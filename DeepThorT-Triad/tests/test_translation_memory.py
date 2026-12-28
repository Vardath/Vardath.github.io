import json
import unittest
from unittest.mock import patch
from deepthort_local import book_translation as book
from deepthort_local import translation_memory as memory


class TranslationMemoryTests(unittest.TestCase):
    def test_shipped_memory_is_local_and_well_formed(self):
        data = json.loads(memory.MEMORY.read_text(encoding="utf8"))
        self.assertGreaterEqual(len(data["languages"]), 12)
        self.assertGreaterEqual(sum(map(len, data["languages"].values())), 50)
        self.assertTrue(memory.reviewed_cues("ko"))

    def test_retrieves_advice_for_new_context_not_a_cached_answer(self):
        # Unseen contexts use lexical facts without storing entire translations.
        self.assertIn("direction of transfer", book._lexical_review_hint(
            "La biblioteca va manllevar un mapa.", {"source_language": "ca"}))
        self.assertIn("one negation", book._lexical_review_hint(
            "Sy het die trein nie gehoor nie.", {"source_language": "af"}))
        self.assertIn("restrict the object", book._lexical_review_hint(
            "青い傘だけを選んだ。", {"source_language": "ja"}))
        self.assertEqual(book._lexical_review_hint(
            "La biblioteca va manllevar un mapa.", {"source_language_candidates": ["ca", "es"]}), "")

    def test_missing_memory_never_becomes_an_answer(self):
        with patch.object(memory, "_load", side_effect=OSError("missing")):
            self.assertEqual(memory.reviewed_cues("en"), ())
            self.assertEqual(book._lexical_review_hint(
                "Only then open the window.", {"source_language": "en"}), "")

    def test_memory_never_writes_or_publishes_a_translation(self):
        data = memory.MEMORY.read_bytes()
        book._lexical_review_hint("Only then close the door.", {"source_language": "en"})
        self.assertEqual(memory.MEMORY.read_bytes(), data)


if __name__ == "__main__":
    unittest.main()
