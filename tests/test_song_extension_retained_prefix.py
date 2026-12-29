import unittest,tempfile
from pathlib import Path
from deepthort_local.verified_music.retained_prefix import copy_verified_prefix
from deepthort_local.verified_music.source_binding import hash_file

class RetainedPrefix(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);p=Path(self.t.name)
        self.src=p/'original';self.dst=p/'extension';self.src.mkdir();self.dst.mkdir();self.phase=self.src/'phrase-0001';self.phase.mkdir()
        for n in ['receipt.json','section.mid','mix.wav','stem-01.wav']:(self.phase/n).write_bytes(n.encode())
        self.ev={'semantic_musical_audit_verified':True,'phrases':[{'index':1,'receipt_sha256':hash_file(self.phase/'receipt.json'),'section.mid':hash_file(self.phase/'section.mid'),'audio':{n:hash_file(self.phase/n) for n in ('mix.wav','stem-01.wav')}}]}
    def copy(self,**kwargs):return copy_verified_prefix(self.src,self.dst,self.ev,cancelled=kwargs.get('cancelled',lambda:False),stage=lambda _:None)
    def test_copy_and_resume_immutable(self):
        before={p:hash_file(p) for p in self.phase.iterdir()};self.assertEqual(self.copy(),['phrase-0001']);self.assertEqual(self.copy(),['phrase-0001'])
        self.assertEqual(before,{p:hash_file(p) for p in before});self.assertEqual(before,{p:hash_file(self.dst/'phrase-0001'/p.name) for p in before})
        self.assertNotEqual((self.phase/'mix.wav').stat().st_ino,(self.dst/'phrase-0001'/'mix.wav').stat().st_ino)
    def test_no_overwrite(self):
        self.copy();p=self.dst/'phrase-0001'/'mix.wav';p.write_bytes(b'changed')
        with self.assertRaises(ValueError):self.copy()
        self.assertEqual(p.read_bytes(),b'changed')
    def test_cancel(self):
        with self.assertRaises(ValueError):self.copy(cancelled=lambda:True)
        self.assertEqual(list(self.dst.iterdir()),[])
    def test_changed_source(self):
        (self.phase/'mix.wav').write_bytes(b'different')
        with self.assertRaises(ValueError):self.copy()
    def test_no_same_directory(self):
        self.dst=self.src
        with self.assertRaises(ValueError):self.copy()
    def test_link_rejected(self):
        p=self.phase/'mix.wav';p.unlink();p.symlink_to(self.phase/'section.mid')
        with self.assertRaises(ValueError):self.copy()
if __name__=='__main__':unittest.main()
