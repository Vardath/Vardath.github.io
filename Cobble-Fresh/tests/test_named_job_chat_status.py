import tempfile
from pathlib import Path
import unittest

from cobble.project_dispatch import ProjectDispatch
from cobble.reception import Reception
from cobble.state import State


class NamedJobChatStatusTest(unittest.TestCase):
    def test_exact_named_job_read_from_original_chat_but_no_cross_scope_or_new_job(self):
        with tempfile.TemporaryDirectory() as f:
            root=Path(f).resolve()
            state=State(root/'state.sqlite')
            h,n,z=(root/name for name in ('Home','Named project','Unrelated'))
            for path in (h,n,z):
                path.mkdir()
            home=Reception(state,str(h),'main',None)
            router=ProjectDispatch(home,lambda target:Reception(state,str(target),'main',None),state)
            try:
                self.assertTrue(state.register_named_project(str(h),'main',str(n),router.identify(n)))
                router.restore()
                own=state.register_work(str(h),'main','a local job',1)
                linked=state.register_work(str(n),'main','a named job',3)
                secret=state.register_work(str(n),'private','a job in a separate conversation',1)
                unrelated=state.register_work(str(z),'main','an unrelated private project job',1)
                self.assertTrue(state.claim_work(linked))
                expected='Job #'+str(linked)+' is running.'
                reply=router.submit(f'What is the progress on job #{linked}?').result(5)
                self.assertIn(f'In {n}: {expected}',reply)
                self.assertIn('0/3 planned files saved',reply)
                self.assertIn(f'Job #{own} is queued',router.submit(f'Is job #{own} running?').result(5))
                for token in (secret,unrelated):
                    self.assertIn("don't have a record",router.submit(f'What is the status of job #{token}?').result(5))
                stop=router.submit(f'Cancel job #{linked}.').result(5)
                self.assertIn('No active or interrupted job',stop)
                self.assertEqual(state.latest_work(str(n),'main',linked)['state'],'running')
                self.assertEqual(sum(len(state.list_work(str(k),chat)) for k,chat in
                                     ((h,'main'),(n,'main'),(n,'private'),(z,'main'))),4)
                self.assertTrue(any(row['response']==reply for row in state.history(str(h),'main')))
            finally:
                router.close()
