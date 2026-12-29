"""Storage restart regression; the selector is scripted, not native inference."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock

from deepthort_local.conversation_memory import advice, run_once
from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.job_queue import JobStore
from deepthort_local.memory_governor import HEADER, canonical, retrieve
from deepthort_local.permanent_memory import assess_review_use, scoped_records
from deepthort_local.task_memory import sha

ORIGINAL = "Preserve docking clearance"
FOCUS = "docking clearance"
CHAT = "current"


def seed(root):
    jobs = JobStore(root / "jobs.sqlite3")
    chats = ConversationStore(root / "conversations.sqlite3")
    project = str(root / "project")
    other = str(root / "other")
    current = jobs.submit(project, CHAT, "plan", ORIGINAL)
    for p, c, detail, observation in (
        (project, CHAT, "Use cobalt docking clearance during startup.",
         "Owner review confirmed the silver docking clearance."),
        (project, "other-chat", "Use amber docking clearance during startup.", "amber docking clearance"),
        (other, CHAT, "Use ivory docking clearance during startup.", "ivory docking clearance"),
    ):
        request = chats.submit(c, p, "chat", detail)
        chats.change(request, "responded", "Responded", response="No evidence")
        if c == CHAT and p == project:
            active_source = request
        task = jobs.submit(p, c, "plan", ORIGINAL)
        jobs.remember(task, "verification", FOCUS, sha(ORIGINAL), sha(observation), observation)
        assert retrieve(jobs.path, project=p, chat_id=c, original=ORIGINAL,
                        focus=FOCUS, job_id=task)
    args = dict(project=project, chat_id=CHAT, original=ORIGINAL, focus=FOCUS, job_id=current)
    retained = next(row for row in retrieve(jobs.path, **args)
                    if "silver" in row["observation"])
    wording = "The clearance observation supports the owner check."
    council = Mock()
    council._run.return_value = json.dumps({"useful": [
        {"id": retained["id"], "review_quote": wording,
         "contribution": "The verified clearance informed the rule."}
    ]})
    assert assess_review_use(
        jobs.path, council, None, **args, session="seed", portion=0,
        memory=HEADER + canonical(retained) + "\n",
        chunk="Check owner before docking", answer="ACCEPT\n" + wording,
        review_identity=sha("approved review"),
    ) == 1
    prior = jobs.submit(project, CHAT, "plan", ORIGINAL)
    jobs.remember(prior, "verification", "docking clearance north hatch",
                  sha(ORIGINAL), sha("historical receipt"), "Open the north hatch.")
    assert any("north hatch" in item["observation"] for item in retrieve(jobs.path, **args))
    return dict(job=current, active_source=active_source, useful_id=retained["id"])


def recall(root, ids):
    jobs = JobStore(root / "jobs.sqlite3")
    chats = ConversationStore(root / "conversations.sqlite3")
    project = str(root / "project")
    request = chats.submit(CHAT, project, "chat", "Which docking clearance should I use during startup?")
    active_prompts = []

    def select(_, prompt, __):
        active_prompts.append(prompt)
        return json.dumps({"keep": ["C" + str(ids["active_source"])],
                           "reason": "Scoped prior user wording"})

    for _ in range(8):
        run_once(jobs.path, select)
        active = advice(jobs.path, chats.get(request))
        if active:
            break
    args = dict(project=project, chat_id=CHAT, original=ORIGINAL, focus=FOCUS, job_id=ids["job"])
    combined = retrieve(jobs.path, **args, read_only=True)
    fallback = retrieve(jobs.path, **dict(args, focus="north hatch"), read_only=True)
    retained = list(scoped_records(jobs.path, project, CHAT, sha(ORIGINAL)))
    return dict(active=active, request=request, active_prompts=active_prompts, combined=combined,
                preferred_ids=sorted(combined.preferred_ids), fallback=fallback,
                retained=retained)


def reopen_active(root, request):
    chats = ConversationStore(root / "conversations.sqlite3")
    return advice(root / "jobs.sqlite3", chats.get(request))


class SingleWorkerStorageRestartTests(unittest.TestCase):
    def test_three_scopes_survive_process_restart(self):
        with tempfile.TemporaryDirectory() as folder:
            def phase(name, *args):
                return json.loads(subprocess.check_output(
                    [sys.executable, "-m", "tests.test_single_worker_memory_restart",
                     name, folder, *args], text=True, timeout=30))
            ids = phase("seed")
            result = phase("recall", json.dumps(ids))
            self.assertEqual(phase("reopen", str(result["request"])), result["active"])
        self.assertIn("cobalt docking clearance", result["active"])
        self.assertTrue(result["active_prompts"])
        for foreign in ("amber docking clearance", "ivory docking clearance"):
            self.assertNotIn(foreign, json.dumps(result))
        self.assertEqual(result["preferred_ids"], [ids["useful_id"]])
        self.assertEqual(result["combined"][0]["id"], ids["useful_id"])
        self.assertIn("silver docking clearance", result["combined"][0]["observation"])
        self.assertNotIn("silver docking clearance", result["active"])
        self.assertTrue(any("north hatch" in row["observation"] for row in result["combined"][1:]))
        self.assertEqual(len(result["fallback"]), 1)
        self.assertIn("north hatch", result["fallback"][0]["observation"])
        self.assertEqual(len(result["retained"]), 1)
        self.assertIn("verified clearance", result["retained"][0]["assessment"]["contribution"])


if __name__ == "__main__":
    stage, folder, *extra = sys.argv[1:]
    actions = {"seed": seed, "recall": recall, "reopen": reopen_active}
    print(json.dumps(actions[stage](Path(folder), *(json.loads(value) for value in extra))))
