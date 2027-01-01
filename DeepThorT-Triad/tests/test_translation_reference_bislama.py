"""Test the reference adapter with small independent fixtures, no network."""
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from deepthort_local import translation_reference_classical as classical
from deepthort_local import translation_reference_bislama as b
from deepthort_local import translation_reference_db as ref


class BislamaReferenceTests(unittest.TestCase):
    def test_bidirectional_build_preserves_candidates_and_provenance(self):
        records = [
            {"bislama": "abu", "english": "grandparent", "word_type": "noun",
             "notes": "grandfather or grandmother", "bi_en_page": 1, "en_bi_page": 27},
            {"bislama": "bubu", "english": "grandparent", "word_type": "noun",
             "notes": "", "bi_en_page": 10, "en_bi_page": 27},
            {"bislama": "mi", "english": "I", "word_type": "pronoun",
             "notes": "I, me", "bi_en_page": 45, "en_bi_page": 36},
        ]
        with TemporaryDirectory() as path:
            root = Path(path)
            spec = {"format":"bislama-spelling", "license":"GPL-2.0",
                    "language":"bi","repo":"fixture","revision":b.REVISION,
                    "citation":"Independent miniature test fixture",
                    "files":{}, "counts":{"BI-EN.pdf":3},
                    "expected_bislama_keys":3,"expected_english_keys":2,
                    "expected_reverse_links":3}
            with patch.object(classical,"sources",return_value={b.NAME:spec}), patch.object(b,"records",return_value=records):
                base = classical._dir(b.NAME, root)
                base.mkdir(parents=True)
                for name in b.SOURCES:
                    raw = ("fixture:"+name).encode()
                    (base/name).write_bytes(raw)
                    spec["files"][name] = {"url":b.SOURCES[name][0],"bytes":len(raw),
                                          "sha256":hashlib.sha256(raw).hexdigest()}
                classical.acquire(b.NAME,root,0)
                self.assertTrue((base/"COPYING.GPL-2.txt").is_file())
                self.assertEqual(classical.build(b.NAME,root,0),
                                 {"entries":3,"forms":3,"bislama_keys":3,"english_keys":2,"reverse_links":3})
                self.assertEqual(b.index_lookup("bis","bubu",root)[0]["english"],"grandparent")
                self.assertEqual([r["bislama"] for r in b.index_lookup("en","grandparent",root)],["abu","bubu"])
                self.assertIn("grandfather or grandmother",b.translation_hint("eng","bis","grandparent",root))
                self.assertIn('"page": 27',ref.target_translation_hint("en","Bislama","grandparent",root))
                self.assertIn('"term": "grandparent"',b.translation_hint("bis","en","bubu",root))
                self.assertFalse(b.translation_hint("fr","bi","grandparent",root))
                self.assertFalse(b.index_lookup("fr","bubu",root))
                (base/"bislama.txt").write_bytes(b"changed")
                with self.assertRaisesRegex(ValueError,"source mismatch"):
                    classical.verify(b.NAME,root)


    def test_bundled_full_source_acquires_without_network_and_rejects_corruption(self):
        with TemporaryDirectory() as path:
            root=Path(path)
            with patch.object(classical.urllib.request, "build_opener") as opener:
                opener.return_value.open.side_effect=AssertionError("network forbidden")
                base=classical.acquire(b.NAME,root,0)
                b.verify_sources(base)
                # Full PDF extraction and two-way reconciliation run in the
                # installed-runtime gate with its pinned pypdf dependency.
                self.assertTrue((base/"COPYING.GPL-2.txt").is_file())
                self.assertTrue((base/"INDEX-LICENSE.txt").is_file())
                opener.return_value.open.assert_not_called()
            (base/"BI-EN.pdf").write_bytes(b"corrupt")
            with self.assertRaisesRegex(ValueError,"Changed classical source"):
                classical.acquire(b.NAME,root,0)

    def test_wrong_bundled_source_fails_closed(self):
        with TemporaryDirectory() as path:
            root=Path(path)
            with patch.object(classical,"_verified",return_value=False), patch.object(classical.urllib.request,"build_opener") as opener:
                with self.assertRaisesRegex(ValueError,"Missing or modified bundled Bislama source"):
                    classical.acquire(b.NAME,root,0)
                opener.return_value.open.assert_not_called()
