"""Varied synthetic museum exhibit request. Never an owner account or external site."""
import json
import os
import threading
import unittest
from contextlib import contextmanager
from pathlib import Path
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest import mock
from deepthort_local import browser_form_assist as lane

HTML="""<h1>Museum exhibit request</h1><form method=post>
<label for=promo>Membership number</label><input id=promo>
<label for=secret>One-time verification code</label><input id=secret value=MUSEUM_OTP_HIDDEN>
<label for=private>Password</label><input id=private type=password value=MUSEUM_PASSWORD_HIDDEN>
<label for=note>Exhibit accessibility notes</label><textarea id=note></textarea>
<label for=kind>Visit type</label><select id=kind><option>Self guided</option><option>Quiet guided</option></select>
<label for=dup1>Dup</label><input id=dup1><label for=dup2>Dup</label><input id=dup2>
<label for=h hidden>Hidden text</label><input id=h hidden>
<button>Reserve visit</button></form>"""
FIELDS=[{'intent':'Accessibility requirements for the museum visit','kind':'text','value':'Wheelchair access; avoid flashing lights.'},
        {'intent':'Prefer the quieter guided tour option','kind':'choice','value':'Quiet guided'}]
@contextmanager
def service():
    posts=[]
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def do_GET(self):
            body=HTML.encode()
            self.send_response(200)
            self.send_header('Content-Type','text/html; charset=utf-8')
            self.send_header('Content-Length',str(len(body)))
            self.end_headers();self.wfile.write(body)
        def do_POST(self):
            posts.append(self.path);self.send_response(400);self.end_headers()
    s=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    t=threading.Thread(target=s.serve_forever,daemon=True);t.start()
    try:yield 'http://127.0.0.1:'+str(s.server_port)+'/',posts
    finally:s.shutdown();s.server_close();t.join(3)

def choice(prompt):
    assert 'MUSEUM_OTP_HIDDEN' not in prompt and 'MUSEUM_PASSWORD_HIDDEN' not in prompt and 'One-time verification code' not in prompt
    c=json.loads(prompt.split(lane.MARKER)[1]); ids={x['label']:x['id'] for x in c}
    assert 'Dup' not in ids and 'Hidden text' not in ids and 'Reserve visit' not in ids
    return json.dumps({'mappings':{'r0':ids['Exhibit accessibility notes'],'r1':ids['Visit type']}})

class ContractTests(unittest.TestCase):
    def test_model_cannot_supply_value_or_raw_control(self):
        obs={'url':'https://example.com/test','controls':[{'id':'c0','label':'Memo','kind':'text','options':[]}]}
        fields=lane.request(FIELDS[:1]);prompt=lane.prompt_for(obs,fields)
        spec=json.loads(lane.schema_for_prompt(prompt)); self.assertEqual(spec['properties']['mappings']['anyOf'][0]['properties']['r0']['enum'],['c0'])
        for bad in [{'mappings':{'r0':'#arbitrary'}},
                    {'mappings':{'r0':{'control':'c0','value':'injected'}}},
                    {'mappings':{}}]:
            with self.assertRaises(ValueError):lane.plan(json.dumps(bad),obs,fields)
        r=lane.plan('{"mappings":{"r0":"c0"}}',obs,fields)
        self.assertEqual(r['operations'][0]['value'],FIELDS[0]['value']);self.assertFalse(r['submit'])
    def test_natural_chat_resolves_actual_review_handler(self):
        from deepthort_local.chat_action_router import resolve,candidates,needs_typed_preparation
        q='Fill website form on https://example.com/museum with accessibility notes for wheelchair access and choose Quiet guided.'
        row=resolve(q)
        self.assertEqual(row['id'],'tool.browser_authenticated_form')
        self.assertEqual(candidates(q)[0]['id'],row['id'])
        self.assertTrue(needs_typed_preparation(row,q))
        from functional_test_inventory import build
        record=next(x for x in build(Path(__file__).resolve().parents[1])['operations'] if x['operation']==row['id'])
        self.assertIn('test_browser_form_assist.py',record['candidate_suites'])
        from deepthort_local.browser_authenticated_form import checked
        self.assertEqual(checked(dict(browser='edge',url='https://example.com/museum',
            expected_heading='Museum exhibit request',seconds=180,fields=FIELDS))['fields'],FIELDS)
    def test_cannot_select_an_unoffered_visit_type(self):
        fields=lane.request(FIELDS[1:])
        obs={'url':'https://example.com/test','controls':[{'id':'c0','label':'Visit type','kind':'choice','options':['Self guided','Private ticket']}]}
        with self.assertRaises(ValueError):
            lane.plan('{"mappings":{"r0":"c0"}}',obs,fields)
    def test_not_external_http_or_userinfo(self):
        for url in ('http://example.com/','https://a:b@example.com/','https://example.com/#other'):
            with self.assertRaises(ValueError):lane.approved_url(url)
        self.assertEqual(lane.approved_url('http://127.0.0.1:1234/',owned=True),'http://127.0.0.1:1234/')

@unittest.skipUnless(os.environ.get('COBBLE_TEST_BROWSER'),'Requires explicit browser path')
class BrowserTests(unittest.TestCase):
    def probe(self,action):
        from playwright.sync_api import sync_playwright
        with service() as (url,posts),sync_playwright() as p:
            b=p.chromium.launch(executable_path=os.environ['COBBLE_TEST_BROWSER'],headless=True,
                args=['--disable-background-networking','--proxy-server=http://127.0.0.1:9','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1'])
            ctx=b.new_context()
            ctx.route('**/*',lambda route:route.continue_() if route.request.url==url else route.abort())
            page=ctx.new_page();page.goto(url)
            try:action(page,url);self.assertEqual(posts,[])
            finally:ctx.close();b.close()
    def test_real_form_fill_approved_values_not_submit(self):
        def run(page,url):
            seen=[]
            r=lane.assist(page,url,FIELDS,choice,lambda d:seen.append(d) or True,owned=True)
            self.assertEqual(r['fields_filled'],2)
            self.assertEqual(page.locator('#note').input_value(),FIELDS[0]['value'])
            self.assertEqual(page.locator('#kind option:checked').inner_text(),'Quiet guided')
            self.assertEqual(page.locator('#promo').input_value(),'')
            self.assertEqual(page.locator('#secret').input_value(),'MUSEUM_OTP_HIDDEN')
            self.assertEqual(page.locator('#private').input_value(),'MUSEUM_PASSWORD_HIDDEN')
            self.assertEqual(page.locator('#dup1').input_value(),'')
            self.assertEqual(page.locator('#dup2').input_value(),'')
            self.assertEqual(seen[0]['operations'][0]['label'],'Exhibit accessibility notes')
            self.assertIn('autosave',seen[0]['notice'])
        self.probe(run)
    def test_choice_drift_before_mutation_and_hidden_value_retained(self):
        def run(page,url):
            def changed(_):
                page.locator('#kind option').last.evaluate("e=>e.textContent='Private ticket'")
                return True
            with self.assertRaises(ValueError):
                lane.assist(page,url,FIELDS,choice,changed,owned=True)
            self.assertEqual(page.locator('#note').input_value(),'')
            self.assertEqual(page.locator('#secret').input_value(),'MUSEUM_OTP_HIDDEN')
        self.probe(run)
    def test_changed_prior_value_is_not_reported_as_success(self):
        def run(page,url):
            page.locator('#kind').evaluate("e=>e.addEventListener('change',()=>document.querySelector('#note').value='')")
            with self.assertRaisesRegex(ValueError,'filled value changed'):
                lane.assist(page,url,FIELDS,choice,lambda _:True,owned=True)
            self.assertEqual(page.locator('#note').input_value(),'')
        self.probe(run)
    def test_decline_and_drift_before_first_mutation(self):
        def run(page,url):
            r=lane.assist(page,url,FIELDS,choice,lambda _:False,owned=True)
            self.assertEqual(r['fields_filled'],0)
            def changed(_):
                page.locator('label[for=note]').evaluate("e=>e.textContent='Changed label'")
                return True
            with self.assertRaisesRegex(ValueError,'changed after review'):
                lane.assist(page,url,FIELDS,choice,changed,owned=True)
            self.assertEqual(page.locator('#note').input_value(),'')
            self.assertEqual(page.locator('#kind option:checked').inner_text(),'Self guided')
        self.probe(run)

class OrchestrationTests(unittest.TestCase):
    """Drive the installed entry point with no real credentials or network.

    This tests approval sequencing and receipts; BrowserTests use real Edge/Chromium.
    """
    def exercise(self, case):
        import tempfile
        import time
        from contextlib import ExitStack, nullcontext
        from types import SimpleNamespace
        from deepthort_local import browser_authenticated_form as app
        from deepthort_local import client, intelligence_mode_readiness, triad_job, triad_profiles

        root_context = tempfile.TemporaryDirectory()
        self.addCleanup(root_context.cleanup)
        root = Path(root_context.name)
        out = root / 'proof.json'
        url = 'https://example.com/synthetic'
        spec = dict(browser='edge', url=url, expected_heading='Museum exhibit request', seconds=120, fields=FIELDS)
        obs = {'url':url, 'controls':[
            {'id':'c3','label':'Exhibit accessibility notes','kind':'text','options':[]},
            {'id':'c4','label':'Visit type','kind':'choice','options':['Self guided','Quiet guided']}]}
        events = []
        token = {'output':'proof.json'}
        alive = [True]

        @contextmanager
        def user_session(plan, received, *, yield_endpoint):
            self.assertIs(plan,token)
            self.assertEqual(received,app.session(spec))
            self.assertTrue(yield_endpoint)
            events.append('open')
            try:
                yield 12345,'/devtools/browser/synthetic',lambda:alive[0],time.monotonic()+120,None,None
            finally:
                events.append('closed')

        def bridge(argv, **kwargs):
            data=json.loads(kwargs['input'])
            self.assertEqual(data['url'],url)
            self.assertIn('-I',argv)
            events.append(data['mode'])
            if data['mode']=='observe':
                return SimpleNamespace(stdout=json.dumps(obs))
            self.assertEqual(data['review_sha'], lane.digest(data['decision']))
            self.assertEqual([op['value'] for op in data['decision']['operations']],
                             [row['value'] for row in FIELDS])
            return SimpleNamespace(stdout=json.dumps(dict(status='fields_filled',fields_filled=2,submitted=case=='unsafe_receipt')))

        def model(*args, **kwargs):
            events.append('model')
            if case=='session_closed':alive[0]=False
            return '{"mappings":{"r0":"c3","r1":"c4"}}'

        def review(title, contents, *_):
            if title=='Cobble: approve exact website fields':
                events.append('review')
                self.assertIn('Wheelchair access; avoid flashing lights.',contents)
                decision=json.loads(contents)
                self.assertFalse(decision['submit'])
                return case!='denied'
            events.append('preview')
            return True

        def publish(data, dst, revalidate):
            events.append('publish')
            self.assertEqual(dst,out)
            payload=json.loads(data)
            self.assertTrue(payload['profile_cleanup_completed'])
            self.assertFalse(payload['submitted'])
            self.assertFalse(payload['authentication_independently_verified'])
            self.assertEqual(revalidate(),(spec,out))
            return 'test-digest'

        replacements=[
            (triad_job,'verify_root_cap',mock.DEFAULT),
            (triad_profiles,'runtime_path',lambda:root/'python.exe'),
            (intelligence_mode_readiness,'runtime_read_guard',lambda _:nullcontext()),
            (app,'validate',lambda *_:(spec,out)), (app,'user_session',user_session),
            (app.subprocess,'run',bridge), (client,'LocalModelClient',lambda *a,**kw:SimpleNamespace(chat=model)),
            (app,'dialog',review), (app.guard,'publish',publish),
        ]
        with ExitStack() as stack:
            for mod, name, replacement in replacements:
                stack.enter_context(mock.patch.object(mod,name,replacement))
            if case=='ok':
                result=app.execute(root,token)
                self.assertEqual(result['status'],'reviewed_fields_filled')
                self.assertFalse(result['submitted'])
            else:
                with self.assertRaisesRegex(ValueError,{'denied':'declined','session_closed':'session ended','unsafe_receipt':'Unable to verify'}[case]):
                    app.execute(root,token)
        return events

    def test_publishes_only_after_approval_exact_fill_and_cleanup(self):
        self.assertEqual(self.exercise('ok'),['open','observe','model','review','apply','preview','closed','publish'])

    def test_decline_and_dead_session_never_write(self):
        self.assertEqual(self.exercise('denied'),['open','observe','model','review','closed'])
        self.assertEqual(self.exercise('session_closed'),['open','observe','model','closed'])

    def test_submission_receipt_cannot_be_claimed_as_safe_fill(self):
        self.assertEqual(self.exercise('unsafe_receipt'),['open','observe','model','review','apply','closed'])
