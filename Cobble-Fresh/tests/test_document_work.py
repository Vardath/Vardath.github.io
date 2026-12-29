from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import time
import unittest

from cobble.reception import Reception
from cobble.state import State
from cobble.work import DocumentWorker, document_name, exact_title


class TestDocumentWork(unittest.TestCase):
    def test_no_work_for_discussion_quoted_paths_or_existing_file(self):
        self.assertIsNone(document_name('Could we discuss making launch.md?'))
        self.assertIsNone(document_name('Build ../launch.md'))
        self.assertIsNone(document_name('Build c:launch.md'))
        self.assertIsNone(document_name('Build CON.txt'))
        self.assertIsNone(document_name("Build launch.md, but don't write it yet."))
        self.assertIsNone(document_name('Build launch.md and release.md'))
        self.assertEqual(document_name('Please create a checklist called launch.md.'),'launch.md')

    def test_document_title_is_exact_not_model_style_guess(self):
        request='Please create a checklist called release-checklist.md. Title it Cobble release checks.'
        self.assertEqual(exact_title(request,'# Cobble Release Checks\n- Confirm launch'),
                         '# Cobble release checks\n- Confirm launch')
        with self.assertRaises(ValueError):
            exact_title(request,'# Unrelated doc\n- Confirm launch')

    def test_work_from_ordinary_language_and_fast_actual_status(self):
        with TemporaryDirectory() as path:
            root=Path(path)
            project=root/'project'
            project.mkdir()
            state=State(root/'state.sqlite')
            entered,go=threading.Event(),threading.Event()
            class Model:
                def draft(self,request,name):
                    self.request=request
                    self.filename=name
                    entered.set()
                    if not go.wait(3):
                        raise RuntimeError('Test failed to release worker')
                    return '# Launch checks\n\n- Verify exact saved file.\n- Do not claim a Windows installer.'
            worker=DocumentWorker(state,str(project),'main',project,Model())
            reception=Reception(state,str(project),'main',None,work=worker)
            text='Please write a checklist called launch.md with two release checks.'
            try:
                queued=reception.submit(text).result(timeout=1)
                self.assertIn('Job #1',queued)
                self.assertTrue(entered.wait(1))
                status=reception.submit('How is job 1 actually going?').result(timeout=1)
                self.assertIn('0/1 planned files saved',status)
                self.assertFalse((project/'launch.md').exists())
                go.set()
                until=time.monotonic()+3
                while time.monotonic()<until and state.latest_work(str(project),'main',1)['state']!='complete':
                    time.sleep(.02)
                after=reception.submit('What is the status of job #1?').result(timeout=1)
                self.assertIn('1/1 planned files saved',after)
                self.assertIn('saved and reopened',after)
                self.assertIn('Do not claim a Windows installer.',(project/'launch.md').read_text())
                self.assertIn('already exists',reception.submit(text).result(timeout=1))
                with state.db() as db:
                    self.assertEqual(db.execute('SELECT original FROM work').fetchone()[0],text)
                    self.assertEqual(db.execute('SELECT count(*) FROM work').fetchone()[0],1)
            finally:
                go.set()
                reception.close()


    def test_continue_same_document_job_after_reopen(self):
        with TemporaryDirectory() as path:
            root=Path(path)
            project=root/'project'
            project.mkdir()
            db=root/'state.sqlite'
            state=State(db)
            original='Create launch.md describing the tested launch checks.'
            token=state.register_work(str(project),'main',original,1,document_name='launch.md')
            state.claim_work(token,ttl=1,clock=lambda:100)
            state.detect_expired(str(project),'main',clock=lambda:102)
            class Model:
                def draft(self,request,name):
                    assert request==original and name=='launch.md'
                    return '# Acceptance launch review\n\n- Verify the original app was not changed.'
            reloaded=State(db)
            worker=DocumentWorker(reloaded,str(project),'main',project,Model())
            try:
                self.assertTrue(worker.can_continue(token))
                self.assertFalse((project/'launch.md').exists())
                self.assertTrue(worker.continue_job(token))
                until=time.monotonic()+3
                while time.monotonic()<until and reloaded.latest_work(str(project),'main',token)['state']!='complete':
                    time.sleep(.02)
                self.assertEqual(reloaded.latest_work(str(project),'main',token)['state'],'complete')
                self.assertTrue((project/'launch.md').is_file())
                self.assertFalse(worker.continue_job(token))
                self.assertEqual(len(reloaded.list_work(str(project),'main')),1)
            finally:
                worker.close()

    def test_amendment_during_real_background_job_blocks_obsolete_file(self):
        with TemporaryDirectory() as path:
            root=Path(path)
            project=root/'project'
            project.mkdir()
            state=State(root/'state.sqlite')
            entered,released=threading.Event(),threading.Event()
            original='Please create notes.md with the first draft.'
            class Model:
                def draft(self,request,name):
                    if 'Switch to indigo' not in request:
                        entered.set()
                        if not released.wait(3):
                            raise RuntimeError('Test did not release the draft')
                        return '# Obsolete notes\n\nDo not save this.'
                    return '# Revised notes\n\nUse indigo.'
            worker=DocumentWorker(state,str(project),'main',project,Model())
            reception=Reception(state,str(project),'main',None,work=worker)
            try:
                self.assertIn('Job #1',reception.submit(original).result(timeout=1))
                self.assertTrue(entered.wait(1))
                reply=reception.submit('Amend job #1: Switch to indigo.').result(timeout=1)
                self.assertIn('earlier draft cannot be saved',reply)
                self.assertFalse((project/'notes.md').is_file())
                released.set()
                end=time.monotonic()+3
                while time.monotonic()<end and state.latest_work(str(project),'main',1)['state']!='complete':
                    time.sleep(.02)
                self.assertEqual((project/'notes.md').read_text(),'# Revised notes\n\nUse indigo.\n')
                order=state.document_order(str(project),'main',1)
                self.assertEqual(order['original'],original)
                self.assertEqual(state.document_amendments(1),('Switch to indigo.',))
                self.assertEqual(len(state.list_work(str(project),'main')),1)
            finally:
                released.set()
                reception.close()
