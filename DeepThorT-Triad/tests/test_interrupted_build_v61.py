import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from deepthort_local.interrupted_build import validate_interrupted, RecoveryError, INTERRUPTED

class Store:
    def __init__(self,value):self.value=value
    def get(self,ident):return self.value
    def recovery_snapshot(self,job,steps):return self.value
    def list(self,ident):return self.value
    def _verify_binding(self,job,steps,records):
        root=Path(job['project'])
        return root,[(s['path'],root/s['path']) for s in steps]

class InterruptedBuildTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.job=dict(id=1,project=str(self.root),mode='build',state='paused',detail=INTERRUPTED)
        self.steps=[dict(id=10,path='a.py',state='saved'),dict(id=11,path='b.py',state='planned')]
        self.grant={'files':[dict(step_id=10,path='a.py',before_sha256=None,written_sha256='hash-a'),
                             dict(step_id=11,path='b.py',before_sha256=None,written_sha256=None)]}
        self.graph={'state':'active','active_action':None,'nodes':[
            dict(node='file:10',state='saved',evidence_sha256='hash-a'),
            dict(node='file:11',state='waiting',evidence_sha256='')]}
        self.checkpoint={'reason':'artifact_saved','files':{'a.py':'hash-a','b.py':None}}
        self.hashes={'a.py':'hash-a','b.py':None}

    def validate(self,cycle=None):
        with patch('deepthort_local.interrupted_build._active',return_value=self.grant),\
             patch('deepthort_local.interrupted_build._safe_auto_path',side_effect=lambda root,path:(path,root/path)),\
             patch('deepthort_local.interrupted_build._sha',side_effect=lambda target:self.hashes[target.name]):
            return validate_interrupted(self.job,self.steps,grants=self.root,graphs=Store(self.graph),
                checkpoints=Store([self.checkpoint]),cycles=Store(cycle),enabled=True)

    def test_consistent_saved_prefix_resumes(self):
        self.assertEqual(self.validate(),{'job_id':1,'saved':1,'planned':1})

    def test_external_change_cannot_resume(self):
        self.hashes['a.py']='external'
        with self.assertRaisesRegex(RecoveryError,'Workspace differs'):self.validate()

    def test_uncertain_planned_write_cannot_resume(self):
        self.grant['files'][1]['written_sha256']='unexpected'
        with self.assertRaisesRegex(RecoveryError,'planned file'):self.validate()

    def test_cycle_or_running_lease_cannot_resume(self):
        with self.assertRaisesRegex(RecoveryError,'test or repair cycle'):self.validate({'phase':'testing'})
        self.graph['active_action']={'kind':'write'}
        with self.assertRaisesRegex(RecoveryError,'not idle'):self.validate()

    def test_resource_wait_reconciles_only_exact_saved_prefix(self):
        from deepthort_local.interrupted_build import RESOURCE_WAIT
        self.job['detail']=RESOURCE_WAIT
        self.assertEqual(self.validate(),{'job_id':1,'saved':1,'planned':1})
        self.hashes['a.py']='changed'
        with self.assertRaises(RecoveryError):self.validate()

    def test_resource_wait_cooldown_and_cancel(self):
        import sqlite3
        from contextlib import closing
        from deepthort_local.job_queue import JobStore
        jobs=JobStore(self.root/'jobs.sqlite3')
        ident=jobs.submit(str(self.root),'chat','build','Exact approved work')
        jobs.change(ident,'running','inference',allowed=('queued',))
        self.assertTrue(jobs.defer_resource_build(ident,'memory_pressure'))
        self.assertEqual(jobs.interrupted_builds(),[])
        self.assertFalse(jobs.requeue_interrupted_build(ident))
        with closing(sqlite3.connect(jobs.path)) as db,db:
            db.execute("UPDATE jobs SET updated_at=datetime('now','-61 seconds') WHERE id=?",(ident,))
        self.assertEqual([j['id'] for j in jobs.interrupted_builds()],[ident])
        self.assertTrue(jobs.cancel(ident))
        self.assertFalse(jobs.requeue_interrupted_build(ident))

    def test_graceful_shutdown_uses_same_saved_prefix_validation(self):
        from deepthort_local.interrupted_build import CLOSED
        self.job['detail']=CLOSED
        self.assertEqual(self.validate(),{'job_id':1,'saved':1,'planned':1})
        self.hashes['a.py']='changed after closure'
        with self.assertRaises(RecoveryError):self.validate()

    def test_reopened_queue_recovers_clean_shutdown_after_older_blockers(self):
        from deepthort_local.interrupted_build import CLOSED,resume_interrupted
        from deepthort_local.job_queue import JobStore
        from deepthort_local.development_cycle import DevelopmentCycleStore
        cycles=DevelopmentCycleStore(self.root/'cycles.sqlite3')
        path=self.root/'jobs.sqlite3'
        jobs=JobStore(path)
        # Over one page of earlier crash candidates with uncertain evidence.
        old=[]
        for i in range(41):
            ident=jobs.submit(str(self.root),'old-'+str(i),'build','Uncertain earlier work')
            jobs.change(ident,'running','inference',allowed=('queued',))
            old.append(ident)
        held=jobs.submit(str(self.root),'held','build','Explicit pause')
        jobs.change(held,'running','inference',allowed=('queued',))
        jobs.change(held,'paused','Paused by user',allowed=('running',))
        stopped=jobs.submit(str(self.root),'stopped','build','Explicit stop')
        jobs.change(stopped,'running','inference',allowed=('queued',))
        jobs.change(stopped,'paused','Model stopped by user before result; resume this job when ready',allowed=('running',))
        current=jobs.submit(str(self.root),'current','build','Exact original request')
        jobs.change(current,'running','inference',allowed=('queued',))
        jobs.change(current,'paused',CLOSED,allowed=('running',))
        jobs=JobStore(path)
        self.assertEqual(jobs.get(current)['prompt'],'Exact original request')
        self.assertEqual(jobs.get(current)['chat_id'],'current')
        self.assertNotIn(held,[j['id'] for j in jobs.interrupted_builds(limit=100)])
        self.assertNotIn(stopped,[j['id'] for j in jobs.interrupted_builds(limit=100)])
        checked=[]
        def validate(job,steps,**kwargs):
            checked.append(job['id'])
            if job['id']!=current:raise RecoveryError('Uncertain evidence')
            return {'job_id':current,'saved':1,'planned':1}
        with patch('deepthort_local.interrupted_build.validate_interrupted',side_effect=validate):
            self.assertIsNone(resume_interrupted(jobs,None,None,cycles,self.root,enabled=False))
            self.assertEqual(checked,[])
            self.assertIsNone(resume_interrupted(jobs,None,None,cycles,self.root,enabled=True))
            self.assertEqual(checked,[])
            result=resume_interrupted(jobs,None,None,cycles,self.root,enabled=True,owner_choice=current)
            self.assertEqual(result['job_id'],current)
            self.assertEqual(checked,[current])
        self.assertEqual(jobs.get(current)['state'],'queued')
        self.assertFalse(jobs.requeue_interrupted_build(current))
        self.assertEqual(jobs.get(held)['state'],'paused')
        self.assertEqual(jobs.get(stopped)['state'],'paused')
        self.assertTrue(all(jobs.get(ident)['state']=='paused' for ident in old))

    def test_ordinary_recovery_respects_admission_and_exact_step_snapshot(self):
        from deepthort_local.job_queue import JobStore
        from deepthort_local.interrupted_build import CLOSED,resume_interrupted
        from deepthort_local.development_cycle import DevelopmentCycleStore
        jobs=JobStore(self.root/'jobs.sqlite3')
        cycles=DevelopmentCycleStore(self.root/'cycles.sqlite3')
        ident=jobs._record_approved_build(str(self.root),'chat','Preserve original approved task',
            [{'path':'a.py','description':'Create module'}],'draft:1')
        jobs.change(ident,'running','inference',allowed=('queued',))
        jobs.change(ident,'paused',CLOSED,allowed=('running',))
        jobs=JobStore(jobs.path)
        job=jobs.get(ident);steps=jobs.steps(ident)
        receipt={'job_id':ident,'saved':0,'planned':1}
        self.assertFalse(jobs.requeue_interrupted_build(ident))
        with patch('deepthort_local.interrupted_build.validate_interrupted',return_value=receipt) as validate:
            self.assertIsNone(resume_interrupted(jobs,None,None,cycles,self.root,
                enabled=True,owner_choice=ident,can_complete=lambda job:False))
            validate.assert_not_called()
            allowed=iter([True,False])
            self.assertIsNone(resume_interrupted(jobs,None,None,cycles,self.root,
                enabled=True,owner_choice=ident,can_complete=lambda job:next(allowed)))
            self.assertEqual(jobs.get(ident)['state'],'paused')
        def changed_during_validation(*args,**kwargs):
            jobs.set_step(steps[0]['id'],'failed','Concurrent uncertain outcome')
            return receipt
        with patch('deepthort_local.interrupted_build.validate_interrupted',side_effect=changed_during_validation):
            self.assertIsNone(resume_interrupted(jobs,None,None,cycles,self.root,
                enabled=True,owner_choice=ident,can_complete=lambda job:True))
        self.assertEqual(jobs.get(ident)['state'],'paused')
        self.assertEqual(jobs.steps(ident)[0]['state'],'failed')
        self.assertFalse(jobs.requeue_interrupted_build(ident,expected_job=job,expected_steps=steps))
        jobs.set_step(steps[0]['id'],'planned')
        with patch('deepthort_local.interrupted_build.validate_interrupted',return_value=receipt):
            self.assertEqual(resume_interrupted(jobs,None,None,cycles,self.root,
                enabled=True,owner_choice=ident,can_complete=lambda job:True),receipt)
        self.assertEqual(jobs.get(ident)['state'],'queued')
        self.assertEqual(jobs.get(ident)['prompt'],'Preserve original approved task')

    def test_completed_source_lease_reconciles_missing_queue_update_after_reopen(self):
        from deepthort_local.job_queue import JobStore
        from deepthort_local.task_graph import TaskGraphStore
        from deepthort_local.source_checkpoints import SourceCheckpoints
        from deepthort_local.development_cycle import DevelopmentCycleStore
        from deepthort_local.project_authority import issue_grant,authorize_file,record_file
        from deepthort_local.workspace import apply_approved_file
        from deepthort_local.interrupted_build import resume_interrupted
        root=self.root;project=root/'workspace';project.mkdir()
        jobs=JobStore(root/'jobs.sqlite3')
        graphs=TaskGraphStore(root/'graphs.sqlite3')
        checkpoints=SourceCheckpoints(root/'checkpoints')
        cycles=DevelopmentCycleStore(root/'cycles.sqlite3')
        grants=root/'grants'
        ident=jobs._record_approved_build(str(project),'chat','Exact original approved task',
            [{'path':'a.py','description':'Create first module'},{'path':'b.py','description':'Create second module'}],'draft:1')
        job=jobs.get(ident);steps=jobs.steps(ident);step=steps[0]
        issue_grant(grants,job,steps)
        graphs.create(job,steps)
        checkpoints.capture(job,steps,'approval_baseline',baseline=True)
        jobs.change(ident,'running','inference',allowed=('queued',))
        job=jobs.get(ident)
        authority=authorize_file(grants,job,steps,step,enabled=True)
        lease=graphs.begin_action(job,steps,'write',f"file:{step['id']}")
        apply_approved_file(project,'a.py','answer = 42'+chr(10),root/'backups',
                           expected_existing_sha=authority['before_sha256'])
        evidence=record_file(grants,job,steps,step,enabled=True)
        graphs.record_artifact(job,steps,step,evidence['sha256'])
        checkpoints.capture(job,steps,'artifact_saved')
        # Simulate the exact crash window after durable lease close, before
        # job_steps and jobs are updated. Before closing, do not infer success.
        jobs=JobStore(jobs.path)
        self.assertIsNone(resume_interrupted(jobs,graphs,checkpoints,cycles,grants,enabled=True,owner_choice=ident))
        graphs.finish_action(lease,ident,'saved')
        target=project/'a.py';original=target.read_bytes()
        target.write_bytes(b'external change')
        self.assertIsNone(resume_interrupted(jobs,graphs,checkpoints,cycles,grants,enabled=True,owner_choice=ident))
        target.write_bytes(original)
        jobs=JobStore(jobs.path)
        graphs=TaskGraphStore(graphs.path)
        checkpoints=SourceCheckpoints(root/'checkpoints')
        receipt=resume_interrupted(jobs,graphs,checkpoints,cycles,grants,enabled=True,owner_choice=ident)
        self.assertEqual(receipt['reconciled'],{step['id']:evidence['sha256']})
        self.assertEqual((receipt['saved'],receipt['planned']),(1,1))
        self.assertEqual(jobs.get(ident)['state'],'queued')
        self.assertEqual(jobs.get(ident)['prompt'],'Exact original approved task')
        self.assertEqual([s['state'] for s in jobs.steps(ident)],['saved','planned'])
        self.assertEqual(target.read_bytes(),original)
        self.assertFalse((project/'b.py').exists())
        self.assertIsNone(resume_interrupted(jobs,graphs,checkpoints,cycles,grants,enabled=True,owner_choice=ident))

    def test_accepted_verification_completes_queue_after_restart_without_test_replay(self):
        import json
        import sys
        import subprocess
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
        root=self.root;project=root/'verified';project.mkdir()
        jobs=JobStore(root/'jobs.sqlite3');graphs=TaskGraphStore(root/'graphs.sqlite3')
        assignments=ProjectAssignments(graphs)
        checkpoints=SourceCheckpoints(root/'checkpoints')
        cycles=DevelopmentCycleStore(root/'cycles.sqlite3');grants=root/'grants'
        source='import unittest\nclass TestValue(unittest.TestCase):\n    def test_value(self):self.assertEqual(2+3,5)\n'
        ident=jobs._record_approved_build(str(project),'chat','Create a verified test',
            [{'path':'test_value.py','description':'Implement test'}],'draft:1')
        job=jobs.get(ident);steps=jobs.steps(ident);step=steps[0]
        issue_grant(grants,job,steps);graphs.create(job,steps)
        checkpoints.capture(job,steps,'approval_baseline',baseline=True)
        jobs.change(ident,'running','inference',allowed=('queued',))
        job=jobs.get(ident)
        auth=authorize_file(grants,job,steps,step,enabled=True)
        apply_approved_file(project,step['path'],source,root/'backups',expected_existing_sha=auth['before_sha256'])
        saved=record_file(grants,job,steps,step,enabled=True)
        graphs.record_artifact(job,steps,step,saved['sha256'])
        checkpoints.capture(job,steps,'artifact_saved')
        jobs.set_step(step['id'],'saved')
        jobs.change(ident,'waiting_verification','Ready',allowed=('running',))
        job=jobs.get(ident);steps=jobs.steps(ident)
        cmd=[sys.executable,'-m','unittest','discover']
        graphs.ready_to_test(job,steps,cmd);lease=graphs.begin_action(job,steps,'test','verify')
        cycles.begin_test(job,steps,cmd)
        jobs.change(ident,'running','Testing',allowed=('waiting_verification',))
        job=jobs.get(ident)
        dependency=project/'dependency.py';dependency.write_text('value=1\n')
        scope={'job_id':ident,'project':str(project),'protected':['test_value.py','dependency.py']}
        before=capture(scope)
        result=subprocess.run(cmd,cwd=project,capture_output=True,text=True,timeout=30)
        lines=(result.stdout+result.stderr).splitlines()
        check=assess_verification(cmd,result.returncode,lines)
        self.assertTrue(check['accepted'])
        snapshot=attach_verification(capture_verified_sources(project,steps),check,cmd)
        graphs.finish_action(lease,ident,'passed')
        graphs.test_finished(job,steps,True,snapshot,check['assurance'],lease=lease,
            execution={'argv':cmd,'lines':lines,'regression_scope':scope,
                       'regression_before':before,'regression_after':capture(scope)},exit_code=result.returncode)
        # Interrupt after accepted graph receipt but before cycle and queue completion.
        jobs=JobStore(jobs.path);graphs=TaskGraphStore(graphs.path);cycles=DevelopmentCycleStore(cycles.path)
        dependency.write_text('value=2\n')
        reconcile_startup_leases(jobs,graphs,checkpoints,cycles,grants,enabled=True)
        self.assertEqual(cycles.get(ident)['phase'],'testing')
        dependency.write_text('value=1\n')
        reconcile_startup_leases(jobs,graphs,checkpoints,cycles,grants,enabled=True)
        self.assertEqual(cycles.get(ident)['phase'],'verified')
        self.assertEqual(graphs.interrupted()+assignments.recover()+cycles.interrupted(),[])
        self.assertEqual(jobs.get(ident)['state'],'paused')
        self.assertIsNone(resume_interrupted(jobs,graphs,checkpoints,cycles,grants,enabled=False,can_complete=lambda job:True))
        self.assertIsNone(resume_interrupted(jobs,graphs,checkpoints,cycles,grants,enabled=True,owner_choice=ident,can_complete=lambda job:False))
        dependency.write_text('value=3\n')
        self.assertIsNone(resume_interrupted(jobs,graphs,checkpoints,cycles,grants,enabled=True,owner_choice=ident,can_complete=lambda job:True))
        dependency.write_text('value=1\n')
        recovered=resume_interrupted(jobs,graphs,checkpoints,cycles,grants,enabled=True,owner_choice=ident,can_complete=lambda job:True)
        self.assertTrue(recovered['verified'])
        self.assertEqual(jobs.get(ident)['state'],'complete')
        self.assertEqual(json.loads(jobs.get(ident)['result']),snapshot)
        self.assertEqual(cycles.get(ident)['tests'],1)
        self.assertEqual(cycles.get(ident)['last_exit'],0)
        self.assertIsNone(resume_interrupted(jobs,graphs,checkpoints,cycles,grants,enabled=True,owner_choice=ident,can_complete=lambda job:True))

    def test_completed_repair_recovers_to_fresh_retest_after_restart(self):
        import sys
        from deepthort_local.job_queue import JobStore
        from deepthort_local.task_graph import TaskGraphStore
        from deepthort_local.project_assignments import ProjectAssignments
        from deepthort_local.source_checkpoints import SourceCheckpoints
        from deepthort_local.development_cycle import DevelopmentCycleStore
        from deepthort_local.project_authority import issue_grant,authorize_file,record_file,authorize_repair,record_repair
        from deepthort_local.workspace import apply_approved_file
        from deepthort_local.interrupted_build import reconcile_startup_leases,resume_interrupted
        root=self.root;project=root/'repair';project.mkdir()
        jobs=JobStore(root/'jobs.sqlite3');graphs=TaskGraphStore(root/'graphs.sqlite3')
        assignments=ProjectAssignments(graphs)
        checkpoints=SourceCheckpoints(root/'checkpoints')
        cycles=DevelopmentCycleStore(root/'cycles.sqlite3');grants=root/'grants'
        ident=jobs._record_approved_build(str(project),'chat','Create approved addition module',
            [{'path':'a.py','description':'Implement addition'}],'draft:1')
        job=jobs.get(ident);steps=jobs.steps(ident);step=steps[0]
        issue_grant(grants,job,steps);graphs.create(job,steps)
        checkpoints.capture(job,steps,'approval_baseline',baseline=True)
        jobs.change(ident,'running','inference',allowed=('queued',))
        job=jobs.get(ident)
        auth=authorize_file(grants,job,steps,step,enabled=True)
        apply_approved_file(project,'a.py','def add(a,b):return a-b'+chr(10),root/'backups',expected_existing_sha=auth['before_sha256'])
        saved=record_file(grants,job,steps,step,enabled=True)
        graphs.record_artifact(job,steps,step,saved['sha256'])
        checkpoints.capture(job,steps,'artifact_saved')
        jobs.set_step(step['id'],'saved')
        jobs.change(ident,'waiting_verification','Ready',allowed=('running',))
        job=jobs.get(ident);steps=jobs.steps(ident);step=steps[0]
        cmd=[sys.executable,'-m','unittest','discover']
        graphs.ready_to_test(job,steps,cmd)
        lease=graphs.begin_action(job,steps,'test','verify')
        cycles.begin_test(job,steps,cmd)
        graphs.finish_action(lease,ident,'failed')
        graphs.test_finished(job,steps,False)
        self.assertEqual(cycles.finish_test(ident,1,False,['FAILED (failures=1)','AssertionError: wrong result'])['phase'],'repair_ready')
        jobs.change(ident,'waiting_repair','Test failure',allowed=('waiting_verification',))
        job=jobs.get(ident)
        lease=graphs.begin_action(job,steps,'repair','verify')
        cycles.claim_repair(ident)
        jobs.change(ident,'running','Repair',allowed=('waiting_repair',))
        job=jobs.get(ident)
        auth=authorize_repair(grants,job,steps,step,enabled=True)
        source='def add(a,b):return a+b'+chr(10)
        apply_approved_file(project,'a.py',source,root/'backups',expected_existing_sha=auth['before_sha256'])
        receipt=record_repair(grants,job,steps,step,enabled=True)
        graphs.record_repaired_artifact(job,steps,step,receipt['sha256'])
        checkpoints.capture(job,steps,'repair_saved')
        cycles.finish_repair(ident,'a.py',receipt['sha256'])
        jobs=JobStore(jobs.path)
        target=project/'a.py';target.write_bytes(b'external change')
        self.assertEqual(reconcile_startup_leases(jobs,graphs,checkpoints,cycles,grants,enabled=True),[])
        target.write_bytes(source.encode())
        self.assertEqual(reconcile_startup_leases(jobs,graphs,checkpoints,cycles,grants,enabled=True),[ident])
        self.assertEqual(graphs.interrupted()+assignments.recover()+cycles.interrupted(),[])
        self.assertIsNone(resume_interrupted(jobs,graphs,checkpoints,cycles,grants,enabled=False))
        result=resume_interrupted(jobs,graphs,checkpoints,cycles,grants,enabled=True,owner_choice=ident)
        self.assertTrue(result['retest'])
        self.assertEqual(jobs.get(ident)['state'],'waiting_verification')
        self.assertEqual(cycles.get(ident)['phase'],'repair_saved')
        self.assertEqual(cycles.get(ident)['tests'],1)
        self.assertEqual(cycles.get(ident)['repairs'],1)
        self.assertEqual(target.read_bytes(),source.encode())
        self.assertIsNone(resume_interrupted(jobs,graphs,checkpoints,cycles,grants,enabled=True,owner_choice=ident))
        self.assertEqual(cycles.begin_test(jobs.get(ident),steps,cmd)['tests'],2)

    def test_startup_recovers_completed_committing_assignment_without_rewrite(self):
        import json
        from deepthort_local.job_queue import JobStore
        from deepthort_local.task_graph import TaskGraphStore
        from deepthort_local.project_assignments import ProjectAssignments
        from deepthort_local.project_assignment_probe import fixture_receipt
        from deepthort_local.source_checkpoints import SourceCheckpoints
        from deepthort_local.development_cycle import DevelopmentCycleStore
        from deepthort_local.project_authority import issue_grant,authorize_file,record_file
        from deepthort_local.workspace import apply_approved_file
        from deepthort_local.interrupted_build import reconcile_startup_leases,resume_interrupted
        root=self.root;project=root/'committing';project.mkdir()
        jobs=JobStore(root/'jobs.sqlite3');graphs=TaskGraphStore(root/'graphs.sqlite3')
        assignments=ProjectAssignments(graphs)
        checkpoints=SourceCheckpoints(root/'checkpoints')
        cycles=DevelopmentCycleStore(root/'cycles.sqlite3');grants=root/'grants'
        original='Create exact approved module'
        ident=jobs._record_approved_build(str(project),'chat',original,
            [{'path':'a.py','description':'Create source module'}],'draft:1')
        job=jobs.get(ident);steps=jobs.steps(ident);step=steps[0]
        issue_grant(grants,job,steps);graphs.create(job,steps)
        checkpoints.capture(job,steps,'approval_baseline',baseline=True)
        jobs.change(ident,'running','inference',allowed=('queued',))
        job=jobs.get(ident)
        attempt,_=assignments.begin(job,steps,step,original,[],grants,enabled=True)
        plan=json.dumps({'path':step['path'],'description':step['description']},ensure_ascii=False)
        source='answer = 42'+chr(10)
        assignments.review(attempt,'plan',plan,fixture_receipt(original,plan))
        assignments.review(attempt,'code',source,fixture_receipt(original,source))
        assignments.seal(attempt,source)
        authority=authorize_file(grants,job,steps,step,enabled=True)
        lease=graphs.begin_action(job,steps,'write',f"file:{step['id']}")
        assignments.commit(attempt,job,steps,step,original,[],grants,source,lease,enabled=True)
        apply_approved_file(project,step['path'],source,root/'backups',
                           expected_existing_sha=authority['before_sha256'])
        evidence=record_file(grants,job,steps,step,enabled=True)
        graphs.record_artifact(job,steps,step,evidence['sha256'])
        jobs=JobStore(jobs.path)
        self.assertEqual(reconcile_startup_leases(jobs,graphs,checkpoints,cycles,grants,enabled=True),[])
        self.assertEqual(assignments.summary(ident)[0]['state'],'committing')
        checkpoints.capture(job,steps,'artifact_saved')
        with graphs._db() as db:
            db.execute("UPDATE project_assignments_v43 SET candidate_sha=? WHERE attempt=?",('b'*64,attempt))
        self.assertEqual(reconcile_startup_leases(jobs,graphs,checkpoints,cycles,grants,enabled=True),[])
        with graphs._db() as db:
            db.execute("UPDATE project_assignments_v43 SET candidate_sha=? WHERE attempt=?",(evidence['sha256'],attempt))
        # Simulate a second interruption after the recovered assignment is
        # saved but before the existing lease is closed.
        with patch.object(graphs,'finish_action',side_effect=OSError('interrupted fixture')):
            self.assertEqual(reconcile_startup_leases(jobs,graphs,checkpoints,cycles,grants,enabled=True),[])
        self.assertEqual(assignments.summary(ident)[0]['state'],'saved')
        self.assertEqual(reconcile_startup_leases(jobs,graphs,checkpoints,cycles,grants,enabled=True),[ident])
        self.assertEqual(graphs.interrupted()+assignments.recover(),[])
        receipt=resume_interrupted(jobs,graphs,checkpoints,cycles,grants,enabled=True,owner_choice=ident)
        self.assertEqual(receipt['reconciled'],{step['id']:evidence['sha256']})
        self.assertEqual(jobs.steps(ident)[0]['state'],'saved')
        self.assertEqual((project/'a.py').read_bytes(),source.encode())
        self.assertIsNone(resume_interrupted(jobs,graphs,checkpoints,cycles,grants,enabled=True,owner_choice=ident))

    def test_startup_closes_proven_retained_source_lease_only(self):
        from deepthort_local.job_queue import JobStore
        from deepthort_local.task_graph import TaskGraphStore
        from deepthort_local.project_assignments import ProjectAssignments
        from deepthort_local.source_checkpoints import SourceCheckpoints
        from deepthort_local.development_cycle import DevelopmentCycleStore
        from deepthort_local.project_authority import issue_grant,record_retained_file,_sha
        from deepthort_local.interrupted_build import reconcile_startup_leases,resume_interrupted
        root=self.root;project=root/'retained';project.mkdir()
        target=project/'a.py';target.write_bytes(b'answer = 42')
        jobs=JobStore(root/'jobs.sqlite3');graphs=TaskGraphStore(root/'graphs.sqlite3')
        assignments=ProjectAssignments(graphs)
        checkpoints=SourceCheckpoints(root/'checkpoints')
        cycles=DevelopmentCycleStore(root/'cycles.sqlite3');grants=root/'grants'
        ident=jobs._record_approved_build(str(project),'chat','Retain approved module',
            [{'path':'a.py','description':'Retain source'}],'draft:1')
        job=jobs.get(ident);steps=jobs.steps(ident);step=steps[0]
        issue_grant(grants,job,steps);graphs.create(job,steps)
        checkpoints.capture(job,steps,'approval_baseline',baseline=True)
        jobs.change(ident,'running','inference',allowed=('queued',))
        job=jobs.get(ident)
        lease=graphs.begin_action(job,steps,'retain',f"file:{step['id']}")
        digest=_sha(target)
        record_retained_file(grants,job,steps,step,digest,ident+1,'b'*64,enabled=True)
        graphs.record_artifact(job,steps,step,digest)
        jobs=JobStore(jobs.path)
        self.assertEqual(reconcile_startup_leases(jobs,graphs,checkpoints,cycles,grants,enabled=True),[])
        checkpoints.capture(job,steps,'artifact_saved')
        self.assertEqual(reconcile_startup_leases(jobs,graphs,checkpoints,cycles,grants,enabled=False),[])
        target.write_bytes(b'changed')
        self.assertEqual(reconcile_startup_leases(jobs,graphs,checkpoints,cycles,grants,enabled=True),[])
        target.write_bytes(b'answer = 42')
        self.assertEqual(reconcile_startup_leases(jobs,graphs,checkpoints,cycles,grants,enabled=True),[ident])
        self.assertEqual(graphs.interrupted()+assignments.recover(),[])
        self.assertEqual(reconcile_startup_leases(jobs,graphs,checkpoints,cycles,grants,enabled=True),[])
        receipt=resume_interrupted(jobs,graphs,checkpoints,cycles,grants,enabled=True,owner_choice=ident)
        self.assertEqual(receipt['reconciled'],{step['id']:digest})
        self.assertEqual(jobs.steps(ident)[0]['state'],'saved')
        self.assertEqual(target.read_bytes(),b'answer = 42')

    def test_stage_projection_refuses_stale_queue_snapshot(self):
        from deepthort_local.job_queue import JobStore
        jobs=JobStore(self.root/'jobs.sqlite3')
        ident=jobs._record_approved_build(str(self.root),'chat','Original task',
            [{'path':'a.py','description':'Create module'}],'draft:2')
        jobs.change(ident,'running','inference',allowed=('queued',))
        jobs=JobStore(jobs.path)
        job=jobs.get(ident);steps=jobs.steps(ident)
        self.assertTrue(jobs.cancel(ident))
        self.assertFalse(jobs.requeue_interrupted_build(ident,reconciled={steps[0]['id']:'a'*64},
            expected_job=job,expected_steps=steps))
        self.assertEqual(jobs.get(ident)['state'],'cancelled')
        self.assertEqual(jobs.steps(ident)[0]['state'],'planned')

    def test_user_paused_is_not_automatic_recovery(self):
        self.job['detail']='Paused by user'
        with self.assertRaisesRegex(RecoveryError,'shutdown-interrupted'):self.validate()

if __name__=='__main__':unittest.main()
