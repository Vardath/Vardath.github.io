import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from deepthort_local import translation_reference_syntax as s

# Public synthetic example; no evaluation answer or actual treebank sentence.
DATA=(
    "# sent_id = sample1\n"
    "1\tShe\tshe\tPRON\t_\tGender=Fem|Number=Sing\t2\tnsubj\t_\t_\n"
    "2\treads\tread\tVERB\t_\tTense=Pres\t0\troot\t_\t_\n"
    "3\tbooks\tbook\tNOUN\t_\tNumber=Plur\t2\tobj\t_\t_\n\n"
    "# sent_id = sample2\n"
    "1\tBooks\tbook\tNOUN\t_\tNumber=Plur\t2\tnsubj\t_\t_\n"
    "2\tfall\tfall\tVERB\t_\tTense=Pres\t0\troot\t_\t_\n\n"
).encode()
class SyntaxReferenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        fake=dict(s.SOURCES["af"],bytes=len(DATA),sha256=hashlib.sha256(DATA).hexdigest())
        self.p=patch.dict(s.SOURCES, {"af":fake}, clear=True)
        self.p.start()
        self.addCleanup(self.p.stop)
        (self.root/"ud-af.source").write_bytes(DATA)

    def test_exact_count_and_form_context(self):
        proof=s.build("af",self.root)
        self.assertEqual((proof["sentences"],proof["tokens"]),(2,5))
        self.assertEqual(proof["source"]["license"],"CC BY-SA 4.0")
        self.assertEqual(s.verify("af",self.root),proof)
        matches=s.observed_forms("af","She reads books",self.root)
        self.assertEqual(matches[0]["form"],"She")
        self.assertEqual(matches[0]["observed_analyses"][0]["pos"],"PRON")
        self.assertIn("Gender=Fem",s.translation_hint("af","She reads",self.root))
        self.assertEqual(s.translation_hint("af","She reads",self.root,max_chars=20),"")

    def test_unspaced_burmese_uses_tentative_corpus_forms(self):
        raw=("1\tသူ\tသူ\tPRON\t_\tPerson=3\t3\tnsubj\t_\t_\n"
             "2\tစာအုပ်\tစာအုပ်\tNOUN\t_\t_\t3\tobj\t_\t_\n"
             "3\tဖတ်\tဖတ်\tVERB\t_\t_\t0\troot\t_\t_\n\n").encode()
        spec=dict(s.SOURCES["af"],code="my",repository="UD_Burmese-DatarrX",name="Burmese",
                  bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),tokens=3,sentences=1)
        with patch.dict(s.SOURCES,{"my-fixture":spec},clear=True):
            (self.root/"ud-my-fixture.source").write_bytes(raw)
            s.build("my-fixture",self.root)
            rows=s.observed_forms("my","သူစာအုပ်ဖတ်။",self.root)
            self.assertEqual({r["form"] for r in rows},{"သူ","စာအုပ်","ဖတ်"})
            self.assertTrue(all("substring candidate" in r["match"] for r in rows))
            self.assertIn("NOUN",s.translation_hint("my","သူစာအုပ်ဖတ်။",self.root,max_chars=1800))
            self.assertEqual(s.observed_forms("my","English only",self.root),[])

    def test_ordinary_name_filter_is_conservative(self):
        with patch.object(s,"candidate_analyses",return_value=[{"pos":"NUM","count":3}]):
            self.assertEqual(s.ordinary_initial_candidates("is","Three red boxes.","Three".split()),{"Three"})
            self.assertFalse(s.ordinary_initial_candidates("is","Three Red boxes.",["Three"]))
            self.assertFalse(s.ordinary_initial_candidates("is","Three red boxes. I met Three.",["Three"]))
            self.assertFalse(s.ordinary_initial_candidates("is","Three red boxes.",["Three"],"Three arrived"))
        with patch.object(s,"candidate_analyses",return_value=[{"pos":"NUM","count":3},{"pos":"PROPN","count":1}]):
            self.assertFalse(s.ordinary_initial_candidates("is","Three red boxes.",["Three"]))

    def test_patterns_and_explicit_query(self):
        s.build("af",self.root)
        self.assertEqual(s.patterns("af","obj",self.root)[0]["dependent_side"],"after")
        self.assertIn("dependency frequencies",s.question("Afrikaans grammar subject",self.root))
        self.assertEqual(s.question("grammar subject",self.root),"")
        self.assertEqual(s.patterns("zzz","obj",self.root),[])

    def test_integrity_and_offline_missing(self):
        self.assertEqual(s.translation_hint("af","She",self.root),"")
        s.build("af",self.root)
        (self.root/"ud-af.source").write_bytes(DATA+b"x")
        with self.assertRaises(ValueError):
            s.verify("af",self.root)
        with self.assertRaises(ValueError):
            s.build("af",self.root)

    def test_malformed_index_returns_no_evidence(self):
        (self.root/"ud-af.sqlite").write_bytes(b"not a database")
        self.assertEqual(s.translation_hint("af","She",self.root),"")
        with self.assertRaises(ValueError):
            s.verify("af",self.root)

    def test_full_splits_aggregate_language_readings_not_other_languages(self):
        first=dict(s.SOURCES["af"],code="af",tokens=5,sentences=2)
        second=dict(first,repository="UD-Fake-Other")
        with patch.dict(s.SOURCES,{"af":first,"af-split":second,"de-split":dict(second,code="de",name="German")},clear=True):
            for k in s.SOURCES:
                (self.root/("ud-"+k+".source")).write_bytes(DATA)
                s.build(k,self.root)
            self.assertEqual(s.candidate_analyses("af","She",self.root),[{"pos":"PRON","count":2}])
            self.assertEqual(s.candidate_analyses("de","She",self.root),[{"pos":"PRON","count":1}])
            self.assertEqual(len(s.observed_forms("af","She",self.root)[0]["observed_analyses"][0]["treebanks"]),2)
            self.assertIn("dependency frequencies",s.question("Afrikaans grammar subject",self.root))

    def test_wrong_pinned_token_count_rejected(self):
        s.SOURCES["af"]["tokens"]=6
        with self.assertRaisesRegex(ValueError,"counts differ"):
            s.build("af",self.root)

    def test_notices_pinned_and_verified_with_full_corpus(self):
        readme=b"synthetic attribution"; license_text=b"synthetic license"
        spec=s.SOURCES["af"]
        spec.update(readme_sha256=hashlib.sha256(readme).hexdigest(),readme_bytes=len(readme),
                    license_sha256=hashlib.sha256(license_text).hexdigest(),license_bytes=len(license_text),
                    license_notice="https://example.invalid/LICENSE.txt")
        self.assertFalse(s.documents_ready("af",self.root))
        with patch.object(s.urllib.request,"build_opener",side_effect=AssertionError("offline")):
            for p,_,_ in s._documents("af",self.root):
                p.parent.mkdir(parents=True,exist_ok=True)
                p.write_bytes(readme if p.name=="README.md" else license_text)
            self.assertTrue(s.documents_ready("af",self.root))
            self.assertEqual(s.acquire("af",self.root),self.root/"ud-af.source")
            self.assertEqual(s.build("af",self.root)["tokens"],5)
            p=s._documents("af",self.root)[1][0]
            p.write_bytes(license_text+b"changed")
            with self.assertRaisesRegex(ValueError,"notice integrity"):
                s.verify("af",self.root)

    def test_batch_forms_opens_each_index_once(self):
        s.build("af",self.root)
        with patch.object(s,"_open",wraps=s._open) as opened:
            observed=s._forms_rows("af",["She","books","reads"],self.root)
            self.assertEqual(opened.call_count,1)
            self.assertEqual(sum(observed["books"][0].values()),2)
            self.assertEqual(sum(observed["she"][0].values()),1)

class SyntaxCatalogueTests(unittest.TestCase):
    def test_full_release_catalogue_matches_installable_corpora(self):
        import json
        from collections import Counter
        audit=json.loads(s.MANIFEST.with_name("translation_reference_ud_219_audit.json").read_text(encoding="utf8"))
        self.assertEqual(audit["release"],"2.19")
        catalogue=audit["catalogue"]
        self.assertEqual(len(catalogue),402)
        counts=Counter()
        tokens=Counter()
        for row in s.SOURCES.values():
            if row["revision"]!="r2.19":continue
            counts[row["repository"]]+=1
            tokens[row["repository"]]+=row["tokens"]
            self.assertIn(row["license"],{"CC BY 4.0","CC BY-SA 4.0","CC BY-SA 3.0"})
            for field in ("sha256","license_sha256","readme_sha256"):
                self.assertRegex(row[field],r"^[0-9a-f]{64}$")
            for field in ("bytes","license_bytes","readme_bytes","tokens","sentences"):
                self.assertGreater(row[field],0)
        included={k:v for k,v in catalogue.items() if v["status"] in {"full corpus indexed and checked","new splits indexed; other files match previous pinned data"}}
        self.assertEqual(set(counts),set(included))
        for k,v in included.items():
            self.assertEqual((counts[k],tokens[k]),(v["files"],v["tokens"]))
