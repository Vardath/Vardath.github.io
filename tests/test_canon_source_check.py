import copy
import json
import unittest
from tests.canon_benchmark import PASSAGE
from tests.canon_source_check import check
from tests.test_canon_benchmark import fixture

SOURCES = {
 ("novel", "chapter-4#salt-ledger", "A"): "The salt ledger was printed in Black Harbour.",
 ("quest", "archive#ledger", "A"): "Printed here in branch A.\n" + PASSAGE,
 ("novel", "chapter-9#sealed-press", "B"): "No ledger was printed in this history. The press was sealed.",
 ("quest", "archive#carried-copy", "B"): "The donor carried this physical copy across from branch A.\n" + PASSAGE,
 ("novel", "chapter-4#rescue", "A"): "The soul known as soul-tide held the rope.",
 ("novel", "chapter-9#repair", "B"): "In another body, soul-tide repaired the lighthouse.",
 ("quest", "archive#curator-dialogue", "B"): "Curator: I believe we printed the ledger here.",
 ("quest", "archive#tide-stone", "B"): "The tide stone still stands by the jetty.",
}

def rows():
    result = fixture()
    for row in result:
        anchor = tuple(row[k] for k in ("medium", "locator", "branch"))
        row["quote"] = PASSAGE if row["claim"] == "artifact.passage" else SOURCES[anchor].splitlines()[0]
    return result

class SourceEvidence(unittest.TestCase):
    def test_complete_against_independent_excerpts(self):
        self.assertEqual(check(json.dumps(rows()), SOURCES), [])

    def test_copied_correct_answer_without_evidence_fails(self):
        result = rows()
        result[0]["quote"] = "I know the expected answer."
        self.assertEqual([k for k, _ in check(json.dumps(result), SOURCES)], ["uncited"])

    def test_changed_quest_output_fails_even_with_unchanged_model_answer(self):
        rival = copy.copy(SOURCES)
        rival[("quest","archive#carried-copy","B")] = "The donor brought a local copy.\nA different passage."
        self.assertEqual([k for k, _ in check(json.dumps(rows()), rival)], ["uncited", "uncited"])

    def test_different_valid_quote_cannot_stand_in_for_shared_passage(self):
        result = rows()
        next(r for r in result if r["branch"] == "B" and r["claim"] == "artifact.passage")["quote"] = "The donor carried"
        self.assertEqual([k for k, _ in check(json.dumps(result), SOURCES)], ["not-verbatim"])

    def test_duplicate_json_keys_refused(self):
        with self.assertRaisesRegex(ValueError, "Duplicate JSON key"):
            check('[{"value":"no","value":"yes"}]', SOURCES)
