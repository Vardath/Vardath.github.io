import ast, hashlib, io, json, tempfile, unittest, wave
from pathlib import Path
from types import SimpleNamespace
from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.mobile_controller import MobileController
from deepthort_local.mobile_attachments import validate
from deepthort_local.media_tools import classify,validate_attachment,extract_attachment
from deepthort_local.verified_music.conversation_adapter import submission_audio_capture

class AudioRoutes(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.store=ConversationStore(self.root/'conversation.sqlite3')
        self.source=self.root/'owner.wav'
        b=io.BytesIO()
        with wave.open(b,'wb') as w:
            w.setparams((1,2,8000,8000,'NONE','not compressed'))
            w.writeframes(b'\x11\x12'*8000)
        self.data=b.getvalue();self.source.write_bytes(self.data)
        self.prompt='Extend this attached song to 2 seconds'
        self.device='a'*64;self.key='b'*32
        self.app=SimpleNamespace(conversations=self.store,
          chats=SimpleNamespace(mobile_thread=lambda p,c:(p,c)==('project','chat')))
        # Test original controller submission method without an HTTP listener.
        self.ctrl=object.__new__(MobileController);self.ctrl.app=self.app
    def test_audio_class_not_text(self):
        self.assertEqual(classify(self.source),'audio')
        self.assertEqual(validate_attachment(self.source),self.source)
        with self.assertRaisesRegex(ValueError,'not a text attachment'):
            extract_attachment(self.source)
    def test_audio_picker_does_not_resolve_symlink(self):
        alias=self.root/'alias.wav';alias.symlink_to(self.source)
        with self.assertRaisesRegex(ValueError,'Linked'):
            validate_attachment(alias)
    def test_recognized_owner_source_only(self):
        self.assertTrue(submission_audio_capture(self.prompt,[str(self.source)]))
        self.assertFalse(submission_audio_capture('Please review this document',[str(self.source)]))
        self.assertFalse(submission_audio_capture('Extend my original song to 2 seconds',[]))
        for prompt,paths in [('Extend my original song to 2 seconds',[str(self.source)]),
          (self.prompt,[str(self.source),str(self.source)]),(self.prompt,['other.mp3']),
          ('Extend this attached song request #2 to 2 seconds',[str(self.source)])]:
            with self.subTest(prompt=prompt,paths=paths),self.assertRaises(ValueError):
                submission_audio_capture(prompt,paths)
    def test_mobile_wav_upload_metadata(self):
        def metadata(body,mime='audio/wav'):
            return dict(project='a'*64,thread='chat',file_id='c'*32,name='Owner.wav',
              mime=mime,digest=hashlib.sha256(body).hexdigest(),size=len(body))
        validate(metadata(self.data),self.data)
        with self.assertRaisesRegex(ValueError,'MIME'):
            validate(metadata(self.data,'image/png'),self.data)
        broken=self.data[:-2]
        with self.assertRaisesRegex(ValueError,'header'):
            validate(metadata(broken),broken)
    def test_mobile_real_submission_and_replay(self):
        def send():
            return self.ctrl.submit(self.device,self.key,self.prompt,'chat',project='project',
              chat='chat',attachments=[str(self.source)])
        ident=send()
        self.source.unlink()
        self.assertEqual(send(),ident)
        self.assertTrue(self.store.change(ident,'running','test',allowed=('pending',)))
        snap,receipt=self.store.verified_attached_song(self.store.get(ident))
        self.assertEqual(snap.read_bytes(),self.data)
        self.assertEqual(receipt['target_frames'],16000)
    def test_mobile_unknown_scope_rejected(self):
        with self.assertRaisesRegex(ValueError,'Unknown shared chat'):
            self.ctrl.submit(self.device,self.key,self.prompt,'chat',project='other',
                chat='chat',attachments=[str(self.source)])
    def test_desktop_original_handler_wires_capture(self):
        root=ast.parse(Path('desktop_app.py').read_text(encoding='utf-8'))
        candidates=[n for n in ast.walk(root) if isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)
                    and n.func.attr=='submit' and any(k.arg=='owner_audio_capture' for k in n.keywords)]
        self.assertEqual(len(candidates),1)
        self.assertTrue(any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name) and
                            n.func.id=='submission_audio_capture' for n in ast.walk(root)))

if __name__=='__main__':unittest.main()
