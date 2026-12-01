"""Local observational PC discovery. Edges are hypotheses, not causal proof."""
import math
from importlib.metadata import version
from .intelligence_bayesian import IDENT

VERSION='0.1.4.8'
ASSUMPTIONS=['independent observations','linear Gaussian conditional-independence model',
             'causal Markov and faithfulness assumptions','no unmeasured confounding or selection bias']

def validate(spec):
    if not isinstance(spec,dict) or set(spec)!={'variables','rows','alpha'}:
        raise ValueError('Expected variables, numerical observations and alpha')
    names=spec['variables'];rows=spec['rows'];alpha=spec['alpha']
    if (not isinstance(names,list) or not 2<=len(names)<=12
            or any(not isinstance(n,str) or not IDENT.fullmatch(n) for n in names)
            or len(set(names))!=len(names)):
        raise ValueError('Expected 2–12 unique variable names')
    if type(alpha) not in (int,float) or not math.isfinite(alpha) or not 0<alpha<1:
        raise ValueError('Expected significance level between zero and one')
    if not isinstance(rows,list) or not max(30,len(names)+5)<=len(rows)<=10000:
        raise ValueError('Expected 30–10000 complete observations')
    if any(not isinstance(row,list) or len(row)!=len(names) for row in rows):
        raise ValueError('Observation width differs from variable list')
    for row in rows:
        for v in row:
            if type(v) not in (float,int) or abs(v)>1e100 or not math.isfinite(v):
                raise ValueError('Observations must be finite numbers')
    if any(all(row[i]==rows[0][i] for row in rows) for i in range(len(names))):
        raise ValueError('Constant variables cannot be tested')
    return names,rows,float(alpha)

def checked(spec,receipt):
    names,rows,alpha=validate(spec)
    if not isinstance(receipt,dict) or set(receipt)!={'matrix'}:
        raise ValueError('Expected native endpoint matrix')
    matrix=receipt['matrix'];n=len(names)
    if not isinstance(matrix,list) or len(matrix)!=n or any(not isinstance(r,list) or len(r)!=n for r in matrix):
        raise ValueError('Incorrect endpoint matrix dimensions')
    if any(type(v) is not int or v not in (-1,0,1) for row in matrix for v in row):
        raise ValueError('Unsupported endpoint marker')
    edges=[]
    for i in range(n):
        if matrix[i][i]!=0:raise ValueError('Unexpected self-edge')
        for j in range(i+1,n):
            pair=(matrix[i][j],matrix[j][i])
            if pair==(0,0):continue
            if pair==(-1,1):kind='directed_hypothesis'
            elif pair==(1,-1):kind='directed_hypothesis'
            elif pair==(-1,-1):kind='unoriented'
            elif pair==(1,1):kind='bidirected_conflict'
            else:raise ValueError('Inconsistent edge endpoints')
            a,b=(names[j],names[i]) if pair==(1,-1) else (names[i],names[j])
            edges.append({'source':a,'target':b,'kind':kind})
    return {'status':'observational_hypotheses','algorithm':'PC-stable/Fisher-Z',
            'variables':list(names),'observations':len(rows),'alpha':alpha,'edges':edges,
            'assumptions':list(ASSUMPTIONS),'causal_claim_verified':False,
            'intervention_effect_estimated':False,'authority':False}

def solve(spec):
    names,rows,alpha=validate(spec)
    if version('causal-learn')!=VERSION:raise RuntimeError('Unexpected causal-learn version')
    import numpy as np
    from causallearn.search.ConstraintBased.PC import pc
    data=np.asarray(rows,dtype=float)
    corr=np.corrcoef(data,rowvar=False)
    if not np.isfinite(corr).all() or np.linalg.matrix_rank(corr)<len(names):
        raise ValueError('Singular observation correlation matrix')
    graph=pc(data,alpha=alpha,indep_test='fisherz',stable=True,show_progress=False,verbose=False)
    receipt={'matrix':graph.G.graph.tolist()}
    checked(spec,receipt)
    return receipt


DOWHY_VERSION='0.14'

def adjustment_spec(spec):
    """Validate a supplied DAG and one proposed adjustment set.

    Graph is an explicit assumption, not generated or confirmed by the adapter.
    The bounded first integration uses the standard backdoor criterion only.
    """
    from graphlib import TopologicalSorter,CycleError
    if not isinstance(spec,dict) or set(spec)!={'nodes','edges','observed','treatment','outcome','adjust'}:
        raise ValueError('Expected declared DAG, observed nodes, treatment, outcome and adjustment set')
    nodes=spec['nodes']
    if (not isinstance(nodes,list) or not 2<=len(nodes)<=24
            or any(not isinstance(n,str) or not IDENT.fullmatch(n) for n in nodes)
            or len(set(nodes))!=len(nodes)):
        raise ValueError('Expected unique graph node names')
    known=set(nodes);edges=spec['edges']
    if not isinstance(edges,list) or len(edges)>len(nodes)*(len(nodes)-1):
        raise ValueError('Invalid edge list')
    parents={n:set() for n in nodes};children={n:set() for n in nodes}
    for edge in edges:
        if (not isinstance(edge,list) or len(edge)!=2 or any(not isinstance(n,str) or n not in known for n in edge)
                or edge[0]==edge[1] or edge[0] in parents[edge[1]]):
            raise ValueError('Invalid or repeated directed edge')
        a,b=edge;parents[b].add(a);children[a].add(b)
    try:list(TopologicalSorter(parents).static_order())
    except CycleError:raise ValueError('Expected an acyclic graph') from None
    for key in ('observed','adjust'):
        values=spec[key]
        if (not isinstance(values,list) or any(not isinstance(n,str) or n not in known for n in values)
                or len(set(values))!=len(values)):
            raise ValueError('Expected unique known nodes in '+key)
    t,y=spec['treatment'],spec['outcome']
    observed=set(spec['observed']);adjust=set(spec['adjust'])
    if (not isinstance(t,str) or not isinstance(y,str) or t==y or t not in observed or y not in observed
            or not adjust<=observed or t in adjust or y in adjust):
        raise ValueError('Expected distinct observed treatment/outcome and observed covariates')
    return parents,children,t,y,adjust

def closure(seeds,links):
    reached=set(seeds);pending=list(reached)
    while pending:
        for nxt in links[pending.pop()]-reached:
            reached.add(nxt);pending.append(nxt)
    return reached

def reference_backdoor(spec):
    """Independent ancestral moral-graph d-separation on backdoor DAG."""
    parents,children,t,y,adjust=adjustment_spec(spec)
    if adjust & (closure([t],children)-{t}):
        return False
    # Remove all arrows out of treatment. Preserve edges entering it.
    parents={n:(p-{t}) for n,p in parents.items()}
    ancestors=closure({t,y}|adjust,parents)
    undirected={n:set() for n in ancestors}
    for n in ancestors:
        p=parents[n]&ancestors
        for a in p:
            undirected[n].add(a);undirected[a].add(n)
            undirected[a].update(p-{a})
    for n in adjust:
        undirected.pop(n,None)
    undirected={n:adj-adjust for n,adj in undirected.items()}
    return y not in closure([t],undirected)

def checked_adjustment(spec,receipt):
    expected=reference_backdoor(spec)
    if not isinstance(receipt,dict) or set(receipt)!={'valid'} or type(receipt['valid']) is not bool:
        raise ValueError('Invalid backdoor check receipt')
    if receipt['valid']!=expected:
        raise ValueError('Native backdoor check disagrees with independent graph reference')
    return {'status':'valid_adjustment' if expected else 'invalid_adjustment',
            'adjustment':list(spec['adjust']),'criterion':'standard_backdoor',
            'independent_graph_check':True,'assumed_graph_only':True,
            'causal_claim_verified':False,'effect_estimated':False,'authority':False}

def solve_adjustment(spec):
    """Prepared DoWhy graph comparator. Not dispatched until dependency review."""
    parents,children,t,y,adjust=adjustment_spec(spec)
    if version('dowhy')!=DOWHY_VERSION:raise RuntimeError('Unexpected DoWhy version')
    import networkx as nx
    from dowhy.graph import check_valid_backdoor_set
    # DoWhy graph helper tests d-separation after surgery. Separately
    # exclude treatment descendants per the standard backdoor criterion.
    graph=nx.DiGraph()
    graph.add_nodes_from(parents)
    graph.add_edges_from((p,n) for n,ps in parents.items() for p in ps)
    if adjust & (closure([t],children)-{t}):valid=False
    else:
        valid=bool(check_valid_backdoor_set(graph,[t],[y],list(adjust))['is_dseparated'])
    receipt={'valid':valid}
    checked_adjustment(spec,receipt)
    return receipt
