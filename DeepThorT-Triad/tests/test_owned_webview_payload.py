"""Installer source contract tests, not a real WebView runtime proof."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from deepthort_local.owned_webview_payload import FILES, HOST, PREFIX, SDK, stage_members


def fake_pe(arch=b'\x64\x86'):
    return b'MZ' + bytes(58) + b'\x40\x00\x00\x00PE\x00\x00' + arch + bytes(18)


class WindowsWebViewPayloadTests(unittest.TestCase):
    def setUp(self):
        scratch = TemporaryDirectory()
        self.addCleanup(scratch.cleanup)
        self.root = Path(scratch.name).resolve()
        for name in FILES:
            (self.root / name).write_bytes(fake_pe())
        self.deps = self.root / (HOST + '.deps.json')
        self.config = self.root / (HOST + '.runtimeconfig.json')
        target = '.NETCoreApp,Version=v8.0/win-x64'
        self.deps.write_text(json.dumps({'runtimeTarget': {'name': target}, 'targets': {target: {SDK: {}}}}))
        self.config.write_text(json.dumps({'runtimeOptions': {'tfm': 'net8.0', 'frameworks': [
            {'name': 'Microsoft.NETCore.App', 'version': '8.0.0'},
            {'name': 'Microsoft.WindowsDesktop.App', 'version': '8.0.0'}]}}))

    def test_exact_payload_and_receipt_ignore_unrelated_publish_output(self):
        (self.root / 'unrelated.exe').write_bytes(fake_pe())
        files, receipt = stage_members(self.root)
        self.assertEqual(set(files), {PREFIX + name for name in FILES})
        self.assertEqual(set(files), set(receipt))
        self.assertTrue(all(len(digest) == 64 for digest in receipt.values()))

    def test_normalizes_loader_from_the_exact_x64_publish_subdirectory(self):
        native = self.root / 'runtimes' / 'win-x64' / 'native'
        native.mkdir(parents=True)
        (self.root / 'WebView2Loader.dll').rename(native / 'WebView2Loader.dll')
        files, _ = stage_members(self.root)
        self.assertEqual(files[PREFIX + 'WebView2Loader.dll'], fake_pe())

    def test_native_loader_wrong_architecture_is_rejected(self):
        (self.root / 'WebView2Loader.dll').write_bytes(fake_pe(b'\x4c\x01'))
        with self.assertRaises(ValueError):
            stage_members(self.root)

    def test_missing_empty_or_linked_members_are_rejected(self):
        launcher = self.root / (HOST + '.exe')
        launcher.unlink()
        with self.assertRaises(ValueError):
            stage_members(self.root)
        launcher.touch()
        with self.assertRaises(ValueError):
            stage_members(self.root)
        launcher.unlink()
        try:
            launcher.symlink_to(self.root / (HOST + '.dll'))
        except OSError:
            return  # Some Windows runner policies disable creating symlinks.
        with self.assertRaises(ValueError):
            stage_members(self.root)

    def test_wrong_sdk_or_framework_is_rejected(self):
        deps = self.deps.read_text()
        self.deps.write_text(deps.replace(SDK, 'Microsoft.Web.WebView2/0.0.0'))
        with self.assertRaises(ValueError):
            stage_members(self.root)
        self.deps.write_text(deps)
        self.config.write_text(self.config.read_text().replace('net8.0', 'net9.0'))
        with self.assertRaises(ValueError):
            stage_members(self.root)

    def test_installer_reserves_the_exact_portable_payload_paths(self):
        from deepthort_local.windows_installer import _destination, _script, build
        for member in FILES:
            self.assertEqual(_destination(PREFIX + member, portable=True),
                             ('runtime/cobble-webview', member))
        for member in ('other.exe', '../WebView2Loader.dll'):
            with self.assertRaises(ValueError):
                _destination(PREFIX + member, portable=True)
        with self.assertRaises(ValueError):
            _destination(PREFIX + FILES[0])
        with self.assertRaises(ValueError):
            build(None, None, None, webview_publish=self.root)
        self.assertIn(b'DestName: "WebView2Loader.dll"',
                      _script([PREFIX + 'WebView2Loader.dll'], portable=True))
