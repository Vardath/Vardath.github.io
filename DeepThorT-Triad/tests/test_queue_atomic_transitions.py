"""Actual SQLite concurrency and guarded process-host recovery regressions."""
from concurrent.futures import ThreadPoolExecutor
import sys
import tempfile
import threading
import unittest
from pathlib import Path

from deepthort_local.job_queue import JobStore
from deepthort_local.conversation_workflow import ConversationStore
from approved_process_host import ApprovedProcessHost


def compete(fn, workers=6):
    barrier=threading.Barrier(workers)
    def call(index):
        barrier.wait(timeout=10)
        return fn(index)
    with ThreadPoolExecutor(max_workers=workers) as pool:
        return list(pool.map(call,range(workers)))


class QueueAtomicTransitions(unittest.TestCase):
    def test_one_real_claim_per_job_or_chat(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name)
            jobs=JobStore(root/'jobs.sqlite3')
            chats=ConversationStore(root/'chat.sqlite3')
            for _ in range(8):
                a=jobs.submit(str(root),'a','chat','Synthetic job')
                b=chats.submit('b',str(root),'chat','Synthetic conversation')
                self.assertEqual(sum(compete(lambda i:jobs.change(a,'running',str(i),allowed=('queued',)))),1)
                self.assertEqual(sum(compete(lambda i:chats.change(b,'running',str(i),allowed=('pending',)))),1)

    def test_cancellation_and_completion_are_serialized(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name)
            jobs=JobStore(root/'jobs.sqlite3')
            chats=ConversationStore(root/'chat.sqlite3')
            for _ in range(8):
                a=jobs.submit(str(root),'a','chat','Synthetic job')
                b=chats.submit('b',str(root),'chat','Synthetic conversation')
                jobs.change(a,'running','claim',allowed=('queued',))
                chats.change(b,'running','claim',allowed=('pending',))
                for ident,store in ((a,jobs),(b,chats)):
                    def resolve(i):
                        return store.change(ident,'cancelled' if i==0 else 'responded','winner',
                                            allowed=('running',))
                    self.assertEqual(sum(compete(resolve,2)),1)
                    outcome=store.get(ident)['state']
                    self.assertIn(outcome,('cancelled','responded'))
                    self.assertFalse(store.change(ident,'responded','late callback',allowed=('running',)))
                    self.assertEqual(store.get(ident)['state'],outcome)

    def test_concurrent_approval_reuses_one_exact_job_and_draft_binding(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve()
            jobs=JobStore(root/'jobs.sqlite3')
            chats=ConversationStore(root/'chat.sqlite3')
            req=chats.submit('a',str(root),'draft_plan','Create sample notes')
            steps=[{'path':'sample.txt','description':'Write synthetic sample notes'}]
            draft=chats.save_draft(req,steps)
            ids=compete(lambda _:jobs.submit_approved_build(str(root),'a','Create sample notes',steps,'draft:'+str(draft)))
            self.assertEqual(len(set(ids)),1)
            self.assertEqual(len(jobs.steps(ids[0])),1)
            # Two distinct bindings can never both be accepted.
            other=jobs.submit(str(root),'other','build','Unrelated synthetic job')
            alternatives=[ids[0],other]
            ack=compete(lambda i:chats.approve(draft,alternatives[i]),2)
            self.assertEqual(sum(ack),1)
            winner=alternatives[ack.index(True)]
            self.assertEqual(chats.draft(draft)['queued_job_id'],winner)
            self.assertTrue(chats.approve(draft,winner))
            self.assertFalse(chats.approve(draft,alternatives[1-ack.index(True)]))

    def test_real_approved_host_exit_does_not_interrupt_unrelated_job(self):
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve()
            jobs=JobStore(root/'jobs.sqlite3')
            sibling=jobs.submit(str(root),'sibling','build','Other work')
            jobs.change(sibling,'running','Sibling still active',allowed=('queued',))
            host=ApprovedProcessHost(root/'actions.sqlite3',jobs.path)
            for code,state in ((0,'complete'),(3,'needs_input')):
                ident=jobs.submit(str(root),'a','build','Synthetic verification')
                jobs.change(ident,'running','Verification pending',allowed=('queued',))
                action=host.store.add_approved_action(argv=[sys.executable,'-I','-c',f'print("synthetic receipt");raise SystemExit({code})'],
                    cwd=root,kind='verification',label='Synthetic local verification',job_id=ident,user_approved=True)
                self.assertEqual(host.execute_next_approved(),action)
                receipt=host.store.action(action)
                self.assertEqual(receipt['status'],'succeeded' if code==0 else 'failed')
                self.assertEqual(receipt['returncode'],code)
                self.assertIn('synthetic receipt',Path(receipt['output_file']).read_text('utf-8'))
                self.assertEqual(jobs.get(ident)['state'],state)
                self.assertEqual(jobs.get(sibling)['state'],'running')
                self.assertIsNone(host.execute_next_approved())
            # A genuine owner desktop restart still prompts for interrupted work.
            reopened=JobStore(jobs.path)
            self.assertEqual(reopened.get(sibling)['state'],'paused')
            self.assertTrue(reopened.restart_choice_pending(sibling))
            self.assertFalse(reopened.resume(sibling))

    def test_manual_verify_does_not_launch_stale_claim_or_leave_ghost_running(self):
        from types import SimpleNamespace
        from unittest.mock import Mock,patch
        import desktop_app as desktop
        with tempfile.TemporaryDirectory() as name:
            root=Path(name).resolve()
            jobs=JobStore(root/'jobs.sqlite3')
            ident=jobs.submit(str(root),'a','build','Synthetic verification')
            jobs.change(ident,'waiting_verification','Ready',allowed=('queued',))
            ui=SimpleNamespace(jobs=jobs,tool_process=None,install_process=None,media_process=None,
                _selected_job=lambda:jobs.get(ident),graphs=SimpleNamespace(status=lambda _:None),
                _block_superseded_build=lambda _:False,_verification_command=lambda _:[sys.executable,'-V'],
                _refresh_jobs=Mock(),_log=Mock(),tabs=Mock(),_start_command=Mock(return_value=False))
            def cancel_during_dialog(*args,**kwargs):
                jobs.cancel(ident)
                return True
            with patch.object(desktop.messagebox,'askyesno',side_effect=cancel_during_dialog):
                desktop.DeepThorTDesktop._verify_build(ui)
            ui._start_command.assert_not_called()
            self.assertEqual(jobs.get(ident)['state'],'cancelled')
            jobs.change(ident,'waiting_verification','New synthetic ready state',allowed=('cancelled',))
            with patch.object(desktop.messagebox,'askyesno',return_value=True):
                desktop.DeepThorTDesktop._verify_build(ui)
            ui._start_command.assert_called_once()
            self.assertEqual(jobs.get(ident)['state'],'waiting_verification')
            self.assertIn('did not start',jobs.get(ident)['detail'])


if __name__=='__main__':unittest.main()
