"""v30 read-only project toolchain discovery."""
from __future__ import annotations
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from deepthort_local.engine_environment import (
    godot_executable, inspect_engine_environment, main,
)


class EnvironmentProbes(unittest.TestCase):
    def setUp(self):
        self.directory=tempfile.TemporaryDirectory();self.addCleanup(self.directory.cleanup)
        self.root=Path(self.directory.name)

    def test_godot_discovery_uses_only_real_files_no_process(self):
        exe=self.root/'godot.exe';exe.write_bytes(b'placeholder')
        fake=self.root/'missing'/'godot.exe'
        with patch('subprocess.run',side_effect=AssertionError('Unexpected process execution')):
            self.assertEqual(godot_executable(environ={'GODOT_EXECUTABLE':str(exe)},which=lambda _:None),str(exe.resolve()))
            self.assertEqual(godot_executable(environ={'GODOT_EXECUTABLE':str(fake)},which=lambda _:None),'')
            self.assertEqual(godot_executable(tools={'tools':[{'name':'Godot','location':str(exe)}]},
                                             environ={},which=lambda _:None),str(exe.resolve()))
            self.assertEqual(godot_executable(tools={'tools':[{'name':'Godot','location':str(self.root)}]},
                                             environ={},which=lambda _:None),'')

    def test_windows_version_named_godot_binary_supported(self):
        binary=self.root/'Godot_v4.5.1-stable_win64.exe';binary.touch()
        self.assertEqual(godot_executable(environ={'GODOT_EXECUTABLE':str(binary)},which=lambda _:None),str(binary.resolve()))
        self.assertFalse(godot_executable(environ={'GODOT_EXECUTABLE':str(self.root/'strange.exe')},
                                          which=lambda _:None))

    def test_godot_project_ready_only_when_executable_is_real(self):
        (self.root/'project.godot').write_text('[application]\n')
        report=inspect_engine_environment(self.root,environ={},which=lambda _:None)
        self.assertFalse(report['can_perform_engine_check'])
        self.assertTrue(report['missing_prerequisites'])
        exe=self.root/'godot';exe.touch()
        report=inspect_engine_environment(self.root,environ={'GODOT_EXECUTABLE':str(exe)},which=lambda _:None)
        self.assertTrue(report['can_perform_engine_check'])
        self.assertEqual(report['tools']['godot'],str(exe.resolve()))
        self.assertIn('No executable run',report['assurance'])

    def test_android_offline_prerequisite_discovery_without_install(self):
        (self.root/'settings.gradle').write_text('include(\":app\")')
        sdk=self.root/'Sdk';(sdk/'build-tools').mkdir(parents=True);(sdk/'platforms').mkdir()
        jdk=self.root/'jdk';(jdk/'bin').mkdir(parents=True);(jdk/'bin/java.exe').touch()
        gradle=self.root/'gradle';(gradle/'bin').mkdir(parents=True);(gradle/'bin/gradle.bat').touch()
        with patch('subprocess.run',side_effect=AssertionError('Unexpected process execution')):
            report=inspect_engine_environment(self.root,environ={
                'ANDROID_SDK_ROOT':str(sdk),'JAVA_HOME':str(jdk),'GRADLE_HOME':str(gradle)},
                which=lambda _:None)
        self.assertEqual(report['engine'],'android_gradle')
        self.assertFalse(report['missing_prerequisites'])
        self.assertTrue(report['tools']['java'].endswith('java.exe'))
        self.assertFalse(report['can_perform_engine_check'])

    def test_android_does_not_claim_sdk_from_empty_folder(self):
        (self.root/'settings.gradle').write_text('include(\":app\")')
        sdk=self.root/'emptySdk';sdk.mkdir()
        report=inspect_engine_environment(self.root,environ={'ANDROID_SDK_ROOT':str(sdk)},which=lambda _:None)
        self.assertFalse(report['tools']['android_sdk'])
        self.assertGreater(len(report['missing_prerequisites']),0)

    def test_cli_reports_inference_not_execution(self):
        (self.root/'content.xml').write_text('<content id="x"/>')
        from contextlib import redirect_stdout
        from io import StringIO
        output=StringIO()
        with redirect_stdout(output):
            self.assertEqual(main([str(self.root)]),0)
        report=json.loads(output.getvalue())
        self.assertEqual(report['engine'],'general')
        self.assertEqual(report['tools'],{})
        self.assertEqual(report['missing_prerequisites'],[])
        self.assertIn('Read-only',report['assurance'])


if __name__=='__main__':
    unittest.main()
