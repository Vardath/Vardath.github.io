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
