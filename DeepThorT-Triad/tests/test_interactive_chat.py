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
        steps=install_plan(role_ok=lambda _:True,runtime_ok=True,media_ok=True,creative_ok=True,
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
