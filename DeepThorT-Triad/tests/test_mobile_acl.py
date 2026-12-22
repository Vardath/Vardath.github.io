"""Windows private state DACL integration checks on isolated synthetic data."""
import os,subprocess,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from deepthort_local.mobile_controller import protect

@unittest.skipUnless(os.name=='nt','Windows ACLs required')
class MobileAcl(unittest.TestCase):
    def test_reapply_existing_and_new_state(self):
        with tempfile.TemporaryDirectory() as tmp:
            private=Path(tmp)/'private state'
            private.mkdir()
            (private/'host-key.pem').write_bytes(b'not a real key')
            sibling=Path(tmp)/'unrelated'
            sibling.write_bytes(b'outside mobile scope')
            protect(private,diagnostic=True)
            (private/'config.json').write_text('{}',encoding='utf-8')
            protect(private,diagnostic=True)
            self.assertEqual((private/'host-key.pem').read_bytes(),b'not a real key')
            self.assertEqual(sibling.read_bytes(),b'outside mobile scope')
    def test_failure_generic_and_fixture_diagnostics(self):
        with tempfile.TemporaryDirectory() as tmp:
            failure=subprocess.CalledProcessError(1,['private command'],stderr=b'Synthetic diagnostic only')
            with patch('deepthort_local.mobile_controller.subprocess.run',side_effect=failure):
                with self.assertRaisesRegex(RuntimeError,'verify private mobile state permissions') as error:
                    protect(Path(tmp)/'private')
                self.assertNotIn('Synthetic diagnostic',str(error.exception))
                with self.assertRaisesRegex(RuntimeError,'Synthetic diagnostic'):
                    protect(Path(tmp)/'private',diagnostic=True)
    def test_known_file_must_not_be_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            private=Path(tmp)/'private'
            (private/'config.json').mkdir(parents=True)
            with self.assertRaisesRegex(RuntimeError,'Unexpected mobile state object'):
                protect(private,diagnostic=True)

if __name__=='__main__':unittest.main(verbosity=2)
