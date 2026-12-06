import json
import queue
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch

from deepthort_local import semantic_work as work
from deepthort_local.conversation_workflow import ConversationStore

ROOT=r'D:\Cobble'
BRIEF=r"I'd like a modernized copy of Cobble in `D:\Cobble Studio`. Keep the original intact, learn the existing workflows, and carry the changes over with a selectable dragon border."
PROJECT=r'D:\Cobble Studio'

class SemanticWorkTests(unittest.TestCase):
    def test_new_phrasing_keeps_user_destination_and_entire_brief(self):
        from deepthort_local.separate_rebuild import request
        self.assertIsNone(request(BRIEF))   # The old command matcher does not accept it.
        scoped=work.scope(BRIEF,ROOT,'(general)')
        self.assertEqual(scoped.destinations,(PROJECT,))
        ask=Mock(return_value='{"kind":"rebuild_copy","destination":0}')
        self.assertEqual(work.interpret(ask,BRIEF,scoped),('rebuild_copy',PROJECT))
        packet=ask.call_args.args[0]
        self.assertIn('selectable dragon border',packet)
        self.assertIn('"allow_fresh": false',packet)
        alternate=work.scope(r'Make a redesigned copy of this installation under D:\CobbleStudio.',ROOT,'(general)')
        self.assertEqual(alternate.destinations,(r'D:\CobbleStudio',))

    def test_logged_native_path_response_selects_original_destination(self):
        request=(r"Examine d:\Cobble, read its documentation, then rebuild it in "
                 r"d:\CobbleUpgraded or use that one if it exists.")
        context=work.scope(request,ROOT,r'D:\CobbleUpgraded')
        ask=Mock(side_effect=['{"kind":"rebuild_copy","destination":null}\n\n**Explanation:** Rebuild the copy.',
                             '```json\n'+json.dumps({'kind':'rebuild_copy','destination':r'd:\CobbleUpgraded'})+'\n```'])
        self.assertEqual(work.interpret(ask,request,context),('rebuild_copy',r'd:\CobbleUpgraded'))
        self.assertEqual(ask.call_count,2)
        self.assertEqual(work.decode(json.dumps({'kind':'rebuild_copy','destination':'D:/COBBLEUPGRADED'}),context),
                         ('rebuild_copy',r'd:\CobbleUpgraded'))

    def test_literal_destination_cannot_add_change_or_authorize_a_path(self):
        context=work.scope(BRIEF,ROOT,'(general)')
        for choice in (r'D:\Cobble',r'D:\Other',r'E:\Cobble Studio',r'D:\Other\..\Cobble Studio',
                       r'D:\Cobble Studio:stream',r'\\?\D:\Cobble Studio',r'D:\Cobble Studio\New',
                       [PROJECT],'0'):
            with self.subTest(choice=choice),self.assertRaises(ValueError):
                work.decode(json.dumps({'kind':'rebuild_copy','destination':choice}),context)
        for name in ('chat','new_local_app'):
            with self.assertRaises(ValueError):
                work.decode(json.dumps({'kind':name,'destination':PROJECT}),context)
        self.assertEqual(work.decode('{"kind":"rebuild_copy","destination":null}',context),
                         ('needs_destination',None))

    def test_out_of_scope_model_output_cannot_create_a_path(self):
        scoped=work.scope(BRIEF,ROOT,'(general)')
        for invalid in ('{"kind":"rebuild_copy","destination":1}',
            '{"kind":"rebuild_copy","destination":true}',
            '{"kind":"install","destination":0}',
            '{"kind":"rebuild_copy","destination":0,"path":"C:/other"}',
            '{"kind":"rebuild_copy","destination":0,"destination":1}'):
            with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                work.decode(invalid,scoped)
        ctx=work.scope(r'Build a second copy of D:\Cobble on E:\Other',ROOT,'(general)')
        self.assertEqual(ctx.destinations,())
        self.assertEqual(work.decode('{"kind":"rebuild_copy","destination":null}',ctx),('needs_destination',None))
        self.assertIsNone(work.scope(r'An example: open D:\Cobble\..\Other',ROOT,'(general)'))

    def test_fresh_request_and_chat_are_distinct(self):
        x=work.scope('What I need is a little program for my book collection.',ROOT,'(general)')
        self.assertTrue(x.allow_fresh)
        self.assertEqual(work.decode('{"kind":"new_local_app","destination":null}',x),('new_local_app',None))
        self.assertEqual(work.decode('{"kind":"chat","destination":null}',x),('chat',None))

    def test_saved_owner_work_order_reaches_scoped_checkout_not_chat(self):
        from desktop_app import DeepThorTDesktop
        with tempfile.TemporaryDirectory() as folder:
            store=ConversationStore(Path(folder)/'conversations.sqlite3')
            ident=store.submit('chat','(general)','chat',BRIEF,semantic_owner=True)
            self.assertTrue(store.semantic_owner(store.get(ident)))
            self.assertFalse(store.semantic_owner(dict(store.get(ident),prompt='changed')))
            scheduled=store.submit('scheduled','(general)','chat',BRIEF)
            self.assertFalse(store.semantic_owner(store.get(scheduled)))
            store.change(ident,'running','routing')
            ui=SimpleNamespace(conversations=store,events=queue.Queue(),active_conversation=ident,
                planner_client=SimpleNamespace(chat_as=Mock(return_value=json.dumps(
                    {'kind':'rebuild_copy','destination':PROJECT}))),
                _project_work_is_enabled=lambda:True,_queue_view=lambda:SimpleNamespace(allowed=lambda r:True),
                _offer_separate_rebuild=Mock(),_render_reply_notice=Mock(),_conversation_reply=Mock())
            with patch('desktop_app.ROOT',ROOT),patch('desktop_app.STATE',Path(folder)):
                self.assertTrue(DeepThorTDesktop._route_owner_work(ui,store.get(ident),lambda:False))
                self.assertEqual(ui.events.get()[0],'conversation_stage')
                kind,*args=ui.events.get()
                self.assertEqual(kind,'semantic_work_ready')
                DeepThorTDesktop._finish_semantic_work(ui,*args)
            ui._offer_separate_rebuild.assert_called_once_with(BRIEF,ROOT,PROJECT,request_id=ident)
            ui._conversation_reply.assert_not_called()

    def test_destination_replacement_requires_owner_permission_not_model(self):
        brief=(r"Examine D:\Cobble and rebuild it in D:\CobbleUpgraded using the newer source. "
               "I have copied the last version of Cobble to the CobbleUpgraded folder so you have "
               "something to work with but feel free to delete it and start fresh, Cobble is newer.")
        target=r'D:\CobbleUpgraded'
        # The later informational clause is in the real owner's wording.
        for replacement in (brief,brief.replace('and start fresh','if you are not going to use it'),
                            brief.split('. I have')[0]+'. You may delete the old copy.'):
            with self.subTest(brief=replacement):
                scoped=work.scope(replacement,ROOT,target)
                self.assertTrue(work.permits_destination_replacement(replacement,scoped,target))
                self.assertFalse(work.permits_destination_replacement(replacement+' Never delete the old copy.',scoped,target))
        for unchanged in (BRIEF,brief.split('. I have')[0]+'. Start fresh.',brief.split('. I have')[0]+'. Replace the old copy.',
                          brief.split('. I have')[0]+'. Do not delete the old copy.',
                          brief+r' Compare the contents of D:\OtherCopy.'):
            ctx=work.scope(unchanged,ROOT,target)
            self.assertFalse(work.permits_destination_replacement(unchanged,ctx,target))

    def test_replacement_permission_is_forwarded_from_saved_owner_request(self):
        from desktop_app import DeepThorTDesktop
        brief=BRIEF+' You may delete the old copy.'
        with tempfile.TemporaryDirectory() as folder:
            store=ConversationStore(Path(folder)/'conversations.sqlite3')
            ident=store.submit('chat','(general)','chat',brief,semantic_owner=True)
            store.change(ident,'running','routing')
            ui=SimpleNamespace(conversations=store,events=queue.Queue(),active_conversation=ident,
                planner_client=SimpleNamespace(chat_as=Mock(return_value=json.dumps(
                    {'kind':'rebuild_copy','destination':PROJECT}))),
                _project_work_is_enabled=lambda:True,_queue_view=lambda:SimpleNamespace(allowed=lambda r:True),
                _offer_separate_rebuild=Mock(),_render_reply_notice=Mock())
            with patch('desktop_app.ROOT',ROOT),patch('desktop_app.STATE',Path(folder)):
                self.assertTrue(DeepThorTDesktop._route_owner_work(ui,store.get(ident),lambda:False))
                self.assertEqual(ui.events.get()[0],'conversation_stage')
                kind,*args=ui.events.get()
                self.assertEqual(kind,'semantic_work_ready')
                DeepThorTDesktop._finish_semantic_work(ui,*args)
            ui._offer_separate_rebuild.assert_called_once_with(brief,ROOT,PROJECT,request_id=ident,replace_existing=True)

    def test_model_chat_does_not_dispatch_a_job(self):
        from desktop_app import DeepThorTDesktop
        with tempfile.TemporaryDirectory() as folder:
            store=ConversationStore(Path(folder)/'conversations.sqlite3')
            ident=store.submit('chat','(general)','chat','Could you explain how Cobble makes a separate copy?',semantic_owner=True)
            ui=SimpleNamespace(conversations=store,events=queue.Queue(),
                planner_client=SimpleNamespace(chat_as=Mock(return_value='{"kind":"chat","destination":null}')))
            with patch('desktop_app.ROOT',ROOT),patch('desktop_app.STATE',Path(folder)):
                self.assertFalse(DeepThorTDesktop._route_owner_work(ui,store.get(ident),lambda:False))
            self.assertEqual(ui.events.get()[0],'conversation_stage')
            self.assertTrue(ui.events.empty())
