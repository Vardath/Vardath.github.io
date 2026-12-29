"""Disposable full installed broker with two actual separate pinned Memory models.

The experimental hosted-only mode is never an owner's default. The native
model group and each Memory child retain existing Windows job limits; both
logical recall lanes, actual pinned library calls, and the front desk are
observed through the real HTTP broker, not a mocked worker transport.
"""
from __future__ import annotations
import argparse,json,os,secrets,sys,threading,time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.error import URLError
from ci_native_gemma_midi import hosted_paths
from ci_native_distinct_memory import (LANES,CANDIDATE_REVISION,CANDIDATE_BYTES,cases,
                                      validate_recall,provision_candidate)
from deepthort_local.triad_profiles import ROOT,MEMORY_PROFILE,PROFILES,RECEPTIONIST_PROFILE


def worker_rows(health,*,pid):
    if (health.get('pid')!=pid or health.get('backend')!='native-openvino-ir-cpu'
            or health.get('ready') is not True):raise ValueError('Expected exact ready native broker')
    memory=health.get('memory_model') or {};rows=memory.get('instances',[])
    if (memory.get('configured_instances')!=2 or memory.get('resident_instances')!=2
            or memory.get('recall_scopes')!=['active','long_term','useful'] or len(rows)!=2):
        raise ValueError('Two Memory checkpoints and all three stores required')
    result={}
    for row,lane,revision in zip(rows,LANES,(MEMORY_PROFILE[2],CANDIDATE_REVISION)):
        if (row.get('duty')!=lane or row.get('revision')!=revision or row.get('resident') is not True
                or type(row.get('pid')) is not int or row['pid']<=0 or row.get('restart_state')!='resident'):
            raise ValueError('Exact resident distinct Memory checkpoint identity missing')
        if row.get('instance')!=len(result)+1:raise ValueError('Unexpected Memory slot identity')
        result[lane]=row
    team=health.get('models') or {};front=health.get('receptionist_model') or {}
    if (set(team)!=set(PROFILES) or any(x.get('resident') is not True or type(x.get('pid')) is not int or x['pid']<=0 for x in team.values())
            or front.get('resident') is not True or front.get('stage')!='resident' or type(front.get('pid')) is not int or front['pid']<=0):
        raise ValueError('All four non-Memory native roles must be resident')
    pids=[x['pid'] for x in (*team.values(),front,*result.values())]
    if len(set(pids))!=6:raise ValueError('Six distinct protected model processes required')
    return result


def wait_ready(health,process,*,seconds=1800):
    deadline=time.monotonic()+seconds;stable=None;count=0
    while time.monotonic()<deadline:
        if process.poll() is not None:raise RuntimeError('Owned distinct broker exited during startup')
        try:
            h=health();rows=worker_rows(h,pid=process.pid)
            pids=tuple(rows[x]['pid'] for x in LANES)+(h['receptionist_model']['pid'],)
            if type(h.get('admission_slots')) is not int or h['admission_slots']<=0:raise ValueError('No measured admission')
            count=count+1 if stable==pids else 1;stable=pids
            if count>=3:return h
        except (OSError,URLError,ValueError,KeyError,TypeError,RuntimeError):
            stable=None;count=0
        time.sleep(1)
    raise TimeoutError('Distinct broker did not become stable with all required native roles under unchanged caps')


def verify_delta(before,after,recalls):
    if len(recalls)!=4:raise ValueError('Four actual scoped recalls required')
    for lane in LANES:
        b,a=before[lane],after[lane];rs=[r for r in recalls if r['lane']==lane]
        if len(rs)!=2 or b['pid']!=a['pid'] or any(r['pid']!=a['pid'] or not r['native_tool_selected'] for r in rs):
            raise ValueError('Changed or wrong scoped Memory worker')
        if a['completed']-b['completed']<2 or a['attempted']-b['attempted']!=a['completed']-b['completed'] or a['failed']!=b['failed']:
            raise ValueError('Memory lane counters did not confirm successful real requests')
    return True


def exercise(record,proof):
    from deepthort_local.client import LocalModelClient
    from deepthort_local.intelligence_runtime import invoke
    from deepthort_local.role_library import checked_recall_request,is_recall_selection
    from deepthort_local.triad_job import verify_root_cap,MEMORY_SPECIALIST_LIMIT
    from ci_live_broker_memory import owned_broker
    from ci_secondary_provision import provision
    from triad_server import request
    prereq=proof.with_name('Distinct-broker-prerequisites.json');provision(record,prereq,full_broker=True)
    candidate=provision_candidate()
    token=secrets.token_hex(32);local=threading.local();guard=threading.Lock();intervals=[]
    def trace(mode,data,**kw):
        result=invoke(mode,data,**kw)
        if hasattr(local,'events'):local.events.append({'mode':mode,'data':data,'result':result})
        return result
    def selection(answer,prompt):
        result=checked_recall_request(answer,prompt)
        if is_recall_selection(answer):
            local.native_selections+=1
        return result
    def launched(process):
        def health():return request(8765,'/health',token)
        initial=wait_ready(health,process);before=worker_rows(initial,pid=process.pid)
        started=threading.Event();observed=set();observed_concurrent=False;peak=initial['admission_slots']
        with TemporaryDirectory(prefix='distinct-broker-recalls-',dir=proof.parent) as folder:
            root=Path(folder)
            def lane_task(lane):
                client=LocalModelClient(root/(lane+'.sqlite3'),timeout=None);results=[]
                for session,prompt,packet,expected in cases(lane):
                    local.events=[];local.native_selections=0
                    start=time.monotonic();started.set()
                    answer=client.chat_as('memory',session,prompt,max_tokens=360,library_request=prompt)
                    end=time.monotonic();validate_recall(expected,packet,local.events,answer)
                    if local.native_selections<1:raise ValueError('Actual model tool selection was not observed')
                    with guard:intervals.append({'lane':lane,'start':start,'end':end})
                    results.append({'lane':lane,'pid':before[lane]['pid'],'expected':expected,'order':json.loads(answer)['order'],'native_tool_selected':True})
                return results
            def front_task():
                if not started.wait(timeout=10):raise TimeoutError('Recall never began')
                client=LocalModelClient(root/'frontdesk.sqlite3',timeout=None)
                answer=client.chat_as('receptionist','distinct-broker-frontdesk','Explain the difference between a poem and a novel in one or two sentences.',max_tokens=180)
                if not isinstance(answer,str) or len(answer.split())<6 or not all(t in answer.casefold() for t in ('poem','novel')):
                    raise ValueError('Native receptionist did not return a meaningful independent answer')
                return {'pid':initial['receptionist_model']['pid'],'answer':answer}
            with patch('deepthort_local.intelligence_runtime.invoke',side_effect=trace), \
                 patch('deepthort_local.role_library.checked_recall_request',side_effect=selection), \
                 ThreadPoolExecutor(max_workers=3) as pool:
                fs=[pool.submit(lane_task,lane) for lane in LANES];front=pool.submit(front_task)
                while not all(f.done() for f in (*fs,front)):
                    if process.poll() is not None:raise RuntimeError('Owned distinct broker exited during recall')
                    try:h=health()
                    except (URLError,TimeoutError,ConnectionError):time.sleep(.3);continue
                    worker_rows(h,pid=process.pid)
                    slots={r['slot'] for r in h.get('active_generations',[])};observed.update(slots)
                    peak=max(peak,h.get('admission_slots',0))
                    if {'memory:0','memory:1'}<=slots:observed_concurrent=True
                    time.sleep(.3)
                recalls=[r for f in fs for r in f.result()];reception=front.result()
        final=health();after=worker_rows(final,pid=process.pid);verify_delta(before,after,recalls)
        if reception['pid']!=final['receptionist_model']['pid']:raise ValueError('Front-desk identity changed')
        if not {'memory:0','memory:1'}<=observed:raise ValueError('Did not observe actual separate memory slots')
        cap,_,_,cpu=verify_root_cap(include_cpu=True)
        return {'scope':'installed-distinct-memory-full-broker-candidate','platform':'win32',
                'source_commit':record['source_commit'],'source_tree':record['source_tree'],'setup_sha256':record['setup_sha256'],
                'candidate_verified_bytes':sum(x['size'] for x in candidate['files'].values()),
                'active_revision':MEMORY_PROFILE[2],'long_term_revision':CANDIDATE_REVISION,
                'worker_pids':{k:v['pid'] for k,v in after.items()},'before':before,'after':after,
                'recalls':recalls,'receptionist':reception,'observed_slots':sorted(observed),
                'native_two_memory_generations_observed_together':observed_concurrent,'peak_admission_slots':peak,
                'memory_worker_limit':MEMORY_SPECIALIST_LIMIT,'root_cap_bytes':cap,'cpu_rate':cpu,
                'worker_commit_limit_bytes':final['worker_commit_limit_bytes'],'production_broker_verified':True,
                'production_default_changed':False,'restart_verified':False,'owner_hardware_verified':False,'whole_release_verified':False}
    with patch.dict(os.environ,{'COBBLE_CI_DISTINCT_MEMORY_BROKER':'1'}):
        result=owned_broker([sys.executable,'-E',str(ROOT/'triad_server.py')],ROOT,proof.with_suffix('.broker.log'),token,launched)
    with proof.open('x',encoding='utf8') as f:json.dump(result,f,indent=2)


def main():
    import contextlib,traceback
    from deepthort_local.win_cpu_cap import run_capped,MAX_RAM_PERCENT
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('proof',type=Path);p.add_argument('--capped',action='store_true');a=p.parse_args()
    record,build,proof=hosted_paths(ROOT,a.build,a.proof,env=os.environ,platform=sys.platform)
    log=proof.with_suffix('.diagnostics.log')
    if a.capped:
        with log.open('x',encoding='utf8',buffering=1) as out,contextlib.redirect_stdout(out),contextlib.redirect_stderr(out):
            try:exercise(record,proof)
            except BaseException:traceback.print_exc(file=out);raise
        return
    code=run_capped([sys.executable,'-E',__file__,'--capped',str(build),str(proof)],cwd=str(ROOT),
                    percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,
                    fixed_ram_ceiling=True,policy_event=lambda m:print(m,flush=True))
    for path in (log,proof.with_suffix('.broker.log')):
        if path.is_file():
            with path.open('rb') as f:f.seek(max(0,path.stat().st_size-12000));print(f.read(12000).decode('utf8',errors='replace'),flush=True)
    raise SystemExit(code)

if __name__=='__main__':main()
