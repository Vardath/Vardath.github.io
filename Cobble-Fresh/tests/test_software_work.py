from pathlib import Path
from tempfile import TemporaryDirectory
import threading
import time
import unittest
from cobble.reception import Reception
from cobble.software_work import SoftwareWorker, batch_estimator_request
from cobble.state import State

REQUEST='Build an executable batch estimator from job count and minutes per job. Format results as H:MM.'
FUNCTION=('long long estimate_minutes(long long jobs, long long minutes) {'
          ' if (jobs<0 || jobs>1000000 || minutes<0 || minutes>1000000) return -1;'
          ' return jobs*minutes; }')

class SoftwareWork(unittest.TestCase):
    def test_recipe_scope_does_not_claim_other_software_tasks(self):
        self.assertTrue(batch_estimator_request(REQUEST))
        self.assertFalse(batch_estimator_request('Build a Windows app to edit photos.'))
        self.assertFalse(batch_estimator_request('Discuss a batch estimator CLI using minutes per job and H:MM.'))

    def test_available_source_job_is_not_reported_as_complete_while_running(self):
        try:
            import pycparser
        except ImportError:
            self.skipTest('pure C source parser is missing')
        if not Path('/usr/bin/gcc').is_file():
            self.skipTest('local test compiler missing')
        with TemporaryDirectory() as scratch:
            path=Path(scratch)
            store=State(path/'state.sqlite')
            entered,released=threading.Event(),threading.Event()
            class Model:
                def implementation(self,request):
                    assert request==REQUEST
                    entered.set()
                    if not released.wait(4):
                        raise RuntimeError('unreleased test fixture')
                    return FUNCTION
            builder=SoftwareWorker(store,str(path),'main',path,Model())
            chat=Reception(store,str(path),'main',None,work=builder)
            try:
                self.assertIn('Job #1',chat.submit(REQUEST).result(timeout=2))
                self.assertTrue(entered.wait(2))
                status=chat.submit('How is job 1 going?').result(timeout=2)
                self.assertIn('0/3',status)
                self.assertNotIn('complete',status)
                released.set()
                until=time.monotonic()+6
                while time.monotonic()<until and store.latest_work(str(path),'main',1)['state']=='running':
                    time.sleep(.02)
                status=chat.submit('How is job 1 going?').result(timeout=2)
                self.assertIn('42 executable tests passed',status)
                self.assertIn('Windows execution is not verified',status)
                self.assertTrue((path/'batch-estimator-project/batch-estimator').is_file())
                self.assertEqual(len(store.list_work(str(path),'main')),1)
            finally:
                released.set()
                chat.close()

    def test_compiler_failure_is_given_to_coder_and_same_job_retested(self):
        try:
            import pycparser
        except ImportError:
            self.skipTest('pure C source parser is missing')
        if not Path('/usr/bin/gcc').is_file():
            self.skipTest('local test compiler missing')
        with TemporaryDirectory() as scratch:
            path=Path(scratch)
            store=State(path/'state.sqlite')
            class Model:
                def __init__(self):
                    self.calls=[]
                def implementation(self,request,feedback=''):
                    self.calls.append((request,feedback))
                    if not feedback:
                        return FUNCTION.replace('return jobs*minutes','return jobs')
                    assert 'Artifact failed command case' in feedback
                    return FUNCTION
            model=Model()
            builder=SoftwareWorker(store,str(path),'main',path,model)
            try:
                self.assertIn('Job #1',builder.enqueue(REQUEST))
                until=time.monotonic()+6
                while time.monotonic()<until and store.latest_work(str(path),'main',1)['state'] in ('queued','running','waiting_verification'):
                    time.sleep(.02)
                status=store.latest_work(str(path),'main',1)
                self.assertEqual(status['state'],'complete')
                self.assertEqual(len(model.calls),2)
                self.assertEqual([call[0] for call in model.calls],[REQUEST,REQUEST])
                self.assertIn('Artifact failed command case', model.calls[1][1])
                self.assertTrue((path/'batch-estimator-project/batch-estimator').is_file())
            finally:
                builder.close()
