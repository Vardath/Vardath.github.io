import shutil
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from cobble.speech_local import narrate,samples

FFMPEG=shutil.which('ffmpeg')
SUPPORT=sys.platform=='win32' or bool(FFMPEG and 'Synthesize voice from text' in subprocess.check_output(
    [FFMPEG,'-hide_banner','-filters'],text=True))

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
