from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import io
import struct
import tarfile

from deepthort_local import desktop_runtime_payload as runtime
from deepthort_local.windows_installer import _destination,_script,_read_runtime_member

def win_pe():
    raw=bytearray(70)
    raw[:2]=b'MZ'
    struct.pack_into('<I',raw,60,64)
    raw[64:]=b'PE\0\0d\x86'
    return bytes(raw)

def package(path,extra=()):
    content=[('python/python.exe',win_pe()),('python/DLLs/_tkinter.pyd',win_pe()),
             ('python/DLLs/tcl86t.dll',b'tcl'),('python/DLLs/tk86t.dll',b'tk'),
             ('python/tcl/tcl8.6/init.tcl',b'init'),('python/tcl/tk8.6/tk.tcl',b'launch')]
    with tarfile.open(path,'w:gz') as archive:
        for name,data in [*content,*extra]:
            member=tarfile.TarInfo(name);member.size=len(data)
            archive.addfile(member,io.BytesIO(data))
    return sha256(path.read_bytes()).hexdigest()

class InstallerRuntime(TestCase):
    def test_hash_preflight_and_verified_layout_in_disposable_staging(self):
        with TemporaryDirectory() as folder:
            r=Path(folder);bundle=r/'python.tar.gz';dst=r/'desktop-python';pin=package(bundle)
            with self.assertRaisesRegex(ValueError,'distribution hash'):
                runtime.stage_desktop_runtime(bundle,dst)
            self.assertFalse(dst.exists())
            receipt=runtime.stage_desktop_runtime(bundle,dst,expected_runtime=pin)
            self.assertEqual(receipt['archive_sha256'],pin)
            self.assertEqual(receipt['members'],6)
            self.assertEqual(runtime.pe_architecture(dst/'python.exe'),0x8664)
            self.assertEqual((dst/'tcl/tk8.6/tk.tcl').read_bytes(),b'launch')
            with self.assertRaises(FileExistsError):
                runtime.stage_desktop_runtime(bundle,dst,expected_runtime=pin)

    def test_unsafe_tar_and_duplicate_case_rejected_before_publication(self):
        with TemporaryDirectory() as folder:
            root=Path(folder)
            for name in ('python/../escape','python/PYTHON.EXE','other/evil','python/CON'):
                with self.subTest(member=name):
                    archive=root/'bad.tar.gz';dst=root/'desktop-python'
                    pin=package(archive,[(name,b'not allowed')])
                    with self.assertRaises(ValueError):
                        runtime.stage_desktop_runtime(archive,dst,expected_runtime=pin)
                    self.assertFalse(dst.exists())

    def test_verified_runtime_zero_length_marker_is_preserved_without_weakening_general_inputs(self):
        from deepthort_local.typed_project_tool import read_bound
        with TemporaryDirectory() as folder:
            root=Path(folder)
            archive=root/'python.tar.gz'
            target=root/'desktop-python'
            pin=package(archive,[('python/Lib/unittest/test/__init__.py',b'')])
            runtime.stage_desktop_runtime(archive,target,expected_runtime=pin)
            marker=target/'Lib/unittest/test/__init__.py'
            self.assertTrue(marker.is_file())
            self.assertEqual(_read_runtime_member(marker),b'')
            with self.assertRaisesRegex(ValueError,'Input empty'):
                read_bound(marker,32)
            with patch('deepthort_local.windows_installer.PORTABLE_PAYLOAD_LIMIT',2):
                with self.assertRaisesRegex(ValueError,'Verified runtime member exceeds'):
                    _read_runtime_member(target/'python.exe')

    def test_portable_runtime_whitelist_does_not_broaden_legacy_project_package_scope(self):
        paths=['desktop_app.py','runtime/desktop-python/python.exe','runtime/desktop-python/DLLs/_tkinter.pyd']
        with self.assertRaises(ValueError):_script(paths)
        with self.assertRaises(ValueError):_destination('runtime/user-data/private.txt',portable=True)
        script=_script(paths,portable=True).decode('utf-8-sig')
        self.assertIn('ArchitecturesAllowed=x64compatible',script)
        self.assertIn('UsePreviousAppDir=no',script)
        self.assertIn('onlyifdoesntexist',script)
        self.assertIn('PrepareToInstall',script)
        self.assertIn('new or empty folder',script)


    def test_portable_setup_bound_uses_existing_atomic_no_overwrite_publisher(self):
        from deepthort_local.typed_project_tool import publish
        from deepthort_local.windows_installer import PORTABLE_SETUP_LIMIT
        with TemporaryDirectory() as folder:
            result=Path(folder)/'Cobble-Setup.exe'
            body=b'portable compiled setup fixture'
            inspected=[]
            def revalidate():inspected.append(result.exists())
            digest=publish(body,result,revalidate,max_output=PORTABLE_SETUP_LIMIT)
            self.assertEqual(digest,sha256(body).hexdigest())
            self.assertEqual(inspected,[False])
            self.assertEqual(result.read_bytes(),body)
            with self.assertRaises(FileExistsError):
                publish(b'never overwrite',result,revalidate,max_output=PORTABLE_SETUP_LIMIT)
            self.assertEqual(result.read_bytes(),body)
