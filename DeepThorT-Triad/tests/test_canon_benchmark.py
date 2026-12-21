import json
import tempfile
import unittest
from pathlib import Path

from tests import canon_benchmark as cb


def fixture():
    return [dict(zip(("medium", "locator", "branch", "claim", "value"), row))
            for row in cb.TIDE_BELL]


class CanonBenchmark(unittest.TestCase):
    def test_carried_copy_and_character_belief_do_not_change_historical_fact(self):
        self.assertEqual(cb.evaluate(json.dumps(fixture())), [])

    def test_conflating_canon_with_belief_fails_even_if_copy_exists(self):
        data = fixture()
        row = next(r for r in data if r["branch"] == "B" and r["claim"] == "edition.printed")
        row["value"] = "yes"
        self.assertEqual(cb.evaluate(json.dumps(data))[0][0], "contradiction")

    def test_paraphrasing_shared_passage_and_losing_provenance_fail(self):
        data = fixture()
        for row in data:
            if row["branch"] == "B" and row["claim"] == "artifact.passage":
                row["value"] = "I heard a bell under water and counted the people."
            elif row["branch"] == "B" and row["claim"] == "artifact.origin":
                row["value"] = "B"
        self.assertEqual([kind for kind, _ in cb.evaluate(json.dumps(data))],
                         ["contradiction", "contradiction"])

    def test_duplicate_record_cannot_erase_conflict(self):
        data = fixture()
        duplicate = dict(data[0], value="no")
        self.assertIn("duplicate", [kind for kind, _ in cb.evaluate(json.dumps([duplicate, *data]))])

    def test_unknown_claim_and_missing_anchor_fail(self):
        data = fixture()
        data[0]["locator"] = "unknown#anchor"
        self.assertEqual([k for k, _ in cb.evaluate(json.dumps(data))], ["missing", "unverified"])

    def test_restart_keeps_separate_project_state_and_cannot_overwrite(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as td:
            ledger = Path(td) / "evidence.sqlite3"
            raw = json.dumps(fixture())
            cb.save_fixture_state(ledger, "project-one", "after-switch", raw)
            self.assertEqual(cb.reload_fixture_state(ledger, "project-one", "after-switch"), raw)
            self.assertIsNone(cb.reload_fixture_state(ledger, "project-two", "after-switch"))
            self.assertIsNone(cb.reload_fixture_state(ledger, "project-one", "before-switch"))
            with self.assertRaises(sqlite3.IntegrityError):
                cb.save_fixture_state(ledger, "project-one", "after-switch", raw)

    def test_wrong_soul_or_unrelated_landmark_revision_fails(self):
        data = fixture()
        for row in data:
            if row["branch"] == "B" and row["claim"] in {"incarnation.identity", "landmark.installed"}:
                row["value"] = "no"
        self.assertEqual(len(cb.evaluate(json.dumps(data))), 2)
