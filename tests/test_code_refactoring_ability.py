import json
import tempfile
import unittest
from pathlib import Path
from deepthort_local.code_refactoring import refactor,review,execute
S={'document':'source.py','function':'compute','old_name':'total','new_name':'result'}
RAW='total = 100\n# total comment\ndef compute(x):\n    total = x + 1\n    text = "total"\n    return total + len("é")\ndef other():\n    return total\n'.encode()
class RefactorTests(unittest.TestCase):
    def test_scoped_exact_edits(self):
        output,r=refactor(RAW,S)
        self.assertEqual(output,RAW.replace(b'    total = x',b'    result = x').replace(b'    return total +',b'    return result +'))
        self.assertEqual(r['changed_occurrences'],2)
        self.assertTrue(r['ast_comparison_verified']);self.assertFalse(r['runtime_equivalence_verified'])
    def test_concrete_syntax_receipt_and_legacy_fallback(self):
        from unittest.mock import patch
        with patch('deepthort_local.intelligence_runtime.invoke',side_effect=ValueError('missing')):
            expected,receipt=refactor(RAW,S)
            self.assertEqual(receipt['concrete_syntax_status'],'unavailable')
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'source':expected.decode('utf-8'),'matched':2}) as run:
            output,receipt=refactor(RAW,S)
            self.assertEqual(output,expected)
            self.assertEqual(receipt['concrete_syntax_status'],'verified')
            run.assert_called_once_with('--verify-refactoring',{'source':RAW.decode('utf-8'),
                'old':'total','new':'result','locations':receipt['source_locations']})
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'source':'changed','matched':2}):
            with self.assertRaisesRegex(ValueError,'Concrete syntax result'):refactor(RAW,S)

    def test_windows_crlf_preserves_exact_source_and_native_locations(self):
        from unittest.mock import patch
        raw='total = 100\r\n# total comment\r\ndef compute(x):\r\n    total = x + 1\r\n    return len("é") + total  # total\r\ndef other():\r\n    return total\r\n'.encode('utf-8')
        wanted=raw.replace(b'    total = x',b'    result = x').replace(b'+ total  # total',b'+ result  # total')
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={
                'source':wanted.decode('utf-8'),'matched':2}) as run:
            output,receipt=refactor(raw,S)
            self.assertEqual(output,wanted)
            self.assertEqual(receipt['concrete_syntax_status'],'verified')
            self.assertEqual(receipt['source_locations'],[
                {'line':4,'utf8_column':4},
                {'line':5,'utf8_column':len('    return len("é") + '.encode('utf-8'))}])
            run.assert_called_once_with('--verify-refactoring',{'source':raw.decode('utf-8'),
                'old':'total','new':'result','locations':receipt['source_locations']})
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={
                'source':wanted.decode('utf-8').replace('\r\n','\n'),'matched':2}):
            with self.assertRaisesRegex(ValueError,'Concrete syntax result'):
                refactor(raw,S)
        with patch('deepthort_local.intelligence_runtime.invoke',side_effect=ValueError('missing')):
            self.assertEqual(refactor(raw,S)[0],wanted)
            with tempfile.TemporaryDirectory() as td:
                root=Path(td).resolve();doc=root/'source.py';doc.write_bytes(raw)
                (root/'spec.json').write_text(json.dumps(S),encoding='utf-8')
                plan,_=review(root,'spec.json','new.py')
                execute(root,plan)
                self.assertEqual((root/'new.py').read_bytes(),wanted)
                self.assertEqual(doc.read_bytes(),raw)
            with self.assertRaises(ValueError):refactor(raw.replace(b'\r\n',b'\r'),S)

    def test_unsafe_bindings_and_collision(self):
        for body in ('    global total\n    total = x\n','    total = x\n    return locals()\n',
                     '    total = x\n    result = 1\n','    total = x\n    return [total for x in range(2)]\n',
                     '    total = x\n    def nested(): return total\n'):
            with self.subTest(body=body),self.assertRaises(ValueError):
                refactor(('def compute(x):\n'+body).encode(),S)
    def test_review_copy_and_stale_source(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);doc=root/'source.py';doc.write_bytes(RAW)
            (root/'spec.json').write_text(json.dumps(S),encoding='utf-8')
            plan,preview=review(root,'spec.json','new.py')
            self.assertEqual(preview['reviewed_rename']['changed_occurrences'],2)
            self.assertTrue(execute(root,plan)['source_unchanged'])
            self.assertEqual((root/'new.py').read_bytes(),refactor(RAW,S)[0]);self.assertEqual(doc.read_bytes(),RAW)
            plan,_=review(root,'spec.json','later.py');doc.write_bytes(RAW+b'\n')
            with self.assertRaises(ValueError):execute(root,plan)
