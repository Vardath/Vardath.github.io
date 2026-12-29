"""Provision exact installed continuation model prerequisites under normal caps."""
from __future__ import annotations
import argparse,json,os,subprocess,sys
from contextlib import redirect_stdout,redirect_stderr
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from ci_native_gemma_midi import hosted_paths
from ci_hosted_model_download import download_command, fast_requested
ROLES=('janus','implementation','sentinel')
BROKER_ROLES=(*ROLES,'receptionist','memory')
PROVISION_STAGES=('runtime',*BROKER_ROLES,'verify-receipts')
PROVISION_EVENTS=frozenset(f"{state} {stage}" for stage in PROVISION_STAGES for state in ('starting','completed'))

def progress_observer(path,emit):
    """Stream only bounded, host-authored stage markers, never model or log text."""
    seen=set()
    def observe(_job,_ram,_finished):
        try:
            with path.open('rb') as f:
                data=f.read(4097)
        except OSError:
            return
        if len(data)>4096:
            return
        # A writer can be between writes; only accept complete newline records.
        for line in data.split(b'\n')[:-1]:
            marker=line.rstrip(b'\r').decode('ascii',errors='replace')
            if marker in PROVISION_EVENTS and marker not in seen:
                seen.add(marker)
                emit('Native provisioning: '+marker)
    return observe

def provision(record,proof,*,full_broker=False,scene_review_only=False,planner_only=False,writer_planner_only=False,progress=lambda _marker:None):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import ALL_PROFILES,smoke_verified,installed_files,RUNTIME_VERSION
    from deepthort_local.intelligence_plugins import installed
    verify_root_cap(include_cpu=True)
    if sum(map(bool,(full_broker,scene_review_only,planner_only,writer_planner_only)))>1:raise ValueError("Select one native provision scope")
    selected=('janus','implementation') if writer_planner_only else ('janus',) if planner_only else ('janus','sentinel') if scene_review_only else BROKER_ROLES if full_broker else ROLES
    for args in (['--runtime-only'],*(['--role',r] for r in selected)):
        stage='runtime' if args==['--runtime-only'] else args[-1]
        progress('starting '+stage)
        p=subprocess.run(download_command(args,root=ROOT),cwd=ROOT,stdout=sys.stdout,stderr=sys.stderr)
        if p.returncode:raise RuntimeError('Continuation prerequisite failed: '+' '.join(args))
        progress('completed '+stage)
    progress('starting verify-receipts')
    if not installed(ROOT):raise RuntimeError('Original intelligence libraries not installed')
    rows={}
    for role in selected:
        files=installed_files(role,ROOT)
        if not smoke_verified(role,ROOT):raise ValueError('Pinned smoke receipt missing')
        rows[role]={'revision':ALL_PROFILES[role][2],'files':len(files),'smoke_verified':True}
    result=dict(platform='win32',scope=('same-installer-writer-planner-prerequisites' if writer_planner_only else 'same-installer-planner-only-prerequisites' if planner_only else 'same-installer-scene-review-prerequisites' if scene_review_only else 'same-installer-full-broker-prerequisites' if full_broker else 'same-installer-independent-continuation-prerequisites'),
        source_commit=record['source_commit'],source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],
        runtime=RUNTIME_VERSION,roles=rows,original_libraries_verified=True,whole_release_verified=False,
        model_transfer_pacing='hosted-unthrottled' if fast_requested() else 'production-paced')
    with proof.open('x',encoding='utf8') as f:json.dump(result,f,indent=2)
    progress('completed verify-receipts')

def main():
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('proof',type=Path)
    p.add_argument('--capped',action='store_true');modes=p.add_mutually_exclusive_group();modes.add_argument('--full-broker',action='store_true');modes.add_argument('--scene-review-only',action='store_true');modes.add_argument('--planner-only',action='store_true');modes.add_argument('--writer-planner-only',action='store_true');a=p.parse_args()
    record,build,proof=hosted_paths(ROOT,a.build,a.proof,env=os.environ,platform=sys.platform)
    log=proof.with_suffix('.diagnostics.log')
    status=proof.with_suffix('.progress.txt')
    if a.capped:
        import traceback
        with status.open('x',encoding='ascii',buffering=1) as stages,log.open('x',encoding='utf8',buffering=1) as f,redirect_stdout(f),redirect_stderr(f):
            def progress(marker):
                stages.write(marker+'\n');stages.flush()
            try:provision(record,proof,full_broker=a.full_broker,scene_review_only=a.scene_review_only,planner_only=a.planner_only,writer_planner_only=a.writer_planner_only,progress=progress)
            except BaseException:traceback.print_exc(file=f);raise
        return
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
    if log.exists() or status.exists():raise ValueError('Expected new continuation diagnostics')
    code=run_capped([sys.executable,'-E',__file__,'--capped',*(['--full-broker'] if a.full_broker else ['--scene-review-only'] if a.scene_review_only else ['--planner-only'] if a.planner_only else ['--writer-planner-only'] if a.writer_planner_only else []),str(build),str(proof)],cwd=ROOT,
        percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,
        fixed_ram_ceiling=True,policy_event=lambda m:print(m,flush=True),
        observe=progress_observer(status,lambda m:print(m,flush=True)))
    if log.is_file():
        with log.open('rb') as f:
            f.seek(max(0,log.stat().st_size-24000));print(f.read().decode('utf8',errors='replace'))
    raise SystemExit(code)
if __name__=='__main__':main()
