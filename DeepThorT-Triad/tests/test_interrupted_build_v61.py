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
            self.assertIsNone(resume_interrupted(jobs,None,None,None,self.root,enabled=False))
            self.assertEqual(checked,[])
            result=resume_interrupted(jobs,None,None,None,self.root,enabled=True)
            self.assertEqual(result['job_id'],current)
            self.assertEqual(checked,old+[current])
        self.assertEqual(jobs.get(current)['state'],'queued')
        self.assertFalse(jobs.requeue_interrupted_build(current))
        self.assertEqual(jobs.get(held)['state'],'paused')
        self.assertEqual(jobs.get(stopped)['state'],'paused')
        self.assertTrue(all(jobs.get(ident)['state']=='paused' for ident in old))

    def test_user_paused_is_not_automatic_recovery(self):
        self.job['detail']='Paused by user'
        with self.assertRaisesRegex(RecoveryError,'shutdown-interrupted'):self.validate()

if __name__=='__main__':unittest.main()
