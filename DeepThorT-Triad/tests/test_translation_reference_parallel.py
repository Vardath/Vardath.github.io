import hashlib
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import zipfile

from deepthort_local import translation_reference_parallel as p

class ParallelReferenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name)
        source=self.root/"tatoeba-en-swh.source"
        with zipfile.ZipFile(source,"w") as z:
            z.writestr("README","License: CC BY 2.0 FR")
            z.writestr("LICENSE","fixture only")
            z.writestr("Tatoeba.en-swh.en","Three wooden chairs.\nThree blue chairs.\nThree blue chairs.\nA different sentence.\n")
            z.writestr("Tatoeba.en-swh.swh","Viti vitatu vya mbao.\nViti vitatu vya bluu.\nViti vitatu vya bluu.\nSentensi tofauti.\n")
        data=source.read_bytes()
        spec=dict(p.SOURCES["en-swh"],bytes=len(data),sha256=hashlib.sha256(data).hexdigest(),pairs=3,raw_pairs=4)
        patcher=patch.dict(p.SOURCES,{"en-swh":spec},clear=True)
        patcher.start();self.addCleanup(patcher.stop)

    def test_build_and_dedup(self):
        self.assertEqual(p.build("en-swh",self.root)["pairs"],3)
        self.assertEqual(p.verify("en-swh",self.root)["raw_pairs"],4)
        rows=p.examples("en","sw","Please bring three wooden chairs.",self.root)
        self.assertEqual(rows[0]["line"],1)
        self.assertEqual(rows[0]["target"],"Viti vitatu vya mbao.")
        self.assertEqual(rows[0]["license"],"CC BY 2.0 FR")

    def test_direction_and_no_exact_copy(self):
        p.build("en-swh",self.root)
        rows=p.examples("sw","en","Viti vitatu vya mbao vimefika.",self.root)
        self.assertEqual(rows[0]["target"],"Three wooden chairs.")
        self.assertNotIn("Three wooden chairs.",[r["source"] for r in p.examples("en","sw","Three wooden chairs.",self.root)])
        self.assertEqual(p.examples("en","fr","Three wooden chairs",self.root),[])
        self.assertEqual(p.examples("en","sw","The chairs",self.root),[])

    def test_bounded_hints_and_corruption(self):
        self.assertEqual(p.translation_hint("en","sw","three wooden chairs now",self.root),"")
        p.build("en-swh",self.root)
        self.assertIn("not answers",p.translation_hint("en","sw","three wooden chairs now",self.root))
        self.assertEqual(p.translation_hint("en","sw","three wooden chairs now",self.root,max_chars=40),"")
        (self.root/"tatoeba-en-swh.source").write_bytes(b"changed")
        with self.assertRaises(ValueError):p.verify("en-swh",self.root)

    def test_application_hint_wired(self):
        from deepthort_local.book_translation import _lexical_review_hint
        with patch.object(p,"translation_hint",return_value="CORPUS_HINT") as hint:
            result=_lexical_review_hint("Please bring three wooden chairs.",{"source_language":"en"},target="Swahili")
        self.assertIn("CORPUS_HINT",result)
        self.assertEqual(hint.call_args.args[:2],("en","sw"))

    def test_full_corpus_not_bypassed_by_small_pair(self):
        from deepthort_local import translation_reference_tatoeba as t
        p.build("en-swh",self.root)
        full={"source":"Bring three wooden chairs tomorrow.","target":"Leta viti vitatu vya mbao kesho.","source_id":432,"target_id":433,"license":"CC BY 2.0 FR"}
        with patch.object(t,"examples",return_value=[full]) as lookup:
            result=p.translation_hint("en","sw","Please bring three wooden chairs tomorrow.",self.root,max_chars=1000)
        lookup.assert_called_once()
        self.assertIn("kesho",result)
        self.assertLess(result.index("kesho"),result.index("Viti vitatu vya mbao."))
        self.assertIn("source_id",result)

    def test_overlong_example_does_not_starve_short_example(self):
        from deepthort_local import translation_reference_tatoeba as t
        p.build("en-swh",self.root)
        full={"source":"Please bring three wooden chairs tomorrow.","target":"X"*2000,"source_id":12}
        with patch.object(t,"examples",return_value=[full]):
            result=p.translation_hint("en","sw","Please bring three wooden chairs tomorrow morning.",self.root,max_chars=500)
        self.assertIn("Viti vitatu vya mbao.",result)
        self.assertNotIn("XXXXX",result)

    def test_corpus_keeps_budget_when_other_references_present(self):
        from deepthort_local.book_translation import _lexical_review_hint
        from deepthort_local import translation_reference_classical as c
        with patch.object(c,"translation_hint",return_value="X"*4000),patch.object(p,"translation_hint",return_value="CORPUS") as lookup:
            result=_lexical_review_hint("Please bring three wooden chairs.",{"source_language":"en"},target="Swahili")
        self.assertIn("CORPUS",result)
        self.assertGreater(lookup.call_args.kwargs["max_chars"],0)


    def test_autshumato_full_archive_preserved_but_bad_numbers_not_retrieved(self):
        import re
        path=self.root/"autshumato-en-zu.source"
        with zipfile.ZipFile(path,"w") as z:
            z.writestr("english.txt","Please bring 3 blue chairs.\nPlease bring 4 blue chairs.\n")
            z.writestr("zulu.txt","Letha 3 izihlalo.\nLetha 6 izihlalo.\n")
            z.writestr("readme.txt","English (en_ZA) & isiZulu (zu_ZA) Creative Commons Attribution 4.0")
        raw=path.read_bytes()
        spec=dict(provider="autshumato",bytes=len(raw),sha256=hashlib.sha256(raw).hexdigest(),pairs=2,raw_pairs=2,
                  members=["english.txt","zulu.txt"],readme="readme.txt",readme_language_marker="English (en_ZA) & isiZulu (zu_ZA)",
                  max_member_bytes=10000,license="CC BY 4.0",revision="test")
        with patch.dict(p.SOURCES,{"en-zu":spec}):
            self.assertEqual(p.build("en-zu",self.root)["pairs"],2)
            rows=p.examples("en","zu","Could you please bring blue chairs tomorrow?",self.root)
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]["target"],"Letha 3 izihlalo.")
            self.assertEqual(rows[0]["license"],"CC BY 4.0")
            self.assertEqual(rows[0]["provider"],"autshumato")
            self.assertFalse(p.examples("en","zu","Please bring 3 blue chairs.",self.root))
            self.assertEqual(p.verify("en-zu",self.root)["raw_pairs"],2)
