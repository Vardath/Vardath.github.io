import json,re,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import ci_native_self_regression as ci
from deepthort_local import self_regression as regression
from deepthort_local.triad_profiles import ALL_PROFILES
from tests.test_self_regression_ability import FIX

EMPTY={'status':'no_counterexample_found','witness':None,'exhaustive':False}
class SelfEvidenceTests(unittest.TestCase):
    def test_replay_complete_scoped_fixture_and_negative_controls(self):
        calls=[]
        def transport(role,session,prompt,max_tokens):
            calls.append(role)
            if role=='janus':
                answer=dict(action='investigate',function=regression.FUNCTION,reason='Missing key faults',test='Missing key should produce false')
            elif role=='implementation':
                answer=dict(function_source=FIX)
            else:
                key=re.search(r'"candidate_sha": "([0-9a-f]{64})"',prompt).group(1)
                answer=dict(accepted=True,candidate_sha=key,reason='Independent restricted fixture supports review')
            return dict(role=role,revision=ALL_PROFILES[role][2],pid=100+len(calls),
                        answer=json.dumps(answer),generation={'budget_observed':True})
        with tempfile.TemporaryDirectory() as td,patch('deepthort_local.intelligence_counterexamples.search',return_value=EMPTY),patch('deepthort_local.intelligence_symbolic_counterexamples.search',return_value=EMPTY):
            result=ci.run_fixture(Path(td),transport)
            self.assertEqual(calls,['janus','implementation','sentinel'])
            self.assertEqual(result['verified']['fixed_cases'],8)
            self.assertFalse(result['verified']['installation_authorized'])
            final=result['final']
            mutated={**final,'regression':{**final['regression'],'symbolic_search':{'status':'unavailable','witness':None,'exhaustive':False}}}
            with self.assertRaises(ValueError):ci.verify_trace(result['calls'],result['steps'],mutated,ci.BASE,result['manifest'])
            altered=[*result['calls']];altered[-2]={**altered[-2],'answer':json.dumps({'function_source':"def _cross_allowed(row):\n    return False"})}
            with self.assertRaises(ValueError):ci.verify_trace(altered,result['steps'],final,ci.BASE,result['manifest'])
            with self.assertRaises(ValueError):ci.verify_trace(result['calls'],result['steps'],final,'changed',result['manifest'])
if __name__=='__main__':unittest.main()
