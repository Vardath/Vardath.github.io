import base64
from hashlib import sha256
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event,Thread
import unittest
from urllib.error import HTTPError
from urllib.parse import parse_qs,urlencode,urlsplit
from urllib.request import urlopen

from cobble.account_registry import Accounts
from cobble.account_vault import Vault
from cobble.gmail_metadata import API,AUTH,SCOPE,TOKEN,authorize_desktop,callback_code
from cobble.state import State


class FixtureProtector:
    def seal(self,payload):
        return bytes((v^170 for v in payload))
    unseal=seal


class GmailMetadataTest(unittest.TestCase):
    client=('desktop-fixture.apps.googleusercontent.com','only-a-fixture-secret')

    def test_real_loopback_rejects_wrong_state_and_exchanges_only_bound_code(self):
        all_calls=[]; queries=[]; browser_done=[]; browser_threads=[]
        def fake_browser(url):
            parts=urlsplit(url)
            self.assertEqual(parts.scheme+'://'+parts.netloc+parts.path,AUTH)
            query=parse_qs(parts.query); queries.append(query)
            self.assertEqual(query['scope'],[SCOPE]); self.assertEqual(query['access_type'],['offline'])
            redirect=query['redirect_uri'][0]
            self.assertEqual(urlsplit(redirect).hostname,'127.0.0.1')
            def callback():
                try:
                    with urlopen(redirect+'?state=wrong&code=wrong',timeout=5):
                        raise AssertionError('wrong state did not fail')
                except HTTPError as error:
                    browser_done.append(error.code)
                legitimate=redirect+'?'+urlencode({'state':query['state'][0],'code':'synthetic_code'})
                with urlopen(legitimate,timeout=5) as reply:
                    browser_done.append(reply.status)
            thread=Thread(target=callback,daemon=True)
            browser_threads.append(thread);thread.start()
            return True
        def fake_google(url,form=None,token=None):
            all_calls.append((url,form,token))
            if url==TOKEN:
                actual=base64.urlsafe_b64encode(sha256(form['code_verifier'].encode()).digest()).decode().rstrip('=')
                self.assertEqual(actual,queries[0]['code_challenge'][0])
                self.assertEqual(form['code'],'synthetic_code')
                return {'scope':SCOPE,'refresh_token':'synthetic_refresh','access_token':'synthetic_access'}
            self.assertEqual(url,API+'/profile'); self.assertEqual(token,'synthetic_access')
            return {'emailAddress':'fixture@example.test'}
        grant=authorize_desktop(self.client,fake_browser,Event(),transport=fake_google,timeout=6)
        self.assertEqual(grant['identity'],'fixture@example.test')
        self.assertEqual([call[0] for call in all_calls],[TOKEN,API+'/profile'])
        browser_threads[0].join(3)
        self.assertEqual(browser_done,[400,200])
        self.assertIsNone(callback_code('/oauth2/callback?state=one&state=two&code=x','one'))

    def test_scoped_unread_dispatch_refreshes_without_bodies_and_disables_on_revoke(self):
        calls=[]
        def metadata(url,form=None,token=None):
            calls.append((url,form,token))
            if url==TOKEN:
                self.assertEqual(form['grant_type'],'refresh_token')
                self.assertEqual(form['refresh_token'],'fixture_refresh')
                return {'access_token':'fresh_token'}
            self.assertEqual(token,'fresh_token')
            route=urlsplit(url)
            if route.path.endswith('/profile'):
                return {'emailAddress':'fixture@example.test'}
            query=parse_qs(route.query)
            if route.path.endswith('/messages'):
                self.assertEqual(query,{'labelIds':['INBOX','UNREAD'],'maxResults':['5']})
                return {'messages':[{'id':'known1'}]}
            self.assertEqual(query['format'],['metadata'])
            self.assertEqual(query['metadataHeaders'],['Subject'])
            return {'payload':{'headers':[{'name':'Subject','value':'A fixture\nsubject'}]}}
        with TemporaryDirectory() as folder:
            state=State(Path(folder)/'state.sqlite')
            vault=Vault(Path(folder),protector=FixtureProtector())
            first=Accounts(state,'project1',vault=vault,gmail_transport=metadata)
            outside=Accounts(state,'private-other-project',vault=vault,gmail_transport=metadata)
            grant={'client_id':self.client[0],'client_secret':self.client[1],
                   'refresh_token':'fixture_refresh','identity':'fixture@example.test'}
            try:
                self.assertTrue(first.request('Show unread Gmail subjects').result().startswith('No Gmail'))
                self.assertIsNone(first.request('Send a message with Gmail'))
                self.assertEqual(calls,[])
                first.gmail.save(grant)
                self.assertTrue(outside.request('Show unread Gmail subjects').result().startswith('No Gmail'))
                self.assertEqual(calls,[])
            finally:
                first.close();outside.close()
            restarted=Accounts(State(state.filename),'project1',vault=vault,gmail_transport=metadata)
            try:
                reply=restarted.request('Show unread Gmail subjects').result(3)
                self.assertIn('A fixture subject',reply)
                self.assertEqual(len(calls),4)
                reopened=state.filename.read_bytes()
                self.assertNotIn(b'fixture_refresh',reopened)
                self.assertNotIn(b'fresh_token',reopened)
                restarted.gmail.revoke()
                self.assertTrue(restarted.request('Show unread Gmail subjects').result().startswith('No Gmail'))
                self.assertEqual(len(calls),4)
            finally:
                restarted.close()
