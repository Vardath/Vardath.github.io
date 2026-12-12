from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cobble.state import State


class BundleAdmissionTests(unittest.TestCase):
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
