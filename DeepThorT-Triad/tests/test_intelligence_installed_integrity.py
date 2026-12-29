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


    def test_mode_audit_deduplicates_shared_packages_and_isolates_failure(self):
        from unittest.mock import Mock
        from deepthort_local.intelligence_installed_integrity import audit_modes
        (self.root/'requirements-intelligence.txt').write_text('fixture')
        modes=['--vector-search','--unit-conversion','--calendar-recurrence']
        identities={
            modes[0]:{'status':'metadata_consistent','packages':{'shared':{},'broken':{}}},
            modes[1]:{'status':'metadata_consistent','packages':{'shared':{}}},
            modes[2]:{'status':'inconsistent','issues':[{'status':'missing'}]},
        }
        identity=Mock(side_effect=lambda mode,*a,**kw:identities[mode])
        scanner=Mock(side_effect=lambda name,env:{'status':'inconsistent' if name=='broken' else 'record_consistent'})
        result=audit_modes(self.root,modes,environment=self.env,distribution=lambda name:name,
                           identity_reader=identity,scanner=scanner)
        self.assertEqual(scanner.call_count,2)
        self.assertEqual(result['modes'][modes[0]]['status'],'inconsistent')
        self.assertEqual(result['modes'][modes[1]]['status'],'record_consistent')
        self.assertEqual(result['modes'][modes[2]]['status'],'metadata_inconsistent')
        self.assertFalse(result['production_receipts_written'])
        self.assertFalse(result['wheel_authenticity_verified'])

    def test_mode_audit_includes_shared_runtime_provider_chain(self):
        from unittest.mock import Mock
        from deepthort_local.intelligence_installed_integrity import audit_modes
        (self.root/'requirements-intelligence.txt').write_text('fixture')
        identity=Mock(return_value={'status':'metadata_consistent','packages':{
            'numpy':{'provider':'openvino-runtime','observations':{'numpy':{'packages':{'numpy':{},'openvino':{},'openvino-genai':{}}}}},
            'scipy':{}}})
        scanner=Mock(return_value={'status':'record_consistent'})
        result=audit_modes(self.root,['--scientific-linear-check'],environment=self.env,
                           distribution=lambda name:name,identity_reader=identity,scanner=scanner)
        self.assertEqual(set(result['packages']),{'numpy','scipy','openvino','openvino-genai'})
        self.assertEqual(scanner.call_count,4)

    def test_mode_audit_rejects_duplicate_or_unknown_modes(self):
        from deepthort_local.intelligence_installed_integrity import audit_modes
        for modes in ([],['--unknown'],['--vector-search','--vector-search']):
            with self.assertRaises(ValueError):
                audit_modes(self.root,modes,environment=self.env)


    def test_other_distribution_record_cannot_be_self(self):
        self.dist._path=self.dist.record.parent
        other=self.base/'different.dist-info'/'RECORD'
        other.parent.mkdir()
        self.write(self.hashed,'different.dist-info/RECORD,,')
        other.write_text(self.dist.record.read_text('utf-8'),'utf-8')
        self.assertIn('wrong_distribution_record',self.statuses())

    def test_invalid_record_reports_actual_row_number(self):
        self.write(self.hashed,'malformed',self.self_row)
        issues=self.scan()['issues']
        self.assertIn({'status':'invalid_record_row','row':2},issues)


    def test_environment_ancestor_alias_is_not_a_package_redirect(self):
        # The trust boundary is the supplied environment root. A path alias
        # above it (for example Windows 8.3 TEMP) is not a package redirect.
        alias=self.root/'alias'
        try:alias.symlink_to(self.env,target_is_directory=True)
        except OSError:self.skipTest('Directory alias unavailable')
        dist=Distribution(alias/'Lib'/'site-packages')
        dist._path=dist.record.parent
        result=verify_distribution(dist,alias)
        self.assertEqual(result['status'],'record_consistent',result['issues'])

    def test_redirect_below_environment_is_rejected(self):
        target=self.base/'target.py'
        target.write_bytes(b'hello')
        self.file.unlink()
        try:self.file.symlink_to(target)
        except OSError:self.skipTest('File symlink unavailable')
        self.assertIn('redirected_record_path',self.statuses())


class PyAgrumPairedRecordTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.env=Path(tmp.name);self.base=self.env/'Lib'/'site-packages'
        self.base.mkdir(parents=True)
        self.dist=Distribution(self.base)
        self.dist.record=self.base/'pyagrum-3.3.2.dist-info'/'RECORD'
        self.dist.record.parent.mkdir()
        self.dist._path=self.dist.record.parent
        self.binary=self.base/'pyagrum'/'_pyagrumcpp.pyd'
        self.binary.parent.mkdir();self.binary.write_bytes(b'fixture')
        self.meta=self.dist.record.parent/'METADATA';self.meta.write_bytes(b'metadata')
        def hashed(name,data):
            encoded=base64.urlsafe_b64encode(hashlib.sha256(data).digest()).decode().rstrip('=')
            return f'{name},sha256={encoded},{len(data)}'
        self.binary_row=hashed(r'pyagrum\_pyagrumcpp.pyd',b'fixture')
        self.meta_row=hashed(r'pyagrum-3.3.2.dist-info\METADATA',b'metadata')
        self.rows=['pyagrum/_pyagrumcpp.pyd,,',self.binary_row,
                   'pyagrum-3.3.2.dist-info/METADATA,,',self.meta_row,
                   'pyagrum-3.3.2.dist-info/RECORD,,',r'pyagrum-3.3.2.dist-info\RECORD,,']
    def scan(self,rows=None):
        self.dist.record.write_text('\n'.join(self.rows if rows is None else rows)+'\n','utf-8')
        return verify_distribution(self.dist,self.env)
    def test_actual_alias_pattern_checks_both_binary_and_metadata_hashes(self):
        report=self.scan()
        self.assertEqual(report['status'],'record_consistent',report['issues'])
        self.assertEqual(report['normalized_paired_record_rows'],3)
        self.assertEqual(report['hashed_files_verified'],2)
        self.assertFalse(report['wheel_authenticity_verified'])
        self.binary.write_bytes(b'FIXTURE')
        report=self.scan()
        self.assertEqual(report['status'],'inconsistent')
        self.assertIn('installed_hash_mismatch',{r['status'] for r in report['issues']})
    def test_unmatched_or_conflicting_entries_remain_invalid(self):
        for bad in (self.rows[1:],self.rows[:1]+self.rows[2:],
                    self.rows+[self.binary_row],
                    [self.binary_row.replace('\\','/')]+self.rows[1:],
                    self.rows+[r'pyagrum\..\outside.py,sha256=invalid,1'],
                    self.rows+['pyagrum/unhashed.py,,']):
            with self.subTest(rows=bad):
                self.assertEqual(self.scan(bad)['status'],'inconsistent')
    def test_missing_binary_still_fails(self):
        self.binary.unlink()
        report=self.scan()
        self.assertIn('missing_installed_file',{r['status'] for r in report['issues']})
    def test_other_distribution_does_not_receive_exception(self):
        self.dist.record=self.base/'other.dist-info'/'RECORD'
        self.dist.record.parent.mkdir();self.dist._path=self.dist.record.parent
        report=self.scan(self.rows[:2]+['other.dist-info/RECORD,,'])
        self.assertEqual(report['status'],'inconsistent')
        self.assertEqual(report['normalized_paired_record_rows'],0)
