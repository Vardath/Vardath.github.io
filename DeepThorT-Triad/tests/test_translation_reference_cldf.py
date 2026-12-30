import csv,hashlib,io,json,tarfile,unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from deepthort_local import translation_reference_cldf as c

class ComparativeReferenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.spec={"wold":{"repo":"test/repo","revision":"test","citation":"https://example.org/wold","license":"CC BY 4.0","counts":{"forms":2,"languages":2,"parameters":1,"borrowings":1},"files":{}}}
        p=patch.object(c,"sources",return_value=self.spec);p.start();self.addCleanup(p.stop)
        self.base=c._dir("wold",self.root);(self.base/"cldf").mkdir(parents=True)
        self.write("languages",["ID","Name","Glottocode","ISO639P3code"],[["A","Swahili","swah1253","swh"],["B","English","stan1293","eng"]])
        self.write("parameters",["ID","Name","Concepticon_ID","Concepticon_Gloss"],[["1","world","965","WORLD"]])
        self.write("forms",["ID","Language_ID","Parameter_ID","Form","Segments","Source","Value","original_script","etymological_note"],[["A1","A","1","dunia","d u n i a","1","dunia","","loan"],["B1","B","1","world","w o r l d","2","world","",""]])
        self.write("borrowings",["ID","Target_Form_ID","Source_languoid","Source_certain","Source_word"],[["B","A1","Arabic","yes","dunyā"]])
    def write(self,name,fields,rows):
        f=self.base/"cldf"/(name+".csv")
        with f.open("w",encoding="utf8",newline="") as out:
            w=csv.writer(out);w.writerow(fields);w.writerows(rows)
        self.spec["wold"]["files"]["cldf/"+f.name]={"bytes":f.stat().st_size,"sha256":hashlib.sha256(f.read_bytes()).hexdigest()}
    def test_full_forms_and_loan(self):
        r=c.build("wold",self.root,0)
        self.assertEqual(r["forms"],2);self.assertTrue(c.ready(self.root))
        hit=c.lookup("sw","dunia",self.root)[0]
        self.assertEqual(hit["concept"],"WORLD")
        self.assertEqual(hit["loanword_relations"][0]["Source_languoid"],"Arabic")
        self.assertFalse(c.lookup("en","dunia",self.root))
        self.assertEqual(c.lookup("en","world",self.root,category="concept")[0]["form"],"world")
        self.assertIn("not exact translation",c.hint("sw","dunia",self.root,max_chars=1500))
    def test_verified_catalogue_names_and_target_concepts(self):
        self.assertIsNone(c.named_language("Swahili",self.root))
        c.build("wold",self.root,0)
        self.assertEqual(c.named_language("Swahili",self.root),("Swahili","swh"))
        self.assertIsNone(c.named_language("Swah",self.root))
        self.assertIsNone(c.named_language("Swahili and upload it",self.root))
        self.assertIn("dunia",c.target_concept_hint("sw","world",self.root,max_chars=1500))
        self.assertIn("not ordinary spelling",c.target_concept_hint("sw","world",self.root,max_chars=1500))

    def test_additional_comparative_packs_retrieved_with_historical_scope(self):
        # Use the same source-shaped synthetic fixture to prove newly added
        # catalogs are actually queried, not merely acquired.
        from shutil import copytree
        for name in ("ids","lsi","polyglottaafricana"):
            self.spec[name]={**self.spec["wold"],
                            "citation":"https://example.org/"+name}
            copytree(self.base,c._dir(name,self.root))
            c.build(name,self.root,0)
        hits=c.lookup("sw","dunia",self.root)
        self.assertEqual({hit["dataset"] for hit in hits},{"ids","lsi","polyglottaafricana"})
        historical=next(hit for hit in hits if hit["dataset"]=="lsi")
        self.assertIn("historical",historical["historical_scope"])
        qualified=c.lookup("polyglottaafricana:A","dunia",self.root)
        self.assertEqual(len(qualified),1)
        self.assertEqual(qualified[0]["dataset"],"polyglottaafricana")
        self.assertEqual(qualified[0]["historical_variety_id"],"A")
        self.assertIn("1854",qualified[0]["historical_scope"])
        self.assertEqual(c.lookup("en","world",self.root,category="concept")[0]["form"],"world")
        self.assertIn("not current usage",c.hint("sw","dunia",self.root,max_chars=2000))
        self.assertEqual(c.named_language("Swahili",self.root),("Swahili","swh"))
    def test_acquires_exact_git_export_bytes(self):
        rel="cldf/forms.csv"; path=self.base/rel
        original=path.read_bytes(); self.assertIn(b"\r\n",original)
        path.unlink()
        payload=io.BytesIO()
        with tarfile.open(fileobj=payload,mode="w:gz") as archive:
            info=tarfile.TarInfo("repo-test/"+rel);info.size=len(original)
            archive.addfile(info,io.BytesIO(original))
        class Response(io.BytesIO):
            def geturl(self):return "https://codeload.github.com/test/repo/tar.gz/test"
        with patch.object(c.urllib.request,"build_opener") as opener:
            opener.return_value.open.return_value=Response(payload.getvalue())
            c.acquire("wold",self.root,0)
        self.assertEqual(path.read_bytes(),original)
        self.assertEqual(c.build("wold",self.root,0)["forms"],2)
    def test_digest_failure(self):
        p=self.base/"cldf/forms.csv";p.write_bytes(p.read_bytes()+b"corrupt")
        with self.assertRaises(ValueError):c.build("wold",self.root,0)
        self.assertFalse(c.ready(self.root))

if __name__=="__main__":unittest.main()
