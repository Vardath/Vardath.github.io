import tempfile, unittest, wave, hashlib
from pathlib import Path
from deepthort_local.verified_music.semantic_source import approved,verify_pcm_prefix
from deepthort_local.verified_music.source_binding import canonical,digest

class SemanticHelpers(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
    def write_wave(self,name,data,rate=8000):
        path=self.root/name
        with wave.open(str(path),'wb') as w:w.setparams((1,2,rate,0,'NONE','not compressed'));w.writeframes(data)
        return path
    def test_exact_prefix(self):
        a=b'\x18\x01'*10;b=b'\x22\x00'*4
        p=self.write_wave('a.wav',a);q=self.write_wave('b.wav',a+b)
        self.assertEqual(verify_pcm_prefix(p,q,10,14),hashlib.sha256(a).hexdigest())
    def test_reject_changed_sample(self):
        p=self.write_wave('a.wav',b'\x18\x01'*10);q=self.write_wave('b.wav',b'\x00\x00'*14)
        with self.assertRaises(ValueError):verify_pcm_prefix(p,q,10,14)
    def test_reject_profile_change(self):
        p=self.write_wave('a.wav',b'\x18\x01'*10);q=self.write_wave('b.wav',b'\x18\x01'*14,16000)
        with self.assertRaises(ValueError):verify_pcm_prefix(p,q,10,14)
    def test_reject_wrong_length(self):
        p=self.write_wave('a.wav',b'\x18\x01'*10);q=self.write_wave('b.wav',b'\x18\x01'*13)
        with self.assertRaises(ValueError):verify_pcm_prefix(p,q,10,14)
    def test_approval_identity(self):
        scope={'id':8};name='Test approval';candidate={'bpm':120};row={'identity':{'scope':scope,'name':name,'prompt_sha256':'a'*64},'candidate':candidate,'candidate_sha256':digest(canonical(candidate).encode()),'review':{'accepted':True}}
        path=self.root/(name+'.json');path.write_text(canonical(row));self.assertEqual(approved(self.root,scope,name)[0],candidate)
        for changed in [dict(row,candidate={'bpm':130}),dict(row,review={'accepted':False}),dict(row,identity=dict(row['identity'],scope={'id':9}))]:
            path.write_text(canonical(changed))
            with self.assertRaises(ValueError):approved(self.root,scope,name)

if __name__=='__main__':unittest.main()
