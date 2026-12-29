import unittest
from deepthort_local import google_oauth as g

class Vault:
    def __init__(self):self.rows={}
    def get(self,key):return self.rows.get(key)
    def put(self,key,value):self.rows[key]=value
    def remove(self,key):return self.rows.pop(key,None) is not None

class GoogleOAuthTests(unittest.TestCase):
    def setUp(self):
        self.store=Vault();self.account='owner@example.com';self.calls=[];self.verified=[]
        self.config=g.client_config({'installed':{'client_id':'12345678-example.apps.googleusercontent.com','client_secret':'fixture_secret'}})
    def wait(self,config,account,purpose,cancelled,open_browser):
        self.assertEqual(config,self.config);self.assertEqual(account,self.account)
        return 'fixture_code','fixture_verifier','http://127.0.0.1:12345/'
    def post(self,fields,cancelled):
        self.calls.append(fields)
        if fields['grant_type']=='authorization_code':
            return {'token_type':'Bearer','access_token':'fixture_access_1','refresh_token':'1//fixture_refresh','scope':g.SCOPES['drive'][0]}
        return {'token_type':'Bearer','access_token':'fixture_access_2'}
    def verify(self,account,purpose,access,cancelled):
        self.verified.append((account,purpose,access))
    def connect(self,**kwargs):
        return g.connect(self.account,'drive',self.config,None,approved=True,backend=self.store,
                         wait_code=self.wait,post=self.post,verify=self.verify,**kwargs)
    def test_connect_refresh_and_scope_isolation(self):
        self.assertEqual(self.connect(),'fixture_access_1')
        self.assertEqual(self.calls[0]['code_verifier'],'fixture_verifier')
        self.assertEqual(self.calls[0]['grant_type'],'authorization_code')
        self.assertTrue(g.saved(self.account,'drive',backend=self.store))
        self.assertFalse(g.saved(self.account,'gmail_read',backend=self.store))
        self.assertFalse(g.saved('other@example.com','drive',backend=self.store))
        self.assertEqual(g.refresh(self.account,'drive',None,approved=True,backend=self.store,post=self.post,verify=self.verify),'fixture_access_2')
        self.assertEqual(self.calls[1]['refresh_token'],'1//fixture_refresh')
        self.assertEqual(self.verified[-1],(self.account,'drive','fixture_access_2'))
        self.assertNotIn('fixture_access_1',str(self.store.rows))
        self.assertNotIn('fixture_access_2',str(self.store.rows))
        self.assertTrue(g.forget(self.account,'drive',approved=True,backend=self.store))
        self.assertIsNone(g.refresh(self.account,'drive',None,approved=True,backend=self.store,post=self.post,verify=self.verify))
    def test_requires_owner_authorization(self):
        with self.assertRaises(PermissionError):g.connect(self.account,'drive',self.config,None,backend=self.store)
        with self.assertRaises(PermissionError):g.refresh(self.account,'drive',None,backend=self.store)
        with self.assertRaises(PermissionError):g.forget(self.account,'drive',backend=self.store)
    def test_wrong_scope_is_not_saved(self):
        with self.assertRaises(ValueError):
            g.connect(self.account,'gmail_read',self.config,None,approved=True,backend=self.store,wait_code=self.wait,post=self.post,verify=self.verify)
        self.assertFalse(self.store.rows)
        self.assertFalse(self.verified)
    def test_account_mismatch_does_not_replace_grant(self):
        self.connect();previous=dict(self.store.rows)
        def wrong(*args):raise ValueError('Wrong account')
        with self.assertRaises(ValueError):
            g.connect(self.account,'drive',self.config,None,approved=True,backend=self.store,wait_code=self.wait,post=self.post,verify=wrong)
        self.assertEqual(self.store.rows,previous)
        with self.assertRaises(ValueError):
            g.refresh(self.account,'drive',None,approved=True,backend=self.store,post=self.post,verify=wrong)
        self.assertEqual(self.store.rows,previous)
    def test_saved_refresh_retries_predispatch_and_read_verification(self):
        self.connect();previous=dict(self.store.rows);posts=[];checks=[];waits=[]
        def post(fields,cancelled):
            posts.append(fields)
            if len(posts)==1:raise g.AuthorizationDeferred(retryable=True)
            return {'token_type':'Bearer','access_token':'fixture_access_3'}
        def verify(account,purpose,access,cancelled):
            checks.append((account,purpose,access))
            if len(checks)==1:raise TimeoutError('fixture network')
        self.assertEqual(g.refresh(self.account,'drive',None,approved=True,backend=self.store,
                                   post=post,verify=verify,wait=waits.append),'fixture_access_3')
        self.assertEqual(posts,[posts[0],posts[0]])
        self.assertEqual(checks,[checks[0],checks[0]])
        self.assertEqual(waits,[1,1])
        self.assertEqual(self.store.rows,previous)

    def test_ambiguous_refresh_and_provider_refusal_do_not_replay_or_erase(self):
        self.connect();previous=dict(self.store.rows)
        for failure in (g.AuthorizationDeferred(),TimeoutError('ambiguous transport'),ValueError('Provider refused')):
            calls=[]
            def post(fields,cancelled):
                calls.append(fields);raise failure
            with self.assertRaises((g.AuthorizationDeferred,ValueError)):
                g.refresh(self.account,'drive',None,approved=True,backend=self.store,
                          post=post,verify=self.verify,wait=lambda _:self.fail('Unsafe retry'))
            self.assertEqual(len(calls),1)
            self.assertEqual(self.store.rows,previous)
        import ssl
        self.assertFalse(g._temporary_transport(ssl.SSLCertVerificationError('certificate refused')))
        self.assertFalse(g._temporary_transport(PermissionError('network permission refused')))

    def test_saved_retry_cancel_and_exhaustion_preserve_credentials(self):
        self.connect();previous=dict(self.store.rows);calls=[];waits=[]
        def unavailable(fields,cancelled):
            calls.append(fields);raise g.AuthorizationDeferred(retryable=True)
        with self.assertRaises(g.AuthorizationDeferred):
            g.refresh(self.account,'drive',None,approved=True,backend=self.store,
                      post=unavailable,verify=self.verify,wait=waits.append)
        self.assertEqual(len(calls),3)
        self.assertEqual(waits,[1,1,1])
        calls.clear();waits.clear()
        with self.assertRaisesRegex(ValueError,'cancelled'):
            g.refresh(self.account,'drive',lambda:bool(waits),approved=True,backend=self.store,
                      post=unavailable,verify=self.verify,wait=waits.append)
        self.assertEqual(len(calls),1)
        self.assertEqual(self.store.rows,previous)

    def test_desktop_client_configuration_only(self):
        with self.assertRaises(ValueError):g.client_config({'web':self.config})
        with self.assertRaises(ValueError):g.client_config({'installed':{'client_id':'https://example.com'}})
