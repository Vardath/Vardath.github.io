import json, hashlib, unittest, zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from deepthort_local import translation_reference_panlex as p

class PanLexReferenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);(self.root/"panlex-acoli").mkdir()
        self.spec={}
        self.mock=patch.object(p,"sources",return_value=self.spec);self.mock.start();self.addCleanup(self.mock.stop)
    def archive(self,code,rows,target="en"):
        self.spec[code]=(0,"")
        path=p._path(code,self.root)
        name=p._member_code(code)
        with zipfile.ZipFile(path,"w",compression=zipfile.ZIP_DEFLATED) as z:
            z.writestr(f"{name}/{name}-{target}.tsv","".join(rows))
        self.spec[code]=(path.stat().st_size,p._blob(path,path.stat().st_size))
        return path
    def row(self,source,target,source_tag="swh",target_tag="en",dictionary="32",other_dictionary=None):
        u="https://panlex.org/snapshot/panlex-20191001-csv/"
        return "\t".join([json.dumps(source,ensure_ascii=False)+"@"+source_tag,
                           "<"+u+dictionary+"#1>","","","",
                           "<"+u+(other_dictionary or dictionary)+"#2>","",
                           json.dumps(target,ensure_ascii=False)+"@"+target_tag,""])+"\n"
    def test_direct_and_reverse_keep_provenance(self):
        self.archive("swh",[self.row("kijiko","spoon"),self.row("kijiko","teaspoon"),self.row("kijiko","unrelated",other_dictionary="33"),self.row("kijiko","spoon")])
        self.assertTrue(p.ready(self.root))
        self.assertEqual(p.verify_all(self.root),{"swh":1})
        rows=p.lookup_many("sw","en",["KIJIKO"],self.root)["kijiko"]
        self.assertEqual([r["target"] for r in rows],["spoon","teaspoon"])
        self.assertEqual(rows[0]["source_entry"],"1")
        reverse=p.lookup_many("en","swh",["spoon"],self.root)["spoon"][0]
        self.assertEqual((reverse["target"],reverse["source_entry"]),("kijiko","2"))
        self.assertIn("not independent proof",p.hint("sw","en","kijiko",self.root))
        self.assertIn('"dictionary":"32"',p.word_hint("sw","kijiko",self.root))
        self.assertEqual(p.coverage(self.root)["catalogued_archives"],1)
    def test_exact_case_for_klingon(self):
        self.archive("tlh",[self.row("Qapla'","success","tlh"),self.row("qapla'","other","tlh")])
        self.assertEqual(p.lookup_many("tlh","en",["Qapla'"],self.root)["Qapla'"][0]["target"],"success")
        self.assertFalse(p.hint("tlh","en","Qapla'",self.root))
    def test_copied_file_or_bad_hash_is_not_used(self):
        path=self.archive("swh",[self.row("kijiko","spoon")])
        data=bytearray(path.read_bytes());data[10]^=1;path.write_bytes(data)
        self.assertFalse(p.verified("swh",self.root))
        self.assertEqual(p.lookup_many("sw","en",["kijiko"],self.root),{"kijiko":[]})
        with self.assertRaises(ValueError):p.acquire("swh",self.root,0)
    def test_cofan_reserved_name(self):
        path=self.archive("con%00",[self.row("test","meaning","con")])
        self.assertEqual(len(p._members("con%00",path)),1)
        self.assertEqual(p.lookup_many("con","en",["test"],self.root)["test"][0]["target"],"meaning")
    def test_split_archive_for_english_and_russian(self):
        self.archive("en2",[self.row("house","haus","en","tpi")],target="tpi")
        self.archive("ru1",[self.row("дом","house","ru","en")],target="en")
        self.assertTrue(p.available_pair("en","tpi",self.root))
        self.assertTrue(p.available_pair("tpi","en",self.root))
        self.assertEqual(p.lookup_many("tpi","en",["haus"],self.root)["haus"][0]["target"],"house")
        self.assertEqual(p.lookup_many("en","ru",["house"],self.root)["house"][0]["target"],"дом")
        self.assertEqual(p.verify_all(self.root),{"en2":1,"ru1":1})
    def test_absent_pair_does_not_trigger_redundant_dictionary_scan(self):
        from deepthort_local import translation_reference_db as d
        with patch.object(d,"bilingual_translation_hint",side_effect=AssertionError("unnecessary scan")):
            self.assertEqual(d.target_translation_hint("sw","English","kijiko",self.root),"")
    def test_source_routing_is_advisory_only(self):
        from deepthort_local import translation_reference_db as d
        self.archive("swh",[self.row("kijiko","spoon")])
        self.assertIn("PanLex",d.target_translation_hint("sw","English","kijiko",self.root))
        with patch.object(d,"bilingual_translation_hint",return_value="stronger dictionary evidence"):
            self.assertEqual(d.target_translation_hint("sw","English","kijiko",self.root),"")
        self.assertIn("PanLex",d.reference_question('What does "kijiko" mean in Swahili?',self.root))
        self.assertNotIn("PanLex",d.reference_question('What is the etymology of "kijiko" in Swahili?',self.root))

if __name__=="__main__":unittest.main()
