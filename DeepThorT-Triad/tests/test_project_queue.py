import tempfile,unittest
from pathlib import Path
from deepthort_local.project_queue import QueuePolicy,inventory,grouped
from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.job_queue import JobStore

class ProjectQueueTests(unittest.TestCase):
    def test_priority_and_hold_persist(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'q.sqlite3';q=QueuePolicy(path)
            q.sync([('A','x'),('A','y'),('B','z')])
            q.move('B',delta=-1,visible=['A','B']);q.move('A','y',delta=-1,visible=['x','y'])
            q.hold('B',held=True);q.hold('A','y',held=True)
            v=QueuePolicy(path).snapshot()
            self.assertFalse(v.allowed({'project':'B','chat_id':'z'}));self.assertFalse(v.allowed({'project':'A','chat_id':'y'}))
            self.assertLess(v.key({'project':'B','chat_id':'z','id':20}),v.key({'project':'A','chat_id':'x','id':1}))
            q.hold('B',held=False);q.hold('A','y',held=False);v=q.snapshot()
            self.assertLess(v.key({'project':'A','chat_id':'y','id':20}),v.key({'project':'A','chat_id':'x','id':1}))
    def test_global_pause_survives_restart_and_blocks_native_admission(self):
        import sys
        from deepthort_local.project_queue import existing_view
        from deepthort_local.janus_engine import JanusStore
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);path=root/'project-task-priority.sqlite3'
            q=QueuePolicy(path)
            project=str(root.resolve())
            q.sync([(project,'task'),(project,'held')])
            q.hold(project,'held',held=True)
            jobs=JobStore(root/'jobs.sqlite3')
            job=jobs.submit(project,'task','image','Preserve queued project')
            s=JanusStore(root/'janus.sqlite3')
            action=s.add_approved_action(argv=[sys.executable,'-V'],cwd=root,label='Git: reviewed test',kind='tool',user_approved=True)
            self.assertFalse(q.paused())
            q.set_paused(True)
            q=QueuePolicy(path)
            s=JanusStore(root/'janus.sqlite3')
            self.assertTrue(q.paused())
            self.assertTrue(existing_view(root).paused)
            self.assertFalse(existing_view(root).allowed({'project':'(general)','chat_id':'chat'}))
            self.assertIsNone(jobs.next_any_queued(priority=q.snapshot()))
            self.assertIsNone(s.claim_next_action())
            self.assertFalse(s.pending_git_action())
            self.assertEqual(s.action(action)['status'],'approved')
            self.assertEqual(jobs.get(job)['state'],'queued')
            q.set_paused(False)
            self.assertFalse(QueuePolicy(path).paused())
            self.assertFalse(q.snapshot().allowed({'project':project,'chat_id':'held'}))
            self.assertEqual(jobs.next_any_queued(priority=q.snapshot())['id'],job)
            self.assertEqual(s.claim_next_action()['id'],action)
            q.set_paused(True)
            # A cooperative pause does not cancel an already claimed process.
            self.assertEqual(s.action(action)['status'],'running')

    def test_explicit_model_stop_persists_independently_of_queue_pause(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'project-task-priority.sqlite3';q=QueuePolicy(path)
            self.assertFalse(q.model_stopped())
            q.set_model_stopped(True)
            q=QueuePolicy(path)
            self.assertTrue(q.model_stopped())
            self.assertFalse(q.paused())
            q.set_paused(True)
            q.set_model_stopped(False)
            q=QueuePolicy(path)
            self.assertFalse(q.model_stopped())
            self.assertTrue(q.paused())
            with self.assertRaises(ValueError):q.set_model_stopped(1)

    def test_real_job_dispatch_and_cooperative_hold(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);j=JobStore(root/'jobs.sqlite3');c=ConversationStore(root/'conversations.sqlite3');q=QueuePolicy(root/'priority.sqlite3')
            a=j.submit('A','x','image','first');b=j.submit('B','z','image','second')
            c.submit('y','A','draft_plan','next project task',independent=True)
            rows=inventory(c.path,j.path);q.sync((r['project'],r['chat_id']) for r in rows)
            q.move('B',delta=-1,visible=['A','B'])
            self.assertEqual(j.next_any_queued(priority=q.snapshot())['id'],b)
            j.change(b,'running','admitted',allowed=('queued',));q.hold('B','z',held=True)
            self.assertEqual(j.get(b)['state'],'running')
            j.change(b,'queued','next safe stage',allowed=('running',))
            self.assertEqual(j.next_any_queued(priority=q.snapshot())['id'],a)
            q.hold('A',held=True);self.assertIsNone(j.next_any_queued(priority=q.snapshot()))
            q.hold('B','z',held=False);self.assertEqual(j.next_any_queued(priority=q.snapshot())['id'],b)
            self.assertIn('y',grouped(rows,q.snapshot())['A'])
    def test_hidden_history_does_not_block_reorder(self):
        with tempfile.TemporaryDirectory() as td:
            q=QueuePolicy(Path(td)/'q.sqlite3');q.sync([('A','old'),('A','x'),('A','y')])
            q.move('A','y',delta=-1,visible=['x','y']);v=q.snapshot()
            self.assertLess(v.key({'project':'A','chat_id':'y'}),v.key({'project':'A','chat_id':'x'}))
            self.assertFalse(q.move('A','y',delta=-1,visible=['x','y']))

    def test_remove_restore_persists_and_never_deletes_workspace(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);folder=root/'project';folder.mkdir();(folder/'keep.txt').write_text('retain')
            p=str(folder);q=QueuePolicy(root/'priority.sqlite3')
            c=ConversationStore(root/'conversations.sqlite3');j=JobStore(root/'jobs.sqlite3')
            ident=c.submit('x',p,'draft_plan','keep this request',independent=True)
            job=j.submit(p,'x','image','keep this job')
            rows=inventory(c.path,j.path);q.sync((r['project'],r['chat_id']) for r in rows)
            q.sync([('other','y')]);q.remove(p)
            q=QueuePolicy(root/'priority.sqlite3');q.sync([(p,'x'),(p,'new')])
            v=q.snapshot();self.assertIn(p,v.removed);self.assertNotIn(p,grouped(rows,v))
            self.assertFalse(v.allowed({'project':p,'chat_id':'new'}))
            self.assertIsNone(j.next_any_queued(priority=v))
            self.assertEqual(c.get(ident)['state'],'pending');self.assertEqual(j.get(job)['state'],'queued')
            self.assertEqual((folder/'keep.txt').read_text(),'retain')
            with self.assertRaises(ValueError):q.hold(p,held=False)
            q.restore(p);v=q.snapshot()
            self.assertIn(p,grouped(rows,v));self.assertFalse(v.allowed({'project':p,'chat_id':'x'}))
            self.assertGreater(v.scope_key({'project':p}),v.scope_key({'project':'other'}))
            q.hold(p,held=False);self.assertEqual(j.next_any_queued(priority=q.snapshot())['id'],job)

    def test_migrate_existing_queue(self):
        import sqlite3
        from contextlib import closing
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'queue.sqlite3'
            with closing(sqlite3.connect(path)) as db,db:
                db.execute('CREATE TABLE project_priority(project TEXT PRIMARY KEY,position INTEGER NOT NULL,held INTEGER NOT NULL DEFAULT 0)')
                db.execute("INSERT INTO project_priority VALUES('old',1,0)")
            q=QueuePolicy(path);self.assertTrue(q.snapshot().allowed({'project':'old'}))
            q.remove('old');self.assertFalse(q.snapshot().allowed({'project':'old'}))

    def test_native_worker_claim_respects_removed_project(self):
        import sys
        from deepthort_local.janus_engine import JanusStore
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);a=root/'a';b=root/'b';a.mkdir();b.mkdir()
            q=QueuePolicy(root/'project-task-priority.sqlite3')
            q.sync([(str(a),'x'),(str(b),'y')]);q.remove(str(a))
            s=JanusStore(root/'janus.sqlite3')
            first=s.add_approved_action(argv=[sys.executable,'-V'],cwd=a,label='Git: reviewed test',kind='tool',user_approved=True)
            self.assertFalse(s.pending_git_action())
            second=s.add_approved_action(argv=[sys.executable,'-V'],cwd=b,label='Queue test',kind='tool',user_approved=True)
            self.assertEqual(s.claim_next_action()['id'],second)
            self.assertEqual(s.action(first)['status'],'approved')
            q.restore(str(a));self.assertIsNone(s.claim_next_action())
            q.hold(str(a),held=False);self.assertEqual(s.claim_next_action()['id'],first)

    def test_native_scope_aliases_never_bypass_hold(self):
        import os
        from deepthort_local.project_queue import project_identity,existing_view
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);folder=root/'MixedCase';folder.mkdir()
            original=str(folder);resolved=str(folder.resolve())
            alternate=resolved.swapcase() if os.name=='nt' else str(folder/'..'/'MixedCase')
            q=QueuePolicy(root/'project-task-priority.sqlite3');q.sync([(original,'task')]);q.remove(original)
            self.assertEqual(project_identity(original),project_identity(alternate))
            self.assertFalse(existing_view(root).allowed({'project':resolved,'chat_id':'task'}))
            self.assertFalse(existing_view(root).allowed({'project':alternate,'chat_id':'task'}))
            q.sync([(alternate,'task')])
            self.assertEqual(len(q.snapshot().projects),1)
            q.restore(original);q.hold(original,held=False)
            self.assertTrue(existing_view(root).allowed({'project':resolved,'chat_id':'task'}))
