from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from cobble.evidence import Receipt, gate_report, verify_receipt


class Evidence(unittest.TestCase):
    def test_local_format_and_model_opinion_cannot_claim_native_windows(self):
        with TemporaryDirectory() as name:
            folder=Path(name)
            path=folder/'artifact.bin'
            path.write_bytes(b'portable artifact test')
            digest=sha256(path.read_bytes()).hexdigest()
            received=[
               Receipt('native_windows_gui_launch','trusted_local_test_harness','linux',True,path.name,digest),
               Receipt('fresh_windows_install','model_verdict','windows-native',True,path.name,digest),
            ]
            self.assertTrue(all(not verify_receipt(folder,r) for r in received))
            result=gate_report(folder,received)
            self.assertFalse(result['windows_release_verified'])
            self.assertIn('fresh_windows_install',result['open_gates']['windows_release']['missing_evidence'])
            self.assertIn('end_to_end_acceptance',result['open_gates']['windows_release']['missing_gates'])

    def test_real_receipt_hash_and_allowed_path_reopened(self):
        with TemporaryDirectory() as name:
            root=Path(name)
            raw=b'safe source check transcript'
            (root/'good.txt').write_bytes(raw)
            digest=sha256(raw).hexdigest()
            a=Receipt('actual_run_test_receipts','trusted_local_test_harness','linux',True,'good.txt',digest)
            self.assertTrue(verify_receipt(root,a))
            b=Receipt('actual_run_test_receipts','trusted_local_test_harness','linux',True,'../good.txt',digest)
            self.assertFalse(verify_receipt(root,b))
            (root/'good.txt').write_bytes(b'a different test')
            self.assertFalse(verify_receipt(root,a))
