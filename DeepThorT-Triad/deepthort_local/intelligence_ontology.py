"""Conditional OWL transitivity over exact, source-located asserted edges."""
import sys
from collections import deque
from importlib.metadata import version

def validate(nodes,edges,source,target):
    if not isinstance(nodes,list) or not nodes or any(not isinstance(n,str) or not n for n in nodes) or len(set(nodes))!=len(nodes):
        raise ValueError('Unique node IDs required')
    known=set(nodes)
    if not isinstance(source,str) or not isinstance(target,str) or source not in known or target not in known or not isinstance(edges,list):
        raise ValueError('Unknown ontology endpoint')
    seen=set()
    for row in edges:
        if (not isinstance(row,dict) or set(row)!={'id','from','to'}
                or any(not isinstance(row[k],str) or not row[k] for k in row)
                or row['id'] in seen or row['from'] not in known or row['to'] not in known):
            raise ValueError('Invalid premise edge')
        seen.add(row['id'])

def proof(nodes,edges,source,target):
    """Independent positive-length path; preserves premise identifiers."""
    validate(nodes,edges,source,target)
    adjacency={n:[] for n in nodes}
    for row in edges:adjacency[row['from']].append(row)
    pending=deque([(source,[])])
    visited={source}
    while pending:
        node,path=pending.popleft()
        for edge in adjacency[node]:
            end=edge['to'];next_path=path+[edge['id']]
            if end==target:return next_path
            if end not in visited:
                visited.add(end);pending.append((end,next_path))
    return None

def entail(nodes,edges,source,target):
    """Real local RDFLib/OWL-RL, no external graph loading or URI input."""
    from rdflib import Graph, URIRef, RDF, OWL
    from owlrl import DeductiveClosure, OWLRL_Semantics
    pins={'rdflib':'7.6.0','owlrl':'7.6.2','pyparsing':'3.3.2'}
    if sys.version_info<(3,11):pins['isodate']='0.7.2'
    if any(version(k)!=v for k,v in pins.items()):
        raise RuntimeError('Unexpected ontology dependency version')
    validate(nodes,edges,source,target)
    names={n:URIRef('urn:deepthor:node:'+str(i)) for i,n in enumerate(nodes)}
    predicate=URIRef('urn:deepthor:predicate:conditional-transitivity')
    graph=Graph()
    graph.add((predicate,RDF.type,OWL.TransitiveProperty))
    for e in edges:graph.add((names[e['from']],predicate,names[e['to']]))
    DeductiveClosure(OWLRL_Semantics,axiomatic_triples=False,datatype_axioms=False).expand(graph)
    return {'entailed':(names[source],predicate,names[target]) in graph}
