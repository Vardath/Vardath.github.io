"""Reviewed, source-located directed knowledge graph from local text.

Edges are reviewer assertions supported by exact quotations, not independent
verification that the asserted predicate is true. No external calls or writes
to the knowledge index; publication uses the existing reviewed tool framework.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deepthort_local import typed_project_tool as guard
from deepthort_local.long_form_writing import ID,literal
from deepthort_local.document_knowledge import MAX_BYTES

SCHEMA='janus-knowledge-graph-v1'
EXTRA=('document',('.txt','.md','.rst','.adoc'))

def locator(evidence):
    if not isinstance(evidence,dict) or set(evidence)!={'line','start','quote'}:
        raise ValueError('Expected exact line, zero-based start and quote')
    if type(evidence['line']) is not int or not 1<=evidence['line']<=MAX_BYTES:
        raise ValueError('Invalid line locator')
    if type(evidence['start']) is not int or not 0<=evidence['start']<MAX_BYTES:
        raise ValueError('Invalid source offset')
    literal(evidence['quote'],500)

def checked(spec):
    if not isinstance(spec,dict) or not {'document','nodes','edges'}<=set(spec) or set(spec)-{'document','nodes','edges','relationship_query','semantic_query','constraint_query'} or not isinstance(spec['document'],str):
        raise ValueError('Expected document, nodes and directed edges')
    nodes=spec['nodes'];edges=spec['edges']
    if not isinstance(nodes,list) or not 1<=len(nodes)<=64 or not isinstance(edges,list) or len(edges)>128:
        raise ValueError('Choose 1–64 nodes and at most 128 edges')
    ids=set();labels=set()
    for n in nodes:
        if not isinstance(n,dict) or set(n)!={'id','label','kind','evidence'} or not isinstance(n['id'],str) or not ID.fullmatch(n['id']) or n['id'] in ids:
            raise ValueError('Invalid or duplicate node ID')
        literal(n['label'],120);literal(n['kind'],80);locator(n['evidence'])
        label=n['label'].casefold()
        if label in labels:raise ValueError('Duplicate node label')
        ids.add(n['id']);labels.add(label)
    seen=set()
    for e in edges:
        if not isinstance(e,dict) or set(e)!={'from','to','predicate','evidence'} or not isinstance(e['from'],str) or not isinstance(e['to'],str):
            raise ValueError('Invalid edge')
        if e['from'] not in ids or e['to'] not in ids:raise ValueError('Unknown edge endpoint')
        literal(e['predicate'],120);locator(e['evidence'])
        key=(e['from'],e['to'],e['predicate'].casefold())
        if key in seen:raise ValueError('Duplicate edge')
        seen.add(key)
    if 'relationship_query' in spec:
        q=spec['relationship_query']
        if not isinstance(q,dict) or set(q)!={'source','target'} or any(not isinstance(q[k],str) or q[k] not in ids for k in ('source','target')):
            raise ValueError('Choose exact known source and target IDs')
    if 'semantic_query' in spec:
        q=spec['semantic_query']
        if (not isinstance(q,dict) or set(q)!={'source','target','predicate','assume_transitive'}
                or any(not isinstance(q[k],str) or q[k] not in ids for k in ('source','target'))
                or q['assume_transitive'] is not True):
            raise ValueError('Semantic query requires known endpoints and explicit conditional transitivity')
        literal(q['predicate'],120)
    if 'constraint_query' in spec:
        from deepthort_local.intelligence_graph_constraints import check
        check([{'id':n['id'],'kind':n['kind']} for n in nodes],
              [dict(id='e'+str(i+1),**{k:e[k] for k in ('from','to','predicate')}) for i,e in enumerate(edges)],
              spec['constraint_query'])
    return spec

def source_lines(raw):
    if not raw or len(raw)>MAX_BYTES or b'\x00' in raw:raise ValueError('Invalid bounded text source')
    return raw.decode('utf-8-sig').splitlines()

def exact_quote(lines,evidence):
    i=evidence['line']-1;start=evidence['start'];quote=evidence['quote']
    if i>=len(lines) or lines[i][start:start+len(quote)]!=quote:
        raise ValueError('Graph evidence does not match exact source')
    return quote

def build(spec,raw):
    checked(spec);lines=source_lines(raw)
    nodes={n['id']:n for n in spec['nodes']}
    adjacency={key:{'outgoing':[],'incoming':[]} for key in nodes}
    for n in nodes.values():
        if n['label'].casefold() not in exact_quote(lines,n['evidence']).casefold():
            raise ValueError('Node label absent from its evidence')
    edges=[]
    for index,e in enumerate(spec['edges']):
        quote=exact_quote(lines,e['evidence']).casefold()
        if any(nodes[key]['label'].casefold() not in quote for key in (e['from'],e['to'])):
            raise ValueError('Both endpoint labels must occur in edge evidence')
        ident='e'+str(index+1)
        edges.append(dict(e,id=ident,status='reviewed_assertion_not_verified'))
        adjacency[e['from']]['outgoing'].append(ident)
        adjacency[e['to']]['incoming'].append(ident)
    result={'schema':'janus-knowledge-graph-result-v1','document':spec['document'],
            'document_sha256':hashlib.sha256(raw).hexdigest(),'nodes':list(nodes.values()),
            'edges':edges,'adjacency':adjacency,'claims_verified':False,'authority':False}
    if 'relationship_query' in spec:
        q=spec['relationship_query']
        from deepthort_local.intelligence_runtime import invoke
        found=invoke('--relationships',{'nodes':list(nodes),
            'edges':[[e['from'],e['to']] for e in edges],**q})
        from deepthort_local.graph_reasoning import checked_relationships
        checked_relationships(list(nodes),[(e['from'],e['to']) for e in edges],**q,result=found)
        path=found['path']
        reachable=found['reachable']
        if not isinstance(reachable,list) or any(not isinstance(v,str) or v not in nodes for v in reachable) or type(found['acyclic']) is not bool:
            raise ValueError('Invalid graph analysis')
        if path is None:
            if found['status']!='no_path' or q['target'] in reachable or q['source']==q['target']:
                raise ValueError('Invalid missing path result')
            evidence=[]
        else:
            if found['status']!='path_found' or not isinstance(path,list) or not path or any(not isinstance(v,str) or v not in nodes for v in path) or path[0]!=q['source'] or path[-1]!=q['target']:
                raise ValueError('Invalid relationship path')
            evidence=[]
            for first,second in zip(path,path[1:]):
                matching=[e['id'] for e in edges if e['from']==first and e['to']==second]
                if not matching:raise ValueError('Relationship path contains an unobserved edge')
                evidence.append(matching)
        result['relationship_analysis']={**found,'source':q['source'],'target':q['target'],
            'path_edge_ids':evidence,'library':'NetworkX','independent_structure_checked':True,
            'claims_verified':False,'authority':False,
            'interpretation':'Structural path through source-located assertions; not a proof of truth, causality, or transitive predicate.'}
    if 'semantic_query' in spec:
        q=spec['semantic_query']
        # Only exact same-predicate source-located assertions enter the graph.
        # Transitivity is an explicit hypothesis, never inferred from a label.
        premises=[{k:e[k] for k in ('id','from','to')} for e in edges if e['predicate']==q['predicate']]
        data={'nodes':list(nodes),'edges':premises,'source':q['source'],'target':q['target']}
        from deepthort_local.intelligence_ontology import proof
        from deepthort_local.intelligence_runtime import invoke
        path=proof(**data)
        found=invoke('--ontology',data)
        if set(found)!={'entailed'} or type(found['entailed']) is not bool or found['entailed']!=(path is not None):
            raise ValueError('Semantic inference failed independent premise verification')
        result['semantic_analysis']={'status':'conditionally_entailed' if path is not None else 'not_entailed',
            'source':q['source'],'target':q['target'],'predicate':q['predicate'],
            'assumptions':{'transitivity':True},'premise_edge_ids':path or [],
            'library':'RDFLib + OWL-RL','claims_verified':False,'authority':False,
            'interpretation':'Conditional inference over supplied assertions and assumed transitivity; not independently verified truth or evidence of causation.'}
    if 'constraint_query' in spec:
        from deepthort_local.intelligence_graph_constraints import verified
        result['constraint_analysis']=verified(
            [{'id':n['id'],'kind':n['kind']} for n in nodes.values()],
            [{k:e[k] for k in ('id','from','to','predicate')} for e in edges],
            spec['constraint_query'])
        result['constraint_analysis']['rules']=spec['constraint_query']
        # Bind every rule result to the complete matching asserted edge set
        # and exact observed target kinds. A zero count is only an absence
        # within this supplied graph, never evidence of absence in reality.
        premises=[]
        for rule in spec['constraint_query']:
            matches=[edge for edge in edges if edge['from']==rule['source']
                     and edge['predicate']==rule['predicate']]
            targets=sorted({edge['to'] for edge in matches})
            premises.append({'rule_id':rule['id'],'source_node_id':rule['source'],
                'observed_edge_ids':[edge['id'] for edge in matches],
                'observed_target_count':len(targets),
                'observed_targets':[{'node_id':ident,'kind':nodes[ident]['kind']} for ident in targets],
                'target_kind_mismatch_ids':[ident for ident in targets
                     if rule['target_kind'] is not None and nodes[ident]['kind']!=rule['target_kind']],
                'violations':[item['constraint'] for item in result['constraint_analysis']['violations']
                              if item['rule_id']==rule['id']]})
        result['constraint_analysis']['premise_receipts']=premises
    return result

def validate(root,plan):
    return guard.validate(root,plan,schema=SCHEMA,checked=checked,output_suffix='.json',extra=EXTRA)
def review(root,source,output,exclude=()):
    plan,spec=guard.review(root,source,output,exclude,schema=SCHEMA,checked=checked,output_suffix='.json',extra=EXTRA)
    _,_,doc=validate(root,plan)
    graph=build(spec,guard.exact(doc,plan['guards'][1],MAX_BYTES))
    return plan,graph
def execute(root,plan):
    spec,dst,doc=validate(root,plan);graph=build(spec,guard.exact(doc,plan['guards'][1],MAX_BYTES))
    payload=json.dumps(graph,ensure_ascii=True,allow_nan=False,sort_keys=True,indent=2).encode()
    digest=guard.publish(payload,dst,lambda:validate(root,plan))
    return {'schema':graph['schema'],'status':'knowledge_graph_structure_verified','output':plan['output'],'sha256':digest,
            'nodes':len(graph['nodes']),'edges':len(graph['edges']),'claims_verified':False}
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--plan',required=True);a=p.parse_args()
    try:print(json.dumps(execute(a.root,json.loads(a.plan)),sort_keys=True),flush=True);return 0
    except Exception as e:
        print(json.dumps({'status':'blocked','error_type':type(e).__name__,'reason':'Graph evidence or reviewed source invalid'}),flush=True);return 1
if __name__=='__main__':sys.exit(main())
