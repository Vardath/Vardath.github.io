"""Hosted exact installed native planner with owned, offline browser service."""
import argparse,json,os,sys
from pathlib import Path
from contextlib import redirect_stdout,redirect_stderr
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from ci_native_gemma_midi import hosted_paths

def root_processes(rows):
    import ctypes
    from ctypes import wintypes as w
    from deepthort_local.triad_job import kernel,fn,check,in_job,verify_root_cap
    verify_root_cap(include_cpu=True)
    if not isinstance(rows,list) or not 1<=len(rows)<=32 or sum(x.get('type')=='browser' for x in rows)!=1:
        raise ValueError('Unexpected browser process inventory')
    k=kernel();close=fn(k,'CloseHandle',[w.HANDLE],w.BOOL)
    job=fn(k,'OpenJobObjectW',[w.DWORD,w.BOOL,w.LPCWSTR],w.HANDLE)(0x0004,False,os.environ['DEEPTHORT_TRIAD_ROOT_JOB'])
    check(job,'Open shared root browser Job Object')
    out=[]
    try:
        for row in rows:
            pid=row.get('id')
            if type(pid) is not int or pid<=0:raise ValueError('Invalid browser PID')
            handle=fn(k,'OpenProcess',[w.DWORD,w.BOOL,w.DWORD],w.HANDLE)(0x1000,False,pid)
            check(handle,'Query observed browser process')
            try:
                if not in_job(k,handle,job):raise RuntimeError('Observed browser process outside shared resource cap')
                out.append({'type':row['type'],'pid':pid,'root_job_verified':True})
            finally:close(handle)
    finally:close(job)
    return out

def child(record,proof):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.browser_devtools import runtime
    from deepthort_local.action_guards import verify_guards
    from deepthort_local.triad_profiles import ALL_PROFILES,smoke_verified
    from triad_openvino_worker import Engine
    from owned_audio_browser_workflow_varied import browser_assisted
    verify_root_cap(include_cpu=True)
    if not smoke_verified('janus',ROOT):raise ValueError('Missing exact installed Planner')
    guard=runtime(ROOT,{'browser':'edge'});verify_guards([guard])
    model=Engine('janus');native=[]
    def plan(prompt):
        result=model.generate([{'role':'system','content':'You are Cobble’s planning model. Select exact observed controls to satisfy the given owner request; return one JSON object only.'},{'role':'user','content':prompt}],256)
        row={'answer':result,'role':'janus','revision':ALL_PROFILES['janus'][2],'generation':model.last_generation.copy()}
        if row['generation'].get('budget_observed') is not True:raise ValueError('No actual model token evidence')
        native.append(row);return result
    # Approval is a fixed synthetic test decision, never a real provider action.
    output=proof.with_name('Varied-native-owned-browser-effect.wav')
    receipt=browser_assisted(guard['path'],output,plan,lambda _:True,verify_processes=root_processes)
    if not 1<=len(native)<=3 or not receipt['restart_reused_receipt'] or len(receipt['browser_process_observations'])<4:
        raise ValueError('Missing actual model/browser/restart proof')
    verify_guards([guard])
    receipt.update(native=native,source_commit=record['source_commit'],source_tree=record['source_tree'],
        setup_sha256=record['setup_sha256'],platform='win32',production_broker_verified=False,
        whole_release_verified=False,synthetic_approval_only=True)
    from ci_owned_audio_browser_evidence_varied import verify
    receipt['verified']=verify(receipt,output,source=record,require_windows=True)
    with proof.open('x',encoding='utf8') as file:json.dump(receipt,file,indent=2)

def main():
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('proof',type=Path);p.add_argument('--capped',action='store_true');a=p.parse_args()
    record,build,proof=hosted_paths(ROOT,a.build,a.proof,env=os.environ,platform=sys.platform)
    log=proof.with_suffix('.diagnostics.log')
    if a.capped:
        import traceback
        with log.open('x',encoding='utf8',buffering=1) as stream,redirect_stdout(stream),redirect_stderr(stream):
            try:child(record,proof)
            except BaseException:traceback.print_exc(file=stream);raise
        return
    from deepthort_local.triad_profiles import runtime_path
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
    if log.exists():raise ValueError('Use a new proof path')
    code=run_capped([str(runtime_path(ROOT)),'-I',__file__,'--capped',str(build),str(proof)],cwd=str(ROOT),
                     percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,
                     fixed_ram_ceiling=True,policy_event=lambda x:print(x,flush=True))
    if log.is_file():
        with log.open('rb') as stream:
            stream.seek(max(0,log.stat().st_size-16000));print(stream.read().decode('utf8',errors='replace'),flush=True)
    raise SystemExit(code)
if __name__=='__main__':main()
