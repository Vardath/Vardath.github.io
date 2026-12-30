from contextlib import closing
import hashlib,io,tarfile,unittest,sqlite3,urllib.error,xml.etree.ElementTree as ET
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from deepthort_local import translation_reference_freedict as f

class FreeDictTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.name="afr-eng";self.source,self.index=f._paths(self.root,self.name);self.source.parent.mkdir(parents=True)
        raw=b'<TEI xmlns="http://www.tei-c.org/ns/1.0"><teiHeader><fileDesc><titleStmt><title>Test</title></titleStmt></fileDesc></teiHeader><text><body><entry><form><orth>stoel</orth><pron>stul</pron></form><sense><gramGrp><pos>noun</pos></gramGrp><cit type="trans"><quote>chair</quote></cit><def>source definition</def><cit type="example"><quote>unrelated example</quote></cit></sense></entry><entry><form><orth>loop</orth></form><sense><cit><quote type="trans">walk</quote></cit></sense></entry></body></text></TEI>'
        header=next(n for n in ET.fromstring(raw).iter() if f._local(n.tag)=="teiHeader")
        with tarfile.open(self.source,"w:xz") as tar:
            for path,data in (("afr-eng/afr-eng.tei",raw),("afr-eng/COPYING",b"GPL test licence")):
                entry=tarfile.TarInfo(path);entry.size=len(data);tar.addfile(entry,io.BytesIO(data))
        data=self.source.read_bytes()
        self.spec={self.name:{"name":self.name,"version":"test","url":"test","bytes":len(data),"sha256":hashlib.sha256(data).hexdigest(),"sha512":hashlib.sha512(data).hexdigest(),"entries":2,"tei":"afr-eng/afr-eng.tei","header_sha256":hashlib.sha256(ET.tostring(header,encoding="unicode").encode()).hexdigest(),"license":"GPL-2.0-or-later"}}
        p=patch.object(f,"sources",return_value=self.spec);p.start();self.addCleanup(p.stop)
    def test_full_source_and_pair_lookup(self):
        self.assertFalse(f.ready(self.root))
        self.assertEqual(f.build(self.name,self.root,0)["entries"],2)
        self.assertTrue(f.ready(self.root))
        rows=f.lookup_many("af","en",["stoel","loop"],self.root)
        self.assertEqual(rows["stoel"]["possible_senses"][0]["translations"],["source definition","chair"])
        self.assertEqual(rows["loop"]["possible_senses"][0]["translations"],["walk"])
        self.assertEqual(rows["stoel"]["possible_senses"][0]["pronunciation"],["stul"])
        self.assertFalse(f.lookup_many("af","de",["stoel"],self.root))
        self.assertIn("FreeDict bilingual",f.translation_hint("af","en","stoel loop",self.root,max_chars=2000))
        self.assertTrue(f.coverage(self.root)[0]["installed"])
        self.assertEqual(f.english_lookup("af","stoel",self.root)[0]["data"]["senses"][0]["glosses"],["source definition","chair"])
        self.assertEqual(f._code("zh"),"zho")
        from deepthort_local import translation_reference_db
        self.assertTrue(any(row["source"]=="test" for row in translation_reference_db.lookup("af","stoel",self.root,category="senses")))
    def test_explicit_reverse_equivalents_only(self):
        self.assertEqual(f.build(self.name,self.root,0)["reverse_equivalents"],2)
        rows=f.lookup_many("en","af",["chair","walk","source definition","unrelated example"],self.root)
        self.assertEqual(set(rows),{"chair","walk"})
        self.assertTrue(rows["chair"]["reversed_evidence"])
        self.assertEqual(rows["chair"]["source_pair"],"afr-eng")
        self.assertEqual(rows["chair"]["possible_senses"],[{"forms":["chair"],"translations":["stoel"],"pronunciation":[],"grammar":[]}])
        hint=f.translation_hint("en","af","chair walk",self.root,max_chars=2000)
        self.assertIn('"reverse":true',hint)
        self.assertIn("afr-eng",hint)
        self.assertIn("stoel",hint)
        self.assertFalse(f.lookup_many("af","en",["stoel"],self.root)["stoel"]["reversed_evidence"])
    def test_rebuilds_owned_schema_two(self):
        f.build(self.name,self.root,0)
        import json
        with closing(sqlite3.connect(self.index)) as db,db:
            db.execute("UPDATE metadata SET v=? WHERE k='identity'",(json.dumps({"schema":2,"source":self.spec[self.name]},sort_keys=True),))
            db.execute("DROP TABLE equivalent")
        self.assertFalse(f.ready(self.root))
        self.assertEqual(f.build(self.name,self.root,0)["reverse_equivalents"],2)
        self.assertTrue(f.lookup_many("en","af",["chair"],self.root))
    def test_recovers_owned_interrupted_index(self):
        stage=self.index.with_suffix(".part")
        with closing(sqlite3.connect(stage)) as db,db:
            db.execute("CREATE TABLE metadata(k TEXT PRIMARY KEY,v TEXT NOT NULL)")
            db.execute("INSERT INTO metadata VALUES('identity',?)",(f._meta(self.spec[self.name]),))
        self.assertEqual(f.build(self.name,self.root,0)["entries"],2)
        self.assertFalse(stage.exists())
    def test_does_not_delete_another_source_stage(self):
        stage=self.index.with_suffix(".part")
        with closing(sqlite3.connect(stage)) as db,db:
            db.execute("CREATE TABLE metadata(k TEXT PRIMARY KEY,v TEXT NOT NULL)")
            db.execute("INSERT INTO metadata VALUES('identity','different')")
        with self.assertRaises(ValueError):f.build(self.name,self.root,0)
        self.assertTrue(stage.exists())
    def test_retry_transient_download(self):
        failure=urllib.error.HTTPError("https://download.freedict.org/",503,"temporary",None,None)
        with patch.object(f,"acquire",side_effect=[failure,self.source]) as acquire,patch.object(f.time,"sleep"):
            self.assertEqual(f.install_all(self.root,0)[self.name]["entries"],2)
        self.assertEqual(acquire.call_count,2)
    def test_rebuilds_own_legacy_index_without_losing_source(self):
        f.build(self.name,self.root,0)
        import json
        with closing(sqlite3.connect(self.index)) as db,db:
            old=json.dumps({"schema":1,"source":self.spec[self.name]},sort_keys=True)
            db.execute("UPDATE metadata SET v=? WHERE k='identity'",(old,))
            db.execute("UPDATE entry SET summary='{}' WHERE id=2")
        self.assertFalse(f.ready(self.root))
        self.assertEqual(f.build(self.name,self.root,0)["entries"],2)
        self.assertEqual(f.lookup_many("af","en",["loop"],self.root)["loop"]["possible_senses"][0]["translations"],["walk"])
    def test_reject_corrupted_source(self):
        self.source.write_bytes(b"x")
        with self.assertRaises(ValueError):f.build(self.name,self.root,0)

if __name__=="__main__":unittest.main()
