"""Whole project intent and exact desktop submission, with no model startup."""
import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
from deepthort_local.production_intent import is_complete_project_request,requires_mixed_roadmap

class Composer:
    def __init__(self,value):self.value=value
    def get(self,*args):return self.value
    def delete(self,*args):self.value=''
    def insert(self,*args):self.value=args[-1]

class ProductionIntentTests(unittest.TestCase):
    def test_complete_deliverable_not_component_or_question(self):
        for text in ('Build an Android space management game','JANUS, please make me a video game',
                     'Develop a Windows desktop application','Create a mod for X4',
                     'Build a website for my music','Make a complete 2D space strategy game'):
            self.assertTrue(is_complete_project_request(text),text)
        for text in ('Create a video about stars','Create a game soundtrack','Create a Word document about a game',
                     'Create a game design document','Make an image of a game character','Write a Python script',
                     'How do I build a game?','Do not create a game','Redesign your own application',
                     '"Build a game" is a phrase','Create a project plan'):
            self.assertFalse(is_complete_project_request(text),text)

    def test_specialized_x4_route_is_not_replaced(self):
        self.assertTrue(is_complete_project_request('Create a Xenon PE mod for X4'))
        self.assertFalse(requires_mixed_roadmap('Create a Xenon PE mod for X4'))
        self.assertTrue(requires_mixed_roadmap('Build a complete 2D space game for Android'))

    def test_desktop_chat_submits_exact_plan_once_including_attachments(self):
        import desktop_app as app
        with tempfile.TemporaryDirectory() as t:
            root=Path(t).resolve()
            attachment=root/'brief.txt';attachment.write_text('Include offline support.',encoding='utf-8')
            brief='Build a Windows desktop application with offline support.'
            ui=SimpleNamespace(input=Composer(brief),imported_spec_source=None,attachments=[attachment],
                current_chat='chat',project=root,_project_key=lambda:str(root),
                conversations=app.ConversationStore(root/'conversations.sqlite3'),
                _clear_imported_specification=Mock(),_reload_chat=Mock(),_render_reply_notice=Mock(),
                _log=Mock(),status=Mock(),node_ready=True,_invoke_chat_action=Mock())
            with patch.object(app,'record'),patch.object(app,'x4_request_in_context',return_value=False):
                app.DeepThorTDesktop._queue_input(ui,'chat')
            rows=ui.conversations.thread('chat')
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['mode'],'draft_plan')
            self.assertEqual(rows[0]['state'],'pending')
            self.assertEqual(rows[0]['prompt'],brief)
            self.assertEqual(json.loads(rows[0]['attachments']),[str(attachment)])
            ui._invoke_chat_action.assert_not_called()

if __name__=='__main__':unittest.main()
