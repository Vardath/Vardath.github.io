"""Discrete-event comparison of explicit finite FIFO resource scenarios.

Simulation is advisory and does not admit, run or reschedule actual work.
Durations and arrival times are supplied assumptions, not measured predictions.
"""
from heapq import heapify,heappop,heappush
from importlib.metadata import version
from .intelligence_relational import literal

def validate(capacity,jobs):
    if type(capacity) is not int or capacity<1:
        raise ValueError('Capacity must be a positive integer')
    if not isinstance(jobs,list):raise ValueError('Expected finite job list')
    seen=set()
    for job in jobs:
        if (not isinstance(job,dict) or set(job)!={'name','arrival','duration'}
                or not literal(job['name']) or job['name'] in seen
                or type(job['arrival']) is not int or job['arrival']<0
                or type(job['duration']) is not int or job['duration']<1):
            raise ValueError('Expected unique jobs with nonnegative arrival and positive duration')
        seen.add(job['name'])
    return sorted(jobs,key=lambda j:j['arrival'])

def report(rows):
    return {'jobs':rows,'finish':max((r['end'] for r in rows),default=0),
            'total_wait':sum(r['wait'] for r in rows)}

def expected(capacity,jobs):
    ordered=validate(capacity,jobs)
    # More slots than submitted jobs cannot change the scenario.
    slots=[0]*min(capacity,len(ordered))
    heapify(slots); rows=[]
    for j in ordered:
        start=max(j['arrival'],heappop(slots))
        end=start+j['duration'];heappush(slots,end)
        rows.append({'name':j['name'],'start':start,'end':end,'wait':start-j['arrival']})
    return report(rows)

def solve(capacity,jobs):
    ordered=validate(capacity,jobs)
    if version('simpy')!='4.1.2':raise RuntimeError('Unexpected simulation version')
    import simpy
    env=simpy.Environment()
    resource=simpy.Resource(env,capacity=capacity)
    rows={}
    def process(j):
        yield env.timeout(j['arrival'])
        with resource.request() as request:
            yield request
            start=env.now
            yield env.timeout(j['duration'])
            rows[j['name']]={'name':j['name'],'start':start,'end':env.now,'wait':start-j['arrival']}
    for j in ordered:env.process(process(j))
    env.run()
    return report([rows[j['name']] for j in ordered])

def checked_result(capacity,jobs,result):
    baseline=expected(capacity,jobs)
    if result!=baseline:
        raise ValueError('Simulation disagrees with independent FIFO schedule')
    return dict(baseline,assumptions_only=True,authority=False,claims_verified=False)
