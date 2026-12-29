import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from deepthort_local import timeline_study as tool
from deepthort_local.chat_action_router import prepare_typed, resolve


class TimelineStudyWiringTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.spec = dict(dataset="dates.json", calendar="synthetic ordinal", start=0, split=20,
                         stop=40, tolerance=1, candidate=dict(name="early", period=10, anchor=0),
                         controls=[dict(name="shift", period=10, anchor=5)])
        self.data = dict(calendar=self.spec["calendar"], observations=[
            dict(day=day, source=f"fixture/{day}") for day in (0, 10, 25, 35)])
        self.dataset = self.root / "dates.json"
        self.dataset.write_text(json.dumps(self.data), encoding="utf8")
        self.spec_path = self.root / "study.json"
        self.spec_path.write_text(json.dumps(self.spec), encoding="utf8")

    def test_routed_preparation_and_reviewed_subprocess_report(self):
        chat = "Compare timeline cycles in my synthetic dates and keep the last twenty days held out"
        row = resolve(chat)
        self.assertEqual(row["id"], "tool.timeline_study")
        client = Mock()
        client.chat.return_value = json.dumps(dict(spec=self.spec, output="result.json"))
        prepared = prepare_typed(client, "fixture", row, chat, self.root, paths=("dates.json",))
        self.assertIn("REQUIRED PROJECT INPUT: dataset", client.chat.call_args.args[1])
        self.assertEqual(prepared["spec"], self.spec)
        self.assertFalse((self.root / "result.json").exists())
        plan, preview = tool.review(self.root, "study.json", prepared["output"])
        run = subprocess.run([sys.executable, "-m", "deepthort_local.timeline_study",
                              "--root", str(self.root), "--plan", json.dumps(plan)],
                             capture_output=True, check=True, timeout=20, text=True)
        receipt = json.loads(run.stdout)
        result = json.loads((self.root / "result.json").read_text(encoding="utf8"))
        self.assertEqual(preview["dataset_sha256"], receipt["dataset_sha256"])
        self.assertEqual(result["dataset"], receipt["dataset_sha256"])
        self.assertEqual(result["schedules"][0]["held_out"]["hits"], 0)
        self.assertEqual(result["schedules"][1]["held_out"]["matches"][0]["source"], "fixture/25")
        self.assertFalse(result["verifies_history_or_causation"])
        with self.assertRaises(ValueError):
            tool.execute(self.root, plan)

    def test_changed_data_missing_inputs_and_calendar_block_publication(self):
        plan, _ = tool.review(self.root, "study.json", "result.json")
        self.dataset.write_text(json.dumps(dict(self.data, calendar="unreviewed")), encoding="utf8")
        with self.assertRaises(ValueError):
            tool.execute(self.root, plan)
        with self.assertRaises(ValueError):
            tool.review(self.root, "study.json", "result.json")
        self.assertFalse((self.root / "result.json").exists())
        row = resolve("Compare timeline cycles")
        client = Mock()
        client.chat.return_value = json.dumps(dict(spec=dict(self.spec, dataset="invented.json"),
                                                   output="result.json"))
        with self.assertRaisesRegex(ValueError, "Input file missing"):
            prepare_typed(client, "fixture", row, "Compare timeline cycles", self.root)
