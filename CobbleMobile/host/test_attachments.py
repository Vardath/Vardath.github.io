"""Paired file transfer into original Cobble chat; synthetic file bytes only."""
import hashlib,json,sqlite3,struct,unittest
from contextlib import closing
from pathlib import Path
from test_shared_chat import SharedChat
from deepthort_local.mobile_controller import MobileController
from deepthort_local.mobile_attachments import MAX_FILE

class AttachmentTests(SharedChat):
    def setUp(self):
        super().setUp()
        # A genuine one-pixel PNG, PDF header fixture and UTF-8 notes.
        import base64
        self.png=base64.b64decode('iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+aR28AAAAASUVORK5CYII=')

    def payload(self,ident,name,mime,body,**change):
        data=dict(project=self.token,thread=self.chat,file_id=ident,name=name,mime=mime,
                  digest=hashlib.sha256(body).hexdigest(),size=len(body),**{})
        data.update(change);meta=json.dumps(data).encode('utf-8')
        return struct.pack('>I',len(meta))+meta+body
    def upload(self,ident,name,mime,body,**change):
        return self.host.shared_upload(self.device,self.payload(ident,name,mime,body,**change))
    def attach(self,key,ids,**change):
        data=dict(project=self.token,thread=self.chat,request_id=key,prompt='Please examine these attachments',kind='chat',files=ids)
        data.update(change);return self.host.shared_submit(self.device,data)
    def test_screenshot_document_text_original_store_and_retry_restart(self):
        sources=[('1'*32,'Screenshot.png','image/png',self.png),
                 ('2'*32,'Excerpt.pdf','application/pdf',b'%PDF-1.4\n% synthetic parser-header only\n%%EOF'),
                 ('3'*32,'Notes.txt','text/plain','Original notes — eight'.encode())]
        for file_id,name,mime,body in sources:
            expected=self.upload(file_id,name,mime,body)
            self.assertEqual(expected,self.upload(file_id,name,mime,body))
            self.assertEqual(expected['digest'],hashlib.sha256(body).hexdigest())
        key='4'*32;ids=[x[0] for x in sources]
        self.attach(key,ids)
        self.assertEqual(self.app.conversations.thread(self.chat),[])
        # Server restart before claim: the durable upload and pending receipt survive.
        self.controller.stop();self.controller=MobileController(self.app,self.private,'127.0.0.1',self.p1,port=0)
        self.host=self.controller.bridge;self.controller.tick()
        rows=self.app.conversations.thread(self.chat);self.assertEqual(len(rows),1)
        paths=[Path(p) for p in json.loads(rows[0]['attachments'])]
        self.assertEqual([p.name for p in paths],[x[1] for x in sources])
        self.assertEqual([p.read_bytes() for p in paths],[x[3] for x in sources])
        self.assertEqual(self.history()['exchanges'][0]['attachments'],[p.name for p in paths])
        self.assertEqual(self.app.input,'unsent desktop draft')
        self.attach(key,list(reversed(ids)));self.controller.tick()
        self.assertEqual(len(self.app.conversations.thread(self.chat)),1)
        with self.assertRaises(ValueError):self.attach(key,ids[:2])
        with self.assertRaises(PermissionError):self.attach('5'*32,ids)
        with closing(sqlite3.connect(self.host.db)) as db,db:
            self.assertEqual(db.execute('SELECT count(*) FROM mobile_uploads WHERE body IS NOT NULL').fetchone()[0],0)
        self.host.revoke_all()
        with self.assertRaises(PermissionError):self.attach(key,ids)
        self.assertTrue(all(p.is_file() for p in paths)) # original owner history persists
    def test_real_signed_https_upload_and_replay(self):
        import ssl,urllib.request,urllib.error,time,secrets
        from cryptography.hazmat.primitives import hashes
        from cryptography.hazmat.primitives.asymmetric import ec
        from bridge import b64,sha
        self.host.start()
        path='/shared-upload';body=self.payload('9'*32,'Screenshot.png','image/png',self.png)
        stamp=str(int(time.time()));nonce=b64(secrets.token_bytes(32))
        signed=('POST\n'+path+'\n'+self.device+'\n'+stamp+'\n'+nonce+'\n'+sha(body)).encode('ascii')
        sig=b64(self.keys[self.device].sign(signed,ec.ECDSA(hashes.SHA256())))
        labels={'X-Cobble-Device':self.device,'X-Cobble-Time':stamp,'X-Cobble-Nonce':nonce,
            'X-Cobble-Signature':sig,'Content-Type':'application/octet-stream'}
        context=ssl.create_default_context(cafile=str(self.host.cert))
        url='https://127.0.0.1:'+str(self.host.port)+path
        def send(headers,raw):
            with urllib.request.urlopen(urllib.request.Request(url,data=raw,headers=headers),context=context,timeout=10) as response:
                return json.loads(response.read())
        self.assertEqual(send(labels,body)['digest'],sha(self.png))
        with self.assertRaises(urllib.error.HTTPError) as exc:send(labels,body)
        self.assertEqual(exc.exception.code,403)
        with self.assertRaises(urllib.error.HTTPError) as exc:send({},body)
        self.assertEqual(exc.exception.code,403)
        # Fresh nonce but stale signature must not authenticate changed bytes.
        with self.assertRaises(urllib.error.HTTPError) as exc:send(dict(labels,**{'X-Cobble-Nonce':b64(secrets.token_bytes(32))}),body+b'x')
        self.assertEqual(exc.exception.code,403)
        self.host.revoke_all()
        with self.assertRaises(urllib.error.HTTPError) as exc:send(labels,body)
        self.assertEqual(exc.exception.code,403)
    def test_failed_materialization_cleans_only_own_unlinked_stage(self):
        first,second,key='a'*32,'b'*32,'c'*32
        self.upload(first,'First.txt','text/plain',b'owned bytes')
        self.upload(second,'Second.txt','text/plain',b'other bytes')
        self.attach(key,[first,second])
        root=self.private/'attachments'/self.device
        # An unexpected replaced local path makes the second file fail; only
        # the first exact staged file may be deleted, never the altered path.
        bad=root/second/'Second.txt';bad.parent.mkdir(parents=True)
        bad.write_bytes(b'changed by local owner')
        self.controller.tick()
        self.assertEqual(self.host.shared_result(self.device,{'project':self.token,'request_id':key})['state'],'failed')
        self.assertTrue((root/first/'First.txt').is_file())
        self.host.cleanup_failed_uploads()
        self.assertFalse((root/first/'First.txt').exists())
        self.assertEqual(bad.read_bytes(),b'changed by local owner')
        self.assertEqual(self.app.conversations.thread(self.chat),[])

    def test_cleanup_preserves_original_mobile_receipt_and_desktop_reference(self):
        first,second,key='a'*32,'b'*32,'c'*32
        self.upload(first,'First.txt','text/plain',b'owned bytes')
        self.upload(second,'Second.txt','text/plain',b'other bytes')
        self.attach(key,[first,second]);self.controller.tick()
        row=self.app.conversations.thread(self.chat)[0]
        paths=[Path(p) for p in json.loads(row['attachments'])]
        # Transport link is lost but the original durable receipt is retained.
        with closing(sqlite3.connect(self.host.db)) as db,db:
            db.execute('UPDATE shared_requests SET original_id=NULL WHERE device=? AND request_key=?',(self.device,key))
        self.host.revoke_all()
        self.assertEqual([p.read_bytes() for p in paths],[b'owned bytes',b'other bytes'])

    def test_cleanup_preserves_direct_desktop_attachment_reference(self):
        ident,key='a'*32,'c'*32;body=b'original owner reference'
        self.upload(ident,'Reference.txt','text/plain',body)
        self.attach(key,[ident])
        path=self.private/'attachments'/self.device/ident/'Reference.txt'
        path.parent.mkdir(parents=True);path.write_bytes(body)
        # The original desktop independently and explicitly attached this exact
        # private path before a mobile submission failure. Never erase it.
        self.app.conversations.submit(self.chat,self.p1,'chat','Owner attached file',attachments=[str(path)])
        with closing(sqlite3.connect(self.host.db)) as db,db:
            db.execute("UPDATE shared_requests SET error='fixture failure' WHERE device=? AND request_key=?",(self.device,key))
        self.host.cleanup_failed_uploads()
        self.assertEqual(path.read_bytes(),body)

    def test_scope_filename_type_size_digest_and_revocation(self):
        i='6'*32
        for name,mime,body in [('../bad.txt','text/plain',b'x'),('C:bad.txt','text/plain',b'x'),
            ('CON.txt','text/plain',b'x'),('x.exe','application/octet-stream',b'MZ'),
            ('x.png','image/png',b'MZ'),('x.txt','text/plain',b'\0x'),
            ('x.png','application/pdf',self.png),('x.txt','text/plain',b'x'*(MAX_FILE+1))]:
            with self.assertRaises(ValueError):self.upload(i,name,mime,body)
        with self.assertRaises(ValueError):self.upload(i,'good.txt','text/plain',b'x',digest='0'*64)
        with self.assertRaises(PermissionError):self.upload(i,'good.txt','text/plain',b'x',project=self.other_token)
        with self.assertRaises(PermissionError):self.upload(i,'good.txt','text/plain',b'x',thread=self.other)
        self.upload(i,'good.txt','text/plain',b'x')
        with self.assertRaises(ValueError):self.upload(i,'good.txt','text/plain',b'y')
        with self.assertRaises(PermissionError):self.attach('7'*32,[i],thread=self.other)
        self.host.revoke_all()
        with closing(sqlite3.connect(self.host.db)) as db,db:
            self.assertEqual(db.execute('SELECT count(*) FROM mobile_uploads').fetchone()[0],0)
        with self.assertRaises(PermissionError):self.upload(i,'good.txt','text/plain',b'x')


    def test_ordinary_mobile_media_receipt_epoch_survives_restart_not_repair(self):
        from desktop_app import DeepThorTDesktop
        from cryptography.hazmat.primitives import serialization
        from bridge import b64
        from types import SimpleNamespace
        file_id='1'*32;key='2'*32
        self.upload(file_id,'Picture.png','image/png',self.png)
        self.attach(key,[file_id],prompt='Describe the attached picture.')
        self.controller.tick()
        row=self.app.conversations.get(self.host.shared_result(self.device,{'project':self.token,'request_id':key})['request'])
        ui=SimpleNamespace(conversations=self.app.conversations,_mobile_controller=self.controller)
        self.assertTrue(DeepThorTDesktop._mobile_attachment_authorized(ui,row))
        self.assertTrue(self.host.attachment_request_scope(row))
        with self.assertRaises(PermissionError):self.host.attachment_reply_scope(row)
        # The already accepted original file is retained, but the revoked
        # request cannot begin a delayed model action or deliver new output.
        self.host.revoke_all()
        self.assertFalse(DeepThorTDesktop._mobile_attachment_authorized(ui,row))
        pub=self.keys[self.device].public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
        self.host.pair({'public_key':b64(pub),'code':self.host.new_code([self.p1])})
        self.assertFalse(DeepThorTDesktop._mobile_attachment_authorized(ui,row))
        self.assertEqual(Path(json.loads(row['attachments'])[0]).read_bytes(),self.png)
        with self.assertRaises(PermissionError):self.attach(key,[file_id],prompt=row['prompt'])

    def test_bounded_mobile_attachment_foreground_receipt_scope_and_revocation(self):
        from deepthort_local.chat_capabilities import interactive_attachment_packet
        file_id='1'*32;key='2'*32
        self.upload(file_id,'Owned.txt','text/plain',b'Marker: Eight lanterns')
        self.attach(key,[file_id],prompt='What does the attached note say?')
        self.controller.tick()
        receipt=self.host.shared_result(self.device,{'project':self.token,'request_id':key})
        row=self.app.conversations.get(receipt['request'])
        self.assertFalse(self.app.conversations.discussion_chat(row['id']))
        self.assertTrue(self.host.attachment_reply_scope(row))
        view=self.app.project_queue.snapshot()
        pending=self.controller.next_discussion(view)
        self.assertEqual(pending['id'],row['id'])
        self.assertTrue(pending['mobile_discussion'])
        self.assertIn('Marker: Eight lanterns',interactive_attachment_packet(row['prompt'],json.loads(row['attachments'])))
        self.assertEqual(self.app.current_chat,'untouched desktop selection')
        self.assertEqual(self.app.input,'unsent desktop draft')
        with self.assertRaises(PermissionError):self.host.attachment_reply_scope(dict(row,project=self.p2))
        with self.assertRaises(PermissionError):self.host.attachment_reply_scope(dict(row,attachments='[]'))
        self.host.revoke_all()
        with self.assertRaises(PermissionError):self.host.attachment_reply_scope(row)
        self.assertIsNone(self.controller.next_discussion(view))
        self.assertEqual(Path(json.loads(row['attachments'])[0]).read_bytes(),b'Marker: Eight lanterns')
        # Re-pairing the same public key with the same grant must not
        # resurrect the previously revoked foreground request.
        from cryptography.hazmat.primitives import serialization
        from bridge import b64
        pub=self.keys[self.device].public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
        self.assertEqual(self.host.pair({'public_key':b64(pub),'code':self.host.new_code([self.p1])})['device'],self.device)
        with self.assertRaises(PermissionError):self.host.attachment_reply_scope(row)
        with self.assertRaises(PermissionError):self.attach(key,[file_id],prompt=row['prompt'])
        self.assertIsNone(self.controller.next_discussion(view))
        self.assertEqual(self.app.conversations.get(row['id'])['state'],'cancelled')
        self.assertEqual(Path(json.loads(row['attachments'])[0]).read_bytes(),b'Marker: Eight lanterns')


if __name__=='__main__':unittest.main()
