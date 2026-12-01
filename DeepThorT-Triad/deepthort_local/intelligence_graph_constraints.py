"""SHACL validation of explicit, source-located graph assumptions.

Only typed local records are translated to RDF. No arbitrary SHACL/SPARQL,
external URI loading, inference or graph mutation is allowed by this route.
"""
from importlib.metadata import version

def check(nodes,edges,rules):
    if not isinstance(nodes,list) or not nodes or not isinstance(edges,list) or not isinstance(rules,list) or not rules:
        raise ValueError('Expected nodes, edges and explicit constraints')
    kinds={}
    for n in nodes:
        if (not isinstance(n,dict) or set(n)!={'id','kind'}
                or any(not isinstance(n[k],str) or not n[k].strip() for k in n)
                or n['id'] in kinds):
            raise ValueError('Invalid constraint node')
        kinds[n['id']]=n['kind']
    seen=set()
    for e in edges:
        if (not isinstance(e,dict) or set(e)!={'id','from','to','predicate'}
                or any(not isinstance(e[k],str) or not e[k].strip() for k in e)
                or e['id'] in seen or e['from'] not in kinds or e['to'] not in kinds):
            raise ValueError('Invalid asserted constraint edge')
        seen.add(e['id'])
    ids=set()
    for r in rules:
        if (not isinstance(r,dict) or set(r)!={'id','source','predicate','target_kind','min_count','max_count'}
                or any(not isinstance(r[k],str) or not r[k].strip() for k in ('id','source','predicate'))
                or r['id'] in ids or r['source'] not in kinds
                or (r['target_kind'] is not None and (not isinstance(r['target_kind'],str) or not r['target_kind'].strip()))
                or type(r['min_count']) is not int or r['min_count']<0
                or (r['max_count'] is not None and (type(r['max_count']) is not int or r['max_count']<r['min_count']))):
            raise ValueError('Invalid explicit graph constraint')
        ids.add(r['id'])
    return kinds

def expected(nodes,edges,rules):
    kinds=check(nodes,edges,rules);violations=set()
    for r in rules:
        matches={e['to'] for e in edges if e['from']==r['source'] and e['predicate']==r['predicate']}
        if len(matches)<r['min_count']:violations.add((r['id'],'min_count'))
        if r['max_count'] is not None and len(matches)>r['max_count']:violations.add((r['id'],'max_count'))
        if r['target_kind'] is not None and any(kinds[t]!=r['target_kind'] for t in matches):
            violations.add((r['id'],'target_kind'))
    return {'conforms':not violations,'violations':[{'rule_id':i,'constraint':c} for i,c in sorted(violations)]}

def solve(nodes,edges,rules):
    kinds=check(nodes,edges,rules)
    if version('pyshacl')!='0.40.2':raise RuntimeError('Unexpected SHACL library version')
    from rdflib import Graph,URIRef,Literal,RDF,Namespace
    from pyshacl import validate
    sh=Namespace('http://www.w3.org/ns/shacl#')
    def names(values,category):
        return {v:URIRef('urn:deepthor:'+category+':'+str(i)) for i,v in enumerate(sorted(set(values)))}
    ns=names(kinds,'node')
    cs=names(list(kinds.values())+[r['target_kind'] for r in rules if r['target_kind'] is not None],'kind')
    ps=names([e['predicate'] for e in edges]+[r['predicate'] for r in rules],'predicate')
    shapes=Graph();data=Graph();reverse={}
    for n,k in kinds.items():data.add((ns[n],RDF.type,cs[k]))
    for e in edges:data.add((ns[e['from']],ps[e['predicate']],ns[e['to']]))
    for i,r in enumerate(rules):
        shape=URIRef('urn:deepthor:shape:'+str(i));prop=URIRef('urn:deepthor:property:'+str(i))
        reverse[prop]=r['id']
        for triple in ((shape,RDF.type,sh.NodeShape),(shape,sh.targetNode,ns[r['source']]),
                       (shape,sh.property,prop),(prop,RDF.type,sh.PropertyShape),
                       (prop,sh.path,ps[r['predicate']]),(prop,sh.minCount,Literal(r['min_count']))):
            shapes.add(triple)
        if r['max_count'] is not None:shapes.add((prop,sh.maxCount,Literal(r['max_count'])))
        if r['target_kind'] is not None:shapes.add((prop,sh['class'],cs[r['target_kind']]))
    conforms,report,_=validate(data,shacl_graph=shapes,inference='none',advanced=False,js=False,
                                do_owl_imports=False,abort_on_first=False)
    codes={sh.MinCountConstraintComponent:'min_count',sh.MaxCountConstraintComponent:'max_count',
           sh.ClassConstraintComponent:'target_kind'}
    violations=set()
    for item in report.subjects(RDF.type,sh.ValidationResult):
        shape=report.value(item,sh.sourceShape);component=report.value(item,sh.sourceConstraintComponent)
        if shape not in reverse or component not in codes:raise ValueError('Unexpected SHACL result')
        violations.add((reverse[shape],codes[component]))
    return {'conforms':bool(conforms),'violations':[{'rule_id':i,'constraint':c} for i,c in sorted(violations)]}

def verified(nodes,edges,rules):
    from .intelligence_runtime import invoke
    data={'nodes':nodes,'edges':edges,'rules':rules}
    baseline=expected(**data)
    result=invoke('--graph-constraints',data)
    if result!=baseline or type(result.get('conforms')) is not bool:
        raise ValueError('SHACL result disagrees with independent constraint calculation')
    return dict(baseline,library='pySHACL',claims_verified=False,authority=False,
                interpretation='Conformance to explicit constraints over asserted edges only; missing assertions are not proof of real-world absence.')
