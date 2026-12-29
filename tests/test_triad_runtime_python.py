import tempfile
import zipfile
import base64
import hashlib
import unittest
from pathlib import Path
from unittest.mock import patch, Mock
import subprocess
import download_model as installer

class TriadRuntimePythonTests(unittest.TestCase):
    def test_unsupported_python_315(self):
        with patch.object(installer.subprocess,'run',return_value=Mock(stdout='["C:/Python315/python.exe",[3,15],8,"AMD64"]')):
            self.assertIsNone(installer.probe_python(['python']))
    def test_supported_python_313(self):
        with patch.object(installer.subprocess,'run',return_value=Mock(stdout='["C:/Python313/python.exe",[3,13],8,"AMD64"]')):
            self.assertEqual(installer.probe_python(['python']),Path('C:/Python313/python.exe'))
    def test_wrong_architecture(self):
        with patch.object(installer.subprocess,'run',return_value=Mock(stdout='["python.exe",[3,13],4,"AMD64"]')):
            self.assertIsNone(installer.probe_python(['python']))
    def test_select_supported_launcher(self):
        with patch.object(installer,'probe_python',side_effect=[None,Path('python313.exe')]) as probe, patch.object(installer.shutil,'which',return_value='py.exe'):
            self.assertEqual(installer.choose_runtime_python(),Path('python313.exe'))
            self.assertEqual(probe.call_args.args[0],['py.exe','-3.13'])
    def test_no_supported_interpreter_bootstraps_private_python(self):
        with patch.object(installer,'probe_python',return_value=None),patch.object(installer.shutil,'which',return_value=None),patch.object(installer,'provision_private_python',return_value=Path('private/python.exe')) as provision:
            self.assertEqual(installer.choose_runtime_python(),Path('private/python.exe'))
            provision.assert_called_once()
    def test_bad_venv_preserved_before_rebuild(self):
        with tempfile.TemporaryDirectory() as tmp:
            env=Path(tmp)/'openvino-env'
            exe=env/'Scripts'/'python.exe'
            exe.parent.mkdir(parents=True)
            exe.write_text('old')
            def create(*args,**kwargs):
                if 'venv' in args[0]:
                    exe.parent.mkdir(parents=True)
                    exe.write_text('new')
                return Mock(returncode=0)
            with patch.object(installer,'probe_python',side_effect=[None,Path('new.exe'),Path('new.exe')]),patch.object(installer,'choose_runtime_python',return_value=Path('python313.exe')),patch.object(installer.subprocess,'run',side_effect=create):
                installer.ensure_runtime_environment(exe)
            self.assertEqual(exe.read_text(),'new')
            backups=list(Path(tmp).glob('openvino-env-incompatible-*'))
            self.assertEqual(len(backups),1)
            self.assertEqual((backups[0]/'Scripts/python.exe').read_text(),'old')
    def test_valid_venv_reused(self):
        with tempfile.TemporaryDirectory() as tmp:
            exe=Path(tmp)/'Scripts/python.exe'
            exe.parent.mkdir();exe.touch()
            with patch.object(installer,'probe_python',return_value=exe),patch.object(installer,'choose_runtime_python') as choose:
                installer.ensure_runtime_environment(exe)
                choose.assert_not_called()

    def test_exact_catalog_hash(self):
        digest=hashlib.sha512(b'package').digest()
        with patch.object(installer,'_metadata',side_effect=[{'catalogEntry':'https://api.nuget.org/catalog0/package.json'},
             {'id':'python','version':installer.PRIVATE_PYTHON_VERSION,'packageHashAlgorithm':'SHA512','packageHash':base64.b64encode(digest).decode()}]):
            self.assertEqual(installer.python_package_hash(),digest)
    def test_archive_rejects_escape(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'test.zip'
            with zipfile.ZipFile(p,'w') as z:z.writestr('tools/../outside','bad')
            with self.assertRaises(ValueError):installer.extract_python_package(p,Path(tmp)/'extract')
            self.assertFalse((Path(tmp)/'outside').exists())
    def test_archive_extracts_only_private_tools(self):
        with tempfile.TemporaryDirectory() as tmp:
            p=Path(tmp)/'test.zip';dest=Path(tmp)/'extract';dest.mkdir()
            with zipfile.ZipFile(p,'w') as z:
                z.writestr('tools/python.exe','test')
                z.writestr('tools/python313.dll','test')
                z.writestr('tools/Lib/site.py','test')
                z.writestr('package/metadata','ignored')
            installer.extract_python_package(p,dest)
            self.assertTrue((dest/'python.exe').is_file())
            self.assertTrue((dest/'Lib/site.py').is_file())
            self.assertFalse((dest/'package').exists())


    def test_model_swap_keeps_verified_runtime_and_library_bytes(self):
        import json
        from deepthort_local.intelligence_plugins import RECEIPT
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            exe=installer.runtime_path(root)
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b'private-runtime')
            marker=root/'runtime'/'openvino-verified.json'
            marker.write_text(json.dumps({'version':installer.RUNTIME_VERSION,'installation_generation':'a'*32}))
            library=root/'runtime'/'intelligence-verified.json'
            library.write_text(json.dumps(RECEIPT))
            original=marker.read_bytes(),library.read_bytes()
            with patch.object(installer,'ROOT',root),patch.object(installer.subprocess,'run') as probe, \
                 patch.object(installer,'install_runtime') as reinstall, \
                 patch('deepthort_local.intelligence_plugins.install') as repair:
                self.assertEqual(installer.prepare_runtime_for_models(),'reused')
                self.assertEqual((marker.read_bytes(),library.read_bytes()),original)
                self.assertEqual(probe.call_args.args[0][-1],'--probe')
                reinstall.assert_not_called()
                repair.assert_not_called()
                library.unlink()
                self.assertEqual(installer.prepare_runtime_for_models(),'libraries-repaired')
                repair.assert_called_once_with(root)
                reinstall.assert_not_called()
                self.assertEqual(marker.read_bytes(),original[0])

    def test_failed_native_probe_does_not_reuse_stale_model_runtime(self):
        import json
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            exe=installer.runtime_path(root)
            exe.parent.mkdir(parents=True)
            exe.write_bytes(b'private-runtime')
            (root/'runtime'/'openvino-verified.json').write_text(json.dumps({'version':installer.RUNTIME_VERSION}))
            with patch.object(installer,'ROOT',root),patch.object(installer.subprocess,'run',
                    side_effect=installer.subprocess.CalledProcessError(1,['probe'])), \
                 patch.object(installer,'install_runtime') as reinstall, \
                 patch('deepthort_local.intelligence_plugins.install') as repair:
                self.assertEqual(installer.prepare_runtime_for_models(),'runtime-and-libraries-installed')
                reinstall.assert_called_once()
                repair.assert_not_called()

    def test_runtime_replacement_invalidates_receipts_under_one_lock(self):
        from deepthort_local.intelligence_mode_receipts import ROOTS,receipt_path
        from deepthort_local.intelligence_mode_readiness import installation_guard
        import json
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            runtime=root/'runtime'
            runtime.mkdir()
            marker=runtime/'openvino-verified.json'
            aggregate=runtime/'intelligence-verified.json'
            mode=next(iter(ROOTS))
            receipt=receipt_path(root,mode)
            receipt.parent.mkdir()
            unrelated=receipt.parent/'unrelated.txt'
            unrelated.write_text('preserve')
            for path in (marker,aggregate,receipt):path.write_text('old')
            def mutation(exe):
                self.assertFalse(marker.exists())
                self.assertFalse(aggregate.exists())
                self.assertFalse(receipt.exists())
                with self.assertRaises(RuntimeError):
                    with installation_guard(root):pass
            def provision(where):
                self.assertEqual(where,root)
                self.assertEqual(json.loads(marker.read_text())['version'],installer.RUNTIME_VERSION)
                with self.assertRaises(RuntimeError):
                    with installation_guard(root):pass
            with patch.object(installer,'ROOT',root),patch.object(installer,'ensure_runtime_environment',side_effect=mutation),patch.object(installer.subprocess,'run'),patch('deepthort_local.intelligence_plugins._install_locked',side_effect=provision) as install:
                installer.install_runtime()
                generation=json.loads(marker.read_text())['installation_generation']
                installer.install_runtime()
                self.assertNotEqual(json.loads(marker.read_text())['installation_generation'],generation)
                self.assertEqual(install.call_count,2)
            self.assertEqual(unrelated.read_text(),'preserve')
            with installation_guard(root):pass

    def test_runtime_install_failure_leaves_old_readiness_invalid(self):
        from deepthort_local.intelligence_mode_receipts import ROOTS,receipt_path
        from deepthort_local.intelligence_mode_readiness import installation_guard
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);runtime=root/'runtime';runtime.mkdir()
            marker=runtime/'openvino-verified.json'
            aggregate=runtime/'intelligence-verified.json'
            receipt=receipt_path(root,next(iter(ROOTS)));receipt.parent.mkdir()
            for path in (marker,aggregate,receipt):path.write_text('old')
            with patch.object(installer,'ROOT',root),patch.object(installer,'ensure_runtime_environment',side_effect=RuntimeError('failed')),patch('deepthort_local.intelligence_plugins._install_locked') as install:
                with self.assertRaisesRegex(RuntimeError,'failed'):installer.install_runtime()
                install.assert_not_called()
            self.assertFalse(any(p.exists() for p in (marker,aggregate,receipt)))
            with installation_guard(root):pass
