from io import BytesIO
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from urllib.parse import parse_qs

from cobble.account_registry import Accounts
from cobble.account_vault import Vault
from cobble.github_device import CODE_URL, TOKEN_URL, VERIFY_URL, DeviceFlow
from cobble.state import State


FIXTURE={'user_code':'BX91-HK72','device_code':'controlled_fixture_device_code',
         'verification_uri':VERIFY_URL,'expires_in':60,'interval':5}
TOKEN='gho_not_a_real_fixture_credential'


class DeviceAuthorization(TestCase):
    def test_no_early_poll_scopes_or_redirect_and_correct_slow_down(self):
        now=[5]
        requested=[]
        replies=iter([FIXTURE,{'error':'authorization_pending'},{'error':'slow_down'},
                      {'access_token':TOKEN,'token_type':'bearer','scope':''}])
        def transport(request,timeout):
            requested.append((request.full_url,request.get_method(),request.data))
            return BytesIO(json.dumps(next(replies)).encode())
        flow=DeviceFlow(transport,clock=lambda:now[0])
        challenge=flow.begin('Iv1.ExampleClient')
        self.assertNotIn(FIXTURE['device_code'],repr(challenge))
        self.assertIsNone(flow.poll(challenge))
        self.assertEqual(len(requested),1)
        self.assertEqual(requested[0][:2],(CODE_URL,'POST'))
        self.assertEqual(parse_qs(requested[0][2].decode(),keep_blank_values=True)['scope'],[''])
        now[0]=10
        self.assertIsNone(flow.poll(challenge))
        now[0]=15
        self.assertIsNone(flow.poll(challenge))
        self.assertEqual(challenge.interval,10)
        now[0]=24
        self.assertIsNone(flow.poll(challenge))
        self.assertEqual(len(requested),3)
        now[0]=25
        self.assertEqual(flow.poll(challenge),TOKEN)
        self.assertTrue(all(a[:2]==(TOKEN_URL,'POST') for a in requested[1:]))
        with self.assertRaisesRegex(RuntimeError,'already ended'):
            flow.poll(challenge)

    def test_rejects_unverified_browser_target_and_extra_oauth_scopes(self):
        replies=[dict(FIXTURE,verification_uri='https://example.org/login/device')]
        def mocked(request,timeout):
            return BytesIO(json.dumps(replies.pop(0)).encode())
        now=[10]
        flow=DeviceFlow(mocked,clock=lambda:now[0])
        with self.assertRaisesRegex(ValueError,'usable device code'):
            flow.begin('Iv1.ExampleClient')
        replies.extend([FIXTURE,{'access_token':TOKEN,'token_type':'bearer','scope':'repo'}])
        challenge=flow.begin('Iv1.ExampleClient')
        now[0]=15
        with self.assertRaisesRegex(ValueError,'no-additional-scopes'):
            flow.poll(challenge)
        self.assertTrue(challenge.finished)

    def test_completed_device_credential_survives_reopen_for_exact_public_metadata(self):
        class TestProtector:
            def seal(self, data):
                return bytes(v ^ 13 for v in data)
            def unseal(self, data):
                return self.seal(data)
        def provider(request,timeout):
            calls.append(request.full_url)
            if request.full_url==CODE_URL:
                return BytesIO(json.dumps(FIXTURE).encode())
            if request.full_url==TOKEN_URL:
                return BytesIO(json.dumps({'access_token':TOKEN,'token_type':'bearer','scope':''}).encode())
            self.assertEqual(request.get_header('Authorization'),'Bearer '+TOKEN)
            return BytesIO(json.dumps({'full_name':'demo/fixture','private':False,
                                       'default_branch':'main'}).encode())
        with TemporaryDirectory() as directory:
            root=Path(directory)
            now=[10]
            calls=[]
            state=State(root/'state.sqlite')
            flow=DeviceFlow(provider,clock=lambda:now[0])
            challenge=flow.begin('Iv1.ExampleClient')
            now[0]=15
            token=flow.poll(challenge)
            first=Accounts(state,'p',vault=Vault(root,TestProtector()),transport=provider)
            first.grant('demo/fixture',token)
            first.close()
            self.assertNotIn(TOKEN.encode(),state.filename.read_bytes())
            reopened=Accounts(State(state.filename),'p',vault=Vault(root,TestProtector()),transport=provider)
            try:
                self.assertIn('GitHub confirmed demo/fixture',reopened.describe('demo/fixture'))
                self.assertIn('No GitHub read grant',reopened.describe('demo/other'))
            finally:
                reopened.close()
            self.assertEqual(calls,[CODE_URL,TOKEN_URL,'https://api.github.com/repos/demo/fixture'])
