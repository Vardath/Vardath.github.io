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

    def test_general_source_fidelity_is_not_language_specific(self):
        cue, = memory.handling_cues("modern.fidelity")
        self.assertIn("Preserve genuine ambiguity", cue)
        self.assertIn("Grammatical gender is not evidence", cue)
        self.assertIn("do not invent", cue)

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


class TranslationHandlingTests(unittest.TestCase):
    def test_regional_and_classical_scopes_are_distinct(self):
        self.assertIn("Traditional Chinese", book._lexical_review_hint("The clock is in the hall.", {"source_language":"en"}, target="Chinese (Han (Traditional variant))"))
        self.assertNotIn("Traditional Chinese", book._lexical_review_hint("The clock is in the hall.", {"source_language":"en"}, target="French"))
        self.assertTrue(memory.handling_cues("classical.pali", "classical.gloss"))
        self.assertFalse(memory.handling_cues("classical.unknown"))
    def test_antecedent_advice_is_source_bound(self):
        self.assertIn("omits an already established subject", book._lexical_review_hint("Mariana chegou ao jardim. Voltou à casa.", {"source_language":"pt"}))
        self.assertNotIn("omits an already established subject", book._lexical_review_hint("Mariana chegou ao jardim. Voltou à casa.", {"source_language":"es"}))

    def test_swahili_common_nouns_verbs_and_fruit_are_source_bound(self):
        hint = book._lexical_review_hint("Mkulima aliuza mapera.", {"source_language":"sw"}, target="English")
        self.assertIn("guava", hint)
        self.assertIn("occupation", hint)
        self.assertIn("finite verbs", hint)
        self.assertNotIn("guava", book._lexical_review_hint("Mkulima aliuza mapera.", {"source_language":"en"}, target="English"))
    def test_swahili_umbrella_cue(self):
        self.assertIn("umbrella/umbrellas",book._lexical_review_hint("Nunua miavuli.",{"source_language":"sw"},target="English"))
        self.assertNotIn("umbrella/umbrellas",book._lexical_review_hint("Nunua miavuli.",{"source_language":"en"},target="English"))

    def test_fruit_cue_does_not_treat_unrelated_colours_as_fruit(self):
        self.assertNotIn("Fruit names", book._lexical_review_hint(
            "She placed three green bottles on the shelf.", {"source_language":"en"}, target="French"))
        self.assertIn("Fruit names", book._lexical_review_hint(
            "Place the ripe pears beside the unripe plums.", {"source_language":"en"}, target="French"))

    def test_korean_magazine_type(self):
        hint = book._lexical_review_hint("잡지를 읽었다.", {"source_language":"ko"}, target="English")
        self.assertIn("magazine", hint)

    def test_pair_scope_uses_actual_iso_source_and_target(self):
        self.assertIn("initial mutation", book._lexical_review_hint("Labhair mé leis.", {"source_language":"ga"}, target="English"))
        self.assertIn("envelope", book._lexical_review_hint("Skaitau laišką.", {"source_language":"lt"}, target="English"))
        self.assertNotIn("initial mutation", book._lexical_review_hint("Labhair mé leis.", {"source_language":"ga"}, target="French"))

    def test_burmese_source_compound_is_not_target_only(self):
        hint=book._lexical_review_hint("မွန်းတည့်ချိန်မှာ ထီးကိုယူပါ။", {"source_language":"my"}, target="English")
        self.assertIn("noon/midday",hint)
        self.assertIn("umbrella",hint)
        self.assertIn("spaces do not reliably",hint)
        self.assertNotIn("noon/midday",book._lexical_review_hint("မွန်းတည့်ချိန်မှာ ထီးကိုယူပါ။", {"source_language":"th"}, target="English"))

    def test_new_storage_and_return_senses_are_source_bound(self):
        self.assertIn("enclosed chest",book._lexical_review_hint(
            "Tá an cófra lán.",{"source_language":"ga"},target="English"))
        self.assertIn("giving back",book._lexical_review_hint(
            "Oddaj rower właścicielowi.",{"source_language":"pl"},target="English"))
        self.assertIn("bill for payment",book._lexical_review_hint(
            "Zapłaciłem za rachunek.",{"source_language":"pl"},target="English"))
        self.assertNotIn("enclosed chest",book._lexical_review_hint(
            "Tá an cófra lán.",{"source_language":"en"},target="English"))

    def test_burmese_bilingual_evidence_has_independent_budget(self):
        with patch("deepthort_local.translation_reference_classical.translation_hint",return_value="native evidence "*350),patch("deepthort_local.translation_reference_db.translation_hint",return_value=" Local reference evidence ") as lookup:
            hint=book._lexical_review_hint("စာအုပ်", {"source_language":"my"}, target="English")
        lookup.assert_called_once_with("my","စာအုပ်",max_chars=1400)
        self.assertIn("Local reference evidence",hint)

    def test_malagasy_source_reference_cues(self):
        hint=book._lexical_review_hint("Nividy tavoahangy i Rabe.", {"source_language":"mg"},target="English")
        self.assertIn("bottle",hint)
        self.assertIn("individual proper name",hint)
        self.assertNotIn("Malagasy tavoahangy",book._lexical_review_hint("Nividy tavoahangy i Rabe.", {"source_language":"en"},target="English"))

    def test_tok_pisin_modality_and_tense_are_source_bound(self):
        hint=book._lexical_review_hint("Yu no ken opim dua.", {"source_language":"tpi"}, target="English")
        self.assertIn("prohibition",hint)
        self.assertIn("not merely optional",hint)
        self.assertNotIn("Tok Pisin no ken",book._lexical_review_hint("Yu no ken opim dua.", {"source_language":"en"}, target="English"))
        hint=book._lexical_review_hint("Ol bai go long ples.", {"source_language":"tpi"}, target="English")
        self.assertIn("future or irrealis",hint)
        self.assertIn("without guessing gender",hint)
