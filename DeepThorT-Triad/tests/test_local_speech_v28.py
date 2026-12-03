import unittest
from deepthort_local.speech_probe import fixture_exercise
from deepthort_local.local_speech import choose_voice,NoVoice
class SpeechTests(unittest.TestCase):
    def test_scene_audio_receipts(self):
        self.assertEqual(fixture_exercise()['status'],'passed')
    def test_language_and_exact_voice(self):
        voices=[{'id':'us','name':'US','culture':'en-US','gender':'Male'},
                {'id':'au','name':'AU','culture':'en-AU','gender':'Female'}]
        self.assertEqual(choose_voice(voices,'Australian English')['id'],'au')
        self.assertEqual(choose_voice(voices,'English','US')['id'],'us')
        with self.assertRaises(NoVoice):choose_voice(voices,'French')
        with self.assertRaises(NoVoice):choose_voice(voices,'en-AU','US')


    def test_production_speech_waits_for_resource_recovery_without_lifetime_limit(self):
        from deepthort_local.local_speech import await_speech_headroom,MEMORY_LIMIT
        total=40*1024**3
        cap=total*80//100
        samples=[0];delays=[];notes=[]
        def sample():
            samples[0]+=1
            return (cap,total//10+MEMORY_LIMIT if samples[0]>800 else 0,total)
        await_speech_headroom(lambda:False,wait=True,notify=notes.append,
                              sample=sample,sleep=delays.append)
        self.assertEqual(samples[0],801)
        self.assertEqual(sum(delays),4000)
        self.assertEqual(len(notes),1)
        self.assertIn('completed scenes retained',notes[0])

    def test_shared_media_admission_keeps_operation_specific_reserve(self):
        from deepthort_local.local_speech import await_media_headroom
        total=40*1024**3; reserve=2*1024**3
        available=iter([total//10+reserve-1,total//10+reserve])
        delays=[];notes=[]
        await_media_headroom(None,reserve=reserve,operation='image operation',wait=True,
            sample=lambda:(total*80//100,next(available),total),sleep=delays.append,notify=notes.append)
        self.assertEqual(delays,[1]*5)
        self.assertIn('image operation waiting',notes[0])

    def test_speech_wait_respects_cancellation_and_finite_diagnostic(self):
        from deepthort_local.local_speech import await_speech_headroom
        from unittest.mock import Mock
        sample=Mock(return_value=(32*1024**3,0,40*1024**3))
        delay=Mock()
        with self.assertRaisesRegex(RuntimeError,'Insufficient foreground'):
            await_speech_headroom(None,sample=sample,sleep=delay)
        sample.assert_called_once();delay.assert_not_called()
        with self.assertRaisesRegex(ValueError,'cancelled'):
            await_speech_headroom(lambda:delay.call_count>=2,wait=True,
                                  sample=sample,sleep=delay)
        self.assertEqual(delay.call_count,2)
        bad=Mock(side_effect=RuntimeError('Missing shared job'))
        with self.assertRaisesRegex(RuntimeError,'Missing shared job'):
            await_speech_headroom(lambda:False,wait=True,sample=bad,sleep=delay)
        bad.assert_called_once()

    def test_interrupted_scene_resume_and_private_scratch_cleanup(self):
        import array,math,sys,tempfile,wave
        from pathlib import Path
        from deepthort_local.local_speech import narrate,inspect_audio
        from deepthort_local.visual_probe import scenario
        from deepthort_local.intelligence_mode_readiness import _file_guard
        request,plan=scenario()
        voice={'id':'fixture','name':'Fixture voice','culture':'en-AU','gender':'Female'}
        class Backend:
            def __init__(self):self.calls=0
            def voices(self,cancelled=None):return [voice]
            def synthesize(self,text,selected,dest,cancelled=None):
                self.calls+=1
                samples=array.array('h',(int(1000*math.sin(i*.2)) for i in range(22050)))
                if sys.byteorder!='little':samples.byteswap()
                with wave.open(str(dest),'wb') as w:
                    w.setnchannels(1);w.setsampwidth(2);w.setframerate(22050);w.writeframes(samples.tobytes())
                return inspect_audio(dest)
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);backend=Backend()
            # First scene publishes; stop at the start of scene two.
            stopped=[False]
            def stage(message):
                if 'scene 2/' in message:stopped[0]=True
            with self.assertRaises(ValueError):
                narrate(root,request,plan,backend=backend,cancelled=lambda:stopped[0],stage=stage)
            folder=next(root.glob('request-*'))
            first=folder/'scene-01'/'speech.wav'
            original=first.read_bytes()
            stale=folder/'.scene-abcdefgh';stale.mkdir();(stale/'partial.wav').write_bytes(b'incomplete')
            manifest=folder/'.narration-abcdefgh';manifest.write_text('partial')
            unrelated=folder/'.scene-user-notes';unrelated.mkdir();(unrelated/'keep.txt').write_text('retain')
            stopped[0]=False
            # A live owner excludes a second writer and cleanup.
            with _file_guard(folder/'.narration-owner.lock'):
                with self.assertRaises(RuntimeError):narrate(root,request,plan,backend=backend)
                self.assertTrue(stale.exists())
            calls=backend.calls
            result,path=narrate(root,request,plan,backend=backend)
            self.assertEqual(backend.calls-calls,2)
            self.assertEqual(first.read_bytes(),original)
            self.assertEqual(len(result['scenes']),3)
            self.assertFalse(stale.exists());self.assertFalse(manifest.exists())
            self.assertTrue((unrelated/'keep.txt').exists())
            self.assertEqual(narrate(root,request,plan,backend=backend),(result,path))
            self.assertEqual(backend.calls-calls,2)
