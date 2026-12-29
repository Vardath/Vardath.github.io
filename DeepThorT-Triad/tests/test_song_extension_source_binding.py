import unittest,tempfile
from pathlib import Path
from dataclasses import replace
from deepthort_local.verified_music.extension_request import Source
from deepthort_local.verified_music.source_binding import *
class SourceBindingTest(unittest.TestCase):
    def setUp(self):
        self.t=tempfile.TemporaryDirectory();self.addCleanup(self.t.cleanup);self.base=Path(self.t.name)
        self.prior={"id":3,"project":"P","chat_id":"C","prompt":"Compose an original work."}
        self.scope={"id":3,"project":"P","chat_id":"C","prompt_sha256":digest(self.prior["prompt"].encode()),"seconds":2}
        scope_sha=digest(canonical(self.scope).encode())
        self.root=self.base/"long-music"/("request-3-"+scope_sha[:20]);self.root.mkdir(parents=True)
        self.put(self.root/"scope.json",self.scope)
        # Deliberately synthetic non-audio bytes: these tests verify receipt
        # binding only, never audio validity or actual musical composition.
        complete=self.root/"complete";complete.mkdir();phase=self.root/"phrase-0001";phase.mkdir()
        audio={}
        for name in ("mix.wav","stem-01.wav"):
            raw=("fixture "+name).encode()
            for folder in (complete,phase):(folder/name).write_bytes(raw)
            audio[name]={"frames":20,"sha256":digest(raw)}
        (phase/"section.mid").write_bytes(b"metadata fixture")
        self.phrase={"grid":{"index":1,"start_frame":0,"frames":20},"midi_sha256":digest(b"metadata fixture"),"audio":audio}
        self.put(phase/"receipt.json",self.phrase)
        self.report={"schema":"cobble-long-music-v1","target_seconds":2,"sample_rate":10,"frames":20,
                     "duration_seconds":2.0,"segment_count":1,"audio":audio,
                     "phrase_receipts_sha256":digest(canonical([self.phrase]).encode())}
        self.put(complete/"receipt.json",self.report)
        self.source=Source(3,"P","C","Original","cobble-original",2,scope_sha,digest(canonical(self.report).encode()))
    def put(self,path,data):path.write_text(canonical(data),encoding="utf8")
    def verify(self):
        r,s=source_directory(self.base,self.source,self.prior)
        return verify_completed_receipt(r,s,self.source,sample_rate=10)
    def test_happy_path_read_only(self):
        before={p:hash_file(p) for p in self.root.rglob("*") if p.is_file()}
        report=self.verify();self.assertEqual(report["frames"],20)
        self.assertFalse(report["semantic_musical_audit_verified"])
        self.assertEqual(before,{p:hash_file(p) for p in before})
    def test_modified_scope_or_request(self):
        for prior in [dict(self.prior,chat_id="other"),dict(self.prior,prompt="altered")]:
            with self.assertRaises(ValueError):source_directory(self.base,self.source,prior)
        self.put(self.root/"scope.json",dict(self.scope,seconds=3))
        with self.assertRaises(ValueError):self.verify()
    def test_modified_original(self):
        (self.root/"complete"/"mix.wav").write_bytes(b"modified")
        with self.assertRaises(ValueError):self.verify()
    def test_modified_score(self):
        (self.root/"phrase-0001"/"section.mid").write_bytes(b"modified")
        with self.assertRaises(ValueError):self.verify()
    def test_modified_receipt(self):
        self.put(self.root/"complete"/"receipt.json",dict(self.report,frames=21))
        with self.assertRaises(ValueError):self.verify()
    def test_link_rejected(self):
        p=self.root/"phrase-0001"/"section.mid";p.unlink()
        p.symlink_to(self.root/"scope.json")
        with self.assertRaises(ValueError):self.verify()
if __name__=="__main__":unittest.main()
