from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile
import hashlib,json,unittest
from cobble.release_deploy import deploy,rollback

def fixture(root,version,filename='Cobble.pyz',payload=b'portable Cobble release'):
    archive=root/(version+'.zip')
    h=hashlib.sha256
    with ZipFile(archive,'w') as z:
        z.writestr('manifest.json',json.dumps(dict(version=version,
                    members={filename:h(payload).hexdigest()},launcher=filename)))
        z.writestr(filename,payload)
    return archive,h(archive.read_bytes()).hexdigest()

class Deploy(unittest.TestCase):
    def test_keeps_user_data_and_old_release_on_failed_update(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            install=root/'candidate'
            archive,safe=fixture(root,'0.1.0')
            def verify(launcher,stage):
                self.assertTrue(launcher.is_file())
                self.assertEqual(launcher.parent.parent,stage)
                self.assertTrue(launcher.read_bytes().endswith(b'release'))
            result=deploy(archive,safe,install,verify)
            self.assertEqual(result['active'],'0.1.0')
            data=install/'user-data'/'projects.sqlite'
            data.write_bytes(b'private-records')
            failed,identity=fixture(root,'0.1.1')
            def fail(*_):
                raise RuntimeError('intentional launcher failure')
            with self.assertRaises(RuntimeError):
                deploy(failed,identity,install,fail)
            self.assertEqual(json.loads((install/'cobble-install.json').read_bytes())['active'],'0.1.0')
            self.assertFalse((install/'releases/0.1.1').exists())
            self.assertEqual(data.read_bytes(),b'private-records')
            result=deploy(failed,identity,install,verify)
            self.assertEqual((result['active'],result['previous']),('0.1.1','0.1.0'))
            self.assertEqual(data.read_bytes(),b'private-records')

    def test_unmanaged_target_and_wrong_hash_are_rejected_before_any_change(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            archive,safe=fixture(root,'0.1.0')
            install=root/'existing'
            install.mkdir()
            (install/'keep').write_text('unmanaged')
            with self.assertRaises(ValueError):
                deploy(archive,safe,install,lambda *_:self.fail())
            self.assertEqual(sorted(x.name for x in install.iterdir()),['keep'])
            with self.assertRaises(ValueError):
                deploy(archive,'0'*64,root/'new',lambda *_:self.fail())
            self.assertFalse((root/'new').exists())

    def test_rollback_only_switches_to_unchanged_prior_version_after_verification(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            install=root/'candidate'
            verify=lambda launcher,stage:self.assertEqual(launcher.parent.parent,stage)
            for version in ('0.1.0','0.1.1'):
                package,identity=fixture(root,version)
                deploy(package,identity,install,verify)
            user=install/'user-data'/'projects.sqlite'
            user.write_bytes(b'never change this')
            previous=install/'releases'/'0.1.0'/'Cobble.pyz'
            original=previous.read_bytes()
            def failed(launcher,stage):
                raise RuntimeError('Verification failed')
            with self.assertRaises(RuntimeError):
                rollback(install,failed)
            self.assertEqual(json.loads((install/'cobble-install.json').read_bytes())['active'],'0.1.1')
            previous.write_bytes(b'changed')
            with self.assertRaisesRegex(ValueError,'(?i)release bytes changed'):
                rollback(install,verify)
            previous.write_bytes(original)
            result=rollback(install,verify)
            self.assertEqual((result['active'],result['previous']),('0.1.0','0.1.1'))
            self.assertEqual(user.read_bytes(),b'never change this')
