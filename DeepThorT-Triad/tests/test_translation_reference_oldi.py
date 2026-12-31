import hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from deepthort_local import translation_reference_parallel as p

class OLDISeedTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
    def fixture(self,variant="ben_Beng",pair="en-bn@oldi-ben_Beng",bad_url=False):
        langs=["eng_Latn",variant];glots=["stan1293","beng1280"]
        src=self.root/("oldi-seed-"+pair+".source");src.mkdir()
        bodies={"README.md":"license: cc-by-sa-4.0\n","bibliography.bib":"fixture bibliography"}
        examples=[["The three blue chairs are here.","তিনটি নীল চেয়ার এখানে আছে।"],["The two wooden chairs are there.","দুটি কাঠের চেয়ার সেখানে আছে।"]]
        for side,code in enumerate(langs):
            lg,sc=code.split("_")
            bodies[code+".jsonl"]="".join(json.dumps(dict(id=i,iso_639_3=lg,iso_15924=sc,glottocode=glots[side],text=row[side],url="https://en.wikipedia.org/wiki/"+("Wrong" if side==1 and bad_url else "Chair"),last_updated="1.0"),ensure_ascii=False)+"\n" for i,row in enumerate(examples))
        files={}
        for name,txt in bodies.items():
            b=txt.encode();(src/name).write_bytes(b)
            files[name]=dict(bytes=len(b),sha256=hashlib.sha256(b).hexdigest())
        return dict(provider="oldi-seed",languages=["en","bn"],publisher_codes=langs,glottocodes=glots,raw_pairs=2,pairs=2,files=files,bytes=sum(v["bytes"] for v in files.values()),revision="fixture",license="CC BY-SA 4.0")
    def test_complete_manifest(self):
        src=[s for s in p.SOURCES.values() if s.get("provider")=="oldi-seed"]
        self.assertEqual(len(src),46)
        self.assertEqual(sum(s["pairs"] for s in src),284792)
        self.assertEqual(len({s["publisher_codes"][1] for s in src}),46)
        self.assertTrue(all(s["raw_pairs"]==6193 and s["license"]=="CC BY-SA 4.0" for s in src))
    def test_both_directions_script_and_provenance(self):
        pair="en-bn@oldi-ben_Beng";spec=self.fixture()
        with patch.dict(p.SOURCES,{pair:spec},clear=True):
            self.assertEqual(p.build(pair,self.root)["pairs"],2)
            a=p.examples("eng_Latn","ben_Beng","Please find the three blue chairs.",self.root)[0]
            self.assertEqual(a["unit"],"0");self.assertEqual(a["source_url"],"https://en.wikipedia.org/wiki/Chair")
            self.assertEqual(a["target_language_script"],"ben_Beng")
            self.assertEqual(p.examples("en_Latn","bn_Beng","Please find the three blue chairs.",self.root)[0]["unit"],"0")
            self.assertIn("oldi-seed",p.translation_hint("en","bn","Please find the three blue chairs.",self.root,max_chars=650))
            b=p.examples("bn","en","নীল চেয়ার এখানে কোথায় আছে।",self.root)[0]
            self.assertEqual(b["target_language_script"],"eng_Latn")
            self.assertEqual(p.examples("eng_Latn","ben_Latn","Please find the three blue chairs.",self.root),[])
    def test_alignment_refuses_wrong_article(self):
        pair="en-bn@oldi-ben_Beng";spec=self.fixture(bad_url=True)
        with patch.dict(p.SOURCES,{pair:spec},clear=True),self.assertRaisesRegex(ValueError,"article alignment"):
            p.build(pair,self.root)
    def test_unicode_sentence_and_digit_equivalence(self):
        self.assertTrue(p._usable_publisher_example("Bring 2 blue chairs.","২ নীল চেয়ার আনুন।","Bring blue chairs."))
        self.assertFalse(p._usable_publisher_example("Bring 2 blue chairs.","৩ নীল চেয়ার আনুন।","Bring blue chairs."))
        self.assertFalse(p._usable_publisher_example("Bring 2 blue chairs.","২ নীল চেয়ার আনুন","Bring blue chairs."))
        self.assertTrue(p._usable_publisher_example("Are the chairs here?","هل الكراسي هنا؟","Where are the chairs?"))
    def test_shan_trigram_lookup(self):
        self.assertGreater(len(p._tokens("ၶႃႈတေၵႂႃႇတီႈၵၢတ်ႇ", "shn")),2)
if __name__=="__main__":unittest.main()
