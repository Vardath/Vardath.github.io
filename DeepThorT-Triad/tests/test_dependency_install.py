import ast
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from deepthort_local.dependency_install import dependency_install_plan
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

if __name__=='__main__':unittest.main()
