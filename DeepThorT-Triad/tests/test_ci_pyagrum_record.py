import hashlib
import tempfile
import unittest
import zipfile
from pathlib import Path
from ci_pyagrum_record import compare,pin,summarize

class PyAgrumRecordTests(unittest.TestCase):
    def test_pin_is_exact_and_not_ambiguous(self):
        text='pyagrum==3.3.2 --hash=sha256:'+'a'*64
        self.assertEqual(pin(text),('3.3.2','a'*64))
        for bad in ('pyagrum>=3.3.2',text+'\n'+text,text+' --hash=sha256:'+'b'*64):
            with self.assertRaises(ValueError):pin(bad)

    def test_wheel_comparison_does_not_extract_or_follow_paths(self):
        with tempfile.TemporaryDirectory() as tmp:
            wheel=Path(tmp)/'fixture.whl'
            with zipfile.ZipFile(wheel,'w') as z:
                z.writestr('pyagrum.dist-info/RECORD','pyagrum/core.py,sha256=fixture,4\npyagrum.dist-info/RECORD,,\n')
            digest=hashlib.sha256(wheel.read_bytes()).hexdigest()
            installed='pyagrum\\core.py,,\nC:/private/secret.py,,\n../../../outside.py,,\npyagrum.dist-info/RECORD,,\n'
            report=compare(wheel,digest,installed)
            self.assertEqual(report['wheel_hashed_installed_unhashed'],1)
            self.assertEqual(report['common_relative_paths'],2)
            self.assertEqual(report['installed']['path_kinds']['absolute_or_drive'],1)
            self.assertEqual(report['installed']['path_kinds']['parent_relative'],1)
            self.assertNotIn('secret.py',str(report))
            self.assertNotIn('outside.py',str(report))
            self.assertFalse(report['integrity_override'])
            self.assertEqual(list(Path(tmp).iterdir()),[wheel])
            with self.assertRaisesRegex(ValueError,'hash mismatch'):compare(wheel,'0'*64,installed)

    def test_generated_bytecode_is_counted_but_not_unexpected(self):
        report=summarize('pkg/__pycache__/a.pyc,,\npkg/a.py,,\npkg.dist-info/RECORD,,\n')
        self.assertEqual(report['unhashed_rows'],3)
        self.assertEqual([r['row'] for r in report['anomalies']],[2])
