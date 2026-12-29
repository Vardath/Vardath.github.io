from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from zipfile import ZipFile
from cobble.python_package import make_python_app

class PythonPackage(TestCase):
    def test_packages_scope_and_compiles_without_executing_project_code(self):
        with TemporaryDirectory() as directory:
            root=Path(directory)
            source=root/'sources'
            source.mkdir()
            (source/'main.py').write_text('raise RuntimeError("must not execute during packaging")\n')
            (source/'helper.py').write_text('value = 1\n')
            (source/'unrelated.txt').write_text('private fixture')
            output=root/'application.pyz'
            self.assertEqual(make_python_app(source,output),3)
            with ZipFile(output) as zipped:
                self.assertEqual(sorted(zipped.namelist()),['__main__.py','helper.py','main.py'])
            (source/'helper.py').write_text('this is bad ???')
            with self.assertRaises(SyntaxError):
                make_python_app(source,root/'rejected.pyz')
            self.assertFalse((root/'rejected.pyz').exists())

    def test_normal_python_packaging_request_matches(self):
        from cobble.python_package import REQUEST
        self.assertIsNotNone(REQUEST.fullmatch('Package this Python application as example.exe.'))
        self.assertIsNone(REQUEST.fullmatch('Let’s plan a Python application.'))

    def test_authored_app_installer_requires_explicit_request_and_native_tooling(self):
        from unittest.mock import patch
        from cobble.python_package import PythonPackager
        from cobble.state import State
        with TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            compiler=root/'compiler.exe'
            compiler.touch()
            store=State(root/'state.sqlite')
            worker=PythonPackager(store,'project','chat',root,compiler,root/'makensis.exe')
            body='Build a Windows records app called "Parts" with text Part, integer Count (0 to 50).'
            original=body+' And make an installer'
            try:
                with patch('cobble.python_package.suitable_runtime',return_value=root), \
                     patch('cobble.tool_installer.configured_nsis',return_value=None):
                    self.assertIn('Select a trusted local Windows installer compiler',worker.enqueue(original))
                    self.assertEqual(store.list_work('project','chat'),())
                with patch('cobble.python_package.suitable_runtime',return_value=root), \
                     patch('cobble.tool_installer.configured_nsis',return_value=root/'makensis.exe'), \
                     patch.object(worker.pool,'submit') as launch:
                    queued=worker.enqueue(original)
                    self.assertEqual(queued.work_id,1)
                    self.assertTrue(launch.call_args.args[-1])
                    with store.db() as db:
                        row=db.execute('SELECT w.original,i.relative_path FROM work w '
                                       'JOIN work_installers i ON i.work_id=w.id').fetchone()
                    self.assertEqual(tuple(row),(original,'parts/parts-Setup.exe'))
                    denied=worker.enqueue('Package this Python application as sample.exe and make an installer.')
                    self.assertIn('Cobble-authored',denied)
                    self.assertEqual(launch.call_count,1)
            finally:
                worker.close()
