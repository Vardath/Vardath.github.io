"""Independent app-generation capability contracts, not Windows app proof."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from deepthort_local.chat_action_router import typed_generation_schema
from deepthort_local.production_intent import is_complete_project_request
from ci_native_media_application import CASES,validate_plan,validate_html,independent_app_review,planning_prompt,source_operation_review,SOURCE_CONCERNS

class NativeMediaApplicationTests(unittest.TestCase):
    def test_general_project_intent_and_plan_schema(self):
        for kind,case in CASES.items():
            self.assertTrue(is_complete_project_request(case['brief']))
            plan={'engine':'WebView2','controls':case['ids'],'behavior':'Actual controls communicate with the real engine.'}
            self.assertEqual(validate_plan(kind,plan),plan)
            invalid=dict(plan,controls=case['ids'][:-1])
            with self.assertRaises(ValueError):validate_plan(kind,invalid)
            prompt=planning_prompt(kind)
            self.assertIn('at most 160 characters',prompt)
            self.assertIn(case['contract'],prompt)
            if kind=='browser':self.assertIn('150 pixels tall',prompt)
            schema=json.loads(typed_generation_schema([{'role':'user','content':prompt}]))
            self.assertEqual(schema['properties']['controls']['minItems'],len(case['ids']))

    def test_plan_review_has_real_host_interface_and_requires_independent_runtime(self):
        for kind,case in CASES.items():
            with patch('deepthort_local.specification_guard.inspect_proposal',return_value={'accepted':True,'verified':False}) as review:
                self.assertFalse(independent_app_review(None,None,kind,'.','actual proposed plan','plan')['verified'])
                kw=review.call_args.kwargs
                self.assertEqual(kw['original'],case['brief'])
                self.assertFalse(kw['whole_small_source'])
                self.assertIn(case['contract'],kw['plan_context'])
                self.assertIn('Reject missing required controls',kw['plan_context'])
                self.assertIn('independent runtime test remains mandatory',kw['plan_context'])

    def test_contradictory_plan_reviewer_acceptance_does_not_approve(self):
        with patch('deepthort_local.specification_guard.inspect_proposal',
                   return_value={'accepted':True,'verdict_reason':'Controls exist; missing required playback behavior.'}):
            result=independent_app_review(None,None,'player','.','actual plan','plan')
            self.assertFalse(result['accepted'])
        with patch('deepthort_local.specification_guard.inspect_proposal',
                   return_value={'accepted':True,'verdict_reason':'Shared HTML5 media engine and error label are implemented.'}) as r:
            self.assertTrue(independent_app_review(None,None,'player','.','actual plan','plan')['accepted'])
            self.assertIn('one common media element',r.call_args.kwargs['plan_context'])

    def test_actual_source_trace_review_requires_all_observed_operations(self):
        # Model replies are simulated only in this unit test; native fixture
        # independently observes every real call and exercises the real app.
        source='<html><script>realCode.addEventListener("click", handle);</script></html>'
        concerns=SOURCE_CONCERNS['browser']
        answers=[row[2] for row in concerns];calls=[]
        def fake(client,**kwargs):
            calls.append(kwargs)
            return answers[len(calls)-1]
        model=SimpleNamespace(_run=fake)
        result=source_operation_review(model,None,'browser',source)
        self.assertTrue(result['accepted'])
        self.assertFalse(result['verified'])
        self.assertEqual(len(result['source_traces']),len(concerns))
        for call in calls:
            self.assertEqual(call['role'],'SENTINEL_APP_SOURCE_TRACE')
            self.assertIn('realCode.addEventListener',call['prompt'])
        answers[-1]='NONE';calls.clear()
        result=source_operation_review(model,None,'browser',source)
        self.assertFalse(result['accepted'])
        self.assertIn(concerns[-1][0],result['verdict_reason'])
        answers[-1]=concerns[-1][2]+' but missing behavior';calls.clear()
        self.assertFalse(source_operation_review(model,None,'browser',source)['accepted'])
        with self.assertRaises(ValueError):
            source_operation_review(None,None,'browser','<html></html>')

    def test_line_citations_must_point_to_real_required_operation(self):
        source="""<html><script>
media.addEventListener('loadedmetadata', () => {
    seek.max = media.duration;
});
media.addEventListener('error', () => {
    status.textContent = 'Error: ' + media.error.message;
});
file.addEventListener('change', () => {
    const url = URL.createObjectURL(file.files[0]);
});
</script></html>"""
        answers=['currentTime','volume','{"line":2}','{"line":2}','play','pause','{"line":2}']
        calls=[]
        def fake(client,**kwargs):
            calls.append(kwargs)
            return answers[len(calls)-1]
        model=SimpleNamespace(_run=fake)
        r=source_operation_review(model,None,'player',source)
        self.assertTrue(r['accepted'])
        self.assertFalse(r['verified'])
        self.assertEqual(r['source_traces'][2]['cited_source_line'],'seek.max = media.duration;')
        for i,wrong in ((2,'seek.max = 0;'),(3,"status.textContent = 'Ready';"),(6,"const url = 'nothing';")):
            calls.clear();changed=source.replace(r['source_traces'][i]['cited_source_line'],wrong)
            self.assertNotEqual(changed,source)
            invalid=source_operation_review(model,None,'player',changed)
            self.assertFalse(invalid['accepted'])
            self.assertFalse(invalid['source_traces'][i]['matched'])
        calls.clear();answers[2]='{"line":999}'
        self.assertFalse(source_operation_review(model,None,'player',source)['accepted'])
        for call in calls:
            if call['prompt'].startswith('COBBLE_APP_SOURCE_LINE'):
                schema=json.loads(typed_generation_schema([{'role':'user','content':call['prompt']}]))
                self.assertEqual(schema['properties']['line']['enum'],[0,1,2,3])

    def test_html_model_fixture_checks_and_rejects_external_resources(self):
        browser='<html><input id="address"><button id="go">Go</button><button id="back">Back</button><button id="forward">Forward</button><span id="status"></span><script>go.onclick=()=>window.chrome.webview.postMessage({action:"navigate",url:address.value})</script></html>'
        self.assertEqual(validate_html('browser',browser),browser)
        for bad in (browser.replace('id="go"','id="address"'),
                    browser.replace('<script>','<script src="https://example.invalid/x.js">'),
                    browser.replace('<script>','<script>fetch("https://example.invalid")'),
                    browser.replace('chrome.webview','fake.webview'),
                    browser.replace('<html>','<html><style>#browser {height:600px}</style>')):
            with self.assertRaises(ValueError):validate_html('browser',bad)
        # A fixture source can pass shape but that isn't proof of playback:
        # only the independent native host can grant actual behavior receipt.
        player='<html><input id="file" type="file"><video id="media"></video><button id="play">Play</button><button id="pause">Pause</button><input id="seek"><input id="volume"><span id="status"></span><script>function loadMedia(url){media.src=url;}</script></html>'
        self.assertEqual(validate_html('player',player),player)
        longer=player.replace('<html>','<html><!--'+('x'*2400)+'-->')
        self.assertGreater(len(longer),2200)
        self.assertEqual(validate_html('player',longer),longer)
        with self.assertRaises(ValueError):validate_html('player',longer+('x'*4001))

if __name__=='__main__':unittest.main()
