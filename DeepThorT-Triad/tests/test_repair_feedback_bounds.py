import json, unittest
from deepthort_local import book_translation as bt, self_investigation as si
from tests.test_book_translation_postedit import Client,answer,SOURCE,RAW,FIXED
class FeedbackBounds(unittest.TestCase):
    def test_translation_schema_matches_parse_bounds(self):
        properties=json.loads(bt.translation_schema())['properties']
        self.assertEqual(properties['note']['maxLength'],640)
        self.assertEqual(properties['draft']['maxLength'],2600)
        with self.assertRaises(ValueError):bt._parse(answer(FIXED,note='x'*641))
        self.assertEqual(bt._parse(answer(FIXED,note='x'*640))[1],FIXED)
    def test_reviewer_retry_rejects_unclosed_json_and_keeps_source(self):
        client=Client(['{"names":["Nora"]}',answer(FIXED),'{"status":"draft","draft":'+json.dumps(FIXED)+',"note":"'+'repeat '*900, answer(FIXED)])
        r=bt._review_specialist_draft(client,'test','French',SOURCE,RAW,lambda:False)
        self.assertEqual(r[:2],('draft',FIXED))
        self.assertIn('Do not list differences',client.calls[-1][1])
        self.assertIn('Prior review was invalid',client.calls[-1][1])
        self.assertIn(RAW['draft'],client.calls[-1][1])
    def test_nonconsecutive_failed_repairs_detected(self):
        a={'logic_sha':'a','status':'failed','author':'implementation'}
        b={'logic_sha':'b','status':'failed','author':'implementation'}
        self.assertFalse(si.same_failed_logic([a,b]))
        self.assertTrue(si.same_failed_logic([a,b,a]))
        self.assertFalse(si.same_failed_logic([{**a,'status':'passed'},b,a]))
    def test_failed_witnesses_keep_both_previous_counterexamples(self):
        empty={'row':{'mode':'draft_plan','project':''},'expected':False,'observed':True}
        missing={'row':{'mode':'draft_plan'},'expected':False,'observed':True}
        first=si.failed_witnesses({}, {'failed_cases':[empty]})
        both=si.failed_witnesses({'fixed_repair_failed_cases':first},{'failed_cases':[missing,empty]})
        self.assertEqual(both,[empty,missing])
