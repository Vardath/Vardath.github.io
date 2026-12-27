import math, tempfile, unittest, wave, struct
from pathlib import Path
from unittest.mock import patch
from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.verified_music.attached_extension_production import broad_profile, _scope_child, run
from deepthort_local import long_music as c

class ProductionScope(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.store=ConversationStore(self.root/'store.sqlite3')
        self.source=self.root/'owner.wav'
        with wave.open(str(self.source),'wb') as w:
            w.setparams((2,2,c.RATE,c.RATE,'NONE','not compressed'))
            w.writeframes(b''.join(struct.pack('<hh',x,x) for i in range(c.RATE)
                for x in [int(8000*math.sin(2*math.pi*397*i/c.RATE))]))
        self.request_id=self.store.submit('chat','project','chat','Extend this attached song to 2 seconds',
                                attachments=[str(self.source)],owner_audio_capture=True)
        self.assertTrue(self.store.change(self.request_id,'running','test',allowed=('pending',)))
        self.request=self.store.get(self.request_id)
        self.snap,self.receipt=self.store.verified_attached_song(self.request)
    def test_profile_not_melodic_or_transcription(self):
        p=broad_profile(self.snap)
        self.assertEqual(set(p),{'rms_dbfs','peak_dbfs','mean_zero_crossings_per_frame'})
        self.assertLess(p['peak_dbfs'],0)
    def test_child_only_original_composition_and_exact_duration(self):
        p=broad_profile(self.snap)
        root,binding,child=_scope_child(self.root,self.request,self.receipt,p,1)
        self.assertEqual(c.requested_song_seconds(child['prompt']),1)
        self.assertEqual(child['attachments'],[])
        self.assertNotIn(str(self.source),child['prompt'])
        self.assertIn('Do not transcribe or reproduce',child['prompt'])
        self.assertEqual(_scope_child(self.root,self.request,self.receipt,p,1)[0],root)
        self.assertEqual(self.store.get(self.request_id)['prompt'],self.request['prompt'])
        alternate={**self.receipt,'sha256':'0'*64}
        self.assertNotEqual(_scope_child(self.root,self.request,alternate,p,1)[0],root)
    def test_instrumental_child_does_not_acquire_lyric_dictionary(self):
        profile=broad_profile(self.snap)
        root,_,child=_scope_child(self.root,self.request,self.receipt,profile,1)
        # Exercise the actual composer through its vocal dispatch. Stop at the
        # subsequent export-format boundary; this is not a mocked music pass.
        with patch('deepthort_local.lyric_singing.ensure_dictionary',
                   side_effect=AssertionError('Instrumental child requested singing')) as dictionary, patch(
                   'deepthort_local.media_exports.requested_formats',
                   side_effect=ValueError('Reached instrumental format dispatch')) as formats:
            with self.assertRaisesRegex(ValueError,'Reached instrumental format dispatch'):
                c.produce(root,child,None,None,review=None,cancelled=lambda:False,stage=lambda _:None)
            dictionary.assert_not_called()
            formats.assert_called_once_with(child['prompt'],'audio')

    def test_cancelled_never_calls_native_production(self):
        with patch.object(c,'produce') as producer, self.assertRaisesRegex(ValueError,'cancelled'):
            run(self.root,self.store,self.request,None,None,review=None,cancelled=lambda:True,stage=lambda _:None)
        producer.assert_not_called()
    def test_native_producer_not_called_for_untrusted_row(self):
        with patch.object(c,'produce') as producer, self.assertRaises(ValueError):
            run(self.root,self.store,{**self.request,'project':'unrelated'},None,None,review=None,cancelled=lambda:False,stage=lambda _:None)
        producer.assert_not_called()
    def test_actual_adapter_routes_attached_source_only(self):
        from deepthort_local.verified_music.conversation_adapter import produce_extension
        with patch('deepthort_local.verified_music.attached_extension_production.run',return_value='verified route') as attached, patch('deepthort_local.verified_music.conversation_adapter.resolve_completed_original') as other:
            result=produce_extension(self.root,self.store,self.request,None,None,review=None,cancelled=lambda:False,stage=lambda _:None)
        self.assertEqual(result,'verified route')
        attached.assert_called_once();other.assert_not_called()
    def test_unverified_native_result_cannot_enter_assembly(self):
        original=self.snap.read_bytes()
        with patch.object(c,'produce',return_value='Pretended success') as producer,self.assertRaises(OSError):
            run(self.root,self.store,self.request,None,None,review=lambda p,f:{'accepted':True},cancelled=lambda:False,stage=lambda _:None)
        producer.assert_called_once()
        self.assertFalse(list((self.root/'attached-audio-extensions').rglob('extended.wav')))
        self.assertEqual(self.snap.read_bytes(),original)
if __name__=='__main__':unittest.main()
