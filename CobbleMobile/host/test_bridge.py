import json, tempfile, unittest, time
from pathlib import Path
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import ec
from bridge import MobileBridge,b64,sha,private_ip

class BridgeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.host=MobileBridge(Path(self.tmp.name),'127.0.0.1',lambda id,p,h:'Reply '+p,0)
        self.key=ec.generate_private_key(ec.SECP256R1())
        self.pub=self.key.public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
        self.code=self.host.new_code()
    def tearDown(self):self.host.stop();self.tmp.cleanup()
    def pair(self):return self.host.pair({'code':self.code,'public_key':b64(self.pub)})['device']
    def signed(self,device,path,body):
        import secrets
        t=str(int(time.time()));n=b64(secrets.token_bytes(32))
        packet=('POST\n'+path+'\n'+device+'\n'+t+'\n'+n+'\n'+sha(body)).encode('ascii')
        return {'X-Cobble-Device':device,'X-Cobble-Time':t,'X-Cobble-Nonce':n,
                'X-Cobble-Signature':b64(self.key.sign(packet,ec.ECDSA(hashes.SHA256())))}
    def test_one_time_pair_and_replay(self):
        id=self.pair()
        with self.assertRaises(PermissionError):self.pair()
        raw=b'{}';sig=self.signed(id,'/history',raw)
        self.assertEqual(self.host.authenticate('/history',sig,raw),id)
        with self.assertRaises(PermissionError):self.host.authenticate('/history',sig,raw)
        sig=self.signed(id,'/history',raw)
        with self.assertRaises(PermissionError):self.host.authenticate('/chat',sig,raw)
    def test_revocation_and_persistent_scoped_history(self):
        id=self.pair();self.host.chat(id,{'prompt':'A story idea'})
        again=MobileBridge(Path(self.tmp.name),'127.0.0.1',lambda *x:'new')
        self.assertEqual(again.history(id)['messages'][0]['content'],'A story idea')
        self.assertEqual(again.history('different')['messages'],[])
        self.assertEqual(again.pin,self.host.pin)
        again.revoke_all()
        with self.assertRaises(PermissionError):again.authenticate('/history',self.signed(id,'/history',b'{}'),b'{}')
    def test_public_or_wildcard_addresses_rejected(self):
        for ip in ('0.0.0.0','8.8.8.8','169.254.2.3','::'):
            with self.assertRaises(ValueError):private_ip(ip)
    def test_https_actual_endpoint(self):
        import urllib.request,ssl
        self.host.start()
        ctx=ssl.create_default_context(cafile=str(self.host.cert))
        url=f'https://127.0.0.1:{self.host.port}'
        def post(path,body,headers={}):
            req=urllib.request.Request(url+path,data=body,headers=headers,method='POST')
            return json.load(urllib.request.urlopen(req,context=ctx,timeout=10))
        id=post('/pair',json.dumps({'code':self.code,'public_key':b64(self.pub)}).encode())['device']
        body=json.dumps({'prompt':'Hello Cobble'}).encode()
        self.assertEqual(post('/chat',body,self.signed(id,'/chat',body))['reply'],'Reply Hello Cobble')
        self.assertEqual(len(post('/history',b'{}',self.signed(id,'/history',b'{}'))['messages']),2)
        with self.assertRaises(urllib.error.HTTPError):post('/history',b'{}')
if __name__=='__main__':unittest.main()
