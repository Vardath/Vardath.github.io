"""Independent app-generation capability contracts, not Windows app proof."""
import json
import unittest
from types import SimpleNamespace
from unittest.mock import patch
from deepthort_local.chat_action_router import typed_generation_schema
from deepthort_local.production_intent import is_complete_project_request
from ci_native_media_application import CASES,validate_plan,validate_html,independent_app_review,planning_prompt,source_operation_review,SOURCE_CONCERNS,PLAN_FLOWS,PLAN_OPERATIONS,PLAN_EXPECTED,validate_plan_contract,repair_plan_flows

class NativeMediaApplicationTests(unittest.TestCase):
    def test_progress_streams_only_complete_fixed_markers_once(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from ci_native_media_application import app_progress_observer
        with TemporaryDirectory() as tmp:
            path=Path(tmp)/'progress.txt';seen=[]
            obs=app_progress_observer(path,seen.append)
            obs(0,0,False);self.assertEqual(seen,[])
            path.write_bytes(b'broker-ready\r\nprivate model output\n browser starting\nbrowser starting\nbrowser plan 1')
            obs(0,0,False)
            self.assertEqual(seen,['Native app authoring: broker-ready','Native app authoring: browser starting'])
            with path.open('ab') as f:f.write(b'\nbrowser plan 1\nbrowser plan 9\nbrowser runtime-passed\n')
            obs(0,0,True);obs(0,0,True)
            self.assertEqual(seen[-2:],['Native app authoring: browser plan 1','Native app authoring: browser runtime-passed'])
            self.assertEqual(len(seen),4)
            path.write_bytes(b'x'*8193+b'\nplayer starting\n')
            obs(0,0,True);self.assertEqual(len(seen),4)

    def test_general_project_intent_and_plan_schema(self):
        for kind,case in CASES.items():
            self.assertTrue(is_complete_project_request(case['brief']))
            plan={'engine':'WebView2','controls':case['ids'],'flows':{k:options[i] for (k,options),i in zip(PLAN_OPERATIONS[kind].items(),PLAN_EXPECTED[kind])}}
            self.assertEqual(validate_plan(kind,plan),plan)
            invalid=dict(plan,controls=case['ids'][:-1])
            with self.assertRaises(ValueError):validate_plan(kind,invalid)
            prompt=planning_prompt(kind)
            self.assertIn('FLOW OPTIONS:',prompt)
            self.assertEqual(validate_plan_contract(kind,plan),plan)
            for key,options in PLAN_OPERATIONS[kind].items():
                for wrong in options:
                    if wrong==plan['flows'][key]:continue
                    alternative=dict(plan,flows={**plan['flows'],key:wrong})
                    self.assertEqual(validate_plan(kind,alternative),alternative)
                    with self.assertRaises(ValueError):validate_plan_contract(kind,alternative)
            with self.assertRaises(ValueError):validate_plan(kind,dict(plan,flows={}))
            self.assertIn(case['contract'],prompt)
            if kind=='browser':self.assertIn('150 pixels tall',prompt)
            schema=json.loads(typed_generation_schema([{'role':'user','content':prompt}]))
            self.assertEqual(schema['properties']['controls']['minItems'],len(case['ids']))
            self.assertEqual(set(schema['properties']['flows']['required']),set(PLAN_FLOWS[kind]))

    def test_focused_operation_correction_retains_all_other_model_choices(self):
        kind='browser'; options=PLAN_OPERATIONS[kind]
        plan={'engine':'WebView2','controls':CASES[kind]['ids'],
              'flows':{k:v[i] for (k,v),i in zip(options.items(),PLAN_EXPECTED[kind])}}
        plan['flows']['state_update']=options['state_update'][2]
        calls=[]
        def ask(client,**kw):
            calls.append(kw)
            return json.dumps({'operation':options['state_update'][1]})
        repaired=repair_plan_flows(SimpleNamespace(_run=ask),None,kind,plan)
        self.assertEqual(len(calls),1)
        self.assertEqual(plan['flows']['state_update'],options['state_update'][2])
        self.assertEqual(validate_plan_contract(kind,repaired),repaired)
        self.assertEqual({k:v for k,v in repaired['flows'].items() if k!='state_update'},
                         {k:v for k,v in plan['flows'].items() if k!='state_update'})
        self.assertEqual(json.loads(typed_generation_schema([{'role':'user','content':calls[0]['prompt']}]))
                         ['properties']['operation']['enum'],list(options['state_update']))
        calls.clear()
        def alternate(client,**kw):
            calls.append(kw)
            return json.dumps({'operation':options['state_update'][1 if len(calls)==2 else 0]})
        self.assertEqual(validate_plan_contract(kind,repair_plan_flows(SimpleNamespace(_run=alternate),None,kind,plan))['flows']['state_update'],options['state_update'][1])
        self.assertEqual([c['role'] for c in calls],['JANUS_APP_FLOW_CORRECTION','GRANITE_ARTIFACTS_APP_FLOW_CORRECTION'])
        with self.assertRaises(ValueError):validate_plan_contract(kind,repair_plan_flows(
            SimpleNamespace(_run=lambda *a,**kw:json.dumps({'operation':options['state_update'][2]})),None,kind,plan))

    def test_plan_review_has_real_host_interface_and_requires_independent_runtime(self):
        for kind,case in CASES.items():
            calls=[]
            plan={'engine':'WebView2','controls':case['ids'],
                  'flows':{k:v[i] for (k,v),i in zip(PLAN_OPERATIONS[kind].items(),PLAN_EXPECTED[kind])}}
            def fake(client,**kwargs):
                calls.append(kwargs)
                return json.dumps({'checks':{k:'compatible' for k in PLAN_FLOWS[kind]},
                                   'reason':'Actual selected operations match the host contract.'})
            model=SimpleNamespace(_run=fake)
            result=independent_app_review(model,None,kind,'.',json.dumps(plan),'plan')
            self.assertFalse(result['verified'])
            self.assertTrue(result['accepted'])
            prompt=calls[0]['prompt']
            self.assertIn(case['brief'],prompt)
            self.assertIn(case['contract'],prompt)
            self.assertIn(json.dumps(plan),prompt)
            self.assertIn('source review and independent runtime test remain mandatory',prompt)
            schema=json.loads(typed_generation_schema([{'role':'user','content':prompt}]))
            self.assertEqual(set(schema['properties']['checks']['required']),set(PLAN_FLOWS[kind]))
            self.assertEqual(schema['properties']['checks']['properties'][next(iter(PLAN_FLOWS[kind]))]['enum'],['compatible','incompatible'])

    def test_contradictory_plan_reviewer_acceptance_does_not_approve(self):
        kind='player'
        plan={'engine':'WebView2','controls':CASES[kind]['ids'],
              'flows':{k:v[i] for (k,v),i in zip(PLAN_OPERATIONS[kind].items(),PLAN_EXPECTED[kind])}}
        checks={k:'compatible' for k in PLAN_FLOWS[kind]}
        for answer in (json.dumps({'checks':checks,'reason':'Controls exist; missing required playback behavior.'}),
                       json.dumps({'checks':{**checks,'seek_seconds':'incompatible'},'reason':'Incorrect seek.'}),
                       'ACCEPT'):
            model=SimpleNamespace(_run=lambda *a,**k:answer)
            result=independent_app_review(model,None,kind,'.',json.dumps(plan),'plan')
            self.assertFalse(result['accepted'])
        model=SimpleNamespace(_run=lambda *a,**k:json.dumps({'checks':checks,'reason':'All operations fit the provided engine.'}))
        self.assertTrue(independent_app_review(model,None,kind,'.',json.dumps(plan),'plan')['accepted'])

    def test_actual_source_trace_review_requires_all_observed_operations(self):
        # Model replies are simulated only in this unit test; native fixture
        # independently observes every real call and exercises the real app.
        source="""<html><script>
document.getElementById('go').addEventListener('click', () => {
    const url = document.getElementById('address').value;
    if (url) {
        window.chrome.webview.postMessage({ action: 'navigate', url });
    }
});
document.getElementById('back').addEventListener('click', () => {
    window.chrome.webview.postMessage({ action: 'back' });
});
document.getElementById('forward').addEventListener('click', () => {
    window.chrome.webview.postMessage({ action: 'forward' });
});
window.chrome.webview.addEventListener('message', e => {
    document.getElementById('status').textContent = e.data.status;
});
</script></html>"""
        concerns=SOURCE_CONCERNS['browser']
        answers=['{"line":2}','{"line":2}','{"line":4}','status'];calls=[]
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
        # Regression: the actual reviewer returned navigate for forward
        # despite its separate, correct registered handler.
        self.assertIn("action: 'forward'",calls[1]['prompt'])
        self.assertNotIn("action: 'navigate'",calls[1]['prompt'])
        self.assertIn("action: 'forward'",result['source_traces'][1]['cited_source_line'])
        calls.clear()
        wrong=source.replace("action: 'forward'","action: 'navigate'")
        self.assertFalse(source_operation_review(model,None,'browser',wrong)['accepted'])
        calls.clear();answers[1]='{"line":1}'
        self.assertFalse(source_operation_review(model,None,'browser',source)['accepted'])
        calls.clear();answers[1]='{"line":2}'
        answers[-1]='NONE'
        result=source_operation_review(model,None,'browser',source)
        self.assertFalse(result['accepted'])
        self.assertIn(concerns[-1][0],result['verdict_reason'])
        answers[-1]=concerns[-1][2]+' but missing behavior';calls.clear()
        self.assertFalse(source_operation_review(model,None,'browser',source)['accepted'])
        with self.assertRaises(ValueError):
            source_operation_review(None,None,'browser','<html></html>')

    def test_qualified_seek_identifier_requires_actual_assignment(self):
        source="<html><script>\nseek.addEventListener('input',()=>{\nmedia.currentTime = seek.value;\n});\nmedia.addEventListener('loadedmetadata',()=>{\nseek.max = media.duration;\n});\nmedia.addEventListener('error',()=>{\nstatus.textContent = media.error.message;\n});\nfile.addEventListener('change',()=>{\nconst url = URL.createObjectURL(file.files[0]);\n});\n</script></html>"
        answers=['media.currentTime','volume','{"line":2}','{"line":2}','play','pause','{"line":2}']
        def observed():
            items=iter(answers)
            return SimpleNamespace(_run=lambda *a,**k:next(items))
        result=source_operation_review(observed(),None,'player',source)
        self.assertTrue(result['accepted'])
        self.assertEqual(result['source_traces'][0]['cited_source_line'],'media.currentTime = seek.value;')
        for invalid in (source.replace('media.currentTime =','other.currentTime ='),
                        source.replace('media.currentTime = seek.value;','let t = media.currentTime;')):
            self.assertFalse(source_operation_review(observed(),None,'player',invalid)['accepted'])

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


class BrowserResourceDiagnosticTests(unittest.TestCase):
    def test_diagnostic_retries_fail_closed_without_production_wall_clock_limit(self):
        import io
        import tempfile
        from pathlib import Path
        from urllib.error import HTTPError
        from deepthort_local.client import LocalModelClient
        from deepthort_local.triad_errors import WorkerFailure
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as tmp:
            model=LocalModelClient(Path(tmp)/'diagnostic.sqlite3',diagnostic_resource_retries=4)
            self.assertIsNone(model.timeout)
            opener=Mock()
            opener.open.side_effect=lambda req,timeout: (_ for _ in ()).throw(
                HTTPError(req.full_url,500,'resource',{},io.BytesIO(b'{"code":"memory_pressure"}')))
            with patch('deepthort_local.client.local_opener',return_value=opener),patch('deepthort_local.client.time.sleep'):
                with self.assertRaisesRegex(WorkerFailure,'Resource recovery exhausted'):
                    model.chat('synthetic','review the local fixture')
            self.assertEqual(opener.open.call_count,5)
            self.assertEqual(model.history('synthetic'),[])
            self.assertIsNone(LocalModelClient(Path(tmp)/'normal.sqlite3').diagnostic_resource_retries)
            for invalid in (-1,21,True,'4'):
                with self.assertRaises(ValueError):
                    LocalModelClient(Path(tmp)/'invalid.sqlite3',diagnostic_resource_retries=invalid)

    def test_browser_only_fixtures_create_html_and_never_access_audio_encoder(self):
        from tempfile import TemporaryDirectory
        from pathlib import Path
        from ci_native_media_application import fixtures
        with TemporaryDirectory() as d:
            root=Path(d)
            with patch('deepthort_local.video_tools.find_pair',side_effect=AssertionError('Unexpected media encoder lookup')),patch('ci_native_media_application.subprocess.run',side_effect=AssertionError('Unexpected media generation')):
                fixtures(root,browser_only=True)
            self.assertEqual({p.name for p in (root/'sites').iterdir()},{'one.html','two.html'})
            self.assertIn('actual JavaScript',(root/'sites'/'one.html').read_text())

    def test_single_app_scope_preserves_default_and_rejects_conflicts(self):
        from ci_native_media_application import selected_app_kinds
        self.assertEqual(selected_app_kinds(),('browser','player'))
        self.assertEqual(selected_app_kinds(browser_only=True),('browser',))
        self.assertEqual(selected_app_kinds(player_only=True),('player',))
        with self.assertRaises(ValueError):selected_app_kinds(browser_only=True,player_only=True)
        with self.assertRaises(ValueError):selected_app_kinds(player_only='true')
