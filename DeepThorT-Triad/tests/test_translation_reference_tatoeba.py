from contextlib import closing
import hashlib
import io
import sqlite3
import tarfile
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from deepthort_local import translation_reference_tatoeba as t
from deepthort_local import translation_reference_parallel as p

class FullTatoeba(TestCase):
    def test_complete_import_resume_and_novel_examples(self):
        with TemporaryDirectory() as temp:
            root=Path(temp);base=t._root(root);base.mkdir()
            payloads={
                "sentences_detailed":"1\teng\tA red apple fell near the gate.\talice\t2020\t2020\n2\tfra\tUne pomme rouge est tombée près du portail.\tbob\t2020\t2020\n3\tdeu\tEin roter Apfel fiel.\tcarl\t2020\t2020\n",
                "links":"1\t2\n2\t1\n1\t3\n",
                "tags":"1\tfruit\n",
                "sentences_CC0":"1\teng\tA red apple fell near the gate.\t2020\n",
            }
            manifest={}
            for name,payload in payloads.items():
                dest=t._source(root,name);data=payload.encode()
                member=tarfile.TarInfo(name+".csv");member.size=len(data)
                with tarfile.open(dest,"w:bz2") as tar:tar.addfile(member,io.BytesIO(data))
                manifest[name]={"url":"https://downloads.tatoeba.org/exports/"+name+".tar.bz2","bytes":dest.stat().st_size,
                                "sha256":hashlib.sha256(dest.read_bytes()).hexdigest(),"members":{member.name:payload.count("\n")}}
            with patch.object(t,"sources",return_value=manifest),patch.object(t,"BATCH",1):
                def stop(name,n):raise InterruptedError("test")
                with self.assertRaises(InterruptedError):t.build(root,reserve_bytes=0,progress=stop)
                self.assertFalse(t.ready(root))
                rows=t.build(root,reserve_bytes=0)
                self.assertEqual(rows["sentences_detailed"],3)
                self.assertTrue(t.ready(root))
                examples=t.examples("en","fr","A red apple fell in the garden.",root)
                self.assertEqual(examples[0]["target_author"],"bob")
                self.assertEqual(examples[0]["source_id"],1)
                self.assertFalse(t.examples("en","fr","A red apple fell near the gate.",root))
                self.assertIn("pomme",p.translation_hint("en","fr","A red apple fell in the garden.",root,max_chars=2000))
                self.assertIn("Apfel",t.examples("en","de","A red apple fell in the garden.",root)[0]["target"])
                self.assertFalse(t.examples("en","es","A red apple fell in the garden.",root))
                with closing(sqlite3.connect(base/"corpus.sqlite")) as db:
                    self.assertEqual(db.execute("SELECT count(*) FROM tag").fetchone()[0],1)
                    self.assertEqual(db.execute("SELECT count(*) FROM cc0").fetchone()[0],1)
                t._source(root,"links").write_bytes(b"bad")
                with self.assertRaises(ValueError):t.verify(root)
