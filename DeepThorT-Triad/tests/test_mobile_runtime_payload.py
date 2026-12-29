"""Offline guards for staging the approved Windows mobile crypto wheels."""
import tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from deepthort_local.mobile_runtime_payload import WHEELS,stage_mobile_wheels
from deepthort_local.windows_installer import build

class MobileRuntimeTests(unittest.TestCase):
    def test_requires_verified_desktop_payload(self):
        with self.assertRaisesRegex(ValueError,'Mobile wheels require'):
            build(None,None,None,mobile_wheels=Path('not-used'))

    def test_extra_unreviewed_wheel_and_invalid_hash_rejected_before_pip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); wheelhouse=root/'wheelhouse'; wheelhouse.mkdir()
            runtime=root/'runtime'; (runtime/'Lib'/'site-packages').mkdir(parents=True)
            for name in WHEELS: (wheelhouse/name).write_bytes(b'not-verifiable')
            unwanted=wheelhouse/'not-reviewed.whl';unwanted.write_bytes(b'extra')
            with patch('deepthort_local.mobile_runtime_payload.subprocess.run') as run:
                with self.assertRaisesRegex(ValueError,'wheelhouse contents'):
                    stage_mobile_wheels(wheelhouse,runtime)
                unwanted.unlink()
                with self.assertRaisesRegex(ValueError,'wheel hash'):
                    stage_mobile_wheels(wheelhouse,runtime)
                run.assert_not_called()

    def test_case_insensitive_collision_blocks_smoke(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); wheelhouse=root/'wheelhouse'; wheelhouse.mkdir()
            runtime=root/'runtime'; target=runtime/'Lib'/'site-packages';target.mkdir(parents=True)
            old=target/'PYCParser.py';old.write_text('existing')
            for name in WHEELS:(wheelhouse/name).write_bytes(b'fixture')
            def staged(args,**kwargs):
                p=Path(args[args.index('--target')+1]);p.mkdir()
                (p/'pycparser.py').write_text('different')
            with patch('deepthort_local.mobile_runtime_payload.identity',side_effect=lambda path:WHEELS[path.name]),                 patch('deepthort_local.mobile_runtime_payload.subprocess.run',side_effect=staged) as run:
                with self.assertRaisesRegex(ValueError,'conflicts'):
                    stage_mobile_wheels(wheelhouse,runtime)
                run.assert_called_once()
            self.assertEqual(old.read_text(),'existing')

if __name__=='__main__':unittest.main()
