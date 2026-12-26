import tempfile,unittest,wave
from pathlib import Path
import test_song_extension_owner_wav_intake as test_wav_intake
from deepthort_local.verified_music.extension_request import recognize
from deepthort_local.verified_music.wav_intake import capture,_hash,_inspect
from deepthort_local.verified_music.exact_prefix_assembly import assemble
class TestAssembly(unittest.TestCase):
    def setUp(self):
        self.f=test_wav_intake.TestIntake();self.f.setUp();self.addCleanup(self.f.tearDown)
        self.source,self.r=capture(self.f.state,self.f.r,recognize)
        self.segment=self.f.root/'new-original.wav'
        with wave.open(str(self.segment),'wb') as f:
            f.setparams((1,2,8000,8000,'NONE','not compressed'));f.writeframes(b'\x01\x02'*8000)
        self.s=dict(provenance='cobble-original-new-segment',native_generation_verified=True,sha256=_hash(self.segment),audio=_inspect(self.segment))
        self.out=self.f.root/'extended.wav'
    def run_assembly(self,**kw):
        return assemble(self.source,self.r,self.segment,self.s,self.out,**kw)
    def test_exact_prefix_and_append(self):
        result=self.run_assembly();self.assertEqual(result['frames'],16000);self.assertEqual(result['seconds'],2);self.assertTrue(result['source_prefix_verified'])
        with wave.open(str(self.out),'rb') as f:actual=f.readframes(16000)
        with wave.open(str(self.source),'rb') as f:a=f.readframes(8000)
        with wave.open(str(self.segment),'rb') as f:b=f.readframes(8000)
        self.assertEqual(actual,a+b);self.assertEqual(_hash(self.source),self.r['sha256'])
        self.assertEqual(self.run_assembly(),result)
    def test_no_overwrite(self):
        self.out.write_bytes(b'other file')
        with self.assertRaises(ValueError):self.run_assembly()
        self.assertEqual(self.out.read_bytes(),b'other file')
    def test_source_tamper(self):
        x=bytearray(self.source.read_bytes());x[-1]^=1;self.source.write_bytes(x)
        with self.assertRaises(ValueError):self.run_assembly()
        self.assertFalse(self.out.exists())
    def test_new_segment_tamper(self):
        x=bytearray(self.segment.read_bytes());x[-1]^=1;self.segment.write_bytes(x)
        with self.assertRaises(ValueError):self.run_assembly()
        self.assertFalse(self.out.exists())
    def test_unverified_segment(self):
        self.s['native_generation_verified']=False
        with self.assertRaises(ValueError):self.run_assembly()
    def test_copy_of_original_is_not_new_segment(self):
        self.segment.write_bytes(self.source.read_bytes())
        self.s.update(sha256=_hash(self.segment),audio=_inspect(self.segment))
        with self.assertRaisesRegex(ValueError,'replay the complete original'):self.run_assembly()
    def test_wrong_duration(self):
        self.r['target_frames']=16001
        with self.assertRaises(ValueError):self.run_assembly()
    def test_cancel(self):
        with self.assertRaises(InterruptedError):self.run_assembly(cancel=lambda:True)
        self.assertFalse(self.out.exists())
    def test_cancel_midstream(self):
        counter=[0]
        def cancel():
            counter[0]+=1;return counter[0]>=3
        with self.assertRaises(InterruptedError):self.run_assembly(cancel=cancel)
        self.assertFalse(self.out.exists());self.assertFalse(list(self.out.parent.glob('assembly-*')))
        self.assertEqual(self.run_assembly()['frames'],16000)
    def test_format_mismatch(self):
        with wave.open(str(self.segment),'wb') as f:
            f.setparams((2,2,8000,8000,'NONE','not compressed'));f.writeframes(b'\x01\x02\x03\x04'*8000)
        self.s.update(sha256=_hash(self.segment),audio=_inspect(self.segment))
        with self.assertRaisesRegex(ValueError,'format'):self.run_assembly()
    def test_source_cannot_be_output(self):
        self.out=self.source
        with self.assertRaises(ValueError):self.run_assembly()
    def test_symlink_output(self):
        self.out.symlink_to(self.segment)
        with self.assertRaises(ValueError):self.run_assembly()
    def test_existing_output_tampered(self):
        self.run_assembly();raw=bytearray(self.out.read_bytes());raw[-1]^=1;self.out.write_bytes(raw)
        with self.assertRaisesRegex(ValueError,'span mismatch'):self.run_assembly()
        self.assertEqual(self.out.read_bytes(),raw)
if __name__=='__main__':unittest.main()
