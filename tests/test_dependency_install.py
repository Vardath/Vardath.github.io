import ast
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from types import SimpleNamespace
import subprocess
from install_desktop_dependencies import GROUPS, group_pins, install_groups
from deepthort_local.dependency_install import dependency_install_plan, run_dependency_groups
from deepthort_local.triad_profiles import RUNTIME_VERSION,runtime_path

class DependencyInstallTests(unittest.TestCase):
    def test_missing_runtime_only_never_downloads_models(self):
        with tempfile.TemporaryDirectory() as temp:
            self.assertEqual(dependency_install_plan(temp)[0][:2],('download_model.py',('--runtime-only',)))

    def test_ready_runtime_retries_dependencies_even_when_receipt_matches(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);exe=runtime_path(root);exe.parent.mkdir(parents=True)
            exe.touch()
            marker=root/'runtime/openvino-verified.json'
            marker.write_text(json.dumps({'version':RUNTIME_VERSION}),'utf-8')
            self.assertEqual(dependency_install_plan(root)[0][:2],('download_model.py',('--intelligence-only',)))
            marker.write_text('broken','utf-8')
            self.assertEqual(dependency_install_plan(root)[0][:2],('download_model.py',('--runtime-only',)))

    def test_desktop_dependency_groups_in_both_native_plans(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp)
            expected=('install_desktop_dependencies.py',())
            self.assertEqual(dependency_install_plan(root)[1][:2],expected)
            exe=runtime_path(root);exe.parent.mkdir(parents=True);exe.touch()
            (root/'runtime/openvino-verified.json').write_text(json.dumps({'version':RUNTIME_VERSION}),'utf-8')
            self.assertEqual(dependency_install_plan(root)[1][:2],expected)

    def test_group_manifest_pins_and_installs_only_missing_groups(self):
        root=Path(__file__).resolve().parents[1]
        for _,_,manifests,modules in GROUPS:
            self.assertEqual(group_pins(root,manifests,modules).keys(),modules.keys())
        calls=[]
        def run(command,**kwargs):
            calls.append(command)
            return SimpleNamespace(returncode=1 if len(calls)==1 else 0)
        install_groups(root,run=run,python='desktop-python')
        self.assertEqual(len(calls),8)
        self.assertEqual(calls[1],['desktop-python','-m','pip','--isolated','install','--no-input','--only-binary=:all:',
                                   '-r',str(root/'requirements-pdf-production.txt')])
        self.assertTrue(all(c[0]=='desktop-python' for c in calls))

    def test_desktop_launch_uses_supported_versions_and_probe_sees_user_site(self):
        root=Path(__file__).resolve().parents[1]
        launch=(root/'START TRIAD.cmd').read_text('utf-8')
        self.assertIn('for %%V in (3.13 3.12 3.11 3.10)',launch)
        self.assertNotIn('py -3 desktop_launcher.py',launch)
        calls=[]
        def run(command,**kwargs):
            calls.append(command)
            return SimpleNamespace(returncode=0)
        install_groups(root,run=run,python='desktop-python')
        self.assertEqual(len(calls),6)
        self.assertTrue(all(c[1:3]==['-E','-c'] for c in calls))
        self.assertTrue(all("del sys.path[0]" in c[3] for c in calls))

    def test_one_failed_desktop_group_does_not_hide_other_checks(self):
        root=Path(__file__).resolve().parents[1]
        calls=[]
        def run(command,**kwargs):
            calls.append(command)
            if len(calls)==1:return SimpleNamespace(returncode=1)
            if len(calls)==2:raise subprocess.CalledProcessError(1,command)
            return SimpleNamespace(returncode=0)
        with self.assertRaisesRegex(RuntimeError,'PDF'):
            install_groups(root,run=run,python='desktop-python')
        self.assertEqual(len(calls),7)

    def test_desktop_coverage_reuses_exact_pinned_hash_row(self):
        from install_desktop_dependencies import install_coverage
        root=Path(__file__).resolve().parents[1];calls=[]
        expected=next(line.strip() for line in (root/'requirements-intelligence.txt').read_text('utf-8').splitlines()
                      if line.startswith('coverage=='))
        def run(command,**kwargs):
            calls.append(command)
            if len(calls)==2:
                self.assertIn('--require-hashes',command)
                self.assertIn('--no-deps',command)
                self.assertEqual(Path(command[-1]).read_text('utf-8').strip(),expected)
            return SimpleNamespace(returncode=1 if len(calls)==1 else 0)
        install_coverage(root,run=run,python='desktop-python')
        self.assertEqual(len(calls),3)
        self.assertEqual(calls[0],calls[2])
        self.assertTrue(all(c[0]=='desktop-python' for c in calls))
        self.assertFalse(Path(calls[1][-1]).exists())

    def test_desktop_pillow_reuses_exact_pinned_hash_row(self):
        from install_desktop_dependencies import install_pillow
        root=Path(__file__).resolve().parents[1];calls=[]
        expected=next(line.strip() for line in (root/'requirements-intelligence.txt').read_text('utf-8').splitlines()
                      if line.startswith('pillow=='))
        def run(command,**kwargs):
            calls.append(command)
            if len(calls)==2:
                self.assertIn('--require-hashes',command)
                self.assertIn('--no-deps',command)
                self.assertEqual(Path(command[-1]).read_text('utf-8').strip(),expected)
            return SimpleNamespace(returncode=1 if len(calls)==1 else 0)
        install_pillow(root,run=run,python='desktop-python')
        self.assertEqual(len(calls),3)
        self.assertEqual(calls[0],calls[2])
        self.assertIn('PIL.Image',calls[0][-1])
        self.assertTrue(all(c[0]=='desktop-python' for c in calls))
        self.assertFalse(Path(calls[1][-1]).exists())

    def test_desktop_property_tests_reuse_hashes_and_conditional_closure(self):
        from install_desktop_dependencies import install_property_tests
        root=Path(__file__).resolve().parents[1];calls=[]
        source=(root/'requirements-intelligence.txt').read_text('utf-8').splitlines()
        def run(command,**kwargs):
            calls.append(command)
            if len(calls)==2:
                self.assertIn('--require-hashes',command)
                self.assertIn('--no-deps',command)
                rows=Path(command[-1]).read_text('utf-8').splitlines()
                self.assertEqual(len(rows),4)
                for name in ('hypothesis','sortedcontainers','exceptiongroup'):
                    self.assertIn(next(line.strip() for line in source if line.startswith(name+'==')),rows)
                expected=next(line.strip() for line in source if line.startswith('typing-extensions=='))
                self.assertIn(expected.split('--hash=')[1],rows[-1])
                self.assertIn('python_version < "3.11"',rows[-1])
            return SimpleNamespace(returncode=1 if len(calls)==1 else 0)
        install_property_tests(root,run=run,python='desktop-python')
        self.assertEqual(len(calls),3)
        self.assertEqual(calls[0],calls[2])
        self.assertTrue(all(c[0]=='desktop-python' for c in calls))
        self.assertFalse(Path(calls[1][-1]).exists())

    def test_independent_native_failure_does_not_skip_desktop_dependencies(self):
        commands=[('native','Native'),('desktop','Desktop')]
        visited=[];reports=[]
        def run(cmd,label):
            visited.append(cmd)
            if cmd=='native':raise RuntimeError('package failed')
        with self.assertRaisesRegex(RuntimeError,'Native'):
            run_dependency_groups(commands,run,cancelled=lambda:False,report=reports.append)
        self.assertEqual(visited,['native','desktop'])
        self.assertEqual(len(reports),1)

    def test_stop_does_not_start_another_group_even_on_failure(self):
        commands=[('native','Native'),('desktop','Desktop')]
        visited=[];stopped=[]
        def run(cmd,label):
            visited.append(cmd);stopped.append(True)
            raise RuntimeError('process terminated')
        with self.assertRaisesRegex(RuntimeError,'stopped by user'):
            run_dependency_groups(commands,run,cancelled=lambda:bool(stopped),report=lambda m:None)
        self.assertEqual(visited,['native'])
        with self.assertRaisesRegex(RuntimeError,'stopped by user'):
            run_dependency_groups(commands,run,cancelled=lambda:True,report=lambda m:None)
        self.assertEqual(visited,['native'])

    def test_desktop_wires_both_buttons_and_separate_completion(self):
        source=(Path(__file__).resolve().parents[1]/'desktop_app.py').read_text('utf-8')
        tree=ast.parse(source)
        cls=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='DeepThorTDesktop')
        methods={n.name:n for n in cls.body if isinstance(n,ast.FunctionDef)}
        buttons=[n for n in ast.walk(cls) if isinstance(n,ast.Tuple) and len(n.elts)==2
                 and isinstance(n.elts[0],ast.Constant) and n.elts[0].value=='Install Dependencies'
                 and isinstance(n.elts[1],ast.Attribute) and n.elts[1].attr=='_install_dependencies']
        self.assertEqual(len(buttons),2)
        # Invoke the actual adapter with a stubbed existing installer; no UI,
        # network, subprocess or model startup.
        method=methods['_install_dependencies']
        ns={};exec(compile(ast.Module(body=[method],type_ignores=[]),'dependency_adapter','exec'),ns)
        class Desktop:
            def _install_ai(self,**kwargs):self.kwargs=kwargs
        app=Desktop();ns['_install_dependencies'](app)
        self.assertEqual(app.kwargs,{'dependencies_only':True})
        self.assertIn("('install_done',dependencies_only)",source)
        self.assertIn("if len(event)>1 and event[1] is True:",source)
        self.assertIn("Dependencies: verified",source)
        self.assertIn("if self.installing:",ast.unparse(methods['_start_ai']))
        self.assertIn('dependency_cancel.set()',ast.unparse(methods['_cancel_tool']))
        self.assertIn('run_dependency_groups',ast.unparse(methods['_install_ai']))

if __name__=='__main__':unittest.main()
