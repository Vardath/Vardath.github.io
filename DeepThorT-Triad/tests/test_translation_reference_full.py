from contextlib import closing
import gzip
import hashlib
import json
import sqlite3
from tempfile import TemporaryDirectory
from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from deepthort_local import translation_reference_full as full
from deepthort_local import translation_reference_db as ref


class FullReference(TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        self.source=self.root/'source.jsonl.gz'
        with gzip.open(self.source,'wt',encoding='utf8') as f:
            for row in [{"word":"somni","lang_code":"ca","lang":"Catalan","pos":"noun","forms":[{"form":"somnis","tags":["plural"]}],"senses":[{"glosses":["dream"]}],"sounds":[{"ipa":"/ˈsɔm.ni/"}]},
                        {"word":"somni","lang_code":"xx","lang":"Fixture","pos":"noun","senses":[{"glosses":["unrelated"]}]},
                        {"word":"somiar","lang_code":"ca","lang":"Catalan","pos":"verb","senses":[{"glosses":["to dream"]}],"etymology_text":"fixture etymology"}]:
                f.write(json.dumps(row)+"\n")
        meta={"url":"https://example.invalid/archive.jsonl.gz","revision":"fixture","license":"fixture","attribution":"fixture","bytes":self.source.stat().st_size,"sha256":hashlib.sha256(self.source.read_bytes()).hexdigest()}
        self.addCleanup(patch.stopall)
        patch.object(full,'spec',return_value=meta).start()
        patch.object(full,'BATCH',2).start()

    def test_resume_and_language_isolation(self):
        def stop(line):
            if line==2:raise InterruptedError("fixture")
        with self.assertRaises(InterruptedError):
            full.build(self.source,self.root,progress=stop,reserve_bytes=0)
        self.assertEqual(full.lookup("ca","somni",self.root),[])
        self.assertEqual(full.build(self.source,self.root,reserve_bytes=0),3)
        self.assertEqual(full.lookup("ca","somnis",self.root)[0]["head"],"somni")
        self.assertEqual(full.lookup("Catalan","somni",self.root)[0]["data"]["senses"][0]["glosses"],["dream"])
        self.assertEqual(full.lookup("xx","somni",self.root)[0]["data"]["senses"][0]["glosses"],["unrelated"])
        self.assertEqual(ref.lookup("ca","somiar",self.root)[0]["data"]["etymology_text"],"fixture etymology")
        with closing(sqlite3.connect(self.root/'full-reference.sqlite')) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM entry").fetchone()[0],3)

    def test_pin_mismatch(self):
        self.source.write_bytes(b"wrong")
        with self.assertRaisesRegex(ValueError,"verification"):
            full.build(self.source,self.root,reserve_bytes=0)

    def test_completed_stage_recovery_closes_probe_before_rename(self):
        self.assertEqual(full.build(self.source,self.root,reserve_bytes=0),3)
        final=self.root/'full-reference.sqlite'
        stage=self.root/'full-reference.sqlite.part'
        final.rename(stage)
        connections=[]
        connect=sqlite3.connect
        replace=full.os.replace
        def track(*args,**kwargs):
            db=connect(*args,**kwargs);connections.append(db);return db
        def checked(src,dest):
            self.assertTrue(connections)
            for db in connections:
                with self.assertRaises(sqlite3.ProgrammingError):db.execute("SELECT 1")
            return replace(src,dest)
        with patch.object(full.sqlite3,"connect",side_effect=track),patch.object(full.os,"replace",side_effect=checked):
            self.assertEqual(full.build(self.source,self.root,reserve_bytes=0),3)
        self.assertTrue(final.is_file())
        self.assertFalse(stage.exists())
