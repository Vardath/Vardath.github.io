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
    def test_actual_fixed_precheck_failure_reaches_coder_before_review(self):
        weak="def _cross_allowed(row):\n    if 'mode' not in row or 'project' not in row:\n        return False\n    return row['mode']=='draft_plan' and row['project']!='(general)'"
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();state=root/'state';(state/'logs').mkdir(parents=True)
            target=root/m.TARGET;target.parent.mkdir();target.write_text(BASE,encoding='utf8')
            row={'component':'desktop','event':'memory_conversation_failed','data':{'error_type':'KeyError'}}
            (state/'logs'/'desktop.jsonl').write_text((json.dumps(row)+'\n')*3,encoding='utf8')
            calls=[]
            class Client:
                def chat_as(self,role,session,prompt,max_tokens):
                    calls.append((role,prompt))
                    if role=='janus':return json.dumps({'action':'investigate','function':m.FUNCTION,'reason':'Missing-project key hypothesis','test':'Malformed row should fail closed'})
                    if role=='implementation':return json.dumps({'function_source':FIX if 'Actual independent fixed-fixture outcome' in prompt else weak})
                    import re
                    key=re.search(r'"candidate_sha": "([0-9a-f]{64})"',prompt).group(1)
                    return json.dumps({'accepted':True,'candidate_sha':key,'reason':'Review exact tested candidate'})
            client=Client();tick=lambda:investigation.run_once(root,state,client,lambda:False)
            self.assertEqual(tick()['state'],'investigation_planned')
            failure=tick();self.assertEqual(failure['state'],'investigation_planned')
            self.assertIn(m.REQUIRED_BEHAVIOR,calls[1][1])
            self.assertIn('Check matching quotes and parentheses',calls[1][1])
            self.assertIn('not HTML or Markdown',calls[1][1])
            self.assertEqual(failure['candidate_precheck']['status'],'failed')
            self.assertEqual(failure['fixed_repair_attempts'],1)
            self.assertEqual(len(failure['candidate_precheck']['failed_cases']),2)
            self.assertTrue(all(r['observed'] is True and r['observed_type']=='bool' for r in failure['candidate_precheck']['failed_cases']))
            self.assertFalse((state/'self-development').exists())
            fixed=tick();self.assertEqual(fixed['state'],'investigation_candidate')
            self.assertEqual(fixed['fixed_repair_attempts'],2);self.assertEqual(fixed['candidate_precheck']['status'],'passed')
            self.assertIn('Actual independent fixed-fixture outcome',calls[2][1])
            self.assertEqual(tick()['state'],'investigation_staged')
            self.assertEqual(tick()['regression']['status'],'passed')
            self.assertEqual([r for r,p in calls],['janus','implementation','implementation','sentinel'])
            self.assertEqual(target.read_text('utf8'),BASE)

    def test_generated_counterexample_returns_to_coder_before_review(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_counterexamples import witness
        weak="def _cross_allowed(row):\n    return row.get('mode')=='draft_plan' and row.get('project')=='example'"
        self.assertTrue(all(x['passed'] for x in m.outcomes(weak)))
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();state=root/'state';(state/'logs').mkdir(parents=True)
            target=root/m.TARGET;target.parent.mkdir();target.write_text(BASE,encoding='utf8')
            event={'component':'desktop','event':'memory_conversation_failed','data':{'error_type':'KeyError'}}
            (state/'logs'/'desktop.jsonl').write_text((json.dumps(event)+'\n')*3,encoding='utf8')
            calls=[]
            class Client:
                def chat_as(self,role,session,prompt,max_tokens):
                    calls.append((role,prompt))
                    if role=='janus':return json.dumps({'action':'investigate','function':m.FUNCTION,'reason':'missing project causes KeyError','test':'missing and arbitrary project values'})
                    if role=='implementation':
                        return json.dumps({'function_source':FIX if 'Actual independent fixed-fixture outcome' in prompt else weak})
                    import re
                    key=re.search(r'"candidate_sha": "([0-9a-f]{64})"',prompt).group(1)
                    return json.dumps({'accepted':True,'candidate_sha':key,'reason':'Restricted fixture evidence supports isolated testing'})
            def property_result(source):
                result=witness(source,{'mode':'draft_plan','project':'other'})
                return {'status':'counterexample_found' if not result['passed'] else 'no_counterexample_found',
                        'witness':result if not result['passed'] else None,'exhaustive':False}
            empty={'status':'no_counterexample_found','witness':None,'exhaustive':False}
            client=Client()
            with patch('deepthort_local.intelligence_counterexamples.search',side_effect=property_result),patch('deepthort_local.intelligence_symbolic_counterexamples.search',return_value=empty):
                tick=lambda:investigation.run_once(root,state,client,lambda:False)
                self.assertEqual(tick()['state'],'investigation_planned')
                rejected=tick()
                self.assertEqual(rejected['state'],'investigation_planned')
                self.assertEqual(rejected['candidate_precheck']['failed_cases'][0]['row']['project'],'other')
                self.assertFalse((state/'self-development').exists())
                self.assertEqual(tick()['state'],'investigation_candidate')
                self.assertIn('other',calls[2][1])
                self.assertEqual(tick()['state'],'investigation_staged')
                self.assertEqual(tick()['regression']['status'],'passed')
                self.assertEqual([r for r,p in calls],['janus','implementation','implementation','sentinel'])
                self.assertEqual(target.read_text('utf8'),BASE)

    def test_five_failed_fixed_candidates_stop_without_staging(self):
        weak="def _cross_allowed(row):\n    return row.get('mode')=='draft_plan' and row.get('project')!='(general)'"
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();state=root/'state';(state/'logs').mkdir(parents=True)
            target=root/m.TARGET;target.parent.mkdir();target.write_text(BASE,encoding='utf8')
            row={'component':'desktop','event':'memory_conversation_failed','data':{'error_type':'KeyError'}}
            (state/'logs'/'desktop.jsonl').write_text((json.dumps(row)+'\n')*3,encoding='utf8')
            roles=[]
            class Client:
                def chat_as(self,role,session,prompt,max_tokens):
                    roles.append(role)
                    if role=='janus' and 'Actual independent fixed-fixture outcome' not in prompt:return json.dumps({'action':'investigate','function':m.FUNCTION,'reason':'Missing key','test':'Malformed row fails closed'})
                    return json.dumps({'function_source':weak})
            client=Client();tick=lambda:investigation.run_once(root,state,client,lambda:False)
            self.assertEqual(tick()['state'],'investigation_planned')
            for _ in range(5):body=tick()
            self.assertEqual(body['state'],'investigation_rejected');self.assertEqual(body['fixed_repair_attempts'],5)
            self.assertIsNone(tick());self.assertEqual(roles,['janus','implementation','implementation','janus','implementation','janus'])
            self.assertEqual(len(body['fixed_repair_history']),5)
            self.assertTrue(investigation.same_failed_logic([{'sha':'raw1','logic_sha':'same'},{'sha':'raw2','logic_sha':'same'}]))
            self.assertFalse((state/'self-development').exists());self.assertEqual(target.read_text('utf8'),BASE)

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

    def test_literal_membership_is_safely_interpreted_and_weak_candidate_fails(self):
        weak="def _cross_allowed(row):\n    if 'mode' not in row or 'project' not in row:\n        return False\n    return row['mode']=='draft_plan' and row['project']!='(general)'"
        outcomes=m.outcomes(weak)
        self.assertEqual([r['case'] for r in outcomes if not r['passed']],[3,4])
        strong=weak.replace("return row['mode']", "return bool(row['project']) and row['mode']")
        self.assertTrue(all(r['passed'] for r in m.outcomes(strong)))
        for bad in ("def _cross_allowed(row):\n    return 'elsewhere' in row", "def _cross_allowed(row):\n    return row['mode'] in row", "def _cross_allowed(row):\n    return False and 'mode' in row.get('project')"):
            with self.assertRaises(ValueError):m.expression(bad)

    def test_never_claim_python_runtime(self):
        self.assertFalse(all(x['passed'] for x in m.outcomes("def _cross_allowed(row):\n    return True")))
if __name__=='__main__':unittest.main()
