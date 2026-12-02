"""Fixed native mathematics, graph, constraint and correction fixtures.

Evidence is limited to these typed cases; no new permissions or model claims.
"""
def paths(*names):
    return tuple('deepthort_local/'+name+'.py' for name in names)

PROFILES={
    '--mathematical':(('sympy','mpmath'),paths('mathematical_reasoning')),
    '--relationships':(('networkx',),paths('graph_reasoning')),
    '--symbolic':(('z3-solver',),paths('symbolic_reasoning')),
    '--memory-contract-feedback':(('jsonschema','attrs','referencing','jsonschema-specifications','rpds-py'),paths('intelligence_contracts','memory_governor','structured_source')),
}

def require(condition):
    if not condition:raise RuntimeError('Independent core fixture disagrees with expected result')

def mathematics():
    from .mathematical_reasoning import solve_linear
    require(solve_linear([[2,1],[1,-1]],[7,2])=={'status':'unique','values':['3','1'],'verified_by_substitution':True})
    require(solve_linear([[3]],[1])=={'status':'unique','values':['1/3'],'verified_by_substitution':True})
    require(solve_linear([[1],[1]],[1,2])=={'status':'inconsistent'})
    require(solve_linear([[1,1]],[2])=={'status':'underdetermined','rank':1,'variables':2})

def relationships():
    from .graph_reasoning import relationships as solve
    nodes=['A','B','C','D'];edges=[['A','B'],['B','C']]
    require(solve(nodes,edges,'A','C')=={'status':'path_found','path':['A','B','C'],'reachable':['B','C'],'acyclic':True,'evidence_scope':'supplied_edges_only'})
    require(solve(nodes,edges,'A','D')=={'status':'no_path','path':None,'reachable':['B','C'],'acyclic':True,'evidence_scope':'supplied_edges_only'})
    require(solve(nodes,edges+[['C','A']],'A','C')['acyclic'] is False)

def precedence():
    from .symbolic_reasoning import examine
    tasks=['A','B','C'];edges=[['R1','A','B'],['R2','B','C']]
    require(examine(tasks,edges)=={'status':'consistent','feasible_order':tasks})
    require(examine(tasks,edges+[['R3','C','A']])=={'status':'inconsistent','conflicting_requirements':['R1','R2','R3']})

def correction():
    from .intelligence_contracts import diagnose
    require(diagnose('MEMORY_SELECT','{"keep":["N1"],"reason":"Relevant"}',['N1'])=={'codes':[]})
    require(diagnose('MEMORY_SELECT','{"keep":["unknown"],"reason":"Relevant"}',['N1'])=={'codes':['enum']})
    require(diagnose('MEMORY_SELECT','not json',['N1'])=={'codes':['json']})
    row='{"id":"N1","basis":"OBSERVATION","direct":true,"compatible":true}'
    require(diagnose('SENTINEL_MEMORY_CHALLENGE','{"checks":['+row+','+row+']}',['N1','N2'])=={'codes':['coverage']})

def run_fixture(mode):
    handlers=dict(zip(PROFILES,(mathematics,relationships,precedence,correction)))
    if mode not in handlers:raise ValueError('Unknown independent core profile')
    handlers[mode]()
    return {'mode':mode,'status':'passed','fixture_only':True}
