"""Scoped literal binding regression, no generated Python execution."""
import ast,json,unittest
from deepthort_local import self_investigation as si,self_regression as sr
BASE="def _cross_allowed(row):\n    return row['mode']=='draft_plan' or row['project']!='(general)'\n"
PLAN={'function':'_cross_allowed'}
CASE={'source':BASE,'evidence':{'target':sr.TARGET},'key':'fixture'}
GOOD="def _cross_allowed(row): return row.get('mode') == DRAFT_MODE and bool(row.get('project')) and row.get('project') != GENERAL_PROJECT"
class Tests(unittest.TestCase):
    def candidate(self,source,case=CASE):
        return si._candidate(case,PLAN,json.dumps({'function_source':source}))
    def test_alias_binding_preserves_actual_logic(self):
        c=self.candidate(GOOD)
        self.assertNotIn('GENERAL_PROJECT',c['source'])
        self.assertNotIn('DRAFT_MODE',c['source'])
        self.assertTrue(all(x['passed'] for x in sr.outcomes(c['source'])))
        self.assertFalse(all(x['passed'] for x in sr.outcomes(BASE)))
        self.assertEqual(c['candidate_sha'],si.sha(c['source']))
        self.assertEqual(self.candidate(c['function_source']),c)
    def test_incorrect_logic_not_laundered(self):
        wrong=GOOD.replace(' and bool(row.get(\'project\'))','')
        self.assertFalse(all(x['passed'] for x in sr.outcomes(self.candidate(wrong)['source'])))
    def test_invalid_observed_alias(self):
        with self.assertRaises(ValueError):
            self.candidate(GOOD,dict(CASE,source=BASE.replace('(general)','other')))
    def test_invalid_syntax_still_rejected(self):
        with self.assertRaises(SyntaxError):
            self.candidate("def _cross_allowed(row): return row.get('project') != '(general')")
    def test_non_scope_is_not_rewritten(self):
        c=self.candidate(GOOD,dict(CASE,evidence={'target':'deepthort_local/other.py'}))
        self.assertIn('GENERAL_PROJECT',c['source'])
    def test_assign_alias_rejected(self):
        with self.assertRaises(ValueError):
            self.candidate("def _cross_allowed(row):\n    GENERAL_PROJECT = ''\n    return row.get('project') != GENERAL_PROJECT")
if __name__=='__main__':unittest.main(verbosity=2)
