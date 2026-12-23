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

    def test_player_and_browser_use_general_app_development(self):
        from deepthort_local.chat_action_router import resolve,is_video_production_request
        from deepthort_local.long_music import requested_song_seconds
        for text in ('Make me a media player','Build a standalone audio/video player',
                     'Create an audio player that plays 3 minute songs','Create a video and audio player',
                     'Develop a web browser with local profiles','Make a browser','Write a Windows video player'):
            self.assertTrue(is_complete_project_request(text),text)
            self.assertIsNone(resolve(text),text)
            self.assertFalse(is_video_production_request(text),text)
            self.assertIsNone(requested_song_seconds(text),text)
        self.assertFalse(is_complete_project_request('Create a browser logo'))
        self.assertFalse(is_complete_project_request('Create a 3 minute song in MP3'))
        self.assertTrue(is_video_production_request('Create a 30 second video in WebM'))

    def test_apps_named_by_purpose_enter_scoped_planning_not_asset_tools(self):
        from deepthort_local.semantic_work import scope,decode
        from deepthort_local.chat_action_router import resolve,is_video_production_request
        from deepthort_local.long_music import requested_song_seconds
        for text in ('Make a calculator','Build a word processor','Develop a photo editor',
                     'Build an offline spreadsheet editor','Create an audio editor','Create a video editor',
                     'Make a web server','Make a database manager','Build a file explorer',
                     'Make a PDF viewer','Create a screen recorder','Make a physics simulator',
                     'Create a video generator','Could you build a standalone code editor?'):
            with self.subTest(text=text):
                self.assertTrue(is_complete_project_request(text))
                self.assertFalse(is_video_production_request(text))
                self.assertIsNone(requested_song_seconds(text))
                action=resolve(text)
                self.assertTrue(action is None or action['id']=='queue_input.plan')
                ctx=scope(text,r'D:\Cobble','(general)')
                self.assertTrue(ctx.allow_project and ctx.allow_fresh)
                # The host still offers a chat verdict and rejects arbitrary paths.
                self.assertEqual(decode('{"kind":"chat","destination":null}',ctx),('chat',None))
                with self.assertRaises(ValueError):
                    decode('{"kind":"project_work","destination":"E:/Unmentioned"}',ctx)
        for text in ('Make a calculator icon','Create a video editor tutorial','Make an image of a calculator',
                     'Make a spreadsheet','Create a 20 minute song','Create a video about a word processor',
                     'How do I make a calculator?','Do not build a photo editor','Make a calculator app icon',
                     'Create a browser application tutorial','Make a media player app interface',
                     '"Make a browser" is an example','“Make a calculator” is an example'):
            self.assertFalse(is_complete_project_request(text),text)

    def test_project_title_does_not_select_a_special_route(self):
        self.assertTrue(is_complete_project_request('Create a Xenon PE mod for X4'))
        self.assertTrue(requires_mixed_roadmap('Create a Xenon PE mod for X4'))
        self.assertTrue(requires_mixed_roadmap('Build a complete 2D space game for Android'))

    def test_desktop_chat_submits_exact_plan_once_including_attachments(self):
        import desktop_app as app
        with tempfile.TemporaryDirectory() as t:
            root=Path(t).resolve()
            attachment=root/'brief.txt';attachment.write_text('Include offline support.',encoding='utf-8')
            brief='Build a Windows desktop application with offline support.'
            ui=SimpleNamespace(input=Composer(brief),imported_spec_source=None,attachments=[attachment],
                current_chat='chat',active_job=None,active_conversation=None,project=root,_project_key=lambda:str(root),
                conversations=app.ConversationStore(root/'conversations.sqlite3'),
                _clear_imported_specification=Mock(),_reload_chat=Mock(),_render_reply_notice=Mock(),
                _log=Mock(),status=Mock(),node_ready=True,_invoke_chat_action=Mock())
            with patch.object(app,'record'):
                app.DeepThorTDesktop._queue_input(ui,'chat')
            rows=ui.conversations.thread('chat')
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['mode'],'draft_plan')
            self.assertEqual(rows[0]['state'],'pending')
            self.assertEqual(rows[0]['prompt'],brief)
            self.assertEqual(json.loads(rows[0]['attachments']),[str(attachment)])
            ui._invoke_chat_action.assert_not_called()

if __name__=='__main__':unittest.main()
