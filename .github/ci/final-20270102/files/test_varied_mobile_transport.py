"""Real local transport and attachment-store controls, not Windows UI proof."""
import json, secrets, ssl, tempfile, time, urllib.request, urllib.error, unittest, sqlite3
from contextlib import closing
from pathlib import Path
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from deepthort_local.mobile_transport import MobileBridge,b64,sha
from deepthort_local import mobile_attachments as files

class AlternateMobileTransport(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.bridge=MobileBridge(Path(self.temp.name)/'owned','127.0.0.1',port=0)
        self.bridge.start()
        self.addCleanup(self.bridge.stop)
        self.url='https://127.0.0.1:'+str(self.bridge.port)
        self.ctx=ssl.create_default_context(cafile=str(self.bridge.cert))
        self.key=ec.generate_private_key(ec.SECP256R1())
        self.pub=self.key.public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
        self.project='museum archive';self.thread='exhibit list'
        self.code=self.bridge.new_code([self.project])
        self.device=self.post('/pair',json.dumps({'code':self.code,'public_key':b64(self.pub)}).encode())['device']
    def post(self,path,raw,headers=None):
        req=urllib.request.Request(self.url+path,data=raw,headers=headers or {'Content-Type':'application/json'},method='POST')
        with urllib.request.urlopen(req,context=self.ctx,timeout=5) as response:
            return json.load(response)
    def signed(self,path,body,offset=0):
        stamp=str(int(time.time())+offset);nonce=b64(secrets.token_bytes(32))
        packet=('POST\n'+path+'\n'+self.device+'\n'+stamp+'\n'+nonce+'\n'+sha(body)).encode('ascii')
        return {'Content-Type':'application/json','X-Cobble-Device':self.device,'X-Cobble-Time':stamp,
                'X-Cobble-Nonce':nonce,'X-Cobble-Signature':b64(self.key.sign(packet,ec.ECDSA(hashes.SHA256())))}
    def test_signed_history_replay_body_tamper_expiry_revoke(self):
        body=b'{}';h=self.signed('/history',body)
        self.assertEqual(self.post('/history',body,h),{'messages':[]})
        with self.assertRaises(urllib.error.HTTPError) as e:self.post('/history',body,h)
        self.assertEqual(e.exception.code,403)
        with self.assertRaises(urllib.error.HTTPError) as e:self.post('/history',b'{"changed":true}',self.signed('/history',body))
        self.assertEqual(e.exception.code,403)
        with self.assertRaises(urllib.error.HTTPError) as e:self.post('/history',body,self.signed('/history',body,offset=-120))
        self.assertEqual(e.exception.code,403)
        self.bridge.revoke_all()
        with self.assertRaises(urllib.error.HTTPError) as e:self.post('/history',body,self.signed('/history',body))
        self.assertEqual(e.exception.code,403)
    def test_attachment_content_and_scope_conflict(self):
        body=b'Museum exhibit label: AMBER-624.'
        ident='9'*32
        def meta(name,raw,mime='text/plain'):
            return dict(project=sha(self.project.encode()),thread=self.thread,file_id=ident,name=name,mime=mime,digest=sha(raw),size=len(raw))
        with closing(sqlite3.connect(self.bridge.db)) as db,db:
            self.assertEqual(files.stage(db,self.device,self.project,meta('Label.txt',body),body)['digest'],sha(body))
            self.assertEqual(files.stage(db,self.device,self.project,meta('Label.txt',body),body)['digest'],sha(body))
            with self.assertRaisesRegex(ValueError,'identity reused'):files.stage(db,self.device,self.project,meta('Label.txt',b'changed'),b'changed')
            with self.assertRaisesRegex(ValueError,'filename'):files.stage(db,self.device,self.project,meta('../escape.txt',body),body)
            with self.assertRaisesRegex(ValueError,'Image header'):files.stage(db,self.device,self.project,meta('Wrong.png',body,'image/png'),body)
            self.assertEqual(db.execute('SELECT body FROM mobile_uploads').fetchall(),[(body,)])
            files.bind(db,self.device,self.project,self.thread,'a'*32,[ident])
            with self.assertRaises(PermissionError):files.bind(db,self.device,self.project,'other thread','b'*32,[ident])
