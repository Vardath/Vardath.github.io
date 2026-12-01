import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock
from deepthort_local.intelligence_mode_readiness import ensure
from deepthort_local.intelligence_mode_receipts import receipt_path,load

class IndependentReadinessTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.mode='--vector-search'
        self.identity={'mode':self.mode,'dependency_identity':'a'*64}
        self.observe=Mock(side_effect=lambda root,mode:dict(self.identity))
        self.fixture=Mock(return_value={'mode':self.mode,'status':'passed','fixture_only':True})
    def ensure(self,**kw):
        return ensure(self.root,self.mode,observe_identity=self.observe,fixture=self.fixture,**kw)
    def test_first_use_then_reuse(self):
        self.assertEqual(self.ensure()['evidence'],'new_verified_fixture')
        self.assertEqual(self.observe.call_count,2)
        self.assertEqual(self.ensure()['evidence'],'reused_verified_fixture')
        self.fixture.assert_called_once_with(self.mode)
        self.assertEqual(self.observe.call_count,3)
    def test_changed_identity_requires_native_refresh(self):
        self.ensure()
        self.identity['dependency_identity']='b'*64
        self.assertEqual(self.ensure()['evidence'],'new_verified_fixture')
        self.assertEqual(self.fixture.call_count,2)
    def test_failure_invalidates_only_selected_record(self):
        self.ensure()
        other=receipt_path(self.root,'--unit-conversion')
        other.write_bytes(b'unrelated')
        self.fixture.side_effect=RuntimeError('native failed')
        with self.assertRaisesRegex(RuntimeError,'native failed'):self.ensure(force=True)
        self.assertIsNone(load(self.root,self.mode))
        self.assertEqual(other.read_bytes(),b'unrelated')
    def test_changed_during_probe_cannot_publish(self):
        self.fixture.side_effect=lambda mode:(self.identity.update(dependency_identity='b'*64)
                                               or {'mode':mode,'status':'passed','fixture_only':True})
        with self.assertRaisesRegex(ValueError,'identity changed'):self.ensure()
        self.assertIsNone(load(self.root,self.mode))
    def test_missing_metadata_never_reuses_receipt(self):
        self.ensure()
        self.observe.side_effect=ValueError('missing dependency')
        with self.assertRaisesRegex(ValueError,'missing dependency'):self.ensure()
        self.fixture.assert_called_once_with(self.mode)
