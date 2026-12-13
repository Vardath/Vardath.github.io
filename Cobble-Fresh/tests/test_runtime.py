import ast
import os
import hashlib
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import threading
import unittest

from cobble.__main__ import default_state_root, work_queue_snapshot
from cobble.reception import Reception
from cobble.state import State


TRACE = (
    'What is the status of job 4?',
    'Please check progress for job #4.',
    'Why are no files saved?',
    'Why were no files saved?',
    'This is not a current task, I was asking you about a past task, why were no files saved?',
)


class Model:
    started = threading.Event()
    release = threading.Event()

    def answer(self, frames, question):
        self.started.set()
        if not self.release.wait(4):
            raise RuntimeError('Test did not release the model')
        self.frames = frames
        return 'Indigo and silver can work. Use silver sparingly to keep the emphasis on the text.'


class Runtime(unittest.TestCase):
    def setUp(self):
        self.tmp = TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.store = State(self.root/'state.sqlite')
        self.model = Model()
        self.model.started.clear()
        self.model.release.clear()
        self.addCleanup(self.model.release.set)
        self.front = Reception(self.store,'test','main',self.model)
        self.addCleanup(self.front.close)
        for i in range(3):
            self.store.register_work('private','main','Other project private '+str(i),1)
        self.target = self.store.register_work('test','main','Exact original request\n',1,
                                               ['Preserve original; use plain models.'])
        self.assertEqual(self.target,4)
        self.store.progress(self.target,'queued','running','Last check rejected a placeholder border.',0)

    def test_durable_report_destination_owned_by_only_one_chat(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        fence=Barrier(2)
        def add(chat,name):
            fence.wait(3)
            try:
                return self.store.register_work('work-project',chat,'build report',1,report_input=(name,'a'*64))
            except ValueError as error:
                return str(error)
        with ThreadPoolExecutor(max_workers=2) as pool:
            first=pool.submit(add,'first','Sales.csv')
            second=pool.submit(add,'second','sales.CSV')
            attempts=[first.result(timeout=5),second.result(timeout=5)]
        ids=[x for x in attempts if type(x) is int]
        self.assertEqual(len(ids),1,attempts)
        self.assertIn('already has an unfinished report',next(x for x in attempts if type(x) is str))
        winner='first' if type(attempts[0]) is int else 'second'
        self.assertTrue(self.store.claim_work(ids[0]))
        self.assertEqual(self.store.detect_expired('work-project',winner,clock=lambda:10**12),tuple(ids))
        with self.assertRaisesRegex(ValueError,'already has an unfinished report'):
            self.store.register_work('work-project','third','build',1,report_input=('sales.csv','a'*64))
        isolated=self.store.register_work('other-project','third','build',1,report_input=('sales.csv','a'*64))
        self.assertTrue(isolated)
        self.assertEqual(self.store.cancel_work('work-project',winner,ids[0]),tuple(ids))
        self.assertTrue(self.store.register_work('work-project','third','build',1,report_input=('sales.csv','a'*64)))

    def test_synthetic_status_queries_do_not_call_models_or_dispatch(self):
        for prompt in TRACE[:3]:
            with self.subTest(prompt=prompt):
                reply = self.front.submit(prompt).result(timeout=1)
                self.assertIn('0/1 planned files saved',reply)
                self.assertIn('rejected a placeholder border',reply)
        self.assertFalse(self.model.started.is_set())
        with self.store.db() as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM work').fetchone()[0],4)
            self.assertEqual(db.execute('SELECT original FROM work WHERE id=4').fetchone()[0],
                             'Exact original request\n')
            self.assertEqual(db.execute('SELECT body FROM amendments WHERE work_id=4').fetchone()[0],
                             'Preserve original; use plain models.')

    def test_past_status_is_not_automatically_the_current_job(self):
        self.assertIn("don't have a finished or failed run", self.front.submit(TRACE[3]).result())
        earlier = self.store.register_work('test','main','Failed prior fixture',1)
        self.store.progress(earlier,'queued','running','Running source check',0)
        self.store.progress(earlier,'running','failed','Rejected broken geometry before saving.',0)
        later = self.store.register_work('test','main','New independent request',1)
        self.store.progress(later,'queued','running','Doing newer work now',0)
        for prompt in TRACE[3:]:
            with self.subTest(prompt=prompt):
                answer=self.front.submit(prompt).result(timeout=1)
                self.assertIn(f'job #{earlier}',answer)
                self.assertIn('Rejected broken geometry',answer)
                self.assertNotIn('newer work',answer)
        self.assertFalse(self.model.started.is_set())

    def test_no_installer_claim_from_recorded_chat_or_python_package(self):
        answer=self.front.submit('Is the installer ready?').result(timeout=1)
        self.assertEqual(answer,'No verified installer is recorded for this project.')
        self.assertFalse(self.model.started.is_set())

    def test_chat_pool_cannot_block_status(self):
        slow = self.front.submit('Could indigo with silver trim work?')
        self.assertTrue(self.model.started.wait(1))
        self.assertIn('running',self.front.submit('how is job 4 going?').result(timeout=1))
        self.assertFalse(slow.done())
        self.model.release.set()
        self.assertIn('Indigo',slow.result(timeout=2))

    def test_readiness_questions_use_real_progress_when_chat_is_busy(self):
        slow = self.front.submit('Could indigo with silver trim work?')
        self.assertTrue(self.model.started.wait(1))
        prompts = ('Is the build ready or are you still testing and fixing?',
                   'Are you still building it?', 'What is blocking the build?',
                    'Why is this job stalled?',
                   'is it ready or are you still testing and improving?',
                   'Are you still working on it or is it finished?',
                   'Did it get past planning yet?', 'How far has Cobble got?',
                   'Has it produced any files yet?', 'And how many files have been saved so far?')
        for prompt in prompts:
            with self.subTest(prompt=prompt):
                reply = self.front.submit(prompt).result(timeout=1)
                self.assertIn('Job #4 is running',reply)
                self.assertIn('rejected a placeholder border',reply)
        self.assertFalse(slow.done())
        self.assertEqual(len(self.store.list_work('test','main')),1)
        self.model.release.set()
        self.assertIn('Indigo',slow.result(timeout=2))


    def test_ongoing_followups_use_active_job_over_newer_finished_job(self):
        done=self.store.register_work('test','main','Newer independent work',0)
        self.store.progress(done,'queued','running','Started newer work',0)
        self.store.progress(done,'running','failed','Newer failure',0)
        for prompt in ('still going?', 'are you?',
                       'Confirm whether you are still working or not.', 'Are you still testing?'):
            with self.subTest(prompt=prompt):
                answer=self.front.submit(prompt).result(timeout=1)
                self.assertIn('Job #4 is running',answer)
                self.assertIn('rejected a placeholder border',answer)
                self.assertNotIn('Newer failure',answer)
        self.assertIn('Newer failure',self.front.submit(f'Is job #{done} blocked?').result(timeout=1))
        self.assertFalse(self.model.started.is_set())
        self.assertEqual(len(self.store.list_work('test','main')),2)
        self.assertFalse(Reception.is_status('Still going? Please start a second build.'))
        self.assertFalse(Reception.is_status('Are you still working and then delete the app?'))

    def test_ambiguous_followup_in_unrelated_chat_is_not_interpreted_as_job_status(self):
        self.model.release.set()
        self.front.submit('Could indigo with silver trim work?').result(timeout=1)
        self.assertIn('Indigo',self.front.submit('Are you?').result(timeout=1))
        self.assertEqual(len(self.store.list_work('test','main')),1)

    def test_stop_revokes_publication_and_keeps_other_scopes(self):
        other=self.store.register_work('other','main','Separate job',1)
        answer=self.front.submit('Stop work and cancel prior jobs.').result(timeout=1)
        self.assertIn('Cancelled job #4',answer)
        self.assertEqual(self.store.latest_work('test','main',4)['state'],'cancelled')
        self.assertEqual(self.store.latest_work('other','main',other)['state'],'queued')
        self.assertEqual(len(self.store.list_work('test','main')),1)
        self.assertFalse(self.model.started.is_set())

    def test_status_reconciles_a_disconnected_worker_before_answering(self):
        job = self.store.register_work('test','main','Disposable build',2)
        self.assertIsNotNone(self.store.claim_work(job,ttl=1,clock=lambda:0))
        reply = self.front.submit(f'Is job #{job} blocked?').result(timeout=1)
        self.assertIn('interrupted',reply)
        self.assertIn('Continue or Cancel',reply)
        self.assertFalse(self.model.started.is_set())
        self.assertEqual(len(self.store.list_work('test','main')),2)

    def test_capability_answer_reports_setup_without_inventing_ready_models_or_jobs(self):
        capabilities=self.front.submit('What can Cobble do?').result(timeout=1)
        self.assertIn('General app or game builds are not verified',capabilities)
        self.assertNotIn('This workspace can queue',capabilities)
        models=self.front.submit('Which AI models are installed?').result(timeout=1)
        self.assertIn('Qwen3-4B for chat (not provisioned',models)
        self.assertIn('no separate recall model is active',models)
        self.assertFalse(self.model.started.is_set())
        self.assertEqual(len(self.store.list_work('test','main')),1)

    def test_isolation_and_no_false_success(self):
        self.assertIn("don't have a record",self.front.submit('What is the status of job #1?').result())
        with self.assertRaises(RuntimeError):
            self.store.progress(self.target,'running','waiting_verification','No artifact.',0)
        self.assertFalse(Reception.is_status('What is the status and then delete the app?'))
        self.assertFalse(Reception.is_status('What is the status? Start another project.'))
        self.assertFalse(Reception.is_status('How is the build supported on Windows?'))
        self.assertTrue(Reception.is_status('What is happening with job #1?'))
        self.assertTrue(Reception.is_status("What's happening with the build now?"))
        self.assertTrue(Reception.is_status('What happened to job #1?'))
        self.assertFalse(Reception.is_status('What is happening with job #1? Start another job.'))
        self.assertFalse(Reception.is_status('What is happening with job #1 and then cancel it?'))


    def test_crash_preserves_progress_and_requires_owner_choice(self):
        token=self.store.register_work('test','main','Exact work prompt',2)
        lease=self.store.claim_work(token,ttl=3,clock=lambda:100)
        self.assertIsNotNone(lease)
        self.assertIsNone(self.store.claim_work(token,clock=lambda:101))
        self.store.progress(token,'running','running','One verified file',1,lease=lease,clock=lambda:102)
        self.assertEqual(self.store.detect_expired('test','other',clock=lambda:105),())
        self.assertEqual(self.store.detect_expired('test','main',clock=lambda:102),())
        self.assertTrue(self.store.heartbeat(token,lease,ttl=3,clock=lambda:102))
        self.assertEqual(self.store.detect_expired('test','main',clock=lambda:104),())
        again=State(self.store.filename)
        self.assertEqual(again.detect_expired('test','main',clock=lambda:106),(token,))
        state=again.latest_work('test','main',token)
        self.assertEqual((state['saved'],state['state']),(1,'interrupted'))
        self.assertIsNone(again.claim_work(token,clock=lambda:106))
        self.assertFalse(again.heartbeat(token,lease,clock=lambda:106))
        with self.assertRaises(RuntimeError):
            again.progress(token,'running','running','Stale old worker',2,lease=lease,clock=lambda:106)
        self.assertFalse(again.resolve_interruption('test','wrong',token,proceed=True))
        self.assertTrue(again.resolve_interruption('test','main',token,proceed=True))
        fresh=again.claim_work(token,clock=lambda:107)
        self.assertNotEqual(lease,fresh)
        self.assertEqual(again.latest_work('test','main',token)['saved'],1)
        with again.db() as db:
            self.assertEqual(db.execute('SELECT original FROM work WHERE id=?',(token,)).fetchone()[0],
                             'Exact work prompt')
        with self.assertRaises(RuntimeError):
            again.progress(token,'running','running','Expired worker result',2,lease=lease,clock=lambda:107)
        again.progress(token,'running','waiting_verification','Both verified',2,lease=fresh,clock=lambda:108)

    def test_queue_detects_interrupted_work_without_showing_other_projects(self):
        job=self.store.register_work('test','main','Keep me after disconnect',2)
        self.assertIsNotNone(self.store.claim_work(job,ttl=1,clock=lambda:0))
        items=work_queue_snapshot(self.front)
        self.assertEqual([row['id'] for row in items],[job,4])
        self.assertEqual(items[0]['state'],'interrupted')
        self.assertIn('Continue or Cancel',items[0]['detail'])
        self.assertEqual(items[1]['state'],'running')

    def test_unwired_software_work_does_not_get_a_fake_queue_receipt(self):
        answer=self.front.submit('Build me a complete Windows app.').result(timeout=1)
        self.assertIn('No work was queued.',answer)
        self.assertIn('cannot handle that software-build request yet',answer)
        self.assertEqual(len(self.store.list_work('test','main')),1)
        self.assertFalse(self.model.started.is_set())

    def test_entry_point_round_trip(self):
        self.store.progress(self.target,'running','waiting_verification','File confirmed; launch untested.',1)
        completed = subprocess.run([
            sys.executable,'-m','cobble','--state',str(self.store.filename),'--project','test',
            '--ask','how is job 4 going?'
        ],capture_output=True,text=True,check=True,timeout=10)
        answer = json.loads(completed.stdout)['response']
        self.assertIn('1/1 planned files saved',answer)
        self.assertIn('launch untested',answer)
        self.assertEqual(State(self.store.filename).history('test','main')[-1]['response'],answer)

    def test_default_app_root_does_not_reuse_existing_cobble_install(self):
        env = dict(os.environ, XDG_STATE_HOME=str(self.root))
        completed = subprocess.run([sys.executable,'-m','cobble','--ask','Status?'],
                                   capture_output=True,text=True,check=True,timeout=10,env=env)
        self.assertIn('no recorded work', json.loads(completed.stdout)['response'])
        self.assertTrue((self.root/'CobbleNext'/'state.sqlite').is_file())
        self.assertEqual(default_state_root('win32',{'LOCALAPPDATA':str(self.root)}),
                         self.root/'CobbleNext')
        self.assertFalse((self.root/'Cobble').exists())

    def test_ui_file_matches_independently_tested_bytes(self):
        path = Path(__file__).resolve().parents[1]/'cobble/ui/chat_interface.py'
        data = path.read_bytes()
        self.assertEqual(hashlib.sha256(data).hexdigest(),
                         '9977849362ff4823771cdfc75a2782a2bd50de24ca6a92211194d7e2881906d2')
        self.assertIn('create_chat',{n.name for n in ast.parse(data).body if isinstance(n,ast.FunctionDef)})


if __name__ == '__main__':
    unittest.main()


class QueueStatusScope(unittest.TestCase):
    def test_active_job_not_hidden_by_newer_result_and_list_stays_scoped(self):
        with TemporaryDirectory() as tmp:
            state=State(Path(tmp)/'state.sqlite')
            running=state.register_work('project','main','first',3)
            lease=state.claim_work(running)
            state.progress(running,'running','running','Checking the first real file.',1,lease=lease)
            queued=state.register_work('project','main','second',2)
            completed=state.register_work('project','main','third',1)
            lease2=state.claim_work(completed)
            state.progress(completed,'running','waiting_verification','Saved temporary file.',1,lease=lease2)
            state.progress(completed,'waiting_verification','complete','Newest job ended.',1)
            foreign=state.register_work('project','private','Private job',1)
            state.claim_work(foreign)
            count=len(state.list_work('project','main'))
            listener=Reception(state,'project','main',None)
            try:
                self.assertIn(f"Job #{running} is running",listener.submit('Progress?').result())
                heads=listener.submit('What are my jobs doing right now?').result()
                self.assertIn('2 unfinished jobs',heads)
                self.assertIn(f'#{running} is running. 1/3',heads)
                self.assertIn(f'#{queued} is queued',heads)
                self.assertNotIn(f'#{completed}',heads)
                self.assertNotIn(f'#{foreign}',heads)
                self.assertIn(f'#{completed} is complete',listener.submit(
                    f'What is the status of job #{completed}?').result())
                self.assertEqual(len(state.list_work('project','main')),count)
                self.assertEqual(state.cancel_work('project','main',queued),(queued,))
                self.assertIn(running,state.detect_expired('project','main',clock=lambda:10**11))
                self.assertIn(f"Job #{running} is interrupted",listener.submit('Progress?').result())
            finally:
                listener.close()
