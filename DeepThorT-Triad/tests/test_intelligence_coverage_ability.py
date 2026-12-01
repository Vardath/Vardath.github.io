import json
from pathlib import Path
import tempfile
import unittest
from deepthort_local.intelligence_coverage import baseline,read_result,MARKER

class CoverageReceiptTests(unittest.TestCase):
    def test_exact_baseline_and_missing_lines(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);scope=root/'deepthort_local';scope.mkdir()
            path=scope/'fixture.py';path.write_bytes(b'def choose(flag):\n    if flag:\n        return 1\n    return 0\n')
            before=baseline(root)
            row={'path':'deepthort_local/fixture.py','sha256':before['deepthort_local/fixture.py'],
                 'statements':4,'missing_lines':[4],'branches':2,'branches_taken':1}
            report={'status':'observed','files':[row]}
            line=MARKER+json.dumps(report)
            self.assertEqual(read_result(line,root,before),report)
            self.assertEqual(read_result(line,root,before,timed_out=True)['status'],'incomplete')
            self.assertEqual(read_result(line+'\n'+line,root,before)['status'],'incomplete')
            for bad in (dict(row,path='../outside.py'),dict(row,branches_taken=3),dict(row,missing_lines=[5]),
                        dict(row,sha256='wrong')):
                self.assertEqual(read_result(MARKER+json.dumps(dict(report,files=[bad])),root,before)['status'],'incomplete')
            path.write_bytes(b'# changed\n')
            self.assertIn(read_result(line,root,before)['status'],('stale_source','incomplete'))

    def test_optional_coverage_does_not_create_success_evidence(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/'deepthort_local').mkdir()
            before=baseline(root)
            self.assertEqual(read_result(MARKER+'{"status":"unavailable","files":[]}',root,before)['status'],'unavailable')
            self.assertEqual(read_result('Ran 10 tests\nOK',root,before)['status'],'incomplete')
