import queue
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch

from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.delegation import DelegationStore
from deepthort_local.interactive_chat import command, available_role

class InteractiveChatTests(unittest.TestCase):
    def test_status_stop_and_correction_are_explicit(self):
        self.assertEqual(command('Stop this build!'),('stop',None))
        self.assertEqual(command('Stop job 19.'),('stop',19))
        self.assertEqual(command('Correction: use blue'),('amend','use blue'))
        self.assertEqual(command('do not stop the build'),(None,None))
        self.assertEqual(command('What are you working on?'),('status',None))

    def test_status_reads_actual_creative_lease_without_queuing_or_leaking(self):
        from desktop_app import DeepThorTDesktop
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'conversation.sqlite3'
            conv=ConversationStore(path)
            store=DelegationStore(path,Path(folder)/'assets')
            brief='Compose a MIDI with four rising notes at 100 BPM.'
            ident=conv.submit('own','project','chat',brief)
            self.assertTrue(store.start(ident))
            ui=SimpleNamespace(conversations=conv,delegations=store,
                active_job=None,active_conversation=None,current_chat='own',
                _project_key=lambda:'project',_direct_chat_notice=Mock())
            self.assertTrue(DeepThorTDesktop._chat_work_control(ui,'Receptionist, what is the current progress?'))
            self.assertIn('Waiting for the next stage',ui._direct_chat_notice.call_args.args[1])
            stage=store.claim(ident,'multimedia')
            self.assertIsNotNone(stage)
            for prompt in ('What are you doing?', 'Are you still testing and improving?',
                           'Which tests are running?', 'Where are we up to?'):
                self.assertTrue(DeepThorTDesktop._chat_work_control(ui,prompt))
                answer=ui._direct_chat_notice.call_args.args[1]
                self.assertIn(f'Creative request #{ident}',answer)
                self.assertIn('0/2 recorded stages complete',answer)
                self.assertIn('Running: Multimedia model (compose)',answer)
                self.assertNotIn('No active',answer)
            self.assertEqual(len(conv.thread('own')),1)
            self.assertEqual(store.summary(ident)['state'],'running')
            ui.current_chat='other'
            self.assertTrue(DeepThorTDesktop._chat_work_control(ui,'Progress?'))
            self.assertNotIn(f'Creative request #{ident}',ui._direct_chat_notice.call_args.args[1])
            ui.current_chat='own'
            conv.cancel_chat_requests('own','Cancelled')
            self.assertTrue(DeepThorTDesktop._chat_work_control(ui,'Progress?'))
            self.assertNotIn(f'Creative request #{ident}',ui._direct_chat_notice.call_args.args[1])
            self.assertEqual(command('What are you doing? Can you build a game?'),(None,None))

    def test_open_job_reveals_the_exact_workspace_without_running_it(self):
        from desktop_app import DeepThorTDesktop
        with tempfile.TemporaryDirectory() as p:
            job={'id':2,'mode':'build','project':p,'state':'failed'}
            ui=SimpleNamespace(jobs=SimpleNamespace(get=lambda _:job),active_job=None,
                active_conversation=None,_direct_chat_notice=Mock(),_project_key=lambda:'different',
                _set_project=Mock(),job_filter=Mock(),job_query=Mock(),_refresh_jobs=Mock(),
                tabs=Mock(),job_tree=Mock(),_job_selected=Mock())
            self.assertTrue(DeepThorTDesktop._chat_work_control(ui,'Open job #2'))
            ui._set_project.assert_called_once_with(Path(p))
            ui.job_tree.selection_set.assert_called_once_with('2')
            ui.tabs.select.assert_called_once_with(1)

    def test_overnight_status_questions_use_saved_counts_without_model(self):
        from desktop_app import DeepThorTDesktop
        for question in ('How goes it?', 'Progress report?', 'is the job running? has it run? what is going on?'):
            job={'id':2,'state':'running','mode':'build','detail':'Processing source'}
            jobs=SimpleNamespace(get=lambda ident:job,steps=lambda ident:[
                {'path':'audit.txt','state':'saved'},{'path':'desktop_app.py','state':'planned'}])
            ui=SimpleNamespace(jobs=jobs,active_job=2,active_conversation=None,_direct_chat_notice=Mock())
            self.assertTrue(DeepThorTDesktop._chat_work_control(ui,question))
            result=ui._direct_chat_notice.call_args.args[1]
            self.assertIn('1/2 planned files saved',result)
            self.assertIn('Next unsaved file: desktop_app.py',result)
            self.assertNotIn('minutes',result)

    def test_live_status_question_is_answered_before_job_exists(self):
        from desktop_app import DeepThorTDesktop
        planning={'id':27,'detail':'JANUS is identifying the requested work and workspace'}
        ui=SimpleNamespace(active_job=None,active_conversation=27,
            conversations=SimpleNamespace(get=lambda _:planning),_direct_chat_notice=Mock())
        question='is the job running? has it run? what is going on?'
        self.assertTrue(DeepThorTDesktop._chat_work_control(ui,question))
        ui._direct_chat_notice.assert_called_once_with(question,'Receptionist: Working on request #27: '+planning['detail'])
        self.assertEqual(command('is the job running? can you make it blue?'),(None,None))

    def test_receptionist_reads_linked_rebuild_and_never_dispatches_it(self):
        from desktop_app import DeepThorTDesktop
        from deepthort_local.direct_chat_work import link_origin, publish_origin_failure
        with tempfile.TemporaryDirectory() as folder:
            conv=ConversationStore(Path(folder)/'conversations.sqlite3')
            brief='Rebuild into my exact chosen folder.'
            origin=conv.submit('home','original','chat',brief)
            conv.change(origin,'responded','Separate workspace result',response='Source prepared')
            plan=conv.submit('target','copy','draft_plan',brief+'\n\nSource steps',independent=True,direct_source=True)
            link_origin(conv,origin,plan)
            conv.change(plan,'running','Sentinel is reviewing attempt 4/5')
            ui=SimpleNamespace(conversations=conv,active_job=None,active_conversation=plan,
                current_chat='home',_project_key=lambda:'original',_direct_chat_notice=Mock())
            self.assertTrue(DeepThorTDesktop._chat_work_control(ui,'Receptionist, what is the team doing?'))
            self.assertIn('Sentinel is reviewing attempt 4/5',ui._direct_chat_notice.call_args.args[1])
            self.assertIn('No build is queued',ui._direct_chat_notice.call_args.args[1])
            self.assertEqual(conv.get(origin)['prompt'],brief)
            self.assertEqual(conv.get(plan)['state'],'running')
            self.assertFalse(DeepThorTDesktop._chat_work_control(ui,'Receptionist, rebuild the source'))
            conv.change(plan,'failed','Failure')
            publish_origin_failure(conv,conv.get(plan),'Five rejected plans; no build was queued.')
            self.assertTrue(DeepThorTDesktop._chat_work_control(ui,'How is the rebuild going?'))
            self.assertIn('Five rejected plans',ui._direct_chat_notice.call_args.args[1])
            ui.current_chat='unrelated'
            self.assertTrue(DeepThorTDesktop._chat_work_control(ui,'Are you there?'))
            self.assertNotIn('Five rejected plans',ui._direct_chat_notice.call_args.args[1])

    def test_status_after_failed_plan_does_not_invent_completion_eta(self):
        from desktop_app import DeepThorTDesktop
        with tempfile.TemporaryDirectory() as folder:
            conv=ConversationStore(Path(folder)/'conversations.sqlite3')
            ident=conv.submit('home','own','draft_plan','Rebuild the app')
            conv.change(ident,'failed','Section 13 failed; no build approved.')
            ui=SimpleNamespace(conversations=conv,active_job=None,active_conversation=None,
                current_chat='home',_project_key=lambda:'own',_direct_chat_notice=Mock())
            question='Has any work taken place yet and how long until project completion?'
            self.assertTrue(DeepThorTDesktop._chat_work_control(ui,question))
            answer=ui._direct_chat_notice.call_args.args[1]
            self.assertIn(f'Planning request #{ident} failed',answer)
            self.assertIn('no build approved',answer)
            self.assertIn('no verified completion estimate',answer)
            self.assertEqual(command('is the job running? can you make it blue?'),(None,None))

    def test_receptionist_reports_current_linked_job_not_stale_queue_receipt(self):
        from desktop_app import DeepThorTDesktop
        plan=dict(id=9,job_id=71,project='copy',chat_id='target',
                  origin_detail='Separate rebuild job queued',response='Job queued')
        job=dict(id=71,project='copy',chat_id='target',mode='build',
                 state='failed',detail='Runtime verification failed')
        ui=SimpleNamespace(conversations=Mock(),active_job=None,active_conversation=None,
            current_chat='home',_project_key=lambda:'original',_direct_chat_notice=Mock(),
            jobs=SimpleNamespace(get=lambda _:job,steps=lambda _:[]))
        with patch('deepthort_local.direct_chat_work.observed_rebuild',return_value=plan):
            self.assertTrue(DeepThorTDesktop._chat_work_control(ui,'What happened to the rebuild?'))
        reply=ui._direct_chat_notice.call_args.args[1]
        self.assertIn('Job #71 (failed): Runtime verification failed',reply)
        self.assertNotIn('Job queued',reply)

    def test_receptionist_is_own_pinned_install_and_worker(self):
        from deepthort_local.multimedia_profile import install_plan
        from deepthort_local.triad_profiles import ALL_PROFILES, model_path, PROFILES
        from deepthort_local.lattice_ui import operative_rows
        from triad_server import Pool, MODEL_ID, command, validate
        steps=install_plan(reference_ok=True,translator_ok=lambda _:True,role_ok=lambda _:True,runtime_ok=True,media_ok=True,creative_ok=True,
                           memory_ok=True,intelligence_ok=True,receptionist_ok=False)
        self.assertEqual([item[:2] for item in steps],[('download_model.py',('--role','receptionist'))])
        self.assertNotEqual(model_path('receptionist'),model_path('memory'))
        self.assertNotEqual(ALL_PROFILES['receptionist'][1],ALL_PROFILES['memory'][1])
        self.assertEqual(validate({'model':MODEL_ID,'triad_role':'receptionist',
                                   'messages':[{'role':'user','content':'Hello'}]},'janus')[0],'receptionist')
        self.assertEqual(command('receptionist',10000,'secret',4096)[3],'receptionist')
        pool=Pool()
        pool.ready=True
        pool.receptionist_configured=True
        pool.children={role:(12,'key',pid,lambda:True) for pid,role in enumerate(PROFILES,100)}
        pool.children['receptionist']=(13,'key',106,lambda:True)
        with patch('deepthort_local.triad_profiles.smoke_generation_status',return_value='current'):
            status=pool.status(False)
        self.assertTrue(status['ready'])
        self.assertEqual(set(status['models']),set(PROFILES))
        self.assertEqual(dict(operative_rows(status,status['pid']))['receptionist'][2:],('Resident',106))
        self.assertEqual(available_role(status,status['pid']),'receptionist')
        status['receptionist_model']['busy']=True
        self.assertIsNone(available_role(status,status['pid']))

    def test_long_amendment_index_binds_to_effective_saved_text(self):
        from deepthort_local.specification_library import SpecificationIndex
        with tempfile.TemporaryDirectory() as folder:
            base=Path(folder)
            conv=ConversationStore(base/'conversations.sqlite3')
            specs=SpecificationIndex(base/'specifications.sqlite3')
            conv.submit('chat','project','draft_plan','First exact instruction')
            amendment='New detailed input. '*500
            ident=conv.amend_project('chat','project',amendment)
            saved=conv.get(ident)['prompt']
            self.assertIn('First exact instruction',saved)
            self.assertIn(amendment.strip(),saved)
            specs.index(ident,saved)
            self.assertGreater(specs.status(ident,saved)['sections'],0)
            with self.assertRaisesRegex(ValueError,'Source specification changed'):
                specs.index(ident,amendment)

    def test_advisory_packet_uses_existing_scoped_knowledge_and_recall(self):
        from deepthort_local.interactive_chat import advisory_address, advisory_packet, ordinary_advice
        self.assertTrue(advisory_address('Receptionist, explain the build'))
        self.assertFalse(advisory_address('Receptionist, rebuild it'))
        self.assertFalse(ordinary_advice('Please implement the next part'))
        self.assertTrue(ordinary_advice('How does the debugger work?'))
        self.assertFalse(advisory_address('Receptionist, why is it slow? Fix it'))
        self.assertFalse(advisory_address('Receptionist, summarize the plan and build it'))
        request=dict(id=7,project='mine',chat_id='own',prompt='Receptionist, explain the prior build')
        capabilities=SimpleNamespace(retrieval_context=Mock(return_value='Source evidence'))
        with patch('deepthort_local.conversation_memory.advice',return_value='Reviewed memory') as advice:
            packet=advisory_packet(request,'Planning, no job','',capabilities=capabilities,job_db='job.db')
        capabilities.retrieval_context.assert_called_once_with('mine',request['prompt'],max_chars=800)
        advice.assert_called_once_with('job.db',request,budget=450)
        self.assertIn(request['prompt'],packet)
        self.assertIn('Source evidence',packet)
        self.assertIn('Reviewed memory',packet)

    def test_recorded_work_question_preserves_exact_value_and_question_after_history(self):
        from deepthort_local.interactive_chat import advisory_packet
        question='Receptionist, what did the recorded task report as its verification label?'
        reports=[]
        request=dict(id=8,project='(general)',chat_id='own',prompt=question)
        packet=advisory_packet(request,'Active source job #9: Verification label WREN-361.',
            lambda room:'Earlier job was labelled IRIS-729.',budget=1300,
            report=lambda **facts:reports.append(facts))
        self.assertIn('WREN-361',packet)
        self.assertNotIn('Earlier job was labelled IRIS-729.',packet)
        history_question=dict(request,prompt='Receptionist, compare the current job with the earlier one.')
        historical=advisory_packet(history_question,'Active source job #9: Verification label WREN-361.',lambda room:'Earlier job was labelled IRIS-729.')
        self.assertIn('Earlier job was labelled IRIS-729.',historical)
        missing=advisory_packet(request,'Active source job #9: No label recorded.',lambda room:'Earlier job was labelled IRIS-729.')
        self.assertNotIn('IRIS-729',missing)
        self.assertIn('No label recorded.',missing)
        design=dict(request,prompt='Receptionist, explain the current project architecture.')
        self.assertIn('Prior design context',advisory_packet(design,'Active source job #9: building.',lambda room:'Prior design context'))
        self.assertIn('Quote any requested recorded labels, identifiers, or values exactly',packet)
        self.assertTrue(packet.endswith(question))
        self.assertLessEqual(len(packet),1300)
        self.assertEqual(reports[0]['model_input_characters'],len(packet))
        other=dict(request,prompt='Receptionist, explain tides.')
        self.assertNotIn('Do not infer a label from prior chat',advisory_packet(other,'No active work is recorded.',''))

    def test_receptionist_conversion_goes_through_shared_verified_runtime(self):
        from deepthort_local.interactive_chat import verified_calculation
        with patch('deepthort_local.intelligence_runtime.invoke',
                   return_value={'status':'converted','magnitude':2000.0}) as invoke:
            self.assertIn('2 km = 2000 m',verified_calculation('Receptionist, convert 2 km to m'))
            invoke.assert_called_once_with('--unit-conversion',{'value':'2','source':'km','target':'m'})
        with patch('deepthort_local.intelligence_runtime.invoke',
                   return_value={'status':'converted','magnitude':123.0}):
            self.assertIn('couldn’t verify',verified_calculation('convert 2 km to m'))
        self.assertIsNone(verified_calculation('convert project files to Python'))

    def test_rebuild_retry_keeps_roadmap_and_existing_files(self):
        from deepthort_local.agent_plan import generate_model_plan
        from deepthort_local.direct_chat_work import rebuild_file_evidence
        with tempfile.TemporaryDirectory() as folder:
            project=Path(folder).resolve()
            (project/'desktop_app.py').write_text('pass',encoding='utf-8')
            with patch('deepthort_local.github_self_workspace.lookup',return_value={'files':{
                'desktop_app.py':'digest', 'missing.py':'digest', '../escape.py':'digest'}}):
                evidence=rebuild_file_evidence(project,project,project)
            self.assertIn('desktop_app.py',evidence)
            self.assertNotIn('missing.py',evidence)
            self.assertNotIn('escape.py',evidence)
            context='\nSENTINEL ROADMAP: Retain existing behaviour. '+evidence
            brief='Add a responsive front desk to the current app.'
            client=Mock()
            client.completed_exchange=None
            client.db=None
            client.chat.side_effect=[
                '{"files":[{"path":"../outside.py","description":"wrong path"}]}',
                '{"files":[{"path":"desktop_app.py","description":"Report observed progress from the stored job."}]}',
            ]
            _,steps=generate_model_plan(client,'job',brief,project,brief+context,max_rounds=2,
                revision_evidence=context)
            self.assertEqual(steps[0]['path'],'desktop_app.py')
            self.assertIn(context,client.chat.call_args.args[1])
            self.assertIn(brief,client.chat.call_args.args[1])
            self.assertEqual((project/'desktop_app.py').read_text(encoding='utf-8'),'pass')

    def test_explicit_idle_chat_uses_dedicated_receptionist(self):
        from desktop_app import DeepThorTDesktop
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);project=str(root/'work')
            conv=ConversationStore(root/'conversations.sqlite3')
            turn=conv.submit('chat',project,'chat','Receptionist, say hello')
            ui=SimpleNamespace(conversations=conv,delegations=DelegationStore(conv.path,root),
                node_ready=True,node=SimpleNamespace(pid=17,poll=lambda:None),_latest_test_thread=None,
                _quitting=False,_explicit_model_stop=False,active_conversation=None,current_chat='chat',active_job=None,
                last_server_health={'pid':17,'receptionist_model':{'installed':True,'resident':True}},
                _project_key=lambda:project,events=queue.Queue(),_reload_chat=Mock(),
                planner_client=SimpleNamespace(chat_as=Mock(return_value='Hello.')))
            with patch('desktop_app.STATE',root):
                self.assertTrue(DeepThorTDesktop._interactive_chat_tick(ui,SimpleNamespace(allowed=lambda _:True)))
            self.assertEqual(ui.events.get(timeout=3),('interactive_chat_reply',turn,'Receptionist AI: Hello.',True))
            self.assertEqual(ui.planner_client.chat_as.call_args.args[0],'receptionist')
            self.assertEqual(conv.get(turn)['prompt'],'Receptionist, say hello')

    def test_spare_worker_replies_without_touching_primary_build(self):
        from desktop_app import DeepThorTDesktop
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);project=str(root/'work')
            conv=ConversationStore(root/'conversations.sqlite3')
            plan=conv.submit('chat',project,'draft_plan','Make an app')
            conv.change(plan,'running','Planning')
            turn=conv.submit('chat',project,'chat','Can we talk while you work?')
            user=SimpleNamespace(conversations=conv,delegations=DelegationStore(conv.path,root),
                node_ready=True,node=SimpleNamespace(pid=12,poll=lambda:None),_latest_test_thread=None,
                _quitting=False,_explicit_model_stop=False,active_conversation=plan,current_chat='chat',active_job=None,
                last_server_health={'pid':12,'models':{'janus':{'resident':True,'busy':True},
                                                     'implementation':{'resident':True,'busy':False}}},
                _project_key=lambda:project,events=queue.Queue(),_reload_chat=Mock(),
                planner_client=SimpleNamespace(chat_as=Mock(return_value='Yes.')))
            with patch('desktop_app.STATE',root):
                self.assertTrue(DeepThorTDesktop._interactive_chat_tick(user,SimpleNamespace(allowed=lambda _:True)))
            event=user.events.get(timeout=3)
            self.assertEqual(event,('interactive_chat_reply',turn,'Cobble: Yes.',True))
            self.assertEqual(user.active_conversation,plan)
            self.assertEqual(conv.get(plan)['state'],'running')
            self.assertEqual(user.planner_client.chat_as.call_args.args[0],'implementation')
            self.assertIsNone(available_role(user.last_server_health,777))

    def test_receptionist_overtakes_team_work_without_consuming_it(self):
        from desktop_app import DeepThorTDesktop
        from deepthort_local.project_queue import View
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);project=str(root/'work')
            conv=ConversationStore(root/'conversations.sqlite3')
            active=conv.submit('chat',project,'chat','Build the first project',semantic_owner=True)
            conv.change(active,'running','Team is building')
            pending=conv.submit('chat',project,'chat','Receptionist, ask the team to test the build',semantic_owner=True)
            advice=conv.submit('chat',project,'chat','Receptionist, what do you think of the plan?')
            ui=SimpleNamespace(conversations=conv,delegations=DelegationStore(conv.path,root),
                node_ready=False,node=SimpleNamespace(pid=17,poll=lambda:None),
                _latest_test_thread=SimpleNamespace(is_alive=lambda:True),
                _quitting=False,_explicit_model_stop=False,active_conversation=active,current_chat='chat',active_job=None,
                last_server_health={'pid':17,'receptionist_model':{'installed':True,'resident':True}},
                _project_key=lambda:project,events=queue.Queue(),_reload_chat=Mock(),
                planner_client=SimpleNamespace(chat_as=Mock(return_value='I can discuss it while the team works.')))
            with patch('desktop_app.STATE',root):
                self.assertTrue(DeepThorTDesktop._interactive_chat_tick(ui,View({}, {},paused=True)))
            self.assertEqual(ui.events.get(timeout=3)[1],advice)
            self.assertEqual(ui.planner_client.chat_as.call_args.args[0],'receptionist')
            self.assertEqual(conv.get(active)['state'],'running')
            self.assertEqual(conv.get(pending)['state'],'pending')
            self.assertEqual(ui.active_conversation,active)

    def test_handoff_is_saved_and_acknowledged_without_waiting_for_ai(self):
        from desktop_app import DeepThorTDesktop
        from deepthort_local.interactive_chat import team_handoff
        self.assertFalse(team_handoff('Receptionist, what do you think about the build?'))
        self.assertTrue(team_handoff('Receptionist, could you build a calculator?'))
        self.assertTrue(team_handoff('Pass this to the team: review the current source.'))
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            conv=ConversationStore(root/'conversations.sqlite3')
            first=conv.submit('chat','project','chat','Earlier work',semantic_owner=True)
            conv.change(first,'running','Working')
            raw='Receptionist, tell the team to test the export next.'
            composer=Mock();composer.get.return_value=raw
            ui=SimpleNamespace(input=composer,current_chat='chat',_project_key=lambda:'project',
                imported_spec_source=None,attachments=[],conversations=conv,status=Mock(),
                _reload_chat=Mock(),_clear_imported_specification=Mock(),active_job=None,
                active_conversation=first,node_ready=False)
            with patch('desktop_app.STATE',root):
                DeepThorTDesktop._queue_input(ui,'chat')
            row=conv.get(first+1)
            self.assertEqual((row['prompt'],row['state']),(raw,'pending'))
            self.assertTrue(conv.semantic_owner(row))
            self.assertIn('Work has not started',row['detail'])
            self.assertEqual(conv.get(first)['state'],'running')
            self.assertEqual(len(conv.thread('chat')),2)

    def test_broker_reserves_last_safe_slot_and_does_not_raise_serial_limit(self):
        import threading
        import time
        from triad_server import Pool
        from deepthort_local.triad_profiles import PROFILES
        from deepthort_local.adaptive_admission import GIB
        for safe_slots in (1,2):
            p=Pool(resource_sample=lambda:(24*GIB,(3+safe_slots)*GIB,40*GIB))
            p.worker_commit_limit=12*GIB
            p.children={role:(1234,'fixture',200+i,lambda:True) for i,role in enumerate(PROFILES)}
            p.activate_resident_pool()
            p.children['receptionist']=(1235,'fixture',221,lambda:True)
            if safe_slots==1:p.serial_memory_mode=True
            in_team=threading.Event();in_front=threading.Event();in_next=threading.Event()
            release=threading.Event()
            failures=[]
            def invoke_worker(port,path,key,body,timeout):
                role=body['model']
                if role=='janus':
                    in_team.set()
                    if not release.wait(5):raise RuntimeError('Fixture not released')
                elif role=='sentinel':in_next.set()
                else:in_front.set()
                return {'model':role,'choices':[{'message':{'content':'ok'}}]}
            def run(role):
                try:p.infer(role,[],2)
                except Exception as error:failures.append(error)
            threads=[threading.Thread(target=run,args=(role,),daemon=True)
                     for role in ('janus','sentinel','receptionist')]
            with patch('triad_server.request',side_effect=invoke_worker):
                try:
                    threads[0].start()
                    self.assertTrue(in_team.wait(1))
                    threads[1].start()
                    deadline=time.monotonic()+1
                    while p.status(False)['admission_waiting']==0 and time.monotonic()<deadline:time.sleep(.01)
                    self.assertFalse(in_next.is_set())
                    threads[2].start()
                    self.assertEqual(in_front.wait(.6),safe_slots==2)
                    self.assertFalse(in_next.is_set())
                finally:
                    release.set()
                    for thread in threads:
                        if thread.ident:thread.join(3)
            self.assertTrue(in_front.is_set())
            self.assertTrue(in_next.is_set())
            self.assertEqual(failures,[])
            self.assertEqual(p.status(False)['admission_slots'],safe_slots)

    def test_active_prebuild_receipts_populate_work_queue_and_tasks(self):
        from desktop_app import DeepThorTDesktop
        from deepthort_local.direct_chat_work import link_origin,recorded_planning
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            conv=ConversationStore(root/'conversations.sqlite3')
            origin=conv.submit('home','source','chat','Rebuild into a sibling folder.')
            conv.change(origin,'responded','Original request recorded',response='Accepted for planning')
            plan=conv.submit('separate','destination','draft_plan','Rebuild into a sibling folder.\n\nPrivate full brief',independent=True,direct_source=True)
            link_origin(conv,origin,plan)
            conv.change(plan,'running','Sentinel reviewing section 2/9')
            noise=conv.submit('other','unrelated','chat','unrelated ordinary reply')
            conv.change(noise,'running','Do not expose ordinary reply')
            self.assertEqual([r['id'] for r in recorded_planning(conv,'source','home')],[plan])
            self.assertEqual(recorded_planning(conv,'source','unrelated'),[])
            self.assertNotIn('prompt',recorded_planning(conv,'source','home')[0])
            self.assertEqual(recorded_planning(conv,'source','home',noise)[0]['id'],plan)
            fixture=SimpleNamespace(conversations=conv,current_chat='home',active_conversation=plan,
                active_job=None,queue_paused=False,_project_key=lambda:'source',project=root,
                jobs=SimpleNamespace(items=lambda _:[],visible_items=lambda _:[],get=Mock()),tasks=SimpleNamespace(links=lambda _: {},items=lambda _: []),
                job_tree=SimpleNamespace(selection=Mock(return_value=())),job_filter=Mock(),job_query=Mock(),
                job_filter_count=Mock(),job_details=Mock(),queue_summary=Mock(),tabs=SimpleNamespace(index=lambda _:1),
                inspector_context=Mock(),_show=Mock(),task_tree=SimpleNamespace(selection=Mock(return_value=())),
                task_filter=Mock(),task_query=Mock(),task_count=Mock(),task_notice=Mock(),task_evidence=Mock())
            for field in ('job_filter','task_filter'):getattr(fixture,field).get.return_value='All states'
            for field in ('job_query','task_query'):getattr(fixture,field).get.return_value=''
            with patch('desktop_app.sync_table') as sync:
                DeepThorTDesktop._read_job_overview(fixture)
                work=sync.call_args.args[1]
                DeepThorTDesktop._read_task_overview(fixture)
                tasks=sync.call_args.args[1]
            for table in (work,tasks):
                self.assertEqual(table[0][0],f'plan:{plan}')
                self.assertIn('Sentinel reviewing section 2/9',str(table[0][1]))
            fixture.job_tree.selection.return_value=(f'plan:{plan}',)
            fixture.task_tree.selection.return_value=(f'plan:{plan}',)
            self.assertIsNone(DeepThorTDesktop._selected_job(fixture))
            self.assertIsNone(DeepThorTDesktop._selected_task(fixture))
            fixture.jobs.get.assert_not_called()
            conv.change(plan,'cancelled','Stopped')
            self.assertEqual(recorded_planning(conv,'source','home',plan),[])

            fixture.active_conversation=None
            fixture.active_job=71
            fixture.job_tree.selection.return_value=()
            fixture.task_tree.selection.return_value=()
            fixture.jobs.get.return_value=dict(id=71,project='destination',chat_id='separate',
                                               state='running',mode='build',detail='Generating the export adapter')
            fixture.jobs.steps=lambda ident:[{'state':'saved','path':'launcher.py'},
                                            {'state':'planned','path':'export.py'}]
            with patch('desktop_app.sync_table') as sync:
                DeepThorTDesktop._read_job_overview(fixture)
                work=sync.call_args.args[1]
                DeepThorTDesktop._read_task_overview(fixture)
                tasks=sync.call_args.args[1]
            self.assertEqual(work[0][0],'external-job:71')
            self.assertEqual(tasks[0][0],'job:71')
            for rows in (work,tasks):
                self.assertIn('Generating the export adapter',str(rows[0][1]))
                self.assertIn('1/2 files saved, 0 verified',str(rows[0][1]))
            fixture.job_tree.selection.return_value=('external-job:71',)
            fixture.task_tree.selection.return_value=('job:71',)
            self.assertIsNone(DeepThorTDesktop._selected_job(fixture))
            self.assertIsNone(DeepThorTDesktop._selected_task(fixture))

    def test_amendment_in_direct_chat_preserves_exact_source_scope(self):
        with tempfile.TemporaryDirectory() as folder:
            conv=ConversationStore(Path(folder)/'conversations.sqlite3')
            direct=conv.submit('chat','project','draft_plan','Make a local tool',independent=True,direct_source=True)
            edited=conv.amend_project('chat','project','Make it blue',keep_direct_scope=True)
            self.assertTrue(conv.direct_source(conv.get(edited)))
            self.assertTrue(conv.amendment_supersedes(direct,'chat','project'))
            normal=conv.submit('other','project','draft_plan','Make a tool')
            manual=conv.amend_project('other','project','Make it green',keep_direct_scope=True)
            self.assertFalse(conv.direct_source(conv.get(normal)))
            self.assertFalse(conv.direct_source(conv.get(manual)))

    def test_live_receptionist_uses_shared_context_without_crossing_projects(self):
        from desktop_app import DeepThorTDesktop
        from deepthort_local.project_queue import View
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder); project=str(root/'work')
            conv=ConversationStore(root/'conversations.sqlite3')
            def complete(prompt,response,where=project,chat='chat'):
                ident=conv.submit(chat,where,'chat',prompt)
                conv.change(ident,'responded','Complete',response=response)
            complete('The telemetry dashboard destination is Blue Harbor.', 'Noted, Blue Harbor.')
            for n in range(10):
                complete('A note about todays lunch '+str(n), 'Acknowledged lunch.')
            complete('The telemetry destination is not this one.', 'WRONG PROJECT',str(root/'other'))
            complete('The telemetry destination is not this one.', 'WRONG THREAD',chat='other')
            active=conv.submit('chat',project,'draft_plan','Build the first project')
            conv.change(active,'running','Reviewing section seven')
            question='What did we decide about telemtry?'
            turn=conv.submit('chat',project,'chat',question)
            complete('The telemetry destination is not this one.', 'FUTURE REPLY')
            client=SimpleNamespace(chat_as=Mock(return_value='Blue Harbor.'))
            ui=SimpleNamespace(conversations=conv,delegations=DelegationStore(conv.path,root),
                active_conversation=active,active_job=None,current_chat='chat',
                _quitting=False,_explicit_model_stop=False,
                node=SimpleNamespace(pid=17,poll=lambda:None),
                last_server_health={'pid':17,'receptionist_model':{'installed':True,'resident':True}},
                _project_key=lambda:project,events=queue.Queue(),_reload_chat=Mock(),
                planner_client=client, capabilities=SimpleNamespace(
                    retrieval_context=Mock(return_value='Verified project context')))
            with patch('desktop_app.STATE',root), patch('desktop_app.record') as observed, patch(
                    'deepthort_local.intelligence_runtime.invoke',
                    return_value={'suggestions':{'telemtry':'telemetry'}}) as native:
                self.assertTrue(DeepThorTDesktop._interactive_chat_tick(ui,View({}, {},paused=True)))
                self.assertEqual(ui.events.get(timeout=3),
                    ('interactive_chat_reply',turn,'Receptionist AI: Blue Harbor.',True))
            role,_,packet=client.chat_as.call_args.args
            self.assertEqual(role,'receptionist')
            for phrase in (question,'Blue Harbor','Acknowledged lunch','Reviewing section seven',
                           'Verified project context','context only'):
                self.assertIn(phrase,packet)
            for phrase in ('WRONG PROJECT','WRONG THREAD','FUTURE REPLY'):
                self.assertNotIn(phrase,packet)
            self.assertLessEqual(len(packet),4000)
            self.assertEqual(native.call_args.args[0],'--fuzzy-vocabulary')
            self.assertEqual(native.call_args.kwargs['timeout'],1)
            self.assertEqual(conv.get(active)['state'],'running')
            self.assertTrue(any(c.args[2]=='interactive_chat_context' and
                c.kwargs['sources']['Conversation context']>0 for c in observed.call_args_list))

    def test_history_recall_keeps_recent_exchange_when_shared_library_unavailable(self):
        from deepthort_local.interactive_chat import chat_history
        pairs=[{'role':role,'content':value} for role,value in (
            ('user','Set telemetry destination.'),('assistant','Blue Harbor.'),
            ('user','Lunch first.'),('assistant','Lunch accepted.'))]
        conv=SimpleNamespace(prior_chat_exchanges=Mock(return_value=pairs))
        request={'prompt':'What about telemtry?','id':3}
        with patch('deepthort_local.intelligence_runtime.invoke',side_effect=ValueError('No native runtime')):
            result=chat_history(conv,request,1200)
        self.assertIn('Lunch accepted',result)
        self.assertIn('context only',result)
        conv.prior_chat_exchanges.assert_called_once_with(request,limit=32,max_exchange_chars=1200)

    def test_brainstorming_and_its_follow_up_stay_in_chat_during_a_build(self):
        from desktop_app import DeepThorTDesktop as Desktop
        from deepthort_local.project_queue import View
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            project=r'D:\OtherProject'
            conv=ConversationStore(root/'conversations.sqlite3')
            active=conv.submit('chat',project,'draft_plan','An unrelated active task')
            conv.change(active,'running','Working')
            client=SimpleNamespace(chat_as=Mock(return_value='We can discuss the trade-offs.'))
            ui=SimpleNamespace(conversations=conv,delegations=DelegationStore(conv.path,root),
                active_conversation=active,active_job=None,current_chat='chat',project=root,
                _quitting=False,_explicit_model_stop=False,
                node=SimpleNamespace(pid=17,poll=lambda:None),node_ready=True,
                last_server_health={'pid':17,'receptionist_model':{'installed':True,'resident':True}},
                _project_key=lambda:project,events=queue.Queue(),_reload_chat=Mock(),
                _clear_imported_specification=Mock(),_render_reply_notice=Mock(),
                _auto_start_if_installed=Mock(),_is_local_diagnostic_request=lambda _:False,
                attachments=[],imported_spec_source=None,input=Mock(),status=Mock(),
                planner_client=client,_queue_direct_source=Mock(),_choose_project=Mock())
            idea=r'What if we build an invoice app in D:\InvoiceIdeas?'
            follow='Receptionist, could you build it?'
            order=r'Build the invoice app in "D:\InvoiceIdeas" now.'
            with patch('desktop_app.STATE',root), patch('desktop_app.ROOT',r'D:\Cobble'):
                for prompt in (idea,follow,'That sounds interesting. What about a different theme?',
                               'I think a contrasting voice would help.'):
                    ui.input.get.return_value=prompt
                    Desktop._queue_input(ui,'chat')
                    row=conv.thread('chat')[-1]
                    self.assertTrue(conv.discussion_chat(row['id']))
                    self.assertFalse(conv.semantic_owner(row))
                    self.assertIsNone(ui.delegations.next_candidate())
                    self.assertTrue(Desktop._interactive_chat_tick(ui,View({}, {},paused=True)))
                    _,ident,answer,success=ui.events.get(timeout=3)
                    self.assertEqual((ident,success),(row['id'],True))
                    conv.change(ident,'responded','Replied',response=answer)
                    ui._interactive_reply_id=None
                self.assertIn(__import__('json').dumps(idea),client.chat_as.call_args.args[2])
                self.assertEqual(conv.get(active)['state'],'running')
                ui._queue_direct_source.assert_not_called()
                ui._choose_project.assert_not_called()
                # After explicit direction, keep the destination exact and use the team lane.
                ui.input.get.return_value=order
                Desktop._queue_input(ui,'chat')
                row=conv.thread('chat')[-1]
                self.assertFalse(conv.discussion_chat(row['id']))
                self.assertTrue(conv.semantic_owner(row))
                client.chat_as.return_value='{"kind":"project_work","destination":"D:/InvoiceIdeas"}'
                self.assertTrue(Desktop._route_owner_work(ui,row,lambda:False))
                self.assertEqual(ui.events.get()[0],'conversation_stage')
                self.assertEqual(ui.events.get(),('semantic_work_ready',row['id'],'project_work',r'D:\InvoiceIdeas'))
                route_packet=client.chat_as.call_args.args[2]
                self.assertIn('Historical assistant proposals',route_packet)
                self.assertIn('PRIOR COMPLETED CHAT EXCHANGES',route_packet)

    def test_conversational_replies_require_a_scoped_completed_receptionist_turn(self):
        from deepthort_local.interactive_chat import conversational_followup
        prior={'state':'responded','response':'Receptionist AI: Two ideas.'}
        for text in ('That sounds interesting. What about a city under water?',
                     'I think a different species could make the story more interesting.',
                     'And how might the musicians hear each other?',
                     'Maybe a different language would suit the characters.'):
            with self.subTest(text=text):
                self.assertTrue(conversational_followup(text,prior))
                self.assertFalse(conversational_followup(text,{'state':'pending','response':prior['response']}))
                self.assertFalse(conversational_followup(text,{'state':'responded','response':'Team finished'}))
        for text in ('Build it now.', 'That sounds interesting. Build it now.',
                     'I think you should tell the team to implement it.',
                     'Maybe we could do that, but now publish it.',
                     'Please write the book.'):
            with self.subTest(text=text):
                self.assertFalse(conversational_followup(text,prior))

    def test_discussion_survives_interrupted_reply_without_getting_promoted(self):
        with tempfile.TemporaryDirectory() as folder:
            path=Path(folder)/'conversations.sqlite3'
            conv=ConversationStore(path)
            turn=conv.submit('chat','project','chat','Receptionist, could you build it?',discussion=True)
            conv.change(turn,'running','Answering')
            recovered=ConversationStore(path)
            self.assertTrue(recovered.discussion_chat(turn))
            self.assertEqual(recovered.get(turn)['state'],'waiting_restart')
            self.assertTrue(recovered.continue_after_restart(turn))
            row=DelegationStore(path,Path(folder)).next_interactive(
                'project','chat',priority=SimpleNamespace(allowed=lambda _:True),dedicated=True)
            self.assertEqual(row['id'],turn)
            self.assertFalse(recovered.semantic_owner(row))

    def test_capability_guide_indexes_all_installed_actions_and_named_roles(self):
        from deepthort_local.chat_action_router import actions
        from deepthort_local.receptionist_guide import catalogue,overview,question
        self.assertEqual({entry[0] for entry in catalogue()},set(actions()))
        for text in ('Who does what?', 'What can you do?', 'What are you capable of?',
                     'Can Cobble compile a Windows executable?'):
            self.assertTrue(question(text),text)
        for text in ('Can you build it?', 'Build a Windows application.',
                     'What can Cobble do and then build it?'):
            self.assertFalse(question(text),text)
        result=overview('How would Cobble build a Windows executable?',1600)
        for role in ('Receptionist','Planner','Reviewer','Coding','Gemma','Memory'):
            self.assertIn(role,result)
        self.assertIn('project toolchain',result)
        self.assertIn('not run',result)
        self.assertLessEqual(len(result),1600)
        result=overview('Can Cobble organise Gmail?',1600)
        self.assertIn('sign-in',result)
        self.assertIn('Gmail',result)

    def test_receptionist_explains_a_build_directly_while_team_is_busy(self):
        from desktop_app import DeepThorTDesktop as Desktop
        from deepthort_local.project_queue import View
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);project=str(root/'project')
            conv=ConversationStore(root/'conversations.sqlite3')
            active=conv.submit('chat',project,'draft_plan','The active unrelated build')
            conv.change(active,'running','Working on section twelve')
            client=SimpleNamespace(chat_as=Mock(return_value='JANUS would plan it; Granite would build it.'))
            ui=SimpleNamespace(conversations=conv,delegations=DelegationStore(conv.path,root),
                active_conversation=active,active_job=None,current_chat='chat',project=root,
                _quitting=False,_explicit_model_stop=False,
                node=SimpleNamespace(pid=17,poll=lambda:None),node_ready=True,
                last_server_health={'pid':17,'receptionist_model':{'installed':True,'resident':True}},
                _project_key=lambda:project,events=queue.Queue(),_reload_chat=Mock(),
                _clear_imported_specification=Mock(),_render_reply_notice=Mock(),
                _auto_start_if_installed=Mock(),_is_local_diagnostic_request=lambda _:False,
                attachments=[],imported_spec_source=None,input=Mock(),status=Mock(),
                planner_client=client,_queue_direct_source=Mock(),_choose_project=Mock())
            ui.input.get.return_value='How would Cobble build a Windows invoice app and hand me an executable?'
            with patch('desktop_app.STATE',root):
                Desktop._queue_input(ui,'chat')
                row=conv.thread('chat')[-1]
                self.assertTrue(conv.discussion_chat(row['id']))
                self.assertFalse(conv.semantic_owner(row))
                self.assertTrue(Desktop._interactive_chat_tick(ui,View({}, {},paused=True)))
                _,ident,answer,ok=ui.events.get(timeout=3)
            self.assertEqual((ident,ok),(row['id'],True))
            self.assertIn('Receptionist AI',answer)
            client.chat_as.assert_called_once()
            role,_,packet=client.chat_as.call_args.args
            self.assertEqual(role,'receptionist')
            self.assertIn('Reviewer checks scope',packet)
            self.assertIn('Windows executable needs a supported',packet)
            self.assertIn('Working on section twelve',packet)
            self.assertEqual(conv.get(active)['state'],'running')
            ui._queue_direct_source.assert_not_called()
            ui._choose_project.assert_not_called()
