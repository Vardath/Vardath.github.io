import json
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import Mock

from deepthort_local import scene_options
from deepthort_local.chat_action_router import prepare_typed, resolve


class SceneOptionsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.source = self.root / "approved.json"
        self.source.write_text('{"facts":{"bell":"silent"}}', encoding="utf8")
        self.baseline = self.source.read_bytes()
        self.spec = dict(canon="approved.json", options=[
            dict(angle="Protect the gatekeeper", voice="Short and spare", viewpoint="Iris",
                 prose="No bell. Iris pocketed the broken clapper.", facts=dict(bell="silent")),
            dict(angle="Trade away the gate key", voice="Flowing and rueful", viewpoint="Mora",
                 prose="The silence was the only thing Mora had left to bargain with.", facts=dict(bell="silent"))])

    def prepare(self):
        chat = "Draft contrasting scenes. Canon: bell is silent. Use approved.json."
        row = resolve(chat)
        self.assertEqual(row["id"], "tool.scene_options")
        client = Mock()
        client.chat.return_value = json.dumps(dict(spec=self.spec, output="draft.json"))
        prepared = prepare_typed(client, "fixture", row, chat, self.root, paths=("approved.json",))
        self.assertIn("REQUIRED PROJECT INPUT: canon", client.chat.call_args.args[1])
        self.assertFalse((self.root / "draft.json").exists())
        (self.root / "spec.json").write_text(json.dumps(prepared["spec"]), encoding="utf8")
        return scene_options.review(self.root, "spec.json", prepared["output"])

    def test_model_proposal_to_review_and_real_child(self):
        plan, preview = self.prepare()
        self.assertFalse(preview["prose_reconciled"])
        proc = subprocess.run([sys.executable, "-m", "deepthort_local.scene_options", "--root",
                              str(self.root), "--plan", json.dumps(plan)], timeout=20, check=True,
                              capture_output=True, text=True)
        self.assertFalse(json.loads(proc.stdout)["canon_changed"])
        output = json.loads((self.root / "draft.json").read_text(encoding="utf8"))
        self.assertEqual(output["options"], self.spec["options"])
        self.assertEqual(self.source.read_bytes(), self.baseline)
        with self.assertRaises(ValueError):
            scene_options.execute(self.root, plan)

    def test_changed_source_blocks_after_review(self):
        plan, _ = self.prepare()
        self.source.write_text('{"facts":{"bell":"ringing"}}', encoding="utf8")
        with self.assertRaises(ValueError):
            scene_options.execute(self.root, plan)
        self.assertFalse((self.root / "draft.json").exists())

    def test_unknown_or_contradictory_citation_is_blocked(self):
        for facts in ({"bell":"ringing"}, {"made-up":"yes"}):
            self.spec["options"][0]["facts"] = facts
            with self.assertRaisesRegex(ValueError, "unknown or conflicting"):
                self.prepare()

    def test_cosmetic_duplicate_does_not_qualify(self):
        self.spec["options"][1]["prose"] = self.spec["options"][0]["prose"].swapcase()+"!!"
        with self.assertRaisesRegex(ValueError, "must differ"):
            self.prepare()

    def test_near_copy_with_different_style_label_is_rejected(self):
        self.spec["options"][0]["prose"] = ("No bell rang. Iris pocketed the broken clapper as the "
            "gatekeeper watched the empty road and listened for footsteps behind the gate.")
        self.spec["options"][1]["prose"] = self.spec["options"][0]["prose"].replace("empty", "dark")
        with self.assertRaisesRegex(ValueError, "near copies"):
            self.prepare()

    def test_different_prose_with_shared_canon_is_allowed(self):
        self.spec["options"][0]["prose"] = ("No bell rang. Iris pocketed the broken clapper as the "
            "gatekeeper watched the empty road and listened for footsteps behind the gate.")
        self.spec["options"][1]["prose"] = ("The gatekeeper could not bring herself to disturb the "
            "silent bell, and in her heart she counted all the years since Iris had come home.")
        plan,_=self.prepare()
        self.assertEqual(scene_options.execute(self.root,plan)["status"],"drafted")
