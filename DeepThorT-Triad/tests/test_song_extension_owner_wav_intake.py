import sys, tempfile, unittest, wave, struct, json, hashlib, os, io
from pathlib import Path
from deepthort_local.verified_music.extension_request import recognize
from deepthort_local.verified_music.wav_intake import capture,verify

class TestIntake(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.root=Path(self.tmp.name)
        self.state=self.root/'state';self.state.mkdir()
        self.path=self.root/'owner.wav'
        self.write(self.path)
        self.r={'id':7,'project':'test','chat_id':'thread','mode':'chat','prompt':'Extend this attached song to 2 seconds','attachments':json.dumps([str(self.path)])}
    def tearDown(self):self.tmp.cleanup()
    def write(self,p,frames=8000):
        with wave.open(str(p),'wb') as f:
            f.setparams((1,2,8000,frames,'NONE','not compressed'))
            f.writeframes(b''.join(struct.pack('<h',i%100) for i in range(frames)))
    def cap(self,**kw):return capture(self.state,{**self.r,**kw},recognize)
    def test_handle_identity_of_reopened_file(self):
        from deepthort_local.verified_music import wav_intake as intake
        another=self.root/'another.wav';self.write(another)
        if os.name=='nt':
            with intake._windows_open(self.path) as first, intake._windows_open(self.path) as again, intake._windows_open(another) as other:
                self.assertEqual(intake._windows_identity(first),intake._windows_identity(again))
                self.assertNotEqual(intake._windows_identity(first)[0],intake._windows_identity(other)[0])
        else:
            with self.path.open('rb') as first, self.path.open('rb') as again, another.open('rb') as other:
                self.assertEqual(intake._identity(os.fstat(first.fileno())),intake._identity(os.fstat(again.fileno())))
                self.assertNotEqual(intake._identity(os.fstat(first.fileno())),intake._identity(os.fstat(other.fileno())))
    def test_capture_rejects_concurrent_source_mutation(self):
        from deepthort_local.verified_music import wav_intake as intake
        original=self.path.read_bytes()
        if os.name=='nt':
            with self.path.open('r+b'):
                with self.assertRaises(OSError):intake._copy(self.path,io.BytesIO())
            with intake._windows_open(self.path):
                with self.assertRaises(OSError):self.path.open('r+b')
        else:
            path=self.path
            class MutatingSink(io.BytesIO):
                def write(self,block):
                    with path.open('ab') as f:f.write(b'x')
                    return super().write(block)
            with self.assertRaisesRegex(ValueError,'(?:changed|grew) during capture'):
                intake._copy(self.path,MutatingSink())
            self.path.write_bytes(original)
        output=io.BytesIO();sha,count=intake._copy(self.path,output)
        self.assertEqual(output.getvalue(),original)
        self.assertEqual((sha,count),(hashlib.sha256(original).hexdigest(),len(original)))
    def test_capture_and_repeat(self):
        p,r=self.cap()
        self.assertEqual(p.read_bytes(),self.path.read_bytes())
        self.assertEqual(r['audio']['frames'],8000)
        self.assertEqual(r['target_frames'],16000)
        self.assertEqual((p,r),self.cap())
        self.path.unlink()
        self.assertEqual((p,r),verify(self.state,self.r,recognize))
    def test_file_edit_after_capture_does_not_replace_snapshot(self):
        p,r=self.cap()
        self.write(self.path,16000)
        self.assertEqual((p,r),self.cap())
        self.assertNotEqual(p.read_bytes(),self.path.read_bytes())
    def test_distinct_scope_cannot_borrow_snapshot(self):
        self.cap()
        for key,val in [('id',8),('project','different'),('chat_id','different'),('prompt','Extend this attached song to 3 seconds')]:
            with self.subTest(key=key),self.assertRaises((ValueError,FileNotFoundError)):
                verify(self.state,{**self.r,key:val},recognize)
    def test_multiple_or_no_source_rejected(self):
        for a in ([],[str(self.path),str(self.path)]):
            with self.assertRaises(ValueError):self.cap(attachments=a)
    def test_ambiguous_prompt(self):
        for p in ('Extend my original song to 2 seconds','Extend this attached song to 2 seconds request #1','Extend this attached song to 2 seconds from https://example.com/a.wav','What is music?'):
            with self.subTest(p=p),self.assertRaises(ValueError):self.cap(prompt=p)
    def test_relative_path(self):
        with self.assertRaises(ValueError):self.cap(attachments=['owner.wav'])
    def test_unsupported_format(self):
        with self.assertRaises(ValueError):self.cap(attachments=[str(self.path.with_suffix('.mp3'))])
    def test_direct_symlink(self):
        link=self.root/'link.wav';link.symlink_to(self.path)
        with self.assertRaises(ValueError):self.cap(attachments=[str(link)])
    def test_ancestor_symlink(self):
        folder=self.root/'data';folder.mkdir();self.write(folder/'source.wav')
        link=self.root/'linked';link.symlink_to(folder,target_is_directory=True)
        with self.assertRaises(ValueError):self.cap(attachments=[str(link/'source.wav')])
    def test_wrong_duration(self):
        with self.assertRaises(ValueError):self.cap(prompt='Extend this attached song to 1 second')
    def test_fractional_duration(self):
        self.write(self.path,8001)
        _,r=self.cap()
        self.assertEqual(r['target_frames'],16000)
        _,r=self.cap(id=8,prompt='Extend this attached song by 2 seconds')
        self.assertEqual(r['target_frames'],24001)

    def test_truncated_wave(self):
        self.path.write_bytes(self.path.read_bytes()[:-2])
        with self.assertRaisesRegex(ValueError,'RIFF'):self.cap()
    def test_invalid_pcm_metadata(self):
        raw=bytearray(self.path.read_bytes());raw[32:34]=b'\x00\x00'
        self.path.write_bytes(raw)
        with self.assertRaises(ValueError):self.cap()
    def test_snapshot_tamper(self):
        p,r=self.cap();data=bytearray(p.read_bytes());data[-1]^=1;p.write_bytes(data)
        with self.assertRaisesRegex(ValueError,'mismatch'):verify(self.state,self.r,recognize)
    def test_receipt_wrong_scope(self):
        p,r=self.cap();r['binding']['project']='another';(p.parent/'receipt.json').write_text(json.dumps(r,sort_keys=True,separators=(',',':')))
        with self.assertRaisesRegex(ValueError,'mismatch'):verify(self.state,self.r,recognize)
    def test_partial_capture_recovers_same_bytes(self):
        p,r=self.cap();(p.parent/'receipt.json').unlink()
        self.assertEqual((p,r),self.cap())
    def test_partial_capture_rejects_changed_source(self):
        p,r=self.cap();(p.parent/'receipt.json').unlink();self.write(self.path,8000);raw=bytearray(self.path.read_bytes());raw[-1]^=1;self.path.write_bytes(raw)
        with self.assertRaisesRegex(ValueError,'previous partial source differs'):
            self.cap(prompt=self.r['prompt'])
    def test_lock_contention(self):
        from deepthort_local.intelligence_mode_readiness import _file_guard
        p,r=self.cap();(p.parent/'receipt.json').unlink()
        with _file_guard(p.parent/'capture.lock'):
            with self.assertRaises(RuntimeError):self.cap()
        self.assertEqual((p,r),self.cap())
    def test_same_audio_distinct_request(self):
        p,r=self.cap();q,s=self.cap(id=8)
        self.assertNotEqual(p,q);self.assertEqual(r['sha256'],s['sha256'])
    def test_no_source_read_on_unknown_request(self):
        self.path.unlink()
        with self.assertRaises(ValueError):self.cap(mode='draft_plan')
if __name__=='__main__':unittest.main()
