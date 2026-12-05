"""Verify a separately resident fifth memory worker and its actual recall evidence."""
from .triad_profiles import MEMORY_PROFILE
from .triad_acceptance import resident_roles


def resident_memory(health,pid):
    models=resident_roles(health,pid)
    row=health.get('memory_model')
    if (not isinstance(row,dict) or row.get('resident') is not True
            or row.get('name')!=MEMORY_PROFILE[0] or row.get('revision')!=MEMORY_PROFILE[2]
            or type(row.get('pid')) is not int or row['pid']<=0
            or row['pid'] in {pid,*[m['pid'] for m in models.values()]}):
        raise ValueError('Independent fifth memory model not resident; install it or inspect broker memory admission')
    return row


def parallel_recall(health,pid,memory_pid,ask,cancelled):
    """Measure real overlapping generation with independent scoped nomination checks."""
    from concurrent.futures import ThreadPoolExecutor
    import json
    import threading
    import time
    from .memory_governor import parse_selection
    before=health()
    models=resident_roles(before,pid)
    m=resident_memory(before,pid)
    ids={k:v['pid'] for k,v in models.items()}
    retries=before.get('memory_retries',0)
    if (m['pid']!=memory_pid or before.get('serial_memory_mode') is not False or
            m.get('busy') or any(v.get('busy') for v in models.values())):
        return 'inconclusive','Workers busy or protected serial mode; no overlap test started'
    gate=threading.Barrier(2)
    prompt=('Nominate possible historical leads for repairing ship ownership. '
            'N1: Regression: reloading incorrectly resets player ship owner. '
            'N2: Visual test of blue interface text. Return only JSON '
            '{"keep":["record ID"],"reason":"short explanation"}.')
    def work(role,request,tokens):
        gate.wait(timeout=10)
        return ask(role,request,tokens)
    overlap=False
    stopped=False
    try:
        with ThreadPoolExecutor(max_workers=2) as pool:
            mem=pool.submit(work,'memory',prompt,96)
            jan=pool.submit(work,'janus','Return exactly PLAN_READY and nothing else.',32)
            while not (mem.done() and jan.done()):
                stopped=stopped or cancelled()
                try:
                    current=health()
                    cm=resident_memory(current,pid)
                    roles=resident_roles(current,pid)
                    if (cm['pid']==memory_pid and {k:v['pid'] for k,v in roles.items()}==ids
                            and current.get('serial_memory_mode') is False
                            and current.get('memory_retries',0)==retries
                            and cm.get('generating') and roles['janus'].get('generating')):
                        overlap=True
                except (ValueError,TypeError,KeyError,OSError):
                    pass
                time.sleep(.2)
            selected=set(parse_selection(mem.result(),{'N1','N2'}))
            janus=jan.result().strip()
        if stopped or cancelled():return 'cancelled','Stopped after in-flight inference completed'
        final=health()
        if (resident_memory(final,pid)['pid']!=memory_pid
                or {k:v['pid'] for k,v in resident_roles(final,pid).items()}!=ids
                or final.get('serial_memory_mode') is not False
                or final.get('memory_retries',0)!=retries):
            return 'inconclusive','Worker configuration or pressure policy changed'
        if 'N1' not in selected or janus!='PLAN_READY':
            return 'failed','Concurrent memory/JANUS outputs did not meet exact task requirements'
        if not overlap:return 'inconclusive','Both replies correct but simultaneous generation was not observed'
        return 'passed','Native fifth AI and JANUS generated simultaneously, both correct, no worker changes or memory retries'
    except Exception as exc:
        return ('cancelled' if cancelled() else 'blocked',
                'Parallel memory probe unavailable: '+type(exc).__name__)


def exercise(health,pid,live_result,*,cancelled=lambda:False,ask=None):
    if cancelled():return {'status':'cancelled','detail':'Fifth-core test stopped'}
    try:row=resident_memory(health(),pid)
    except (OSError,ValueError,TypeError,KeyError) as error:
        return {'status':'blocked','detail':str(error)[:300]}
    if not live_result or live_result.get('status')!='passed':
        return {'status':'blocked','detail':'Independent live governed recall must finish successfully first'}
    cases=live_result.get('evidence',{}).get('memory_cases',{})
    expected_calls={'ownership':1,'prices':1,'advice_only':0}
    if set(cases)!=set(expected_calls) or any(
        cases[k].get('memory_core_status')!='passed' or cases[k].get('memory_core_calls') not in ((1,2) if n else (0,))
        for k,n in expected_calls.items()):
        return {'status':'failed','detail':'Memory worker missed a required lead or failed to supply a valid scoped nomination. Sentinel recovery is not a worker pass.',
                'evidence':{'pid':row['pid'],'memory_cases':cases}}
    evidence={'pid':row['pid'],'memory_cases':cases}
    if ask is not None:
        status,detail=parallel_recall(health,pid,row['pid'],ask,cancelled)
        evidence['simultaneous_roles']=['memory','janus'] if status=='passed' else []
        return {'status':status,'detail':'Exact governed recall passed. '+detail,'evidence':evidence}
    return {'status':'passed','detail':'Memory worker surfaced required leads; Sentinel independently governed exact delivery; advisory-only records were excluded. Live overlap not exercised.',
            'evidence':evidence}


def exercise_instances(health,pid,ask,cancelled=lambda:False,*,count=2):
    """Exercise every production Memory worker despite an individual failure.

    Keep the ordinary logical role and round-robin dispatcher. Counter deltas
    establish attribution, rather than guessing from invocation order.
    """
    from .memory_governor import parse_selection
    from .triad_errors import http_failure,error_record
    from urllib.error import HTTPError
    def snapshot():
        h=health()
        models=resident_roles(h,pid)
        row=h.get('memory_model',{})
        instances=row.get('instances',[])
        if row.get('configured_instances')!=count or row.get('resident_instances')!=count or len(instances)!=count:
            raise ValueError('Configured production Memory instances are not resident')
        if {r.get('instance') for r in instances}!=set(range(1,count+1)):
            raise ValueError('Invalid Memory instance identities')
        ids=[r.get('pid') for r in instances]
        if (any(type(v) is not int or v<=0 for v in ids) or len(set(ids))!=count
                or set(ids)&{pid,*[m['pid'] for m in models.values()]}
                or any(r.get('resident') is not True or
                    any(type(r.get(k)) is not int or r[k]<0 for k in ('attempted','completed','failed'))
                    for r in instances)):
            raise ValueError('Invalid independent Memory process receipts')
        return {r['pid']:{k:r[k] for k in ('instance','attempted','completed','failed')} for r in instances}
    try:before=snapshot()
    except Exception as exc:return {'status':'blocked','detail':str(exc)[:200]}
    prompt=('Nominate possible historical leads for repairing ship ownership. '
            'N1: Regression: reloading incorrectly resets player ship owner. '
            'N2: Visual test of blue interface text. Return only JSON '
            '{"keep":["record ID"],"reason":"short explanation"}.')
    calls=[];attributed=set();previous=before;unattributed=False
    def evidence():
        return {'pids':sorted(before),
                'per_instance_completed':{str(k):previous[k]['completed']-v['completed'] for k,v in before.items() if k in previous},
                'correct_replies':sum(c['status']=='passed' for c in calls),
                'recall_attempts':calls}
    for turn in range(count):
        if cancelled():return {'status':'cancelled','detail':'Memory pool test cancelled','evidence':evidence()}
        call={'turn':turn+1,'status':'failed'}
        try:
            raw=ask('memory',prompt,96)
        except Exception as exc:
            failure=http_failure(exc) if isinstance(exc,HTTPError) else exc
            call.update(status='blocked',error_code=error_record(failure)['code'])
        else:
            try:correct='N1' in parse_selection(raw,{'N1','N2'})
            except (ValueError,TypeError,KeyError):correct=False
            call.update(status='passed' if correct else 'failed')
            if not correct:call['error_code']='invalid_or_incorrect_selection'
        calls.append(call)
        try:current=snapshot()
        except Exception:
            return {'status':'inconclusive','detail':'Memory residency changed during recall; prior attempts retained','evidence':evidence()}
        if set(current)!=set(previous) or any(current[k]['instance']!=previous[k]['instance'] for k in previous):
            return {'status':'inconclusive','detail':'Memory process identity changed during recall','evidence':evidence()}
        deltas={k:tuple(current[k][f]-previous[k][f] for f in ('attempted','completed','failed')) for k in current}
        changed=[k for k,v in deltas.items() if v!=(0,0,0)]
        if len(changed)==1:
            worker=changed[0];delta=deltas[worker]
            expected=(1,0,1) if call['status']=='blocked' else (1,1,0)
            if delta==expected and worker not in attributed:
                call.update(pid=worker,instance=current[worker]['instance'])
                attributed.add(worker)
            else:unattributed=True
        else:unattributed=True
        previous=current
    if unattributed or attributed!=set(before):
        return {'status':'inconclusive','detail':'Concurrent work or unmatched recall counters prevented unique attribution; individual outcomes retained','evidence':evidence()}
    passed=all(c['status']=='passed' for c in calls)
    return {'status':'passed' if passed else 'failed',
            'detail':f'All {count} distinct Memory workers were exercised through the ordinary broker; '+str(sum(c['status']=='passed' for c in calls))+f'/{count} scoped nomination replies passed.',
            'evidence':evidence()}


def exercise_parallel_instances(health,pid,ask,cancelled=lambda:False,*,count=2):
    """Measure the first wave, then permit production-style format correction.

    Distinct required nomination oracles, one completion per original PID, no changes
    to admission limits and no success when execution was only serial. A format
    retry cannot establish overlap or replace an incorrect valid nomination.
    """
    from concurrent.futures import ThreadPoolExecutor
    import threading
    import time
    from .memory_governor import parse_nomination,specialist_prompt,correction_prompt,MEMORY_SPECIALIST_TOKENS
    def snapshot():
        h=health();models=resident_roles(h,pid)
        row=h.get('memory_model',{});rs=row.get('instances',[])
        if row.get('configured_instances')!=count or row.get('resident_instances')!=count or len(rs)!=count:
            raise ValueError('Configured Memory instances not resident')
        if {r.get('instance') for r in rs}!=set(range(1,count+1)):
            raise ValueError('Invalid Memory identities')
        ids={r.get('pid') for r in rs}
        if len(ids)!=count or any(type(i) is not int or i<=0 for i in ids) or ids&{pid,*[v['pid'] for v in models.values()]}:
            raise ValueError('Invalid Memory PIDs')
        if any(not r.get('resident') or any(type(r.get(k)) is not int or r[k]<0 for k in ('attempted','completed','failed')) for r in rs):
            raise ValueError('Invalid Memory counters')
        return h,{r['pid']:r for r in rs}
    evidence={'maximum_observed_simultaneous':0,'calls':[]}
    def done(status,detail):return {'status':status,'detail':detail,'evidence':evidence}
    if cancelled():return done('cancelled','Concurrent Memory test cancelled')
    try:
        initial,before=snapshot()
        if any(r.get('busy') for r in before.values()):
            return done('inconclusive','Memory pool busy before concurrent test')
    except (ValueError,TypeError,KeyError,OSError) as exc:return done('blocked',str(exc)[:200])
    gate=threading.Barrier(count)
    cases=[('ship ownership','saved player ship becomes NPC','blue menu text'),
           ('trade prices','saved price differs from approved price','background music'),
           ('docking permission','denied unauthorized docking','icon color'),
           ('save integrity','save checksum mismatch','menu font')]
    def fixture(i):
        subject,relevant,distractor=cases[i]
        correct='N1' if i%2==0 else 'N2'
        other='N2' if correct=='N1' else 'N1'
        focus='Investigate the regression in '+subject
        prompt=specialist_prompt(focus,focus,'diagnostic','',[
            {'id':correct,'kind':'observation','observation':'Regression: '+relevant},
            {'id':other,'kind':'observation','observation':'Visual/audio observation: '+distractor},
        ])
        return {'case':subject,'status':'failed','required_id':correct},prompt
    def nominate(row,prompt):
        try:raw=ask('memory',prompt,MEMORY_SPECIALIST_TOKENS)
        except Exception as exc:
            return dict(row,error=type(exc).__name__,reason='worker_request_failed')
        try:selected=parse_nomination(raw,{'N1','N2'})
        except (ValueError,TypeError,KeyError):
            return dict(row,reason='invalid_scoped_reply')
        return dict(row,status='passed' if row['required_id'] in selected else 'failed',nominated_ids=selected)
    def task(i):
        row,prompt=fixture(i)
        gate.wait(timeout=10)
        return nominate(row,prompt)
    identity_changed=False
    with ThreadPoolExecutor(max_workers=count) as executor:
        futures=[executor.submit(task,i) for i in range(count)]
        while not all(f.done() for f in futures):
            try:
                h,rows=snapshot()
                if set(rows)!=set(before) or any(rows[k]['instance']!=before[k]['instance'] for k in before):
                    identity_changed=True
                else:
                    overlap=sum(r.get('generating') is True for r in rows.values())
                    evidence['maximum_observed_simultaneous']=max(evidence['maximum_observed_simultaneous'],overlap)
            except (ValueError,TypeError,KeyError,OSError):identity_changed=True
            time.sleep(.2)
        evidence['calls']=[f.result() for f in futures]
    if cancelled():return done('cancelled','Stopped after in-flight Memory requests completed')
    try:final,after=snapshot()
    except (ValueError,TypeError,KeyError,OSError):return done('inconclusive','Memory residency changed during concurrent test')
    if identity_changed or set(after)!=set(before) or any(after[k]['instance']!=before[k]['instance'] for k in before):
        return done('inconclusive','Memory process identities changed during concurrent test')
    deltas={str(before[k]['instance']):[after[k][f]-before[k][f] for f in ('attempted','completed','failed')] for k in before}
    evidence['per_instance_counter_deltas']=deltas
    if any(d!=[1,1,0] for d in deltas.values()):
        return done('inconclusive','Could not attribute exactly one successful call to every original worker')
    if evidence['maximum_observed_simultaneous']!=count:
        return done('inconclusive','Full simultaneous generation was not observed under current resource admission')
    corrections=[]
    evidence['format_corrections']=corrections
    previous=after
    for i,row in enumerate(evidence['calls']):
        if row.get('reason')!='invalid_scoped_reply':continue
        if cancelled():return done('cancelled','Stopped before format correction')
        baseline,prompt=fixture(i)
        retry=nominate(baseline,correction_prompt('MEMORY_SELECT',prompt))
        corrections.append(retry)
        if cancelled():return done('cancelled','Stopped after format correction')
        try:_,current=snapshot()
        except (ValueError,TypeError,KeyError,OSError):
            return done('inconclusive','Memory residency changed during format correction')
        if set(current)!=set(before) or any(current[k]['instance']!=before[k]['instance'] for k in before):
            return done('inconclusive','Memory process identities changed during format correction')
        delta={k:[current[k][f]-previous[k][f] for f in ('attempted','completed','failed')] for k in before}
        changed=[k for k,v in delta.items() if v!=[0,0,0]]
        expected_delta=[1,0,1] if retry.get('reason')=='worker_request_failed' else [1,1,0]
        if len(changed)!=1 or delta[changed[0]]!=expected_delta:
            return done('inconclusive','Could not attribute the format correction to a resident Memory worker')
        retry['instance']=before[changed[0]]['instance']
        previous=current
    corrected={c['case'] for c in corrections if c['status']=='passed'}
    if any(c['status']!='passed' and c['case'] not in corrected for c in evidence['calls']):
        return done('failed','One or more Memory nominations missed the required lead or did not return a valid scoped reply')
    detail='All configured native Memory processes generated simultaneously and all scoped nomination oracles passed'
    if corrected:detail+=f'; {len(corrected)} malformed reply corrected once after the overlap check'
    return done('passed',detail)
