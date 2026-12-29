"""Prepared independent logic, graph and language verification profiles.

Only exact existing typed operations and fixed local evidence. Optional
lexical enhancements remain optional; no additional installation required.
"""
def paths(*names):
    return tuple('deepthort_local/'+name+'.py' for name in names)

PROFILES={
    '--rules':(('problog',),paths('rule_reasoning')),
    '--rule-text':(('lark','problog'),paths('intelligence_grammar','rule_reasoning')),
    '--default-logic':(('clingo','cffi','pycparser'),paths('intelligence_defaults')),
    '--ontology':(('rdflib','owlrl','pyparsing'),paths('intelligence_ontology')),
    '--graph-constraints':(('pyshacl','rdflib'),paths('intelligence_graph_constraints')),
    '--fuzzy-vocabulary':(('rapidfuzz','jellyfish'),paths('intelligence_vocabulary','intelligence_lexical_similarity','intelligence_wordnet')),
}

def require(condition):
    if not condition:raise RuntimeError('Independent logic/language fixture disagrees with expected result')

def rules():
    from .rule_reasoning import deduce,expected_deduction
    rules=[{'if':['A'],'then':'B'},{'if':['B'],'then':'C'}]
    for facts,status in ((['A'],'entailed'),([], 'not_entailed')):
        result=deduce(facts,rules,'C')
        require(result==expected_deduction(facts,rules,'C') and result['status']==status)

def grammar():
    from .intelligence_grammar import infer,expected_inference
    for text,status in (('fact "A"\nfact "B"\nif "A" and "B" then "C"\nquery "C"','entailed'),
                        ('if "A" then "B"\nquery "B"','not_entailed')):
        result=infer(text)
        require(result==expected_inference(text) and result['deduction']['status']==status)
    try:infer('fact "A"\nquery "A"\nquery "B"')
    except ValueError:pass
    else:raise RuntimeError('Invalid fixture grammar accepted')

def defaults():
    from .intelligence_defaults import solve,checked_result
    spec={'facts':['A'],'rules':[{'then':'B','if':['A'],'unless':['C']}],'query':'B'}
    require(checked_result(**spec,result=solve(**spec))['status']=='necessary_in_solver_models')
    blocked=dict(spec,facts=['A','C'])
    require(checked_result(**blocked,result=solve(**blocked))['status']=='absent_in_solver_models')
    contradiction={'facts':['A'],'rules':[{'then':None,'if':['A'],'unless':[]}],'query':'A'}
    require(solve(**contradiction)=={'with_query':None,'without_query':None})

def ontology():
    from .intelligence_ontology import entail,proof
    spec={'nodes':['A','B','C','D'],'edges':[{'id':'e1','from':'A','to':'B'},{'id':'e2','from':'B','to':'C'}],
          'source':'A','target':'C'}
    require(entail(**spec)=={'entailed':True} and proof(**spec)==['e1','e2'])
    absent=dict(spec,target='D')
    require(entail(**absent)=={'entailed':False} and proof(**absent) is None)

def graph():
    from .intelligence_graph_constraints import solve,expected
    nodes=[{'id':'a','kind':'worker'},{'id':'b','kind':'artifact'},{'id':'c','kind':'worker'}]
    edges=[{'id':'e1','from':'a','to':'b','predicate':'produces'},
           {'id':'e2','from':'a','to':'c','predicate':'produces'}]
    rules=[{'id':'r1','source':'a','predicate':'produces','target_kind':'artifact','min_count':1,'max_count':1}]
    require(solve(nodes,edges,rules)==expected(nodes,edges,rules)=={'conforms':False,'violations':[
            {'rule_id':'r1','constraint':'max_count'},{'rule_id':'r1','constraint':'target_kind'}]})
    require(solve(nodes,edges[:1],rules)==expected(nodes,edges[:1],rules)=={'conforms':True,'violations':[]})
    require(solve(nodes,[],rules)==expected(nodes,[],rules)=={'conforms':False,'violations':[{'rule_id':'r1','constraint':'min_count'}]})

def vocabulary():
    from .intelligence_vocabulary import expand
    require(expand(['documant','spredsheet','colur','document'],['document','spreadsheet','colour','color'])
            =={'suggestions':{'documant':'document','spredsheet':'spreadsheet'}})
    require(expand(['fonetic'],['phonetic','document'])=={'suggestions':{'fonetic':'phonetic'}})
    require(expand(['fonetic'],['phonetic','phonetik'])=={'suggestions':{}})

def run_fixture(mode):
    handlers=dict(zip(PROFILES,(rules,grammar,defaults,ontology,graph,vocabulary)))
    if mode not in handlers:raise ValueError('Unknown prepared logic/language profile')
    handlers[mode]()
    return {'mode':mode,'status':'passed','fixture_only':True}
