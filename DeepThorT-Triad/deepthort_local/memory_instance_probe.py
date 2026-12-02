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
        from .intelligence_mode_readiness import runtime_read_guard
        with runtime_read_guard(ROOT):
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


def root_peak_commit():
    """Read the actual shared root's historical peak, including Gemma."""
    import os
    from .win_cpu_cap import ExtendedLimitInfo,JobObjectExtendedLimitInformation
    k=kernel();H=wintypes.HANDLE;D=wintypes.DWORD;P=ctypes.c_void_p
    root=fn(k,'OpenJobObjectW',[D,wintypes.BOOL,wintypes.LPCWSTR],H)(
        0x0004,False,os.environ['DEEPTHORT_TRIAD_ROOT_JOB'])
    check(root,'Open shared root for feasibility measurement')
    try:
        limits=ExtendedLimitInfo()
        check(fn(k,'QueryInformationJobObject',[H,ctypes.c_int,P,D,P],wintypes.BOOL)(
            root,JobObjectExtendedLimitInformation,ctypes.byref(limits),ctypes.sizeof(limits),None),
            'Measure shared root peak commit')
        return int(limits.PeakJobMemoryUsed)
    finally:fn(k,'CloseHandle',[H],wintypes.BOOL)(root)


def team_identity(workers,memory_count=2):
    if type(memory_count) is not int or memory_count not in (2,3,4):
        raise ValueError('Unsupported diagnostic Memory count')
    ids=[w['pid'] for w in workers]
    if len(ids)!=3+memory_count or any(type(pid) is not int or pid<=0 for pid in ids) or len(set(ids))!=len(ids):
        raise RuntimeError('Distinct protected text worker processes required')
    if not all(w['alive']() for w in workers):
        raise RuntimeError('A resident worker exited')
    return ids


SCALING_CASES=PROMPTS+(
 ('Select the relevant record for a missing task amendment. A: recorded user amendment supersedes the original storage size. B: unrelated screen colour. Return only JSON with keep (array of IDs) and reason (short explanation).','A'),
 ('Select the relevant record for a repeated compile failure. A: unrelated music tempo. B: verified earlier build test isolated a missing dependency. Return only JSON with keep (array of IDs) and reason (short explanation).','B'),
)

def scaling_recall(workers):
    """Same four fixed cases in order for two, three and four instances."""
    if len(workers) not in (2,3,4):raise ValueError('Unsupported diagnostic Memory count')
    rounds=[]
    started=time.monotonic()
    for offset in range(0,len(SCALING_CASES),len(workers)):
        cases=SCALING_CASES[offset:offset+len(workers)]
        # Measure all Memory residents even during a partial final wave.
        rounds.append(trial(workers,cases))
    return {'rounds':rounds,'requests':[r for wave in rounds for r in wave['requests']],
            'elapsed_seconds':round(time.monotonic()-started,3)}

def exercise_full_team(logs,*,memory_count=2,scaling=False):
    """Actual native resident language workers plus on-demand Gemma.

    Isolated diagnostic, not the running desktop. No extra inference
    during Gemma's generation: Medium must remain safe and serial.
    """
    if type(memory_count) is not int or memory_count not in (2,3,4) or (memory_count!=2 and not scaling):
        raise ValueError('Unsupported diagnostic Memory count')
    from .triad_profiles import PROFILES,ready,total_weights
    from .creative_profile import installed as gemma_installed
    from .creative_core import create_midi,creative_headroom
    from .triad_errors import WORDS
    from .kv_cache_policy import installed_profiles
    from triad_server import Pool,admission,request
    import os
    result={'schema':'deepthort-memory-full-team-feasibility-v1','status':'blocked',
            'memory_revision':MEMORY_PROFILE[2],'runtime':RUNTIME_VERSION,
            'full_desktop_acceptance':False,'simultaneous_generation_proven':False,
            'second_context_tokens':BASE_CONTEXT,'memory_instance_count':memory_count,'scaling_comparison':scaling,'stages':{}}
    stages=result['stages']
    try:
        cap,available,total=verify_root_cap()
        from .intelligence_mode_readiness import runtime_read_guard
        with runtime_read_guard(ROOT):
            if not ready() or not memory_installed() or not gemma_installed():
                raise RuntimeError('All pinned models and native runtime must be installed')
            admission(cap,available,total,total_weights())
            with ExitStack() as stack:
                group,budget=stack.enter_context(model_group())
                result['aggregate_text_worker_cap_bytes']=budget
                pool=Pool()
                pool.cache_profiles=installed_profiles(verify_root_cap(include_cpu=True))
                for role in PROFILES:
                    pool.children[role]=pool.start_cached_worker(stack,group,logs,role)
                memory_specialist_admission()
                pool.memory_child=pool.start_cached_worker(stack,group,logs,'memory')
                def row(child):
                    port,key,pid,alive=child
                    return dict(port=port,key=key,pid=pid,alive=alive)
                team={role:row(child) for role,child in pool.children.items()}
                first=row(pool.memory_child)
                residents=[*team.values(),first]
                stages['original_residency']=sample(residents)
                memories=[first]
                for index in range(2,memory_count+1):
                    memory_specialist_admission()
                    extra=start(stack,group,index,logs)
                    memories.append(extra)
                    residents.append(extra)
                    stages['startup_'+str(index)+'_seconds']=extra['startup_seconds']
                    if not all(w['alive']() for w in residents):raise RuntimeError('Resident worker exited during admission')
                    if len({w['pid'] for w in residents})!=len(residents):raise RuntimeError('Duplicate process identity')
                ids=team_identity(residents,memory_count)
                result['resident_text_pids']=dict(zip([*team,'memory','requested_memory','consolidation_memory','associative_memory'][:3+memory_count],ids))
                if os.getpid() in ids:raise RuntimeError('Probe process cannot be a worker')
                stages['dual_residency']=sample(residents)
                stages['initial_root_peak_commit_bytes']=root_peak_commit()
                def check_text():
                    answers={}
                    for role,worker in team.items():
                        t=time.monotonic()
                        reply=request(worker['port'],'/v1/chat/completions',worker['key'],{
                            'model':role,'messages':[{'role':'user','content':'Return exactly '+WORDS[role]+' and nothing else.'}],
                            'max_tokens':32,'stream':False,'temperature':0},timeout=900)
                        answers[role]={'correct':reply.get('model')==role and reply['choices'][0]['message']['content'].strip()==WORDS[role],
                                       'elapsed_seconds':round(time.monotonic()-t,3)}
                    return answers
                stages['language_before']=check_text()
                stages['memory_before']=scaling_recall(memories) if scaling else trial(memories,PROMPTS)
                if not creative_headroom():
                    raise RuntimeError('Existing Gemma admission cannot accommodate this Memory configuration')
                expected={'bpm':100,'notes':[[60,480],[62,480],[64,480],[65,480]]}
                # The existing Gemma path validates the native PID, shared cap,
                # checkpoint revision, MIDI semantics and actual artifact.
                ready_samples=[]
                def gemma_ready(message):
                    if team_identity(residents,memory_count)!=ids:raise RuntimeError('Resident team changed')
                    ready_samples.append({'text_workers':sample(residents),'root_peak_commit_bytes':root_peak_commit()})
                _,receipt=create_midi(requester='acceptance',scope='memory-full-team-feasibility',
                    brief='Produce MIDI at exactly 100 BPM: four quarter notes, MIDI pitches 60, 62, 64, 65 in this order. No additional notes.',
                    notify=gemma_ready,accept=lambda score:score==expected)
                if (receipt.get('native_inference_verified') is not True or receipt.get('pid') in [os.getpid(),*ids]
                        or type(receipt.get('pid')) is not int or receipt['pid']<=0 or not ready_samples):
                    raise RuntimeError('Independent Gemma native execution not verified')
                stages['gemma']={'pid':receipt['pid'],'revision':receipt['revision'],'artifact_sha256':receipt['sha256'],
                    'ready_samples':ready_samples,'root_peak_commit_bytes':root_peak_commit()}
                if team_identity(residents,memory_count)!=ids:raise RuntimeError('Resident team changed during Gemma task')
                stages['language_after']=check_text()
                stages['memory_after']=scaling_recall(memories) if scaling else trial(memories,PROMPTS)
                stages['final_residency']=sample(residents)
                stages['final_root_peak_commit_bytes']=root_peak_commit()
                if team_identity(residents,memory_count)!=ids:raise RuntimeError('Resident team changed')
                correct=all(r['correct'] for k in ('language_before','language_after') for r in stages[k].values())
                correct=correct and all(r['correct'] for k in ('memory_before','memory_after') for r in stages[k]['requests'])
                result['status']='passed' if correct else 'failed'
                result['detail']='Native synthetic language and recall cases plus exact Gemma MIDI with resident text workers; not full desktop or concurrent all-worker inference acceptance.'
    except Exception as exc:
        result['detail']=type(exc).__name__+': '+str(exc)[:250]
    return result
