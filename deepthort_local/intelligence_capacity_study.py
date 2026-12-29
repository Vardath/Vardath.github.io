"""Explicit finite Optuna capacity studies, never live resource admission.

The user/operative supplies the candidate capacities and a deadline. Every
candidate uses the same FIFO simulation assumptions and exact host replay.
"""
from importlib.metadata import version
from .intelligence_simulation import validate,expected,checked_result,solve as simulate

def parameters(capacity,jobs,spec):
    validate(capacity,jobs)
    if (not isinstance(spec,dict) or set(spec)!={'candidates','deadline'}
            or type(spec['deadline']) is not int or spec['deadline']<0):
        raise ValueError('Expected candidate capacities and nonnegative integer deadline')
    choices=spec['candidates']
    if (not isinstance(choices,list) or not choices
            or any(type(c) is not int or not 1<=c<=capacity for c in choices)
            or len(set(choices))!=len(choices)):
        raise ValueError('Expected unique positive candidate capacities within supplied maximum')
    return sorted(choices),spec['deadline']

def measurements(capacity,jobs):
    report=expected(capacity,jobs)
    return {'capacity':capacity,'finish':report['finish'],'total_wait':report['total_wait']}

OBJECTIVES=('capacity','finish','total_wait')

def objective_vectors(rows):
    """Keep integer objective ordering exact, including beyond float precision."""
    vectors=[]
    for row in rows:
        values=tuple(row[key] for key in OBJECTIVES)
        if any(type(value) is not int or value<0 for value in values):
            raise ValueError('Expected nonnegative integer objectives')
        vectors.append(values)
    return vectors

def pareto_indices(rows):
    """Reference nondominated set: all three objectives are minimised."""
    vectors=objective_vectors(rows)
    return [i for i,a in enumerate(vectors)
            if not any(all(x<=y for x,y in zip(b,a))
                       and any(x<y for x,y in zip(b,a)) for b in vectors)]

def pymoo_indices(rows, *, sorter=None):
    """R-L18 native nondominated sorting with an independent exact reference.

    Replace each objective by its exact ordinal rank. This preserves
    dominance without rounding large integer durations into float ties.
    Independently verify the candidate front before returning it.
    """
    from operator import index
    vectors=objective_vectors(rows)
    if not vectors:return []
    columns=list(zip(*vectors))
    ranks=[{value:rank for rank,value in enumerate(sorted(set(column)))} for column in columns]
    ranked=[[rank[value] for rank,value in zip(ranks,row)] for row in vectors]
    if sorter is None:
        if version('pymoo')!='0.6.2':raise RuntimeError('Unexpected pymoo version')
        import numpy as np
        from pymoo.util.nds.non_dominated_sorting import NonDominatedSorting
        sorter=lambda values:NonDominatedSorting().do(np.asarray(values,dtype=np.int64),
                                                       only_non_dominated_front=True)
    observed=[]
    for value in sorter(ranked):
        if isinstance(value,bool):raise ValueError('Invalid Pareto index')
        observed.append(index(value))
    expected_indices=pareto_indices(rows)
    if sorted(observed)!=expected_indices:
        raise ValueError('Pymoo front disagrees with exact dominance reference')
    return expected_indices

def checked(capacity,jobs,spec,receipt):
    choices,deadline=parameters(capacity,jobs,spec)
    rows=[measurements(c,jobs) for c in choices]
    if (not isinstance(receipt,dict) or set(receipt) not in ({'trials'},{'trials','pareto_indices'})
            or not isinstance(receipt['trials'],list) or len(receipt['trials'])!=len(rows)):
        raise ValueError('Incomplete capacity study')
    for observed,reference in zip(receipt['trials'],rows):
        if (not isinstance(observed,dict) or set(observed)!=set(reference)
                or any(type(v) is not int for v in observed.values()) or observed!=reference):
            raise ValueError('Capacity study disagrees with exact FIFO replay')
    indices=pareto_indices(rows)
    backend='exact_reference'
    if 'pareto_indices' in receipt:
        observed=receipt['pareto_indices']
        if (not isinstance(observed,list) or any(type(i) is not int for i in observed)
                or observed!=indices):
            raise ValueError('Native Pareto front disagrees with exact dominance reference')
        backend='pymoo_verified'
    feasible=[row for row in rows if row['finish']<=deadline]
    return {'status':'deadline_met' if feasible else 'deadline_unmet',
            'deadline':deadline,'trials':rows,'selected':feasible[0] if feasible else None,
            'pareto_front':[rows[i] for i in indices],
            'pareto_objectives':list(OBJECTIVES),'pareto_backend':backend,
            'all_supplied_candidates_checked':True,'assumptions_only':True,'authority':False}

def solve(capacity,jobs,spec):
    choices,deadline=parameters(capacity,jobs,spec)
    if version('optuna')!='5.1.0':raise RuntimeError('Unexpected Optuna version')
    import optuna
    # Exact grid enumeration, not a claim of unrestricted optimality.
    # Encode deadline feasibility as a small rank rather than float time.
    ranks={c:i for i,c in enumerate(choices)}
    seen={}
    def objective(trial):
        c=trial.suggest_categorical('capacity',choices)
        actual=simulate(c,jobs)
        checked_result(c,jobs,actual)
        row={'capacity':c,'finish':actual['finish'],'total_wait':actual['total_wait']}
        seen[c]=row
        return ranks[c]+(len(choices) if row['finish']>deadline else 0)
    study=optuna.create_study(direction='minimize',sampler=optuna.samplers.GridSampler({'capacity':choices},seed=0))
    study.optimize(objective,n_trials=len(choices),n_jobs=1,show_progress_bar=False)
    receipt={'trials':[seen[c] for c in choices]}
    # Preserve the valid Optuna result if an optional native comparison
    # is unavailable; the independent host front remains authoritative.
    try:
        receipt['pareto_indices']=pymoo_indices(receipt['trials'])
    except (ValueError,RuntimeError,ImportError,OSError):
        pass
    verified=checked(capacity,jobs,spec,receipt)
    if len(study.trials)!=len(choices) or (verified['selected'] is not None and study.best_params.get('capacity')!=verified['selected']['capacity']):
        raise ValueError('Optuna study winner disagrees with independent selection')
    return receipt

def observe(capacity,jobs,spec):
    parameters(capacity,jobs,spec)
    from .intelligence_runtime import invoke
    try:
        return checked(capacity,jobs,spec,invoke('--capacity-study',{'capacity':capacity,'jobs':jobs,'spec':spec},timeout=30))
    except (ValueError,OSError,RuntimeError,TypeError,KeyError,OverflowError):
        return {'status':'unavailable','selected':None,'all_supplied_candidates_checked':False,
                'assumptions_only':True,'authority':False}
