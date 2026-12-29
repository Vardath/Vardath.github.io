import math, shutil, struct, subprocess, tempfile, unittest, wave
from pathlib import Path
from deepthort_local import long_music as c
from deepthort_local.verified_music.new_segment_pcm import convert
from deepthort_local.verified_music.wav_intake import _hash
class NewSegmentConversion(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.segment=self.root/'original-new.wav'
        with wave.open(str(self.segment),'wb') as f:
            f.setparams((2,2,c.RATE,c.RATE,'NONE','not compressed'))
            f.writeframes(b''.join(struct.pack('<hh',i,i) for j in range(c.RATE)
               for i in [int(8000*math.sin(j*2*math.pi*397/c.RATE))]))
        self.sha=_hash(self.segment)
    def runner(self,cmd,folder,cancelled,seconds):
        subprocess.run(cmd,cwd=folder,check=True,capture_output=True,timeout=20)
    def call(self,a,frames,**kwargs):
        return convert(self.segment,self.root,a,frames,cancelled=kwargs.pop('cancelled',lambda:False),stage=lambda _:None,runner=self.runner,
            tools=lambda:(shutil.which('ffmpeg'),shutil.which('ffprobe')),**kwargs)
    def test_native_exact_unchanged(self):
        source={'sample_rate':c.RATE,'channels':2,'bits':16}
        self.assertEqual(self.call(source,c.RATE)[0],self.segment)
        self.assertEqual(_hash(self.segment),self.sha)
    @unittest.skipUnless(shutil.which('ffmpeg'),'local ffmpeg required; native suite must provision')
    def test_24bit_44100_mono_fractional_and_resume(self):
        source={'sample_rate':44100,'channels':1,'bits':24}
        out,a=self.call(source,32789)
        self.assertEqual((a['frames'],a['channels'],a['bits'],a['sample_rate']),(32789,1,24,44100))
        self.assertEqual(self.call(source,32789),(out,a))
        self.assertEqual(_hash(self.segment),self.sha)
        raw=bytearray(out.read_bytes());raw[65]^=1;out.write_bytes(raw)
        with self.assertRaises(ValueError):self.call(source,32789)
    @unittest.skipUnless(shutil.which('ffmpeg'),'local ffmpeg required; native suite must provision')
    def test_unsigned_8bit_odd_length(self):
        source={'sample_rate':8000,'channels':1,'bits':8}
        out,a=self.call(source,7999)
        with wave.open(str(out),'rb') as w:
            self.assertEqual(w.getnframes(),7999)
            data=w.readframes(7999)
        self.assertGreater(max(data),128);self.assertLess(min(data),128)
        self.assertEqual(out.stat().st_size,44+8000)
    @unittest.skipUnless(shutil.which('ffmpeg'),'local ffmpeg required; native suite must provision')
    def test_interrupted_publication_recovers_only_exact_rerender(self):
        source={'sample_rate':32000,'channels':2,'bits':16}
        out,a=self.call(source,30001)
        (self.root/'new-segment-conversion.json').unlink()
        self.assertEqual(self.call(source,30001),(out,a))
        (self.root/'new-segment-conversion.json').unlink()
        changed=bytearray(out.read_bytes());changed[-2]^=1;out.write_bytes(changed)
        with self.assertRaisesRegex(ValueError,'differs'):
            self.call(source,30001)
        self.assertEqual(out.read_bytes(),changed)
    def test_reject_output_longer_than_actual_native_generation(self):
        source={'sample_rate':44100,'channels':1,'bits':16}
        with self.assertRaisesRegex(ValueError,'generated duration'):
            self.call(source,44101)
    def test_cancel_no_output(self):
        source={'sample_rate':44100,'channels':2,'bits':16}
        with self.assertRaisesRegex(ValueError,'cancelled'):
            self.call(source,44100,cancelled=lambda:True)
        self.assertFalse((self.root/'new-segment.wav').exists())
if __name__=='__main__':unittest.main()
