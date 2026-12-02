"""Independent probability, capacity and scoped recall fixtures.

Only fixed typed data; no new authority, live schedules or causal proof.
Optional recall and Pareto comparators remain optional in the base operation.
"""
def paths(*names):
    return tuple('deepthort_local/'+name+'.py' for name in names)

PROFILES={
    '--bayesian-query':(('pyagrum','pgmpy','numpy'),paths('intelligence_bayesian')),
    '--causal-discovery':(('causal-learn','numpy'),paths('intelligence_causal','intelligence_bayesian')),
    '--capacity-study':(('optuna','simpy'),paths('intelligence_capacity_study','intelligence_simulation','intelligence_relational','intelligence_unification')),
    '--rank-recall':(('rank-bm25','numpy','rapidfuzz','jellyfish'),paths('recall_ranking','intelligence_vocabulary','intelligence_sparse_recall','intelligence_linguistic','intelligence_lexical_similarity','intelligence_wordnet','intelligence_word_senses')),
}

def require(condition):
    if not condition:raise RuntimeError('Independent probability/recall fixture disagrees with expected result')

BAYES={'nodes':[{'name':'fault','parents':[],'p_true':['1/10']},
                {'name':'signal','parents':['fault'],'p_true':['1/5','4/5']}],
       'evidence':{'signal':1},'query':'fault'}

def bayesian():
    from .intelligence_bayesian import solve_backends,checked_backends
    result=checked_backends(BAYES,solve_backends(BAYES))
    require(result['posterior']=='4/13' and result['verified_backends']==['pyAgrum','pgmpy']
            and result['independent_exact_check'] is True and result['causal_claim_verified'] is False)
    both={'nodes':BAYES['nodes']+[{'name':'alarm','parents':['fault','signal'],
           'p_true':['0','1/3','2/3','1']}],'evidence':{'alarm':1,'signal':1},'query':'fault'}
    require(checked_backends(both,solve_backends(both))['posterior']=='4/7')
    impossible={'nodes':[{'name':'fault','parents':[],'p_true':['0']}],
                'evidence':{'fault':1},'query':'fault'}
    require(checked_backends(impossible,solve_backends(impossible))['status']=='impossible_evidence')

def causal_case():
    import numpy as np
    rng=np.random.default_rng(192)
    a,b,noise=rng.normal(size=(3,4000))
    c=a+b+noise*.7
    return {'variables':['A','B','C'],'rows':np.column_stack((a,b,c)).tolist(),'alpha':.001}

def causal_result(spec,receipt):
    from .intelligence_causal import checked
    result=checked(spec,receipt)
    return ({(e['source'],e['target'],e['kind']) for e in result['edges']}==
            {('A','C','directed_hypothesis'),('B','C','directed_hypothesis')}
            and result['causal_claim_verified'] is False
            and result['intervention_effect_estimated'] is False
            and result['authority'] is False)

def causal():
    from .intelligence_causal import solve
    spec=causal_case()
    require(causal_result(spec,solve(spec)))
    singular=dict(spec,rows=[[i,i,i] for i in range(30)])
    try:solve(singular)
    except ValueError:pass
    else:raise RuntimeError('Singular causal fixture was accepted')

JOBS=[{'name':'A','arrival':0,'duration':2},{'name':'B','arrival':0,'duration':2},
      {'name':'C','arrival':0,'duration':8}]
CAPACITY={'candidates':[1,2,3],'deadline':10}

def capacity():
    from .intelligence_capacity_study import solve,checked
    result=checked(3,JOBS,CAPACITY,solve(3,JOBS,CAPACITY))
    require(result['status']=='deadline_met' and result['selected']['capacity']==2
            and result['all_supplied_candidates_checked'] is True
            and result['assumptions_only'] is True and result['authority'] is False)
    impossible=dict(CAPACITY,deadline=1)
    result=checked(3,JOBS,impossible,solve(3,JOBS,impossible))
    require(result['status']=='deadline_unmet' and result['selected'] is None)

RECALL=[{'id':'A','observation':'blue menu'},{'id':'B','observation':'phonetic recall'}]

def recall():
    from .recall_ranking import rank,COMPARISON_STATES
    for query,rows,order in (
            ('fonetic',RECALL,['B','A']),
            ('fonetic blue',RECALL,['A','B']),
            ('fonetic',RECALL+[{'id':'C','observation':'phonetik notes'}],['A','B','C']),
            ('',RECALL,['A','B'])):
        result=rank(query,rows)
        require(result['order']==order and result['sparse_comparison'] in COMPARISON_STATES)
    # Optional segmentation and sparse comparators are not prerequisites
    # for base BM25+ availability. Full smoke still tests their actual use.

def run_fixture(mode):
    handlers=dict(zip(PROFILES,(bayesian,causal,capacity,recall)))
    if mode not in handlers:raise ValueError('Unknown prepared probability/recall profile')
    handlers[mode]()
    return {'mode':mode,'status':'passed','fixture_only':True}
