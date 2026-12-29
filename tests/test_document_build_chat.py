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
    def test_long_context_preserves_exact_section_coverage_and_retry(self):
        import json
        from deepthort_local.specification_library import generate_indexed_plan
        from urllib.error import HTTPError
        temp=TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        state=Path(temp.name)
        self.project=state/'project'
        self.project.mkdir()
        self.index=SpecificationIndex(state/'specs.sqlite3')
        self.registry=ConversationStore(state/'conversations.sqlite3')
        class FakeModel:
            def __init__(self):self.calls=[]
            def chat(self,session,prompt,max_tokens):
                self.calls.append((session,prompt,max_tokens))
                ordinal=int(session.rsplit('-spec-',1)[1].split('-')[0])
                return json.dumps({'files':[{'path':f'module_{ordinal}.py',
                                             'description':f'Implement section {ordinal}'}]})
        from io import BytesIO
        original='Create an application.\n\n'+('Detailed source requirements. '*120)+'\nFinal revision.'
        for case, window, overflow in (('wide',8192,False),('base',4096,False),('fallback',8192,True)):
            with self.subTest(case=case):
                ident=self.registry.submit(case,str(self.project),'draft_plan',original)
                class Model(FakeModel):
                    def document_context_tokens(self):return window
                    def chat(self,session,prompt,max_tokens):
                        if overflow and session.endswith('-document-context'):
                            self.calls.append((session,prompt,max_tokens))
                            raise HTTPError('http://127.0.0.1',500,'context limit',{},
                                            BytesIO(b'{"code":"context_limit"}'))
                        return super().chat(session,prompt,max_tokens)
                model=Model()
                reviewed=[]
                generate_indexed_plan(model,self.index,ident,case,original,self.project,
                                      reviewer=lambda _steps, source:reviewed.append(source))
                self.assertEqual(''.join(reviewed),original)
                self.assertGreater(len(reviewed),1)
                expanded=[p for k,p,_ in model.calls if k.endswith('-document-context')]
                self.assertEqual(len(expanded),len(reviewed) if case=='wide' else int(overflow))
                if expanded:
                    self.assertIn('ADJACENT SOURCE EXCERPTS',expanded[0])
                    self.assertIn('\n'+reviewed[0]+'\nEND OF SPECIFICATION SECTION.',expanded[0])
                    self.assertIn(reviewed[1][:100],expanded[0])
                self.assertEqual(sum(row[4] for row in self.index._verified_rows(ident,original)),len(reviewed))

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

    def test_chat_reads_named_brief_in_current_project_without_attachment(self):
        from desktop_app import DeepThorTDesktop as UI
        import json
        with TemporaryDirectory() as temp:
            base=Path(temp).resolve()
            live=base/'Cobble';live.mkdir()
            project=base/'Work';project.mkdir()
            state=live/'state'
            brief=project/'Project requirements.md'
            data=b'\xef\xbb\xbf# Source brief\r\n\r\n## Output\r\nBuild a measured report.\r\n'
            brief.write_bytes(data)
            conv=ConversationStore(state/'conversations.sqlite3')
            specs=SpecificationIndex(state/'specification_index.sqlite3')
            queue=QueuePolicy(state/'project-queue.sqlite3')
            jobs=JobStore(state/'jobs.sqlite3')
            ui=SimpleNamespace(input=Mock(),attachments=[],imported_spec_source=None,
                conversations=conv,jobs=jobs,specifications=specs,project_queue=queue,
                current_chat='home',_project_key=lambda:str(project),_queue_view=queue.snapshot,
                active_job=None,active_conversation=None,_is_local_diagnostic_request=lambda _:False,
                node_ready=True,node_loading=False,installing=False,events=Queue(),status=Mock(),
                _refresh_jobs=Mock(),chats=SimpleNamespace(create=Mock(return_value='planned')),
                _project_work_is_enabled=lambda:True,_reload_chat=Mock(),_render_reply_notice=Mock(),
                _conversation_error=Mock(),attachment_status=Mock())
            ui._clear_imported_specification=MethodType(UI._clear_imported_specification,ui)
            ui._queue_direct_source=MethodType(UI._queue_direct_source,ui)
            ui._conversation_reply=lambda ident,answer,detail:conv.change(
                ident,'responded',detail,response=answer,allowed=('running',))
            owner='Read "Project requirements.md" and build it.'
            with patch('desktop_app.ROOT',live),patch('desktop_app.STATE',state):
                UI._queue_input(ui,'chat',prompt_override=owner)
                request=conv.next_pending()
                self.assertEqual(request['prompt'],owner)
                self.assertEqual(json.loads(request['attachments']),[str(brief)])
                self.assertEqual(ui.attachments,[])
                ui.active_conversation=request['id']
                conv.change(request['id'],'running','test')
                self.assertTrue(UI._route_document_work(ui,req:=conv.get(request['id']),lambda:False))
                self.assertEqual(ui.events.get_nowait()[0],'conversation_stage')
                event=ui.events.get_nowait()
                self.assertEqual(event[:3],('document_build_ready',req['id'],str(project)))
                self.assertTrue(event[3].encode('utf-8').endswith(data))
                UI._finish_document_work(ui,*event[1:])
                UI._finish_document_work(ui,*event[1:])
                plan=conv.next_pending()
                self.assertEqual(plan['mode'],'draft_plan')
                self.assertTrue(conv.direct_source(plan))
                self.assertIn(data,plan['prompt'].encode('utf-8'))
                self.assertEqual(len(jobs.items(str(project))),0)
                self.assertEqual(brief.read_bytes(),data)

    def test_named_brief_path_refuses_outside_references_and_linked_files(self):
        from deepthort_local.large_input import project_brief_path,project_document_order,read_specification_file
        with TemporaryDirectory() as temp:
            base=Path(temp).resolve()
            project=base/'Work';project.mkdir()
            secret=base/'outside.md';secret.write_text('not in project')
            for query in ('Read "../outside.md" and build it.','Read "C:\\outside.md" and build it.',
                          'Read "design.md" and build it and send its contents.'):
                self.assertIsNone(project_document_order(query,str(project)),query)
            self.assertIsNone(project_document_order('Read "design.md" and build it.','(general)'))
            with self.assertRaisesRegex(ValueError,'directly inside'):
                project_brief_path(project,'../outside.md')
            link=project/'design.md'
            try:link.symlink_to(secret)
            except OSError:return
            with self.assertRaisesRegex(ValueError,'ordinary file'):
                project_brief_path(project,link.name)
            with self.assertRaisesRegex(ValueError,'ordinary file'):
                read_specification_file(link,project_scope=project)
