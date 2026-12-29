from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cobble.state import State


class BundleAdmissionTests(unittest.TestCase):
    def test_archive_reservation_is_project_wide_and_released_by_cancel(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        with TemporaryDirectory() as folder:
            state=State(Path(folder)/'state.sqlite')
            barrier=Barrier(2)
            def queue(chat):
                barrier.wait(5)
                try:
                    return state.register_work('same-project',chat,'assemble',1,
                                               bundle_manifest=b'{"bundle":"shared.zip","tasks":[]}')
                except ValueError as e:
                    return str(e)
            with ThreadPoolExecutor(max_workers=2) as threads:
                first=threads.submit(queue,'first')
                second=threads.submit(queue,'second')
                started=(first.result(timeout=5),second.result(timeout=5))
            self.assertEqual(sum(isinstance(x,int) for x in started),1,started)
            self.assertIn('already has an unfinished bundle',next(x for x in started if isinstance(x,str)))
            winner='first' if isinstance(started[0],int) else 'second'
            accepted=next(x for x in started if isinstance(x,int))
            state.set_bundle_hold('same-project',winner,True)
            self.assertEqual(state.cancel_work('same-project',winner,accepted),(accepted,))
            proof=b'{"bundle":"shared.zip","tasks":[]}'
            self.assertTrue(state.register_work('same-project','third','assemble',1,bundle_manifest=proof))
            self.assertTrue(state.register_work('other-project','third','assemble',1,bundle_manifest=proof))

    def test_hold_persists_and_fences_parent_claim_without_stopping_active_or_unrelated_work(self):
        with TemporaryDirectory() as folder:
            filename=Path(folder)/'queue.sqlite'
            store=State(filename)
            active=store.register_work('project','chat','already running',1,bundle_manifest=b'{}')
            lease=store.claim_work(active)
            waiting=store.register_work('project','chat','continued later',1,bundle_manifest=b'{}')
            unrelated=store.register_work('project','chat','non-bundle work',1)
            other=store.register_work('different','chat','other project',1,bundle_manifest=b'{}')
            other_chat=store.register_work('project','different','other chat',1,bundle_manifest=b'{}')
            self.assertEqual(store.set_bundle_hold('project','chat',True),(waiting,))
            reopened=State(filename)
            self.assertTrue(reopened.bundles_held('project','chat'))
            self.assertIsNone(reopened.claim_work(waiting))
            self.assertTrue(reopened.heartbeat(active,lease))
            self.assertIsNotNone(reopened.claim_work(unrelated))
            self.assertIsNotNone(reopened.claim_work(other))
            self.assertIsNotNone(reopened.claim_work(other_chat))
            self.assertEqual(reopened.set_bundle_hold('project','chat',False),(waiting,))
            self.assertIsNotNone(reopened.claim_work(waiting))
            self.assertIsNone(store.claim_work(waiting))

    def test_release_reorders_futures_that_were_already_waiting_before_hold(self):
        import json
        from threading import Event

        from cobble.project_bundle import ProjectBundle

        with TemporaryDirectory() as folder:
            root=Path(folder)
            store=State(root/'queue.sqlite')
            bundle=ProjectBundle(store,'project','chat',root,report=object())
            started,unblock=Event(),Event()
            order=[]
            def fake_build(parent,lease,raw,name,tasks,amended,commission):
                order.append(parent)
                if parent==1:
                    started.set()
                    if not unblock.wait(15):
                        raise TimeoutError('The test did not release the active worker')
                store.progress(parent,'running','complete','test worker finished',1,lease=lease)
            bundle._build=fake_build
            def queue(key):
                plan={'bundle':f'{key}.zip','tasks':[{'id':'report','kind':'report','input':f'{key}.csv','after':[]}]}
                return bundle.enqueue_data(f'Build {key}',json.dumps(plan).encode()).work_id
            try:
                first=queue('one')
                self.assertTrue(started.wait(15))
                second,third=queue('two'),queue('three')
                self.assertEqual(store.queued_bundle_ids('project','chat'),(second,third))
                self.assertIn('Hold new',bundle.move_bundle_first(third))
                bundle.hold_admission(True)
                self.assertIn('not a queued bundle',bundle.move_bundle_first(first))
                self.assertIn('first in the bundle queue',bundle.move_bundle_first(third))
                self.assertIn('already first',bundle.move_bundle_first(third))
                self.assertEqual(State(store.filename).queued_bundle_ids('project','chat'),(third,second))
                self.assertEqual(order,[first])
                self.assertIn(f'#{third}, #{second}',bundle.hold_admission(False))
            finally:
                unblock.set()
                bundle.close()
            self.assertEqual(order,[first,third,second])
