import tempfile
from pathlib import Path
from types import SimpleNamespace
import unittest

from cobble.__main__ import live_work_snapshot, live_work_summary
from cobble.project_dispatch import ProjectDispatch
from cobble.state import State


class TestNamedLiveProgress(unittest.TestCase):
    def test_real_scoped_state_prioritizes_active_named_project_without_dispatch(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder).resolve()
            state=State(root/'state.sqlite')
            home_path=root/'home'
            other_path=root/'named'
            foreign_path=root/'unrelated'
            for path in (home_path,other_path,foreign_path):
                path.mkdir()
            def owner(path,chat='main'):
                return SimpleNamespace(store=state,project=str(path),chat=chat,close=lambda:None)
            home=owner(home_path)
            other=owner(other_path)
            router=ProjectDispatch(home,owner,state)
            identity=router.identify(other_path)
            self.assertIsNotNone(identity)
            self.assertTrue(state.register_named_project(home.project,'main',other.project,identity))
            router.restore()
            self.addCleanup(router.close)
            waiting=state.register_work(home.project,'main','home job',1)
            foreign=state.register_work(str(foreign_path),'main','unrelated document',1)
            secret=state.register_work(other.project,'private','private conversation job',1)
            running=state.register_work(other.project,'main','named job',2)
            self.assertTrue(state.claim_work(running))
            for i in range(4):
                state.register_work(home.project,'main',f'supplemental request {i}',1)
            before=tuple(tuple(row) for project,chat in [(home.project,'main'),(other.project,'main'),
                          (other.project,'private'),(str(foreign_path),'main')]
                         for row in state.list_work(project,chat))
            old_count,old_home=state.active_top_level_work(home.project,'main')
            self.assertEqual(old_count,5)
            self.assertNotIn(running,[row['id'] for row in old_home])
            total,shown=live_work_snapshot(home,router,4)
            self.assertEqual(total,6)
            self.assertEqual((shown[0][0],shown[0][1]['id'],shown[0][1]['state']),('named',running,'running'))
            summary=live_work_summary(home,router)
            self.assertIn(f'named · Job #{running}: running',summary)
            self.assertIn('2 more in Work Queue.',summary)
            self.assertNotIn(f'Job #{secret}:',summary)
            self.assertNotIn(f'Job #{foreign}:',summary)
            self.assertEqual(len(shown),4)
            after=tuple(tuple(row) for project,chat in [(home.project,'main'),(other.project,'main'),
                         (other.project,'private'),(str(foreign_path),'main')]
                        for row in state.list_work(project,chat))
            self.assertEqual(before,after)
            self.assertIsNotNone(waiting)
