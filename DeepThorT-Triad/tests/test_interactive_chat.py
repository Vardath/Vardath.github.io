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
        ui._direct_chat_notice.assert_called_once_with(question,'Working on request #27: '+planning['detail'])
        self.assertEqual(command('is the job running? can you make it blue?'),(None,None))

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
            self.assertEqual(event,('interactive_chat_reply',turn,'Yes.',True))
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
