import json
import tempfile
import unittest
from pathlib import Path
from deepthort_local import intelligence_mode_receipts as receipts
from deepthort_local.triad_profiles import runtime_path,RUNTIME_VERSION

class IndependentReceiptTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.mode='--vector-search'
        for name in (*receipts.COMMON,*receipts.SOURCES[self.mode]):
            path=self.root/name
            path.parent.mkdir(parents=True,exist_ok=True)
            path.write_bytes(name.encode())
        exe=runtime_path(self.root)
        exe.parent.mkdir(parents=True,exist_ok=True)
        exe.write_bytes(b'fixture interpreter')
        (self.root/'runtime/openvino-verified.json').write_text(
            json.dumps({'version':RUNTIME_VERSION}),encoding='utf-8')
        self.identity={'mode':self.mode,'status':'metadata_consistent','identity_sha256':'a'*64}
        self.fixture={'mode':self.mode,'status':'passed','fixture_only':True}
    def bound(self):
        return receipts.binding(self.root,self.mode,self.identity)
    def test_successful_fixture_required(self):
        before=self.bound()
        with self.assertRaises(ValueError):receipts.receipt(before,before,dict(self.fixture,status='failed'))
        with self.assertRaises(ValueError):receipts.receipt(before,dict(before,dependency_identity='b'*64),self.fixture)
        record=receipts.receipt(before,before,self.fixture)
        self.assertTrue(receipts.matches(record,before))
        self.assertIsNone(receipts.load(self.root,self.mode))
        receipts.publish(self.root,self.mode,record,self.bound())
        self.assertEqual(receipts.load(self.root,self.mode),record)
    def test_changed_source_runtime_and_dependency_invalidate(self):
        before=self.bound()
        record=receipts.receipt(before,before,self.fixture)
        path=self.root/receipts.SOURCES[self.mode][0]
        original=path.read_bytes()
        path.write_bytes(b'changed')
        self.assertFalse(receipts.matches(record,self.bound()))
        with self.assertRaises(ValueError):receipts.publish(self.root,self.mode,record,self.bound())
        path.write_bytes(original)
        self.assertTrue(receipts.matches(record,self.bound()))
        self.identity['identity_sha256']='b'*64
        self.assertFalse(receipts.matches(record,self.bound()))
        self.identity['identity_sha256']='a'*64
        runtime_path(self.root).write_bytes(b'new interpreter')
        self.assertFalse(receipts.matches(record,self.bound()))
    def test_independent_records_do_not_replace_other_modes(self):
        before=self.bound()
        other=receipts.receipt_path(self.root,'--unit-conversion')
        other.parent.mkdir(parents=True,exist_ok=True)
        other.write_bytes(b'unchanged')
        receipts.publish(self.root,self.mode,receipts.receipt(before,before,self.fixture),before)
        self.assertEqual(other.read_bytes(),b'unchanged')
        self.assertIsNone(receipts.load(self.root,'--unit-conversion'))
        with self.assertRaises(ValueError):receipts.receipt_path(self.root,'../outside')
