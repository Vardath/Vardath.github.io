"""Actual process interruption/recovery of an owned four-file synthetic project.

Uses the shipped original durable work, authority, checkpoint, graph, and test
contracts. The four source texts are fixed synthetic fixtures, not model
outputs. This is not a proof of arbitrary autonomous project authorship.
"""
from __future__ import annotations
import hashlib,json,os,secrets,subprocess,sys,tempfile,time
from pathlib import Path

from deepthort_local.job_queue import JobStore
from deepthort_local.task_graph import TaskGraphStore
from deepthort_local.project_assignments import ProjectAssignments
from deepthort_local.source_checkpoints import SourceCheckpoints
from deepthort_local.development_cycle import DevelopmentCycleStore
from deepthort_local.project_authority import issue_grant,authorize_file,record_file
from deepthort_local.workspace import apply_approved_file
from deepthort_local.interrupted_build import reconcile_startup_leases,resume_interrupted
from deepthort_local.regression_guard import capture
from deepthort_local.semantic_reconciliation import capture_verified_sources
from deepthort_local.verification_evidence import assess_verification,attach_verification

BRIEF='Owned alternate interruption fixture: build a three-stage temperature alert pipeline with independent cold, safe and warm checks.'
SOURCES={
    'sensor.py':'def celsius(tenths):\n    return tenths / 10\n',
    'calibrate.py':'from sensor import celsius\ndef calibrated(tenths):\n    return celsius(tenths) - 0.5\n',
    'alert.py':'from calibrate import calibrated\ndef status(tenths):\n    temp = calibrated(tenths)\n    return "cold" if temp < 2 else "warm" if temp > 8 else "safe"\n',
    'test_alert.py':'import unittest\nfrom alert import status\nclass AlertTest(unittest.TestCase):\n    def test_thresholds(self):\n        self.assertEqual([status(x) for x in (20,25,85,90)], ["cold","safe","safe","warm"])\n',
}
DESCRIPTIONS=['Decode tenths of a degree','Calibrate using first module','Classify corrected temperature','Independent boundary test of the three integrated modules']
PURPOSE='owned-crash-recovery-temperature-v2'


def stores(root):
    return (JobStore(root/'jobs.sqlite3'),TaskGraphStore(root/'graphs.sqlite3'),
            SourceCheckpoints(root/'checkpoints'),DevelopmentCycleStore(root/'cycles.sqlite3'),root/'grants')


def inventory(project,names):
    return {name:{'sha256':hashlib.sha256((project/name).read_bytes()).hexdigest(),
                  'mtime_ns':(project/name).stat().st_mtime_ns}
            for name in names}


def atomic_marker(root,phase,data):
    marker=root/(phase+'.json');tmp=marker.with_suffix('.tmp')
    with tmp.open('x',encoding='utf8') as out:
        json.dump(data,out,sort_keys=True);out.flush();os.fsync(out.fileno())
    os.replace(tmp,marker)


def save_source(root,jobs,graphs,checkpoints,grants,ident,step,*,project_step=True):
    job=jobs.get(ident);steps=jobs.steps(ident);project=Path(job['project'])
    authority=authorize_file(grants,job,steps,step,enabled=True)
    lease=graphs.begin_action(job,steps,'write',f"file:{step['id']}")
    apply_approved_file(project,step['path'],SOURCES[step['path']],root/'backups',
                        expected_existing_sha=authority['before_sha256'])
    evidence=record_file(grants,job,steps,step,enabled=True)
    graphs.record_artifact(job,steps,step,evidence['sha256'])
    checkpoints.capture(job,steps,'artifact_saved')
    graphs.finish_action(lease,ident,'saved')
    if project_step:jobs.set_step(step['id'],'saved')
    return evidence['sha256']


def child_create(root):
    project=root/'project';project.mkdir()
    jobs,graphs,checkpoints,cycles,grants=stores(root)
    ident=jobs._record_approved_build(str(project.resolve()),'owned-recovery-temperature-chat',BRIEF,
        [{'path':name,'description':desc} for name,desc in zip(SOURCES,DESCRIPTIONS,strict=True)],'draft:1')
    job=jobs.get(ident);steps=jobs.steps(ident)
    issue_grant(grants,job,steps);graphs.create(job,steps)
    checkpoints.capture(job,steps,'approval_baseline',baseline=True)
    if not jobs.change(ident,'running','Owned fixture producing source',allowed=('queued',)):raise RuntimeError('Cannot start owned work')
    for i,step in enumerate(steps[:3]):
        # Last stage is durably saved but the job-step projection has not run.
        save_source(root,jobs,graphs,checkpoints,grants,ident,step,project_step=i<2)
    atomic_marker(root,'source-ready',{'id':ident,'last_step':steps[2]['id'],
        'inventory':inventory(project,list(SOURCES)[:3])})
    while True:time.sleep(60) # deliberately killed by parent, no graceful cleanup


def child_continue(root):
    saved=json.loads((root/'source-ready.json').read_text());ident=saved['id']
    jobs,graphs,checkpoints,cycles,grants=stores(root);job=jobs.get(ident);steps=jobs.steps(ident)
    if (job['state']!='queued' or jobs.restart_choice_pending(ident)
            or [s['state'] for s in steps]!=['saved','saved','saved','planned']):
        raise RuntimeError('Exactly the previously reconciled job must continue')
    project=Path(job['project'])
    if inventory(project,list(SOURCES)[:3])!=saved['inventory']:raise RuntimeError('Completed source was changed')
    jobs.change(ident,'running','Owned fixture continues the original final stage',allowed=('queued',))
    save_source(root,jobs,graphs,checkpoints,grants,ident,steps[-1])
    jobs.change(ident,'waiting_verification','Ready',allowed=('running',))
    job=jobs.get(ident);steps=jobs.steps(ident)
    cmd=[sys.executable,'-m','unittest','discover']
    graphs.ready_to_test(job,steps,cmd);lease=graphs.begin_action(job,steps,'test','verify')
    cycles.begin_test(job,steps,cmd)
    jobs.change(ident,'running','Actual owned test',allowed=('waiting_verification',));job=jobs.get(ident)
    scope={'job_id':ident,'project':str(project),'protected':list(SOURCES)}
    before=capture(scope)
    result=subprocess.run(cmd,cwd=project,capture_output=True,text=True,timeout=30,
                          env=dict(os.environ,PYTHONDONTWRITEBYTECODE='1'))
    lines=(result.stdout+result.stderr).splitlines()
    check=assess_verification(cmd,result.returncode,lines)
    if not check['accepted']:raise RuntimeError('Independent owned test failed')
    snapshot=attach_verification(capture_verified_sources(project,steps),check,cmd)
    graphs.finish_action(lease,ident,'passed')
    graphs.test_finished(job,steps,True,snapshot,check['assurance'],lease=lease,
        execution={'argv':cmd,'lines':lines,'regression_scope':scope,
                   'regression_before':before,'regression_after':capture(scope)},exit_code=result.returncode)
    if inventory(project,list(SOURCES)[:3])!=saved['inventory']:raise RuntimeError('Continuation rewrote approved source')
    # Real test receipt is committed, but cycle and queue completion are not.
    atomic_marker(root,'test-ready',{'id':ident,'inventory':inventory(project,SOURCES),
        'test_exit':result.returncode,'test_lines':lines})
    while True:time.sleep(60)


def verify_child_scope(root,token):
    root=root.resolve(strict=True);binding=json.loads((root/'binding.json').read_text())
    if binding!={'purpose':PURPOSE,'root':str(root),'token':token}:
        raise PermissionError('Only the explicitly created owned test fixture may run')


def terminate_at(root,phase,marker,token):
    log=root/(phase+'.log')
    with log.open('x',encoding='utf8') as stream:
        process=subprocess.Popen([sys.executable,'-B',str(Path(__file__).resolve()),'--owned-child',
                                   str(root),token,phase],stdout=stream,stderr=subprocess.STDOUT)
        try:
            deadline=time.monotonic()+90
            while not (root/(marker+'.json')).is_file():
                if process.poll() is not None or time.monotonic()>=deadline:
                    raise RuntimeError('Owned child failed to reach '+marker+': '+log.read_text(errors='replace')[-2000:])
                time.sleep(.05)
            if process.poll() is not None:raise RuntimeError('Child was not active at interruption')
            observed=json.loads((root/(marker+'.json')).read_text())
            process.kill();exit_code=process.wait(timeout=15)
            if exit_code==0:raise RuntimeError('Expected ungraceful child termination')
            return observed,exit_code
        finally:
            if process.poll() is None:process.kill();process.wait(timeout=15)


def init_owned(root):
    root.mkdir();root=root.resolve();token=secrets.token_hex(32)
    atomic_marker(root,'binding',{'purpose':PURPOSE,'root':str(root),'token':token})
    return token


def recovery_stores(root):
    jobs,graphs,checkpoints,cycles,grants=stores(root)
    # Same original restart reconciliation sequence, without executing any code.
    reconcile_startup_leases(jobs,graphs,checkpoints,cycles,grants,enabled=True)
    graphs.interrupted();ProjectAssignments(graphs).recover();cycles.interrupted()
    return jobs,graphs,checkpoints,cycles,grants


def exercise():
    with tempfile.TemporaryDirectory(prefix='cobble-owned-interruption-') as d:
        base=Path(d);root=base/'normal';token=init_owned(root)
        source,exit1=terminate_at(root,'create','source-ready',token);ident=source['id']
        jobs,graphs,checkpoints,cycles,grants=recovery_stores(root)
        project=root/'project'
        if jobs.get(ident)['state']!='paused' or not jobs.restart_choice_pending(ident):
            raise RuntimeError('Unsafe automatic resume instead of explicit restart choice')
        if jobs.resume(ident) or resume_interrupted(jobs,graphs,checkpoints,cycles,grants,enabled=True):
            raise RuntimeError('Generic resume bypassed original owner restart choice')
        resumed=resume_interrupted(jobs,graphs,checkpoints,cycles,grants,enabled=True,owner_choice=ident)
        if not resumed or (resumed['saved'],resumed['planned'])!=(3,1) or source['last_step'] not in resumed.get('reconciled',{}):
            raise RuntimeError('Original three-stage saved prefix was not reconciled')
        jobs.clear_restart_choice(ident)
        if inventory(project,list(SOURCES)[:3])!=source['inventory'] or (project/'test_alert.py').exists():
            raise RuntimeError('Resume mutated original completed source or executed final step')
        tested,exit2=terminate_at(root,'continue','test-ready',token)
        if tested['id']!=ident or tested['test_exit']!=0:raise RuntimeError('Different job or failed actual test')
        jobs,graphs,checkpoints,cycles,grants=recovery_stores(root)
        if jobs.get(ident)['state']!='paused' or cycles.get(ident)['phase']!='verified':
            raise RuntimeError('Actual test receipt did not reconcile after second interruption')
        if resume_interrupted(jobs,graphs,checkpoints,cycles,grants,enabled=True):
            raise RuntimeError('Verification completion skipped explicit restart choice')
        from deepthort_local.project_queue import QueuePolicy
        policy=QueuePolicy(root/'queue.sqlite3')
        approved_project=str(project.resolve());approved_chat=jobs.get(ident)['chat_id']
        policy.sync([(approved_project,approved_chat)])
        def can_complete(job):return (job['id']==ident and job['project']==approved_project
                                      and policy.snapshot().allowed(job))
        policy.hold(approved_project,approved_chat,held=True)
        if resume_interrupted(jobs,graphs,checkpoints,cycles,grants,enabled=True,owner_choice=ident,can_complete=can_complete):
            raise RuntimeError('Completion bypassed existing queue admission hold')
        if jobs.get(ident)['state']!='paused':raise RuntimeError('Held verification receipt changed the queue')
        policy.hold(approved_project,approved_chat,held=False)
        final=resume_interrupted(jobs,graphs,checkpoints,cycles,grants,enabled=True,owner_choice=ident,can_complete=can_complete)
        if not final or not final.get('verified') or jobs.get(ident)['state']!='complete':
            raise RuntimeError('Original verified job did not complete from its exact receipt')
        if cycles.get(ident)['tests']!=1 or not graphs.accepted_test_receipt(jobs.get(ident),jobs.steps(ident)):
            raise RuntimeError('Actual independent test receipt was replayed or lost')
        if inventory(project,SOURCES)!=tested['inventory'] or inventory(project,list(SOURCES)[:3])!=source['inventory']:
            raise RuntimeError('Historical bytes or mtimes changed across recovery')
        if resume_interrupted(jobs,graphs,checkpoints,cycles,grants,enabled=True,owner_choice=ident):
            raise RuntimeError('Completed work incorrectly resumed again')
        # Separate owned negative: a user/external source edit is not permission
        # to overwrite it. An actual killed child is used here too.
        bad=base/'tamper';bad_token=init_owned(bad)
        bad_source,exit3=terminate_at(bad,'create','source-ready',bad_token)
        victim=bad/'project'/'sensor.py';tampered=b'# External edit: preserve this exact data\n';victim.write_bytes(tampered)
        jobs2,graphs2,checkpoints2,cycles2,grants2=recovery_stores(bad)
        if resume_interrupted(jobs2,graphs2,checkpoints2,cycles2,grants2,enabled=True,owner_choice=bad_source['id']):
            raise RuntimeError('Externally changed source incorrectly resumed')
        if victim.read_bytes()!=tampered or (bad/'project'/'test_alert.py').exists() or jobs2.get(bad_source['id'])['state']!='paused':
            raise RuntimeError('Negative recovery modified or dispatched unauthorized work')
        return {'status':'passed','actual_process_terminations':3,'saved_prefix_files':3,'final_files':4,
                'same_original_job':True,'exact_hashes_and_mtimes_preserved':True,'actual_independent_test_count':1,
                'explicit_restart_choice_required':True,'external_edit_refused':True,'queue_hold_respected':True,
                'model_inference_verified':False,'whole_release_verified':False}


if __name__=='__main__':
    if len(sys.argv)==5 and sys.argv[1]=='--owned-child':
        root=Path(sys.argv[2]).resolve();verify_child_scope(root,sys.argv[3])
        if sys.argv[4]=='create':child_create(root)
        elif sys.argv[4]=='continue':child_continue(root)
        else:raise SystemExit('Unknown owned fixture phase')
    elif len(sys.argv)==1:print(json.dumps(exercise(),sort_keys=True))
    else:raise SystemExit('No external project arguments supported')
