from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import io
import json
import os
import shutil
import subprocess
import sys
import unittest

from cobble.release_deploy import read_bundle

SOURCE=Path(__file__).resolve().parents[1]


class SourceTrialTests(unittest.TestCase):
    def test_descriptor_permissions_are_not_confused_with_file_identity(self):
        from types import SimpleNamespace
        from cobble.source_trial import regular_snapshot
        metadata=dict(st_dev=42,st_ino=99,st_size=100,st_mtime_ns=50,st_ctime_ns=25)
        by_name=regular_snapshot(SimpleNamespace(st_mode=0o100444,**metadata),'owner.py')
        self.assertEqual(by_name,regular_snapshot(SimpleNamespace(st_mode=0o100666,**metadata),'owner.py'))
        self.assertNotEqual(by_name,regular_snapshot(SimpleNamespace(st_mode=0o100666,
                            **{**metadata,'st_ino':101}),'owner.py'))
        with self.assertRaises(ValueError):
            regular_snapshot(SimpleNamespace(st_mode=0o100666,st_file_attributes=0x400,**metadata),'linked.py')

    def test_windows_compares_creation_time_within_each_view_and_keeps_identity_strict(self):
        from unittest.mock import patch
        from cobble import source_trial
        with TemporaryDirectory() as folder:
            path=Path(folder)/'runtime.pyz'
            path.write_bytes(b'OK')
            by_name=source_trial.ordinary(path)
            # Reproduce the Windows CI lstat/fstat disagreement.
            with patch.object(source_trial,'WINDOWS',True):
                changed_ctime=(*by_name[:4],by_name[4]+100)
                for field in range(4):
                    with self.subTest(identity_field=field):
                        different=list(changed_ctime)
                        different[field]+=1
                        with patch.object(source_trial,'regular_snapshot',side_effect=[by_name,tuple(different)]):
                            with self.assertRaisesRegex(ValueError,'changed before reading'):
                                source_trial.read_source(path,2)
                for handle_after,path_after in [(changed_ctime,by_name),(by_name,by_name),(changed_ctime,changed_ctime)]:
                    with self.subTest(handle_after=handle_after,path_after=path_after):
                        with patch.object(source_trial,'regular_snapshot',
                                          side_effect=[by_name,changed_ctime,handle_after,path_after]):
                            if handle_after==changed_ctime and path_after==by_name:
                                self.assertEqual(source_trial.read_source(path,2),(b'OK',by_name))
                            else:
                                with self.assertRaisesRegex(ValueError,'changed during reading'):
                                    source_trial.read_source(path,2)
            with patch.object(source_trial,'WINDOWS',False), patch.object(
                    source_trial,'regular_snapshot',side_effect=[by_name,changed_ctime]):
                with self.assertRaisesRegex(ValueError,'creation/change time'):
                    source_trial.read_source(path,2)

    def test_two_authored_source_candidates_can_be_prepared_reviewed_and_rolled_back(self):
        with TemporaryDirectory() as folder:
            root=Path(folder).resolve()
            baseline=root/'current.pyz'
            subprocess.run([sys.executable,str(SOURCE/'installer/package_app.py'),str(baseline)],check=True)
            expected=sha256(baseline.read_bytes()).hexdigest()
            local=root/'checkout'
            shutil.copytree(SOURCE/'cobble',local/'cobble',
                            ignore=shutil.ignore_patterns('__pycache__','*.orig'))
            marker=root/'executed.txt'
            trial=root/'trial'
            def call(verb,*args):
                return subprocess.run([sys.executable,str(baseline),'--release-trial',verb,*map(str,args)],
                                      cwd=root,capture_output=True,text=True,encoding='utf-8',timeout=45)
            identical=call('prepare-source','--source',local,'--output',root/'same.zip','--version','2.0.0')
            self.assertNotEqual(identical.returncode,0)
            self.assertIn('already identical',identical.stderr)
            self.assertFalse((root/'same.zip').exists())
            receipts=[]
            for version in ('2.0.1','2.0.2'):
                target=root/f'v{version}.zip'
                init=local/'cobble/__init__.py'
                init.write_bytes((SOURCE/'cobble/__init__.py').read_bytes()+
                    f'\nfrom pathlib import Path as _Path\n_Path({str(marker)!r}).write_text({version!r})\n'.encode())
                prepared=call('prepare-source','--source',local,'--output',target,'--version',version)
                self.assertEqual(prepared.returncode,0,prepared.stderr)
                receipt=json.loads(prepared.stdout)
                self.assertEqual(receipt['changed'],['cobble/__init__.py'])
                self.assertEqual(receipt['baseline_archive_sha256'],expected)
                self.assertFalse(receipt['candidate_executed'])
                self.assertFalse(receipt['activation_approved'])
                self.assertFalse(marker.exists())
                _,files=read_bundle(target,receipt['archive_sha256'])
                with ZipFile(io.BytesIO(files['Cobble.pyz'])) as archive:
                    self.assertEqual(archive.read('cobble/__init__.py'),init.read_bytes())
                self.assertEqual(call('review',target,'--sha256',receipt['archive_sha256']).returncode,0)
                self.assertFalse(marker.exists())
                wrong=call('install',target,'--sha256',receipt['archive_sha256'],
                           '--approve-sha256','0'*64,'--trial-folder',trial)
                self.assertNotEqual(wrong.returncode,0)
                self.assertFalse(marker.exists())
                activated=call('install',target,'--sha256',receipt['archive_sha256'],
                               '--approve-sha256',receipt['archive_sha256'],'--trial-folder',trial)
                self.assertEqual(activated.returncode,0,activated.stderr)
                self.assertEqual(marker.read_text(),version)
                marker.unlink()
                receipts.append(receipt)
            restored=call('rollback','--approve-rollback','--trial-folder',trial)
            self.assertEqual(restored.returncode,0,restored.stderr)
            self.assertEqual(marker.read_text(),'2.0.1')
            self.assertEqual(sha256(baseline.read_bytes()).hexdigest(),expected)
            self.assertNotEqual(receipts[0]['archive_sha256'],receipts[1]['archive_sha256'])

    def test_bad_source_or_redirected_output_is_not_published(self):
        from cobble.source_trial import prepare_checkout
        with TemporaryDirectory() as folder:
            root=Path(folder).resolve()
            baseline=root/'current.pyz'
            subprocess.run([sys.executable,str(SOURCE/'installer/package_app.py'),str(baseline)],check=True)
            src=root/'checkout'
            shutil.copytree(SOURCE/'cobble',src/'cobble',ignore=shutil.ignore_patterns('__pycache__'))
            bad=src/'cobble/bad.py'
            bad.write_text('unfinished = [')
            with self.assertRaises(SyntaxError):
                prepare_checkout(src,baseline,root/'broken.zip','2.0.1')
            self.assertFalse((root/'broken.zip').exists())
            with self.assertRaisesRegex(ValueError,'outside'):
                prepare_checkout(src,baseline,src/'broken.zip','2.0.1')
            bad.unlink()
            try:
                (src/'cobble/alias.py').symlink_to(src/'cobble/__init__.py')
            except (OSError,NotImplementedError):
                return
            with self.assertRaisesRegex(ValueError,'Linked'):
                prepare_checkout(src,baseline,root/'linked.zip','2.0.1')
            self.assertFalse((root/'linked.zip').exists())
