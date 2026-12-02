import json,tempfile,unittest
from pathlib import Path
from deepthort_local import self_investigation as investigation
from deepthort_local import self_regression as m

BASE="def _cross_allowed(row):\n    return row['mode']=='draft_plan' and row['project']!='(general)'\n"
FIX="def _cross_allowed(row):\n    return bool(row.get('project')) and row.get('mode')=='draft_plan' and row.get('project')!='(general)'"

class RegressionTests(unittest.TestCase):
    def test_fixed_oracle_and_unsupported(self):
        self.assertFalse(all(x['passed'] for x in m.outcomes(BASE)))
        self.assertTrue(all(x['passed'] for x in m.outcomes(FIX)))
        for bad in ("def _cross_allowed(row):\n    return __import__('os')","def _cross_allowed(row):\n    return False and row.clear()"):
            with self.assertRaises(ValueError):m.outcomes(bad)
    def test_actual_investigation_advances_without_execution(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();state=root/'state';(state/'logs').mkdir(parents=True)
            target=root/m.TARGET;target.parent.mkdir();target.write_text(BASE,encoding='utf8')
            row={'component':'desktop','event':'memory_conversation_failed','data':{'error_type':'KeyError'}}
            (state/'logs'/'desktop.jsonl').write_text((json.dumps(row)+'\n')*3,encoding='utf8')
            class Client:
                def chat_as(self,role,session,prompt,max_tokens):
                    if role=='janus':return json.dumps({'action':'investigate','function':m.FUNCTION,'reason':'Missing project key','test':'Malformed rows fail closed'})
                    if role=='implementation':return json.dumps({'function_source':FIX})
                    import re
                    key=re.search(r'"candidate_sha": "([0-9a-f]{64})"',prompt).group(1)
                    return json.dumps({'accepted':True,'candidate_sha':key,'reason':'Review exact candidate'})
            client=Client()
            for _ in range(3):body=investigation.run_once(root,state,client,lambda:False)
            self.assertEqual(body['state'],'investigation_staged')
            result=investigation.run_once(root,state,client,lambda:False)
            self.assertEqual(result['state'],'investigation_regression_checked')
            self.assertEqual(result['regression']['status'],'passed')
            self.assertFalse(result['regression']['installation_authorized'])
            self.assertEqual(target.read_text('utf8'),BASE)
            self.assertIsNone(investigation.run_once(root,state,client,lambda:False))
    def test_independent_property_counterexample_replay(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_counterexamples import witness,search
        weak="def _cross_allowed(row):\n    return row.get('mode')=='draft_plan' and row.get('project')=='example'"
        self.assertTrue(all(x['passed'] for x in m.outcomes(weak)))
        row={'mode':'draft_plan','project':'other'}
        observed=witness(weak,row)
        self.assertFalse(observed['passed'])
        result={'status':'counterexample_found','witness':observed}
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=result):
            self.assertEqual(search(weak),dict(result,exhaustive=False))
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=result):
            self.assertEqual(search(FIX)['status'],'unavailable')
        with patch('deepthort_local.intelligence_runtime.invoke',side_effect=ValueError('missing')):
            self.assertEqual(search(FIX)['status'],'unavailable')

    def test_symbolic_counterexample_receipt_requires_replay(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_counterexamples import witness
        from deepthort_local.intelligence_symbolic_counterexamples import search,fixture
        weak="def _cross_allowed(row):\n    return row.get('mode')=='draft_plan' and row.get('project')=='example'"
        observed=witness(weak,fixture('draft_plan','other',True,True))
        receipt={'status':'counterexample_found','witness':observed}
        with patch('deepthort_local.intelligence_runtime.invoke',return_value=receipt) as call:
            self.assertEqual(search(weak),dict(receipt,exhaustive=False))
            call.assert_called_once_with('--symbolic-counterexample',{'source':weak},timeout=30)
            self.assertEqual(search(FIX)['status'],'unavailable')
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'status':'no_counterexample_found','witness':None}):
            self.assertFalse(search(FIX)['exhaustive'])
        with patch('deepthort_local.intelligence_runtime.invoke',side_effect=ValueError('missing')):
            self.assertEqual(search(FIX)['status'],'unavailable')
        self.assertEqual(fixture(None,'other',False,True),{'project':'other'})

    def test_branching_source_supported_without_execution(self):
        from deepthort_local.intelligence_counterexamples import witness
        correct="def _cross_allowed(row):\n    if row.get('mode')!='draft_plan':\n        return False\n    if not row.get('project'):\n        return False\n    return row.get('project')!='(general)'"
        weak="def _cross_allowed(row):\n    if row.get('mode')=='draft_plan':\n        return row.get('project')=='example'\n    else:\n        return False"
        self.assertTrue(all(x['passed'] for x in m.outcomes(correct)))
        self.assertTrue(all(x['passed'] for x in m.outcomes(weak)))
        self.assertFalse(witness(weak,{'mode':'draft_plan','project':'other'})['passed'])
        self.assertTrue(witness(correct,{'mode':'draft_plan','project':'other'})['passed'])
        conditional="def _cross_allowed(row):\n    return True if row.get('project')=='example' else False"
        self.assertFalse(witness(conditional,{'mode':'chat','project':'example'})['passed'])
        for bad in (
            "def _cross_allowed(row):\n    if False:\n        return row.clear()\n    return False",
            "def _cross_allowed(row):\n    if row.get('project'):\n        return True",
            "def _cross_allowed(row):\n    if True:\n        row.clear()\n        return True\n    return False",
            "def _cross_allowed(row):\n    if True:\n        return True\n    else:\n        return False\n    return row.clear()",
        ):
            with self.assertRaises(ValueError):m.expression(bad)

    def test_never_claim_python_runtime(self):
        self.assertFalse(all(x['passed'] for x in m.outcomes("def _cross_allowed(row):\n    return True")))
if __name__=='__main__':unittest.main()
