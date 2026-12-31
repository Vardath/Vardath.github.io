import hashlib,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from deepthort_local import translation_reference_volapuk_history as v, translation_reference_db as db

class VolapukHistoricalReference(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name)
        base=v._base(self.root);base.mkdir()
        source={"wood.txt":b"TEST-ONLY: not historical evidence.\nHouse: dom.\nDOM: house.\nVAT: water.\nVAT: weight.\n","sprague.txt":b"Test-only grammar line describing personal pronouns, not source evidence.\n"}
        specs={}
        for name,data in source.items():
            (base/name).write_bytes(data)
            specs[name]=dict(v.SOURCES[name],bytes=len(data),sha256=hashlib.sha256(data).hexdigest())
        p=patch.object(v,"SOURCES",specs);p.start();self.addCleanup(p.stop)
        self.addCleanup(v._cached_source.cache_clear)
    def test_exact_directional_lookup_preserves_ambiguity(self):
        self.assertTrue(v.ready(self.root))
        self.assertEqual(v.verify(self.root)["wood.txt"]["indexed_headword_like_lines"],5)
        self.assertEqual(v.lookup("house",self.root)[0]["matched_line"],"House: dom.")
        self.assertEqual(v.lookup("dom",self.root)[0]["matched_line"],"DOM: house.")
        self.assertEqual(len(v.lookup("VAT",self.root)),2)
        self.assertIn("unproofread OCR",db.reference_question('Volapük dictionary meaning of "dom"',self.root))
    def test_grammar_and_tamper(self):
        self.assertIn("personal pronouns",v.question("Explain Volapük pronouns",self.root))
        self.assertEqual(v.question("Explain German pronouns",self.root),"")
        (v._base(self.root)/"wood.txt").write_bytes(b"broken")
        self.assertFalse(v.ready(self.root))
        self.assertEqual(v.lookup("house",self.root),[])
        with self.assertRaises(ValueError):v.verify(self.root)
