import shutil
from struct import pack
import wave
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from cobble.speech_local import SAMPLE_RATE,active_audio_seconds,narrate,samples

FFMPEG=shutil.which('ffmpeg')
SUPPORT=sys.platform=='win32' or bool(FFMPEG and 'Synthesize voice from text' in subprocess.check_output(
    [FFMPEG,'-hide_banner','-filters'],text=True))

class ActiveAudio(unittest.TestCase):
    def test_valid_wav_duration_does_not_count_padded_or_near_silent_samples(self):
        with TemporaryDirectory() as folder:
            target=Path(folder)/'padded.wav'
            with wave.open(str(target),'wb') as sound:
                sound.setparams((1,2,SAMPLE_RATE,0,'NONE','not compressed'))
                sound.writeframes(pack('<hh',1200,-1200)*(SAMPLE_RATE//8))
                sound.writeframes(pack('<hh',25,-25)*(3*SAMPLE_RATE//2))
                sound.writeframes(b'\0\0'*SAMPLE_RATE*3+pack('<h',80)*40)
            self.assertGreater(samples(target)/SAMPLE_RATE,6)
            self.assertAlmostEqual(active_audio_seconds(target),.26,delta=.001)


@unittest.skipUnless(SUPPORT,'No supported local speech backend in this environment')
class SpeechLocal(unittest.TestCase):
    def test_synthetic_voice_writes_real_repeatable_audio(self):
        with TemporaryDirectory() as folder:
            path=Path(folder)
            (path/'script.txt').write_text('Here is the first scene.\n\nThis is a different ending.')
            first=narrate(path,'script.txt','voice.wav')
            second=narrate(path,'script.txt','voice-reopened.wav')
            self.assertEqual(first['speech_backend'],'sapi' if sys.platform=='win32' else 'flite')
            self.assertEqual((first['segments'],second['reused_segments']),(2,2))
            self.assertGreater(first['actual_seconds'],1)
            self.assertEqual(first['sha256'],second['sha256'])
            self.assertGreater(samples(path/'voice.wav'),16000)

    def test_chat_narration_returns_a_verified_scoped_file(self):
        import json
        from cobble.state import State
        with TemporaryDirectory() as folder:
            path=Path(folder)
            source=path/'script with spaces.txt'
            source.write_text('Cobble finished this narration on the local computer.',encoding='utf-8')
            state=path/'state.sqlite'
            result=subprocess.run([
                sys.executable,'-m','cobble','--state',str(state),'--workspace',str(path),
                '--ask','Narrate "script with spaces.txt" to "voice recording.wav".'
            ],capture_output=True,text=True,check=True,timeout=30)
            self.assertIn('Job #1 will narrate',json.loads(result.stdout)['response'])
            with State(state).db() as db:
                job=db.execute('SELECT state,saved,planned,detail FROM work').fetchone()
                self.assertEqual(tuple(job)[:3],('complete',1,1),str(tuple(job)))
                self.assertIn('voice recording.wav',job['detail'])
            self.assertGreater(samples(path/'voice recording.wav'),16000)

    def test_chat_no_overwrite_even_on_case_insensitive_windows(self):
        from cobble.media_work import MediaWorker
        from cobble.state import State
        with TemporaryDirectory() as folder:
            path=Path(folder)
            (path/'script.txt').write_text('Fixture.',encoding='utf-8')
            already=path/'approved.wav'
            already.write_bytes(b'do not overwrite')
            state=State(path/'state.sqlite')
            worker=MediaWorker(state,'project','chat',path)
            try:
                output='APPROVED.wav' if sys.platform=='win32' else 'approved.wav'
                self.assertIn('will not be overwritten',
                              worker.enqueue(f'Narrate script.txt to {output}.'))
                self.assertFalse(state.list_work('project','chat'))
                self.assertEqual(already.read_bytes(),b'do not overwrite')
            finally:
                worker.close()
