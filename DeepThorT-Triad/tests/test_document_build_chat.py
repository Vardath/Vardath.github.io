"""Regression for the plain-English Send -> attached Markdown -> Planning path."""
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from types import MethodType, SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch
import os

from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.job_queue import JobStore
from deepthort_local.large_input import document_build_order, read_specification_file
from deepthort_local.project_queue import QueuePolicy, inventory
from deepthort_local.specification_library import SpecificationIndex


class DocumentBuildChat(TestCase):
    def test_replay_from_composer_through_visible_persisted_index(self):
        from desktop_app import DeepThorTDesktop as UI
        with TemporaryDirectory() as temp:
            base=Path(temp).resolve()
            root=base/'Cobble';root.mkdir()
            state=root/'state'
            source=base/'8 Space.md'
            actual=os.getenv('COBBLE_PRIVATE_SPEC_REPLAY')
            data=(Path(actual).read_bytes() if actual else
                  ('# Galactic project\r\n'+''.join(f'## Requirement {i}\r\n'+'Keep exact gameplay requirements. '*20+'\r\n' for i in range(401))+'FINISH').encode())
            source.write_bytes(data)
            conv=ConversationStore(state/'conversations.sqlite3')
            specs=SpecificationIndex(state/'specification_index.sqlite3')
            jobs=JobStore(state/'jobs.sqlite3')
            queue=QueuePolicy(state/'project-queue.sqlite3')
            original=r'read 8 space.md, build it in d:\8Space'
            app=SimpleNamespace(input=Mock(),attachments=[str(source)],imported_spec_source=None,
                conversations=conv,jobs=jobs,specifications=specs,project_queue=queue,
                current_chat='general-chat',_project_key=lambda:'(general)',_queue_view=queue.snapshot,
                active_job=None,active_conversation=None,_is_local_diagnostic_request=lambda _:False,node_ready=True,node_loading=False,installing=False,
                events=Queue(),status=Mock(),_refresh_jobs=Mock(),chats=SimpleNamespace(create=Mock(return_value='new-plan')),
                _project_work_is_enabled=lambda:True,_reload_chat=Mock(),_render_reply_notice=Mock(),
                _conversation_error=Mock(side_effect=AssertionError('Unexpected admission failure')))
            app.input.get.return_value=original
            app._clear_imported_specification=MethodType(UI._clear_imported_specification,app)
            app.attachment_status=Mock()
            app._queue_direct_source=MethodType(UI._queue_direct_source,app)
            app._conversation_reply=lambda ident,answer,detail: conv.change(
                ident,'responded',detail,response=answer,allowed=('running',))
            destination=base/'8Space'
            def named(target, live, local_state):
                self.assertEqual(target,r'd:\8Space')
                self.assertEqual(live,root)
                destination.mkdir()
                return destination
            with (patch('desktop_app.ROOT',root),patch('desktop_app.STATE',state),
                  patch('deepthort_local.direct_chat_work.named_workspace',side_effect=named),
                  patch('deepthort_local.chat_action_router.resolve',side_effect=AssertionError('No generic action'))):
                UI._queue_input(app,'chat')
                req=conv.next_pending();self.assertEqual(req['prompt'],original)
                self.assertTrue(conv.semantic_owner(req))
                app.active_conversation=req['id'];conv.change(req['id'],'running','test claim')
                self.assertTrue(UI._route_document_work(app,req,lambda:False))
                stage=app.events.get_nowait();self.assertEqual(stage[0],'conversation_stage')
                event=app.events.get_nowait();self.assertEqual(event[0],'document_build_ready')
                UI._finish_document_work(app,*event[1:])
                UI._finish_document_work(app,*event[1:]) # duplicate event must not enqueue twice
                rows=inventory(conv.path,jobs.path)
                self.assertEqual([(r['kind'],r['project']) for r in rows],[('prompt',str(destination))])
                plan=conv.get(rows[0]['id']);self.assertIn(read_specification_file(source),plan['prompt'])
                self.assertTrue(conv.direct_source(plan));self.assertEqual(plan['mode'],'draft_plan')
                progress=specs.status(plan['id'],plan['prompt'])
                self.assertGreater(progress['sections'],60);self.assertEqual(progress['characters'],len(plan['prompt']))
                self.assertEqual(source.read_bytes(),data)
                self.assertFalse(any(destination.iterdir()))
                self.assertIn('Source planning',conv.get(req['id'])['response'])
                print(f'Indexed {progress["characters"]:,} characters across {progress["sections"]} sections; one pending plan; no executable job.')

    def test_attachment_presence_does_not_open_document_or_call_model(self):
        from desktop_app import DeepThorTDesktop as UI
        with TemporaryDirectory() as temp:
            conv=ConversationStore(Path(temp)/'conversations.sqlite3')
            source={'path':str(Path(temp)/'Main design.md')}
            app=SimpleNamespace(input=Mock(),attachments=[],imported_spec_source=source,conversations=conv,
                current_chat='chat',_project_key=lambda:'(general)',_reload_chat=Mock())
            app.input.get.return_value='I attached a file, do you see it?'
            with patch('deepthort_local.large_input.read_specification_file',side_effect=AssertionError('No file read')):
                UI._queue_input(app,'chat')
            row=conv.thread('chat')[0]
            self.assertEqual(row['state'],'responded')
            self.assertIn('Main design.md',row['response'])
            self.assertIs(app.imported_spec_source,source)

    def test_destinations_only_come_from_top_level_owner_instruction(self):
        for nonwork in ('Do not read 8 Space.md, build it in D:\\8Space',
                        '"Read 8 Space.md, build it in D:\\8Space"',
                        'read D:\\private.md, build it in D:\\8Space',
                        'read 8 Space.md, build it in D:\\8Space and delete old files',
                        'read 8 Space.md, build it in D:\\8Space\\..\\Windows'):
            self.assertIsNone(document_build_order(nonwork),nonwork)
        self.assertEqual(document_build_order('Use the attachment, then build the game in "D:\\My Game"'),('',r'D:\My Game'))
