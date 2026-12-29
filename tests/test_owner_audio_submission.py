"""Actual ConversationStore transaction/worker binding contracts (local synthetic fixture only)."""
import json,tempfile,unittest,wave
from pathlib import Path
from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.verified_music.wav_intake import _hash
class OwnerAudioSubmission(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.state=Path(self.tmp.name)
        self.store=ConversationStore(self.state/'conversations.sqlite3')
        self.audio=self.state/'owner.wav'
        self.write()
        self.prompt='Extend this attached song to 2 seconds'
        self.key='a'*64+':'+'b'*32
    def write(self,n=8000):
        with wave.open(str(self.audio),'wb') as f:
            f.setparams((1,2,8000,n,'NONE','not compressed'));f.writeframes(b'\x11\x12'*n)
    def submit(self,**kwargs):
        fields=dict(attachments=[str(self.audio)],owner_audio_capture=True)
        fields.update(kwargs)
        return self.store.submit('chat','project','chat',self.prompt,**fields)
    def run_request(self,id):
        self.assertTrue(self.store.change(id,'running','test',allowed=('pending',)))
        return self.store.get(id)
    def test_authorized_current_row_and_exact_snapshot(self):
        original=self.audio.read_bytes()
        id=self.submit()
        request=self.run_request(id)
        self.write(9000)
        snap,receipt=self.store.verified_attached_song(request)
        self.assertEqual(snap.read_bytes(),original)
        self.assertEqual(receipt['target_frames'],16000)
        self.assertNotEqual(snap,self.audio)
        self.assertEqual(receipt['sha256'],_hash(snap))
        self.assertNotEqual(self.audio.read_bytes(),original)
    def test_no_capture_without_explicit_marker(self):
        id=self.submit(owner_audio_capture=False)
        request=self.run_request(id)
        with self.assertRaisesRegex(ValueError,'No trusted submission-time'):
            self.store.verified_attached_song(request)
        self.assertFalse((self.state/'attached-audio-intake').exists())
    def test_mobile_replay_does_not_resnapshot(self):
        id=self.submit(mobile_key=self.key);self.write(9000)
        self.assertEqual(self.submit(mobile_key=self.key),id)
        self.audio.unlink()
        self.assertEqual(self.submit(mobile_key=self.key),id)
        with self.assertRaises(ValueError):self.submit(mobile_key=self.key,owner_audio_capture=False)
        request=self.run_request(id)
        _,r=self.store.verified_attached_song(request)
        self.assertEqual(r['audio']['frames'],8000)
    def test_failed_capture_rolls_back_binding(self):
        self.audio.write_bytes(b'not a WAV')
        with self.assertRaises(ValueError):self.submit(mobile_key=self.key)
        with self.store._db() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM conversation_requests').fetchone()[0],0)
            self.assertEqual(db.execute('SELECT count(*) FROM mobile_request_receipts').fetchone()[0],0)
        self.write()
        self.run_request(self.submit(mobile_key=self.key))
    def test_cancel_and_restart_state_reject(self):
        id=self.submit();request=self.run_request(id)
        self.assertTrue(self.store.change(id,'cancelled','cancelled',allowed=('running',)))
        with self.assertRaises(ValueError):self.store.verified_attached_song(request)
    def test_link_never_becomes_approved_audio(self):
        p=self.state/'alias.wav';p.symlink_to(self.audio)
        with self.assertRaises(ValueError):self.submit(attachments=[str(p)])
        with self.store._db() as db:
            self.assertEqual(db.execute('SELECT count(*) FROM conversation_requests').fetchone()[0],0)
    def test_prohibited_scope_or_background_mode(self):
        for kwargs in ({'independent':True},{'semantic_owner':True},{'discussion':True},{'source_job_id':1},{'retry_of':1}):
            with self.subTest(kwargs=kwargs),self.assertRaises(ValueError):self.submit(**kwargs)
    def test_active_row_identity_not_prompt_claim(self):
        request=self.run_request(self.submit())
        for name in ('project','chat_id','prompt'):
            with self.subTest(name=name),self.assertRaises(ValueError):
                self.store.verified_attached_song({**request,name:'Other'})
    def test_no_file_read_if_no_explicit_source_attached(self):
        self.prompt='Extend my original song to 2 seconds';self.audio.unlink()
        with self.assertRaisesRegex(ValueError,'explicitly as the source'):self.submit()
if __name__=='__main__':unittest.main()
