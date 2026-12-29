import json
from datetime import datetime, timezone, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock
from deepthort_local import gpt_watchdog as g

KEY = 'sk-fixture_12345678901234567890'
MODEL = 'gpt-4.1-mini'

def sample(active=True):
    return {'schema':'cobble-watchdog-summary-v1','window_minutes':30,
            'diagnostics':{'desktop':{'ERROR':1,'tk_callback_failed':1}},
            'selected_scope':{'jobs':{'states':{'running' if active else 'complete':1},'sample_limited':False}}}

class Tests(unittest.TestCase):
    def test_snapshot_does_not_send_private_values(self):
        now = datetime.now(timezone.utc)
        with TemporaryDirectory() as tmp:
            folder=Path(tmp)/'logs';folder.mkdir()
            row={'component':'desktop','utc':now.isoformat(),'event':'tk_callback_failed',
                 'level':'ERROR','data':{'secret':KEY,'path':'D:/private/stuff','prompt':'PRIVATE CONTENT'}}
            bad=dict(row,event='PRIVATE EVENT',data=KEY)
            old=dict(row,utc=(now-timedelta(hours=2)).isoformat())
            (folder/'desktop.jsonl').write_text('\n'.join(map(json.dumps,(row,bad,old))))
            result=g.snapshot(tmp,{'jobs':{'rows':[{'id':61,'state':'running','chat':'PRIVATE CHAT'},
                      {'state':'PRIVATE STATE'}] }},now=now)
            text=json.dumps(result)
            self.assertEqual(result['diagnostics']['desktop'],{'ERROR':2,'tk_callback_failed':1})
            self.assertEqual(result['selected_scope']['jobs']['states'],{'running':1})
            self.assertNotIn('PRIVATE',text);self.assertNotIn(KEY,text);self.assertNotIn('D:/',text)

    def test_https_contract(self):
        response=Mock(status=200);response.getheader.return_value='application/json'
        response.read.return_value=json.dumps({'status':'completed','output':[
            {'type':'reasoning','content':[]},
            {'type':'message','role':'assistant','content':[{'type':'output_text','text':'Investigate repeated fault.'}]}],
            'usage':{'input_tokens':100,'output_tokens':12}}).encode()
        conn=Mock();conn.getresponse.return_value=response
        factory=Mock(return_value=conn)
        result=g.review(KEY,MODEL,sample(),connection_factory=factory)
        factory.assert_called_once_with('api.openai.com',timeout=60)
        method,path,body=conn.request.call_args.args
        self.assertEqual((method,path),('POST','/v1/responses'))
        payload=json.loads(body)
        self.assertFalse(payload['store']);self.assertEqual(payload['max_output_tokens'],1200)
        self.assertNotIn(KEY,body.decode());self.assertNotIn('tools',payload)
        self.assertEqual(conn.request.call_args.kwargs['headers']['Authorization'],'Bearer '+KEY)
        self.assertEqual(result['advice'],'Investigate repeated fault.')
        self.assertEqual(result['input_tokens'],100)
        conn.close.assert_called_once()

    def test_rejects_untrusted_summary_before_network(self):
        malicious=sample()
        malicious['diagnostics']['desktop']['secret text']=1
        factory=Mock()
        with self.assertRaises(ValueError):
            g.review(KEY,MODEL,malicious,connection_factory=factory)
        factory.assert_not_called()

    def test_no_redirect_or_error_body(self):
        conn=Mock();conn.getresponse.return_value=Mock(status=302)
        factory=Mock(return_value=conn)
        with self.assertRaisesRegex(g.WatchdogError,'HTTP 302'):
            g.review(KEY,MODEL,sample(),connection_factory=factory)
        factory.assert_called_once()
        conn.getresponse.return_value.read.assert_not_called()

    def test_stops_on_error_and_no_retry(self):
        reviewer=Mock(side_effect=g.WatchdogError('unavailable'))
        s=g.Session(KEY,MODEL,15,10,reviewer=reviewer)
        with self.assertRaises(g.WatchdogError):s.check(sample(),manual=True)
        self.assertTrue(s.stopped)
        self.assertIsNone(s.check(sample(),manual=True))
        reviewer.assert_called_once()

    def test_idle_skip_periodic_active_checks_and_cap(self):
        reviewer=Mock(return_value={'advice':'example'})
        s=g.Session(KEY,MODEL,15,2,reviewer=reviewer)
        idle=sample(False);idle['diagnostics']={}
        self.assertIsNone(s.check(idle))
        self.assertEqual(s.check(sample()),{'advice':'example'})
        self.assertIsNone(s.check(sample()));self.assertIsNone(s.check(sample()))
        self.assertEqual(s.check(sample()),{'advice':'example'})
        self.assertIsNone(s.check(sample(),manual=True))
        self.assertEqual(reviewer.call_count,2)

    def test_stop_discards_inflight_response(self):
        s=None
        def reviewer(*args):
            s.stop()
            return {'advice':'not delivered'}
        s=g.Session(KEY,MODEL,15,10,reviewer=reviewer)
        self.assertIsNone(s.check(sample(),manual=True))
        self.assertIsNone(s._key)
        self.assertIsNone(s.check(sample(),manual=True))

    def test_key_model_and_allowance_validation(self):
        for args in [('bad-key',MODEL,15,10),(KEY,'https://bad.example',15,10),
                     (KEY,MODEL,0,10),(KEY,MODEL,15,0)]:
            with self.assertRaises(ValueError):g.Session(*args)
        reviewer=Mock();g.Session(KEY,MODEL,15,10,reviewer=reviewer)
        reviewer.assert_not_called()


class RoutingTests(unittest.TestCase):
    def test_explicit_chat_routing(self):
        from deepthort_local.chat_action_router import resolve
        for prompt in ('GPT watchdog','please connect to GPT','open GPT watchdog',
                       'enable GPT watchdog','connect to OpenAI API'):
            self.assertEqual(resolve(prompt)['method'],'_show_gpt_watchdog')
        for prompt in ('What is GPT watchdog?', 'Do not connect to GPT'):
            self.assertIsNone(resolve(prompt))

if __name__=='__main__':unittest.main()
