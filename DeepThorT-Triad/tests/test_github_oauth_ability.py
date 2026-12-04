import json
import unittest
from email.message import Message
from deepthort_local.github_oauth import connect,Session,VERIFY
def resolver(*a,**k):return [(2,1,6,'',('8.8.8.8',443))]
class Response:
    status=200
    def __init__(self,data):
        self.raw=json.dumps(data).encode();self.headers=Message();self.headers['Content-Type']='application/json'
    def getheader(self,k,d=None):return self.headers.get(k,d)
    def read1(self,n):p,self.raw=self.raw[:n],self.raw[n:];return p
class Fixture:
    def __init__(self,scope='read:user'):
        self.scope=scope;self.now=0;self.waits=[];self.codes=[];self.calls=[];self.polls=0
    def clock(self):return self.now
    def wait(self,t):self.waits.append(t);self.now+=t
    def connection(self,host,ip):
        f=self
        class Connection:
            def request(self,method,path,body,headers):self.path=path;f.calls.append((host,method,path))
            def getresponse(self):
                if self.path=='/login/device/code':return Response({'device_code':'fixture_device','user_code':'ABCD-1234','verification_uri':VERIFY,'interval':5,'expires_in':900})
                if self.path=='/user':return Response({'login':'example','id':42})
                f.polls+=1
                if f.polls==1:return Response({'error':'authorization_pending'})
                if f.polls==2:return Response({'error':'slow_down'})
                return Response({'access_token':'fixture_token','token_type':'bearer','scope':f.scope})
            def close(self):pass
        return Connection()
    def run(self):
        return connect('fixture_client'.replace('_',''),self.codes.append,lambda:False,approved=True,resolver=resolver,connection=self.connection,clock=self.clock,wait=self.wait)
class OAuthTests(unittest.TestCase):
    def test_polling_pacing_identity_and_expiry(self):
        f=Fixture();s=f.run()
        self.assertEqual(f.waits,[5,5,10]);self.assertEqual(f.codes,['ABCD-1234'])
        self.assertEqual(s.login,'example');self.assertEqual(s.token(f.now),'fixture_token')
        self.assertNotIn('fixture_token',repr(s));self.assertEqual(f.calls[-1],('api.github.com','GET','/user'))
        with self.assertRaises(ValueError):s.token(f.now+901)
    def test_excess_scope_refused(self):
        f=Fixture('read:user,repo')
        with self.assertRaises(ValueError):f.run()
        self.assertNotIn(('api.github.com','GET','/user'),f.calls)
    def test_no_approval_and_disconnect(self):
        with self.assertRaises(PermissionError):connect('fixtureclient',lambda x:None,lambda:False)
        s=Session('example',1,900,'fixture_token');s.disconnect()
        with self.assertRaises(ValueError):s.token(0)

class DurableAuthorizationTests(unittest.TestCase):
    def test_saved_authorization_revalidated_and_reused_after_local_expiry(self):
        from deepthort_local import github_oauth as g
        from unittest.mock import patch
        class Store:
            def __init__(self):self.data={}
            def get(self,k):return self.data.get(k)
            def put(self,k,v):self.data[k]=v
            def remove(self,k):return self.data.pop(k,None) is not None
        store=Store();f=Fixture();session=f.run()
        # Save against a real local monotonic session deadline.
        import time
        session.expires=time.monotonic()+900
        with self.assertRaises(PermissionError):g.save_session(session,backend=store)
        g.save_session(session,approved=True,backend=store)
        session.disconnect()
        self.assertTrue(g.saved_available(approved=True,backend=store))
        with patch.object(g,'_request',return_value=({'login':'example','id':42},'hash')) as req:
            restored=g.restore_session(approved=True,backend=store,clock=lambda:10000)
            self.assertEqual(restored.token(10000),'fixture_token')
            self.assertEqual(req.call_args.args[:3],('GET','/user',None))
            self.assertNotIn('fixture_token',repr(restored))
        with patch.object(g,'_request',return_value=({'login':'other','id':1},'hash')):
            with self.assertRaises(ValueError):g.restore_session(approved=True,backend=store)
        self.assertTrue(g.forget_session(approved=True,backend=store))
        self.assertIsNone(g.restore_session(approved=True,backend=store))
    def test_saved_identity_retries_transport_only_and_preserves_grant(self):
        from deepthort_local import github_oauth as g
        from unittest.mock import patch
        import ssl,time
        class Store:
            def __init__(self):self.data={}
            def get(self,k):return self.data.get(k)
            def put(self,k,v):self.data[k]=v
        store=Store()
        session=Session('example',42,time.monotonic()+900,'fixture_token')
        g.save_session(session,approved=True,backend=store)
        previous=dict(store.data);waits=[]
        with patch.object(g,'_request',side_effect=[TimeoutError('offline'),
                ConnectionResetError('reset'),({'login':'example','id':42},'hash')]) as request:
            restored=g.restore_session(approved=True,backend=store,wait=waits.append)
            self.assertEqual(restored.token(),'fixture_token')
            self.assertEqual(request.call_count,3)
            self.assertTrue(all(c.args[:3]==('GET','/user',None) for c in request.call_args_list))
        self.assertEqual(waits,[1,1,1])
        self.assertEqual(store.data,previous)
        for failure in (ValueError('Provider refused'),ssl.SSLCertVerificationError('Invalid certificate'),
                        PermissionError('Network refused')):
            with patch.object(g,'_request',side_effect=failure) as request:
                with self.assertRaises(type(failure)):
                    g.restore_session(approved=True,backend=store,wait=lambda _:self.fail('Unexpected retry'))
                request.assert_called_once()
            self.assertEqual(store.data,previous)
        with patch.object(g,'_request',side_effect=TimeoutError('offline')) as request:
            with self.assertRaises(g.SavedSessionDeferred):
                g.restore_session(approved=True,backend=store,wait=lambda _:None)
            self.assertEqual(request.call_count,3)
        stopped=[]
        with patch.object(g,'_request',side_effect=TimeoutError('offline')) as request:
            with self.assertRaisesRegex(ValueError,'cancelled'):
                g.restore_session(lambda:bool(stopped),approved=True,backend=store,wait=stopped.append)
            request.assert_called_once()
        self.assertEqual(store.data,previous)

    def test_explicit_repository_scope(self):
        f=Fixture('repo,read:user')
        s=connect('fixtureclient',f.codes.append,lambda:False,approved=True,repository_access=True,resolver=resolver,connection=f.connection,clock=f.clock,wait=f.wait)
        self.assertTrue(s.repository_access)
