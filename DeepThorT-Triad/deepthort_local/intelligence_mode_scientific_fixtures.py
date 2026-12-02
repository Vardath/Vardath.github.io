"""Prepared scientific profiles for shared native NumPy runtime.

Uses existing independent exact or bounded result checks. Does not change
installed packages, schedule actual work, or claim universal optimality.
"""
def paths(*names):
    return tuple('deepthort_local/'+name+'.py' for name in names)

PROFILES={
    '--scientific-linear-check':(('scipy','numpy','packaging'),paths('intelligence_numerical','mathematics','scientific_computing','typed_project_tool','statistical_analysis','pdf_diagrams')),
    '--change-points':(('ruptures','numpy'),paths('intelligence_change_points','mathematics','typed_project_tool')),
    '--sequential-drift':(('river','numpy>=1.23.0','scipy>=1.14.1,<2','pandas>=2.2.3,<3','packaging'),paths('intelligence_sequential_drift','mathematics','typed_project_tool')),
    '--resource-optimization':(('ortools','numpy>=2.0.2','pandas','protobuf','absl-py','immutabledict','packaging'),paths('intelligence_resource_optimization','intelligence_simulation','intelligence_relational','intelligence_unification')),
}

def require(condition):
    if not condition:raise RuntimeError('Independent scientific fixture disagrees with expected result')

def numerical():
    from .intelligence_numerical import solve,compare
    for matrix,rhs,wanted in (([['2','1'],['1','-1']],['7','2'],['3','1']),
                               ([['0','1'],['1','0']],['5','2'],['2','5']),
                               ([['3']],['1'],['1/3'])):
        require(compare(wanted,solve(matrix,rhs))=='verified')
    require(compare(['3','1'],{'values':[3.0,2.0]})=='disagreement')
    sensitive=solve([['1','0'],['0','1/1000000000000']],['1','1/1000000000000'])
    require(compare(['1','1'],sensitive)=='ill_conditioned')
    require(sensitive['condition_number_2']>=1e11)
    # Exact nonsingular matrix whose distinct rational rows round to the same float64 row.
    rounded=solve([['1','1'],['1','100000000000000000001/100000000000000000000']],['2','200000000000000000001/100000000000000000000'])
    require(compare(['1','1'],rounded)=='ill_conditioned')

def change_points():
    from .intelligence_change_points import solve
    spec={'count':1,'min_segment':4}
    require(solve(['0']*12+['10']*12,spec)=={'points':[12]})
    require(solve(['5']*24,spec)=={'points':[]})
    from fractions import Fraction
    from .intelligence_change_points import filter_gain
    values=['0']*12+['10']*12
    threshold={'count':2,'min_segment':4,'min_gain_fraction':'1/10'}
    native=solve(values,threshold)['points']
    kept,evidence=filter_gain(values,native,Fraction(1,10))
    require(kept==[12] and len(evidence)==len(native))

def drift():
    from .intelligence_sequential_drift import solve,checked
    spec={'delta':'1/500'}
    stream=['0']*256+['1']*256
    signals=checked(solve(stream,spec),len(stream))
    require(bool(signals) and all(256<i<=512 for i in signals))
    require(solve(['0']*512,spec)=={'signals':[]})
    require(solve(stream[:256],spec)=={'signals':[]})
    require(solve(stream[:384],spec)['signals']==[i for i in signals if i<=384])

def optimization():
    from .intelligence_resource_optimization import solve,checked
    jobs=[{'name':'A','arrival':0,'duration':2},{'name':'B','arrival':0,'duration':2},
          {'name':'C','arrival':0,'duration':8}]
    result=checked(2,jobs,solve(2,jobs))
    require(result['status']=='optimal' and result['schedule']['finish']==8 and result['fifo_finish']==10)
    require(result['feasibility_checked'] is True and result['independent_optimality_verified'] is False)
    require(solve(2,[])=={'status':'optimal','schedule':[]})

def run_fixture(mode):
    handlers=dict(zip(PROFILES,(numerical,change_points,drift,optimization)))
    if mode not in handlers:raise ValueError('Unknown prepared scientific profile')
    handlers[mode]()
    return {'mode':mode,'status':'passed','fixture_only':True}
