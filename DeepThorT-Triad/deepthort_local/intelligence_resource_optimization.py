"""Advisory minimum-makespan schedules for an explicit resource scenario."""
from importlib.metadata import version
from .intelligence_simulation import validate,expected,report

def checked(capacity,jobs,receipt):
    ordered=validate(capacity,jobs)
    baseline=expected(capacity,jobs)
    if not isinstance(receipt,dict) or set(receipt)!={'status','schedule'}:
        raise ValueError('Invalid optimization receipt')
    status=receipt['status']
    if status not in ('optimal','feasible'):
        raise ValueError('No solver candidate')
    rows=receipt['schedule']
    if not isinstance(rows,list) or len(rows)!=len(ordered):
        raise ValueError('Missing scheduled jobs')
    by_name={j['name']:j for j in ordered}
    seen=set();events=[]
    for row in rows:
        if not isinstance(row,dict) or set(row)!={'name','start','end','wait'}:
            raise ValueError('Invalid scheduled row')
        name=row['name']
        if not isinstance(name,str) or name not in by_name or name in seen:
            raise ValueError('Incorrect job identity')
        seen.add(name);job=by_name[name]
        start,end,wait=(row[k] for k in ('start','end','wait'))
        if (any(type(v) is not int for v in (start,end,wait))
                or start<job['arrival'] or end!=start+job['duration'] or wait!=start-job['arrival']):
            raise ValueError('Schedule violates release or duration')
        events.extend(((start,1),(end,-1)))
    active=0
    # End events precede starts at the same integer instant.
    for _,delta in sorted(events):
        active+=delta
        if not 0<=active<=capacity:raise ValueError('Schedule exceeds capacity')
    result=report(rows)
    if result['finish']>baseline['finish']:
        raise ValueError('Candidate worse than feasible FIFO bound')
    return {'status':status,'schedule':result,'fifo_finish':baseline['finish'],
            'feasibility_checked':True,'independent_optimality_verified':False,
            'assumptions_only':True,'authority':False}

def solve(capacity,jobs):
    from packaging.specifiers import SpecifierSet
    pins={'ortools':'9.15.6755','pandas':'2.3.3','protobuf':'6.33.6','absl-py':'2.3.0','immutabledict':'4.2.1'}
    if any(version(k)!=v for k,v in pins.items()) or version('numpy') not in SpecifierSet('>=2.0.2'):
        raise RuntimeError('Incompatible optimization dependencies')
    from ortools.sat.python import cp_model
    ordered=validate(capacity,jobs)
    if not ordered:return {'status':'optimal','schedule':[]}
    baseline=expected(capacity,jobs)
    horizon=baseline['finish']
    if horizon>=2**60:raise ValueError('Scenario exceeds native integer domain')
    model=cp_model.CpModel()
    starts=[];ends=[];intervals=[]
    for i,j in enumerate(ordered):
        start=model.new_int_var(j['arrival'],horizon-j['duration'],f'start_{i}')
        end=model.new_int_var(j['arrival']+j['duration'],horizon,f'end_{i}')
        intervals.append(model.new_interval_var(start,j['duration'],end,f'job_{i}'))
        starts.append(start);ends.append(end)
        model.add_hint(start,baseline['jobs'][i]['start'])
        model.add_hint(end,baseline['jobs'][i]['end'])
    model.add_cumulative(intervals,[1]*len(ordered),min(capacity,len(ordered)))
    finish=model.new_int_var(0,horizon,'finish')
    model.add_max_equality(finish,ends)
    model.minimize(finish)
    solver=cp_model.CpSolver()
    solver.parameters.num_search_workers=1
    solver.parameters.max_time_in_seconds=15
    status=solver.solve(model)
    if status not in (cp_model.OPTIMAL,cp_model.FEASIBLE):
        raise ValueError('No native optimization candidate within current time budget')
    rows=[{'name':j['name'],'start':solver.value(start),'end':solver.value(end),
           'wait':solver.value(start)-j['arrival']} for j,start,end in zip(ordered,starts,ends)]
    receipt={'status':'optimal' if status==cp_model.OPTIMAL else 'feasible','schedule':rows}
    checked(capacity,jobs,receipt)
    return receipt

def observe(capacity,jobs):
    from .intelligence_runtime import invoke
    try:
        return checked(capacity,jobs,invoke('--resource-optimization',{'capacity':capacity,'jobs':jobs},timeout=30))
    except (ValueError,OSError,RuntimeError,TypeError,KeyError,OverflowError):
        return {'status':'unavailable','schedule':None,'feasibility_checked':False,
                'independent_optimality_verified':False,'assumptions_only':True,'authority':False}
