"""Independent app-generation capability contracts, not Windows app proof."""
import json
import unittest
from unittest.mock import patch
from deepthort_local.chat_action_router import typed_generation_schema
from deepthort_local.production_intent import is_complete_project_request
from ci_native_media_application import CASES,validate_plan,validate_html,independent_app_review

class NativeMediaApplicationTests(unittest.TestCase):
    def test_general_project_intent_and_plan_schema(self):
        for kind,case in CASES.items():
            self.assertTrue(is_complete_project_request(case['brief']))
            plan={'engine':'WebView2','controls':case['ids'],'behavior':'Actual controls communicate with the real engine.'}
            self.assertEqual(validate_plan(kind,plan),plan)
            invalid=dict(plan,controls=case['ids'][:-1])
            with self.assertRaises(ValueError):validate_plan(kind,invalid)
            prompt='COBBLE_APP_TEST_PLAN\nCONTROL IDS: '+json.dumps(case['ids'])+'\nBRIEF: '+case['brief']
            schema=json.loads(typed_generation_schema([{'role':'user','content':prompt}]))
            self.assertEqual(schema['properties']['controls']['minItems'],len(case['ids']))

    def test_review_has_real_host_interface_and_requires_independent_runtime(self):
        for kind,case in CASES.items():
            for category in ('plan','code'):
                with patch('deepthort_local.specification_guard.inspect_proposal',return_value={'accepted':True,'verified':False}) as review:
                    self.assertFalse(independent_app_review(None,None,kind,'.','actual proposed source',category)['verified'])
                    kw=review.call_args.kwargs
                    self.assertEqual(kw['original'],case['brief'])
                    self.assertIn(case['contract'],kw['plan_context'])
                    self.assertIn('Reject missing required controls',kw['plan_context'])
                    self.assertIn('independent runtime test remains mandatory',kw['plan_context'])

    def test_html_model_fixture_checks_and_rejects_external_resources(self):
        browser='<html><input id="address"><button id="go">Go</button><button id="back">Back</button><button id="forward">Forward</button><span id="status"></span><script>go.onclick=()=>window.chrome.webview.postMessage({action:"navigate",url:address.value})</script></html>'
        self.assertEqual(validate_html('browser',browser),browser)
        for bad in (browser.replace('id="go"','id="address"'),
                    browser.replace('<script>','<script src="https://example.invalid/x.js">'),
                    browser.replace('<script>','<script>fetch("https://example.invalid")'),
                    browser.replace('chrome.webview','fake.webview')):
            with self.assertRaises(ValueError):validate_html('browser',bad)
        # A fixture source can pass shape but that isn't proof of playback:
        # only the independent native host can grant actual behavior receipt.
        player='<html><input id="file" type="file"><video id="media"></video><button id="play">Play</button><button id="pause">Pause</button><input id="seek"><input id="volume"><span id="status"></span><script>function loadMedia(url){media.src=url;}</script></html>'
        self.assertEqual(validate_html('player',player),player)

if __name__=='__main__':unittest.main()
