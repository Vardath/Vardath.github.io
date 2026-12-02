import base64
import hashlib
from pathlib import Path
import tempfile
import unittest
from deepthort_local.intelligence_installed_integrity import verify_distribution

class Distribution:
    def __init__(self,base):self.base=base;self.record=base/'sample.dist-info'/'RECORD'
    def locate_file(self,name):return self.base/name
    def read_text(self,name):return self.record.read_text('utf-8') if self.record.exists() else None

class InstalledIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.env=self.root/'runtime';self.base=self.env/'Lib'/'site-packages'
        self.base.mkdir(parents=True);self.dist=Distribution(self.base)
        self.dist.record.parent.mkdir()
        self.file=self.base/'sample.py';self.file.write_bytes(b'hello')
        self.hashed=self.row('sample.py',b'hello')
        self.self_row='sample.dist-info/RECORD,,'
        self.write(self.hashed,self.self_row)
    def row(self,name,data):
        encoded=base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip('=')
        return f'{name},sha256={encoded},{len(data)}'
    def write(self,*rows):self.dist.record.write_text('\n'.join(rows)+'\n','utf-8')
    def scan(self):return verify_distribution(self.dist,self.env)
    def statuses(self):return {r['status'] for r in self.scan()['issues']}
    def test_valid_record(self):
        result=self.scan()
        self.assertEqual(result['status'],'record_consistent')
        self.assertEqual(result['hashed_files_verified'],1)
        self.assertFalse(result['wheel_authenticity_verified'])
        self.assertFalse(result['unlisted_files_checked'])
    def test_equal_size_tampering(self):
        self.file.write_bytes(b'HELLO')
        self.assertIn('installed_hash_mismatch',self.statuses())
    def test_missing_and_size_changed(self):
        self.file.write_bytes(b'longer')
        self.assertIn('installed_size_mismatch',self.statuses())
        self.file.unlink();self.assertIn('missing_installed_file',self.statuses())
    def test_unhashed_bytecode_is_disclosed(self):
        self.write(self.hashed,'__pycache__/sample.cpython-312.pyc,,',self.self_row)
        result=self.scan()
        self.assertEqual(result['status'],'record_consistent')
        self.assertEqual(result['generated_bytecode_unverified'],1)
        self.write(self.hashed,'unverified.py,,',self.self_row)
        self.assertIn('unexpected_unhashed_file',self.statuses())
    def test_scripts_within_private_env_and_escape(self):
        script=self.env/'Scripts'/'sample.exe';script.parent.mkdir();script.write_bytes(b'exe')
        self.write(self.hashed,self.row('../../Scripts/sample.exe',b'exe'),self.self_row)
        self.assertEqual(self.scan()['hashed_files_verified'],2)
        outside=self.root/'outside';outside.write_bytes(b'secret')
        self.write(self.hashed,self.row('../../../outside',b'secret'),self.self_row)
        self.assertIn('outside_private_environment',self.statuses())
    def test_duplicate_and_missing_self(self):
        self.write(self.hashed,self.hashed,self.self_row)
        self.assertIn('duplicate_record_path',self.statuses())
        self.write(self.hashed)
        self.assertIn('missing_or_duplicate_record_self_row',self.statuses())
    def test_no_record(self):
        self.dist.record.unlink()
        self.assertIn('missing_record',self.statuses())
