from pathlib import Path
import struct
from tempfile import TemporaryDirectory
from unittest import TestCase
from cobble.go_build import binary_kind, source_snapshot

class GoBuild(TestCase):
    def test_snapshot_preserves_module_source_without_reading_unrelated_files(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            origin=root/'project'
            destination=root/'stage'
            origin.mkdir()
            destination.mkdir()
            (origin/'go.mod').write_text('module example.org/checked\ngo 1.24\n')
            (origin/'main.go').write_text('package main\nfunc main(){}\n')
            (origin/'unrelated.txt').write_text('private synthetic note')
            (origin/'.git').mkdir()
            (origin/'.git'/'hidden.go').write_text('not a build input')
            captured=source_snapshot(origin,destination)
            self.assertEqual(set(captured),{'main.go','go.mod'})
            self.assertFalse((destination/'unrelated.txt').exists())

    def test_pe_reopen_requires_the_expected_windows_architecture(self):
        with TemporaryDirectory() as tmp:
            target=Path(tmp)/'app.exe'
            sample=bytearray(512)
            sample[:2]=b'MZ'
            struct.pack_into('<I',sample,60,128)
            sample[128:132]=b'PE\0\0'
            struct.pack_into('<H',sample,132,0x8664)
            struct.pack_into('<H',sample,152,0x20b)
            target.write_bytes(sample)
            self.assertEqual(binary_kind(target,True),'Windows x64 PE')
            self.assertIsNone(binary_kind(target,False))
            struct.pack_into('<H',sample,132,0xaa64)
            target.write_bytes(sample)
            self.assertIsNone(binary_kind(target,True))

    def test_natural_go_build_matches_without_matching_discussion(self):
        from cobble.go_build import REQUEST
        self.assertIsNotNone(REQUEST.fullmatch('Build this Go application as example.exe.'))
        self.assertIsNone(REQUEST.fullmatch('Can we discuss building Go applications?'))
