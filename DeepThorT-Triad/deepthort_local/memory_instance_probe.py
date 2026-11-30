"""Opt-in Windows feasibility measurement for the exact pinned Memory model.

Run only with the desktop stopped, using the shared capped launcher below.
This is an isolated one/two-worker measurement, not full-team acceptance.
"""
import ctypes
from ctypes import wintypes
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
import json
from pathlib import Path
import secrets
import time

from .triad_profiles import ROOT,MEMORY_PROFILE,RUNTIME_VERSION,memory_installed,model_path
from .triad_job import (kernel,fn,check,child_server,model_group,verify_root_cap,
                        memory_specialist_admission,MEMORY_SPECIALIST_LIMIT)
from .resource_policy import managed_slots
from .kv_cache_policy import BASE_CONTEXT,profile
from .memory_governor import parse_selection

PROMPTS=(
 ('Select the relevant record for a ship ownership reload fault. A: reloading resets the ship owner. B: blue menu text. Return only JSON with keep (array of IDs) and reason (short explanation).','A'),
 ('Select the relevant record for audio playback clipping. A: blue menu text. B: recorded playback clips above maximum level. Return only JSON with keep (array of IDs) and reason (short explanation).','B'),
)

class ProcessMemory(ctypes.Structure):
    _fields_=[('cb',wintypes.DWORD),('PageFaultCount',wintypes.DWORD)]+[
        (name,ctypes.c_size_t) for name in ('PeakWorkingSetSize','WorkingSetSize',
         'QuotaPeakPagedPoolUsage','QuotaPagedPoolUsage','QuotaPeakNonPagedPoolUsage',
         'QuotaNonPagedPoolUsage','PagefileUsage','PeakPagefileUsage','PrivateUsage')]

def memory_sample(pid):
    k=kernel();H=wintypes.HANDLE;D=wintypes.DWORD
    handle=fn(k,'OpenProcess',[D,wintypes.BOOL,D],H)(0x0410,False,pid)
    check(handle,'Open worker for memory measurement')
    try:
        data=ProcessMemory();data.cb=ctypes.sizeof(data)
        psapi=ctypes.WinDLL('psapi',use_last_error=True)
        check(fn(psapi,'GetProcessMemoryInfo',[H,ctypes.POINTER(ProcessMemory),D],wintypes.BOOL)(
            handle,ctypes.byref(data),data.cb),'Measure worker memory')
        return {'private_commit_bytes':int(data.PrivateUsage),
                'working_set_bytes':int(data.WorkingSetSize),
                'peak_working_set_bytes':int(data.PeakWorkingSetSize),
                'peak_commit_bytes':int(data.PeakPagefileUsage)}
    finally:fn(k,'CloseHandle',[H],wintypes.BOOL)(handle)

def sample(workers):
    rows={str(w['pid']):memory_sample(w['pid']) for w in workers}
    cap,available,total,cpu=verify_root_cap(include_cpu=True)
    return {'workers':rows,'sum_private_commit_bytes':sum(r['private_commit_bytes'] for r in rows.values()),
            'sum_working_set_bytes':sum(r['working_set_bytes'] for r in rows.values()),
            'root_cap_bytes':cap,'available_physical_bytes':available,'total_physical_bytes':total,
            'cpu_rate':cpu,'slots':managed_slots((cap,available,total,cpu))}

def start(stack,group,index,logs):
    from triad_server import command,free_port,request
    port=free_port();key=secrets.token_hex(32);started=time.monotonic()
    _,alive=stack.enter_context(child_server(command('memory',port,key,BASE_CONTEXT),ROOT,
        logs/f'memory-feasibility-{index}.log',group=group,memory_specialist=True))
    cache=profile('memory')
    while time.monotonic()-started<900:
        if not alive():raise RuntimeError('Memory worker exited during startup')
        try:health=request(port,'/health',key)
        except Exception:time.sleep(1);continue
        pid=health.get('pid')
        if (health.get('status')=='ok' and health.get('role')=='memory'
                and health.get('backend')=='native-openvino-ir-cpu'
                and health.get('context_tokens')==cache.context and health.get('kv_blocks')==cache.blocks
                and alive.member(pid)):
            return {'pid':pid,'port':port,'key':key,'alive':alive,
                    'startup_seconds':round(time.monotonic()-started,3)}
        time.sleep(1)
    raise RuntimeError('Memory worker startup timed out')

def ask(worker,case):
    from triad_server import request
    prompt,expected=case;started=time.monotonic()
    reply=request(worker['port'],'/v1/chat/completions',worker['key'],{
        'model':'memory','messages':[{'role':'user','content':prompt}],
        'max_tokens':96,'stream':False,'temperature':0},timeout=900)
    try:
        answer=reply['choices'][0]['message']['content']
        passed=reply.get('model')=='memory' and parse_selection(answer,{'A','B'})==[expected]
    except (ValueError,TypeError,KeyError,IndexError):passed=False
    return {'pid':worker['pid'],'correct':passed,'elapsed_seconds':round(time.monotonic()-started,3)}

def trial(workers,cases):
    initial=sample(workers)
    # Respect the same admission policy as production. No parallel attempt
    # unless measured slots permit it; never interpret gaming as a work veto.
    simultaneous=len(cases)>1 and initial['slots']>=len(cases)
    snapshots=[initial]
    results=[]
    with ThreadPoolExecutor(max_workers=len(cases) if simultaneous else 1) as pool:
        pairs=list(zip(workers,cases))
        if not simultaneous:
            for worker,case in pairs:
                future=pool.submit(ask,worker,case)
                while not future.done():
                    snapshots.append(sample(workers));time.sleep(.5)
                results.append(future.result())
        else:
            futures=[pool.submit(ask,worker,case) for worker,case in pairs]
            while not all(f.done() for f in futures):
                snapshots.append(sample(workers));time.sleep(.5)
            results=[f.result() for f in futures]
    snapshots.append(sample(workers))
    return {'requests':results,'concurrent_dispatch':simultaneous,
            'initial':initial,'final':snapshots[-1],
            'peak_sampled_sum_private_commit_bytes':max(s['sum_private_commit_bytes'] for s in snapshots),
            'peak_sampled_sum_working_set_bytes':max(s['sum_working_set_bytes'] for s in snapshots),
            'per_process_peak_commit_bytes':{str(w['pid']):max(s['workers'][str(w['pid'])]['peak_commit_bytes'] for s in snapshots) for w in workers},
            'cpu_rates_observed':sorted({s['cpu_rate'] for s in snapshots})}

def exercise(logs):
    result={'schema':'deepthort-memory-instance-feasibility-v1','status':'blocked',
            'model':MEMORY_PROFILE[0],'revision':MEMORY_PROFILE[2],'runtime':RUNTIME_VERSION,
            'model_path':str(model_path('memory')),'worker_commit_cap_bytes':MEMORY_SPECIALIST_LIMIT,
            'context_tokens':BASE_CONTEXT,'full_team_acceptance':False}
    try:
        verify_root_cap()
        if not memory_installed():raise RuntimeError('Pinned Memory model or native smoke receipt missing')
        with ExitStack() as stack:
            group,budget=stack.enter_context(model_group())
            result['aggregate_worker_cap_bytes']=budget
            first=start(stack,group,1,logs)
            result['one_worker_startup_seconds']=first['startup_seconds']
            result['baseline']=[trial([first],[case]) for case in PROMPTS]
            memory_specialist_admission()
            second=start(stack,group,2,logs)
            if first['pid']==second['pid'] or not first['alive']():raise RuntimeError('Independent residency not established')
            result['second_worker_startup_seconds']=second['startup_seconds']
            result['dual']=trial([first,second],PROMPTS)
            if not all(w['alive']() for w in (first,second)):raise RuntimeError('Worker exited')
            correct=all(r['correct'] for t in [*result['baseline'],result['dual']] for r in t['requests'])
            result['status']='passed' if correct else 'failed'
            result['detail']='Two distinct capped resident processes executed fixed recall cases; full-team fit and simultaneous generation remain unproven.'
    except Exception as exc:
        result['detail']=type(exc).__name__+': '+str(exc)[:250]
    return result
