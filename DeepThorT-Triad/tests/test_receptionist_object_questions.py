"""Foreground question grammar and actual durable queue regression."""
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest

from deepthort_local.interactive_chat import ordinary_advice, advisory_address, team_handoff
from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.delegation import DelegationStore

class ForegroundObjectQuestions(unittest.TestCase):
    def test_varied_question_and_natural_paraphrases(self):
        for text in (
            "Receptionist, what verification label did our recorded job report?",
            "Which file did the team select?",
            "What colour scheme was the previous project using?",
            "Receptionist, which coding model is currently resident?",
            "What output filename has the current task recorded",
        ):
            with self.subTest(text=text):
                self.assertTrue(ordinary_advice(text))
                self.assertFalse(team_handoff(text))

    def test_existing_advice_and_discussion(self):
        for text in ("Receptionist, what did our recorded job report as its verification label?",
                     "Explain why the moon exhibits phases.", "How does the debugger work?",
                     "What if our story took place in a floating city?"):
            with self.subTest(text=text):
                self.assertTrue(ordinary_advice(text))

    def test_object_questions_do_not_consume_compound_orders(self):
        for text in (
            "Receptionist, what verification label did our recorded job report? Fix it",
            "Which label did it report and delete the file?",
            "Which label did it report, please delete it?",
            "Which file did we open? Send it to Bob.",
            "Which job did we finish; publish it?",
            "Receptionist, build a browser",
            "Please compose an 8-minute original song.",
            "Which file did the team select?\nInstall it.",
        ):
            with self.subTest(text=text):
                self.assertFalse(ordinary_advice(text))

    def test_new_grammar_is_still_read_only_and_scoped(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'conversations.sqlite3'
            conversations = ConversationStore(path)
            delegation = DelegationStore(path, Path(tmp) / 'assets')
            other = conversations.submit('other','mine','chat','Which file did our team choose?')
            work = conversations.submit('own','mine','chat','Build a browser.')
            semantic = conversations.submit('own','mine','chat','Which input file did we select?',semantic_owner=True)
            wanted = conversations.submit('own','mine','chat','Receptionist, what verification label did our recorded job report?')
            before = {i:conversations.get(i) for i in (other,work,semantic,wanted)}
            priority = SimpleNamespace(allowed=lambda _: False)
            row = delegation.next_interactive('mine','own',priority=priority,dedicated=True)
            self.assertEqual(row['id'],wanted)
            self.assertTrue(conversations.change(wanted,'running','Replying while project work continues',allowed=('pending',)))
            self.assertTrue(conversations.change(wanted,'responded','Read-only reply',response='Verified label CEDAR-516',allowed=('running',)))
            self.assertEqual(conversations.get(wanted)['state'],'responded')
            for i in (other,work,semantic):
                self.assertEqual(conversations.get(i),before[i])
            self.assertIsNone(delegation.next_interactive('mine','own',priority=priority,dedicated=True))

    def test_dedicated_does_not_bypass_removed_scope(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'conversation.sqlite3'
            conversations=ConversationStore(path)
            delegation=DelegationStore(path,Path(tmp)/'assets')
            ident=conversations.submit('chat','project','chat','Which file did the team select?')
            priority=SimpleNamespace(is_removed=lambda _:True,allowed=lambda _:True)
            self.assertIsNone(delegation.next_interactive('project','chat',priority=priority,dedicated=True))
            self.assertEqual(conversations.get(ident)['state'],'pending')

if __name__ == '__main__':
    unittest.main()
