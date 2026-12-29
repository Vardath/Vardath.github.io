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

    def test_fresh_no_path_route_typed_native_schema_and_retry(self):
        from deepthort_local.chat_action_router import typed_generation_schema
        raw='Make me a calculator that works offline'
        context=work.scope(raw,ROOT,'(general)')
        # Observed native failure: an invented object/path is not a valid
        # fresh app result. The model may choose only the grounded kinds.
        ask=Mock(side_effect=['{"kind":"project_work","destination":{"folder":"offline_calculator","deliverable":"calculator"}}',
                              '{"kind":"new_local_app","destination":null}'])
        self.assertEqual(work.interpret(ask,raw,context),('new_local_app',None))
        for call in ask.call_args_list:
            packet=call.args[0]
            self.assertTrue(packet.startswith(work.FRESH_INTENT_PREFIX))
            self.assertIn(raw,packet)
            schema=json.loads(typed_generation_schema([{'role':'user','content':packet}]))
            self.assertEqual(set(schema['properties']['kind']['enum']),{'new_local_app','project_work','chat'})
            self.assertEqual(schema['properties']['destination'],{'type':'null'})
            self.assertFalse(schema['additionalProperties'])
        self.assertIsNone(typed_generation_schema([{'role':'user','content':work.packet(BRIEF,work.scope(BRIEF,ROOT,'(general)'))}]))
        self.assertEqual(work.decode('{"kind":"project_work","destination":null}',context),('needs_work_folder',None))
        with self.assertRaises(ValueError):
            work.decode('{"kind":"new_local_app","destination":"D:/Invented"}',context)

    def test_fresh_scope_blocks_informational_question_and_requires_game_folder(self):
        for raw,expected in [('What features does a spreadsheet editor app have?',('chat',None)),
                             ('Which functions can a photo editor app perform?',('chat',None)),
                             ('Build a game with a small playable map',('needs_work_folder',None)),
                             ('Could you create a small 3D game?',('needs_work_folder',None))]:
            context=work.scope(raw,ROOT,'(general)')
            # General app cue guards the ambiguous purpose; no speculative
            # model-selected action can convert a question into work.
            if context is None and expected[0]=='chat':continue
            ask=Mock(return_value='{"kind":"new_local_app","destination":null}')
            self.assertEqual(work.interpret(ask,raw,context),expected)
            ask.assert_not_called()
        raw='Create a photo editor app with resizing'
        ask=Mock(return_value='{"kind":"new_local_app","destination":null}')
        self.assertEqual(work.interpret(ask,raw,work.scope(raw,ROOT,'(general)')),('new_local_app',None))
        ask.assert_called_once()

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


class ChatWorkspaceTests(unittest.TestCase):
    brief = r'Build an invoice-tracking desktop app in "E:\Projects\Invoice App".'
    sidebar = r'D:\Unrelated'
    target = r'E:\Projects\Invoice App'

    def test_named_project_is_independent_of_sidebar(self):
        for shown in ('(general)', self.sidebar):
            context = work.scope(self.brief, ROOT, shown)
            self.assertEqual(context.work_paths, (self.target,))
            self.assertEqual(work.decode(json.dumps({'kind':'project_work','destination':self.target}),context),
                             ('project_work',self.target))
            for other in (self.sidebar, str(Path(self.target)/'invented')):
                with self.assertRaises(ValueError):
                    work.decode(json.dumps({'kind':'project_work','destination':other}),context)
        context=work.scope('Build a desktop dashboard.',ROOT,self.sidebar)
        self.assertEqual(work.decode('{"kind":"project_work","destination":null}', context),
                         ('needs_work_folder',None))

    def test_huge_brief_routing_keeps_exact_named_folder(self):
        brief = self.brief + '\n' + 'Keep the existing workflow and accessibility requirements.\n' * 3600
        context = work.scope(brief,ROOT,self.sidebar)
        self.assertEqual(context.work_paths,(self.target,))
        self.assertLess(len(work.packet(brief,context)),17000)
        self.assertGreater(len(brief),200000)

    def test_no_picker_and_exact_folder_reaches_planning(self):
        from desktop_app import DeepThorTDesktop as Desktop
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            store=ConversationStore(root/'requests.sqlite3')
            ui=SimpleNamespace(conversations=store, current_chat='original',project=Path('sidebar'),
                input=Mock(), status=Mock(),attachments=[],imported_spec_source=None,
                active_job=None,active_conversation=None,events=queue.Queue(),reply_stage='',
                node_ready=True,node_loading=False,installing=False,
                _project_key=lambda:self.sidebar,_project_work_is_enabled=lambda:True,
                _queue_view=lambda:SimpleNamespace(allowed=lambda row:True),
                _choose_project=Mock(side_effect=AssertionError('unexpected folder selector')),
                _clear_imported_specification=Mock(),_reload_chat=Mock(),_log=Mock(),_render_reply_notice=Mock(),
                _auto_start_if_installed=Mock(),_queue_direct_source=Mock(return_value=83),
                _is_local_diagnostic_request=lambda text:False,
                _conversation_reply=Mock(),
                planner_client=SimpleNamespace(chat_as=Mock(return_value=json.dumps(
                    {'kind':'project_work','destination': self.target}))))
            ui.input.get.return_value=self.brief
            with patch('desktop_app.ROOT',ROOT),patch('desktop_app.STATE',root),\
                    patch.object(Desktop,'_chat_work_control',return_value=False),\
                    patch('deepthort_local.direct_chat_work.named_workspace',return_value=root/'destination') as prep:
                Desktop._queue_input(ui,'chat')
                row=store.thread('original')[0]
                self.assertEqual(row['prompt'],self.brief)
                self.assertTrue(store.semantic_owner(row))
                store.change(row['id'],'running','checking destination')
                ui.active_conversation=row['id']
                self.assertTrue(Desktop._route_owner_work(ui,store.get(row['id']),lambda:False))
                self.assertEqual(ui.events.get()[0],'conversation_stage')
                event,*args=ui.events.get()
                self.assertEqual(event,'semantic_work_ready')
                Desktop._finish_semantic_work(ui,*args)
                prep.assert_called_once_with(self.target,ROOT,root)
                ui._queue_direct_source.assert_called_once_with(self.brief,root/'destination',origin_id=row['id'])
                ui._choose_project.assert_not_called()
                self.assertEqual(ui.project,Path('sidebar'))

    def test_ask_in_chat_then_preserve_brief_when_owner_answers(self):
        from desktop_app import DeepThorTDesktop as Desktop
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            store=ConversationStore(root/'requests.sqlite3')
            brief='Build a desktop invoice tool.'
            ident=store.submit('original',self.sidebar,'chat',brief,semantic_owner=True)
            store.change(ident,'running','awaiting reply')
            ui=SimpleNamespace(conversations=store, current_chat='original',project=Path('sidebar'),
                input=Mock(),status=Mock(),attachments=[],imported_spec_source=None,active_conversation=ident,
                _project_key=lambda:self.sidebar,_project_work_is_enabled=lambda:True,
                _queue_view=lambda:SimpleNamespace(allowed=lambda row:True),
                _reload_chat=Mock(),_render_reply_notice=Mock(),_auto_start_if_installed=Mock(),
                _clear_imported_specification=Mock())
            with patch('desktop_app.ROOT',ROOT),patch('desktop_app.STATE',root):
                Desktop._finish_semantic_work(ui,ident,'needs_work_folder',None)
                self.assertEqual(store.get(ident)['detail'],work.FOLDER_QUESTION)
                self.assertIn('Reply here',store.get(ident)['response'])
                ui.input.get.return_value='Use "'+self.target+'".'
                Desktop._queue_input(ui,'chat')
            retry=store.thread('original')[-1]
            self.assertTrue(store.semantic_owner(retry))
            self.assertTrue(retry['prompt'].startswith(brief))
            self.assertIn(self.target,retry['prompt'])
            self.assertEqual(retry['state'],'pending')

    def test_direct_workspace_uses_exact_folder_without_touching_live_app(self):
        from deepthort_local.direct_chat_work import named_workspace
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            live=root/'Cobble';live.mkdir()
            state=live/'state';state.mkdir()
            destination=root/'Invoice App'
            self.assertEqual(named_workspace(destination,live,state),destination)
            (destination/'keep.txt').write_text('keep me')
            self.assertEqual(named_workspace(destination,live,state),destination)
            self.assertEqual((destination/'keep.txt').read_text(),'keep me')
            for rejected in (live,state,live/'runtime',root,root/'a.py',root/'missing'/'child'):
                with self.subTest(rejected=rejected),self.assertRaises(ValueError):
                    named_workspace(rejected,live,state)

    def test_related_builds_keep_separate_output_and_reference_scopes(self):
        game=r'E:\Projects\Game'
        companion=r'F:\Projects\Companion'
        reference=r'G:\Reference Art'
        brief=f'Build a game in "{game}" and its companion app in "{companion}"; read "{reference}" for reference.'
        scope=work.scope(brief,ROOT,self.sidebar)
        value={'kind':'project_set','destination':{'outputs':[
            {'folder':game,'deliverable':'Game client'},
            {'folder':companion,'deliverable':'Companion app'}],
            'references':[reference]}}
        self.assertEqual(work.decode(json.dumps(value),scope),
                         ('project_set',(((game,'Game client'),(companion,'Companion app')),(reference,))))
        value['destination']['references']=[game]
        with self.assertRaisesRegex(ValueError,'must be separate'):
            work.decode(json.dumps(value),scope)
        value['destination']['references']=[r'G:\Unmentioned']
        with self.assertRaisesRegex(ValueError,'not grounded'):
            work.decode(json.dumps(value),scope)

    def test_folder_clauses_allow_unquoted_spaces_without_swallowing_details(self):
        text=r'Build a desktop app in E:\Projects\Invoice App and keep it offline.'
        context=work.scope(text,ROOT,self.sidebar)
        self.assertEqual(context.work_paths,(self.target,))

    def test_prepare_group_reads_reference_and_preserves_each_folder(self):
        from deepthort_local.direct_chat_work import prepare_project_set
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            live=root/'Cobble';live.mkdir()
            ref=root/'References';ref.mkdir()
            (ref/'README.md').write_text('The companion app uses an offline bridge.')
            (ref/'credentials.txt').write_text('private fixture must not be read')
            game=root/'Game';companion=root/'Companion'
            rows,data=prepare_project_set((((game,'Game'),(companion,'Companion')),(ref,)),
                                          live,live/'state',lambda _:True)
            self.assertEqual(rows,[(game,'Game'),(companion,'Companion')])
            self.assertTrue(game.is_dir() and companion.is_dir())
            self.assertIn('The companion app uses an offline bridge.',data)
            self.assertNotIn('private fixture',data)
            self.assertEqual(sorted(p.name for p in ref.iterdir()),['README.md','credentials.txt'])
            with self.assertRaisesRegex(ValueError,'must not overlap'):
                prepare_project_set((((game,'Game'),(ref/'new','Companion')),(ref,)),
                                    live,live/'state',lambda _:True)
            self.assertFalse((ref/'new').exists())

    def test_group_plans_and_results_are_visible_from_origin_chat(self):
        from desktop_app import DeepThorTDesktop as Desktop
        from deepthort_local.direct_chat_work import recorded_planning, publish_origin_job
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            game=root/'Game';game.mkdir()
            companion=root/'Companion';companion.mkdir()
            brief=r'Build a game in E:\Game and a companion app in F:\Companion.'
            store=ConversationStore(root/'requests.sqlite3')
            origin=store.submit('origin',self.sidebar,'chat',brief,semantic_owner=True)
            store.change(origin,'running','routing')
            ui=SimpleNamespace(conversations=store,chats=SimpleNamespace(create=Mock(side_effect=['game','companion'])),
                project_queue=SimpleNamespace(sync=Mock()),active_conversation=origin,
                _project_work_is_enabled=lambda:True,_queue_view=lambda:SimpleNamespace(allowed=lambda row:True),
                node_ready=True,node_loading=False,installing=False,_refresh_jobs=Mock(),
                _conversation_reply=lambda ident,answer,detail:store.change(ident,'responded',detail,response=answer))
            ui._queue_direct_source=lambda *a,**k:Desktop._queue_direct_source(ui,*a,**k)
            target=(((r'E:\Game','Game'),(r'F:\Companion','Companion')),())
            with patch('desktop_app.ROOT',ROOT),patch('desktop_app.STATE',root),\
                    patch('deepthort_local.direct_chat_work.prepare_project_set',
                          return_value=([(game,'Game'),(companion,'Companion')],'[]')):
                Desktop._finish_semantic_work(ui,origin,'project_set',target)
            rows=recorded_planning(store,self.sidebar,'origin')
            self.assertEqual({r['project'] for r in rows},{str(game),str(companion)})
            for job,plan in enumerate(rows,40):
                req=store.get(plan['id'])
                self.assertTrue(req['prompt'].startswith(brief))
                self.assertTrue(publish_origin_job(store,req,job))
                self.assertFalse(publish_origin_job(store,req,job))
            answer=store.get(origin)['response']
            self.assertIn('Job #40',answer)
            self.assertIn('Job #41',answer)

    def test_old_failed_plan_is_retried_using_original_named_folder(self):
        from desktop_app import DeepThorTDesktop as Desktop
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            store=ConversationStore(root/'requests.sqlite3')
            failed=store.submit('origin',self.sidebar,'draft_plan',self.brief)
            store.change(failed,'failed','Previously bound to the sidebar')
            ui=SimpleNamespace(conversations=store,current_chat='origin',status=Mock(),_project_key=lambda:self.sidebar,
                _reload_chat=Mock(),_render_reply_notice=Mock(),_auto_start_if_installed=Mock())
            with patch('desktop_app.ROOT',ROOT),patch('desktop_app.STATE',root):
                Desktop._retry_conversation(ui)
            first,retry=store.thread('origin')
            self.assertEqual(first['state'],'failed')
            self.assertTrue(store.semantic_owner(retry))
            self.assertEqual(retry['prompt'],self.brief)
            store.change(retry['id'],'responded','Routed to the correct project once')
            reopened=ConversationStore(store.path)
            ui.conversations=reopened
            with patch('desktop_app.messagebox.showinfo') as no_retry:
                Desktop._retry_conversation(ui)
            no_retry.assert_called_once()
            self.assertEqual(len(reopened.thread('origin')),2)
            self.assertEqual(reopened.rerouted_failures('origin'),{failed})


    def test_retry_from_named_destination_recovers_original_chat_once(self):
        from desktop_app import DeepThorTDesktop as Desktop
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            store=ConversationStore(root/'requests.sqlite3')
            destination=r'D:\Cobbl'
            prior_folder=r'D:\New folder (7)'
            original=(r'Make the app in d:\Cobbl, the old app is in d:\Cobble, '
                      'use it as reference material. Make it a clean source project.\n'
                      + 'Long original requirement.\n'*2400)
            failed=store.submit('old-chat',prior_folder,'draft_plan',original)
            store.change(failed,'failed','Legacy indexed plan did not queue')
            store.submit('other','(general)','draft_plan',r'Make a separate app in D:\Other.')
            latest=store.submit('dest-chat',destination,'chat','Ready now?')
            store.change(latest,'responded','Reply',response='Ready')
            ui=SimpleNamespace(conversations=store,current_chat='dest-chat',status=Mock(),
                _project_key=lambda:destination,_reload_chat=Mock(),_render_reply_notice=Mock(),
                _auto_start_if_installed=Mock())
            with patch('desktop_app.ROOT',ROOT),patch('desktop_app.STATE',root):
                Desktop._retry_conversation(ui)
            saved,retry=store.thread('dest-chat')
            self.assertEqual(saved['id'],latest)
            self.assertEqual(retry['prompt'],original)
            self.assertEqual(retry['project'],destination)
            self.assertTrue(store.semantic_owner(retry))
            self.assertEqual(retry['state'],'pending')
            self.assertEqual(store.get(failed)['state'],'failed')
            self.assertEqual(store.rerouted_failures('old-chat'),{failed})
            ui.conversations=ConversationStore(store.path)
            with patch('desktop_app.ROOT',ROOT),patch('desktop_app.STATE',root), \
                 patch('desktop_app.messagebox.showinfo') as no_retry:
                Desktop._retry_conversation(ui)
                ui.current_chat='old-chat';ui._project_key=lambda:prior_folder
                Desktop._retry_conversation(ui)
            self.assertEqual(no_retry.call_count,2)
            self.assertEqual(len(store.thread('dest-chat')),2)
            self.assertEqual(len(store.thread('old-chat')),1)

    def test_retry_never_guesses_between_other_chats_or_moves_the_wrong_request(self):
        from desktop_app import DeepThorTDesktop as Desktop
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory)
            store=ConversationStore(root/'requests.sqlite3')
            ids=[]
            for i in range(2):
                req=store.submit(f'old-{i}',r'D:\Previous','draft_plan',self.brief)
                store.change(req,'failed','Saved failure')
                ids.append(req)
            ui=SimpleNamespace(conversations=store,current_chat='target',status=Mock(),
                _project_key=lambda:self.target)
            with patch('desktop_app.ROOT',ROOT),patch('desktop_app.STATE',root), \
                 patch('desktop_app.messagebox.showinfo') as notice:
                Desktop._retry_conversation(ui)
            self.assertIn('More than one',notice.call_args.args[1])
            self.assertEqual(store.thread('target'),[])
            with self.assertRaisesRegex(ValueError,'does not uniquely name'):
                store.submit('target',r'D:\Elsewhere','chat',self.brief,semantic_owner=True,
                             retry_of=ids[0],retry_install_root=ROOT)


    def test_fresh_send_does_not_run_diagnostics_from_a_build_requirement(self):
        from desktop_app import DeepThorTDesktop as Desktop
        from deepthort_local.direct_chat_work import recorded_planning
        brief=(r'Make the following in d:\Cobbl, the old app is in d:\Cobble, use it as reference material.'
               '\n\nBuild a Windows desktop app from scratch.\n'
               'Add a self-diagnosis panel for Cobble and native-model diagnostic profiles.\n'
               + 'Retain each written requirement without truncation.\n'*1600)
        self.assertFalse(Desktop._is_local_diagnostic_request(brief))
        self.assertTrue(Desktop._is_local_diagnostic_request('Give me a self diagnosis of DeepThorT'))
        self.assertTrue(Desktop._is_local_diagnostic_request('Please diagnose Cobble'))
        self.assertFalse(Desktop._is_local_diagnostic_request('Add a diagnostic button to Cobble'))
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            dest=root/'Cobbl';dest.mkdir()
            requests=ConversationStore(root/'requests.sqlite3')
            ui=SimpleNamespace(conversations=requests,current_chat='origin',project=root/'old-sidebar',
                input=Mock(),events=queue.Queue(),status=Mock(),attachments=[],imported_spec_source=None,
                active_job=None,active_conversation=None,_project_key=lambda:r'D:\Old sidebar',
                node_ready=True,node_loading=False,installing=False,_choose_project=Mock(),
                _clear_imported_specification=Mock(),_reload_chat=Mock(),_render_reply_notice=Mock(),
                _diagnose=Mock(),_is_local_diagnostic_request=Desktop._is_local_diagnostic_request,
                _project_work_is_enabled=lambda:True,_queue_view=lambda:SimpleNamespace(allowed=lambda _:True),
                chats=SimpleNamespace(create=Mock(return_value='source-chat')),
                project_queue=SimpleNamespace(sync=Mock()),_refresh_jobs=Mock(),_auto_start_if_installed=Mock(),
                planner_client=SimpleNamespace(chat_as=Mock(side_effect=AssertionError('explicit scope needs no model'))))
            ui._conversation_reply=lambda i,text,detail:requests.change(i,'responded',detail,response=text)
            ui._queue_direct_source=lambda *a,**k:Desktop._queue_direct_source(ui,*a,**k)
            ui.input.get.return_value=brief
            with patch('desktop_app.ROOT',ROOT),patch('desktop_app.STATE',root), \
                 patch('deepthort_local.direct_chat_work.prepare_project_set',
                       return_value=([(dest,'Clean source project')],'[]')) as prep:
                Desktop._queue_input(ui,'chat')
                origin,=requests.thread('origin')
                self.assertEqual(origin['prompt'],brief.strip())
                initial,=recorded_planning(requests,ui._project_key(),'origin')
                self.assertEqual(initial['state'],'pending')
                self.assertTrue(requests.semantic_owner(origin))
                requests.change(origin['id'],'running','Routing')
                ui.active_conversation=origin['id']
                self.assertTrue(Desktop._route_owner_work(ui,requests.get(origin['id']),lambda:False))
                self.assertEqual(ui.events.get()[0],'conversation_stage')
                event,*args=ui.events.get()
                self.assertEqual(event,'semantic_work_ready')
                Desktop._finish_semantic_work(ui,*args)
                self.assertEqual(prep.call_args.args[0][0][0][0],r'd:\Cobbl')
                self.assertEqual(prep.call_args.args[0][1],(ROOT,))
            plan,=requests.thread('source-chat')
            self.assertEqual(plan['project'],str(dest))
            self.assertTrue(plan['prompt'].startswith(brief.strip()+'\n\n'))
            self.assertTrue(requests.direct_source(plan))
            self.assertIn('Queued source planning',requests.get(origin['id'])['response'])
            self.assertEqual(recorded_planning(requests,ui._project_key(),'origin')[0]['id'],plan['id'])
            self.assertEqual(list(dest.iterdir()),[])
            ui._diagnose.assert_not_called()
            ui._choose_project.assert_not_called()
            ui.planner_client.chat_as.assert_not_called()

    def test_explicit_clean_room_route_does_not_guess_or_start_a_quoted_example(self):
        cases=(r'How would I say "Make the following in D:\NewApp and build from scratch"?',
               r'Make the following in D:\NewApp. Build an app from scratch. Plan only for now.',
               r'Make the following in D:\NewApp and E:\Extra. Build an app from scratch.',
               r'Make the following in D:\Cobble. Build a desktop app from scratch.')
        for example in cases:
            with self.subTest(example=example):
                self.assertIsNone(work.explicit_clean_room_order(example,work.scope(example,ROOT,'(general)')))
