import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.direct_chat_work import link_origin, recorded_planning
from deepthort_local.interactive_chat import command
from deepthort_local.job_queue import JobStore
from deepthort_local.roadmap_runs import RoadmapRuns
from desktop_app import DeepThorTDesktop

class QueueCancellationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        c=ConversationStore(self.root/'conv.db')
        jobs=JobStore(self.root/'jobs.db')
        self.ui=SimpleNamespace(conversations=c,jobs=jobs,active_job=None,active_conversation=None,
            _auto_verification_in_flight=None,roadmap_runs=RoadmapRuns(self.root/'roadmaps.db'),
            current_chat='this-chat',_project_key=lambda:'main',status=Mock(),_log=Mock(),_refresh_jobs=Mock(),
            _reload_chat=Mock(),_job_selected=Mock(),_interrupt_cancelled_inference=Mock(),
            input=Mock(),_clear_imported_specification=Mock(),queue_paused=True,
            cycles=Mock(get=Mock(return_value=None)),media_process=None,tool_process=None,
            _stopped_auto_tests=set(),_graph_repair_leases={},_project_attempts={},project_assignments=Mock())
        for name in ('_send','_queue_input','_direct_chat_notice','_stop_work_from_chat','_cancel_id',
                     '_cancel_plan_id','_archive_queue_row','_work_queue_selection','_cancel_job',
                     '_cancel_queue_row','_job_row_menu'):
            setattr(self.ui,name,getattr(DeepThorTDesktop,name).__get__(self.ui))
        self.c=c;self.jobs=jobs

    def test_stop_prior_jobs_goes_through_send_while_team_busy(self):
        ui=self.ui
        origin=self.c.submit('this-chat','main','chat','Build in a second workspace.')
        self.c.change(origin,'responded','Build requested')
        plan=self.c.submit('linked-chat','dest','draft_plan','Build in a second workspace.\n\nReview requirements',independent=True,direct_source=True)
        link_origin(self.c,origin,plan)
        self.c.change(plan,'running','Working on section 13')
        ui.active_conversation=plan
        old=self.jobs.submit('main','this-chat','build','Earlier queued work')
        unrelated=self.jobs.submit('other','elsewhere','build','Do not touch')
        question=self.c.submit('this-chat','main','chat','Ordinary queued question')
        ui.input.get.return_value='Please stop work and cancel prior jobs.'
        ui._send()
        reply=self.c.thread('this-chat')[-1]
        self.assertEqual(reply['state'],'responded')
        self.assertIn(f'plan #{plan}',reply['response'])
        self.assertIn(f'job #{old}',reply['response'])
        self.assertEqual(self.c.get(question)['state'],'pending')
        self.assertEqual(self.jobs.get(unrelated)['state'],'queued')
        self.assertEqual(ConversationStore(self.c.path).get(plan)['state'],'cancelled')
        self.assertEqual(JobStore(self.jobs.path).get(old)['state'],'cancelled')
        self.assertFalse(self.c.change(plan,'responded','Late reply',allowed=('running',)))
        self.assertEqual(recorded_planning(self.c,'main','this-chat'),[])
        ui._interrupt_cancelled_inference.assert_called_once()

    def test_right_click_cancels_a_planning_row_not_the_old_selection(self):
        ui=self.ui
        plan=self.c.submit('this-chat','main','draft_plan','Draft this project')
        self.c.change(plan,'running','Planning')
        draft=self.c.save_draft(plan,[{'path':'main.py','description':'Main'}])
        self.c.change(plan,'responded','Ready for approval')
        ui._planning_queue_rows={f'plan:{plan}':recorded_planning(self.c,'main','this-chat')[0]}
        job=self.jobs.submit('main','this-chat','build','Leave selected build alone')
        ui.job_tree=Mock()
        ui.job_tree.identify_row.return_value=f'plan:{plan}'
        ui.job_tree.selection.return_value=(str(job),)
        with patch('desktop_app.tk.Menu') as factory:
            self.assertEqual(ui._job_row_menu(SimpleNamespace(y=15,x_root=0,y_root=0)),'break')
            factory.return_value.add_command.call_args.kwargs['command']()
        self.assertEqual(self.c.get(plan)['state'],'cancelled')
        self.assertEqual(self.c.draft(draft)['state'],'discarded')
        self.assertFalse(self.c.approve(draft,job))
        with self.assertRaisesRegex(ValueError,'cancelled'):self.c.save_draft(plan,[{'path':'late.py'}])
        self.assertEqual(self.jobs.get(job)['state'],'queued')

    def test_failed_linked_planning_stays_visible_without_interfering_with_stop(self):
        origin=self.c.submit('this-chat','main','chat','Build elsewhere')
        plan=self.c.submit('linked-chat','dest','draft_plan','Build elsewhere\n\nReview requirements',independent=True,direct_source=True)
        link_origin(self.c,origin,plan)
        self.c.change(plan,'running','Reviewing section')
        self.c.change(plan,'failed','Artifact proposal failed. No build was queued.')
        self.assertEqual(recorded_planning(self.c,'main','this-chat'),[])
        row,=recorded_planning(self.c,'main','this-chat',include_failed=True)
        self.assertEqual((row['id'],row['state']),(plan,'failed'))
        self.assertIn('No build was queued',row['detail'])
        self.assertEqual(recorded_planning(self.c,'main','unrelated',include_failed=True),[])
        self.assertIn('No matching',self.ui._stop_work_from_chat('stop',None))

    def test_stop_running_job_and_remove_only_queue_entry(self):
        ui=self.ui
        ident=self.jobs.submit('main','this-chat','build','Build this')
        self.jobs.change(ident,'running','Working')
        ui.active_job=ident
        ui.input.get.return_value='stop work'
        ui._send()
        self.assertEqual(self.jobs.get(ident)['state'],'cancelled')
        self.assertIsNone(ui.active_job)
        ui._interrupt_cancelled_inference.assert_called_once()
        ui._archive_queue_row(str(ident))
        reopened=JobStore(self.jobs.path)
        self.assertEqual(reopened.visible_items('main'),[])
        self.assertEqual(reopened.get(ident)['prompt'],'Build this')
        self.assertFalse(reopened.resume(ident))

    def test_mentioning_stop_inside_a_brief_is_not_a_command(self):
        self.assertEqual(command('Build an app that lets me stop work and cancel prior jobs.'),(None,None))
        self.assertEqual(command('Could you cancel prior jobs?'),('stop_all',None))
        self.assertEqual(command('Receptionist, please cancel planning request #12'),('stop_plan',12))


@unittest.skipUnless(os.name=='nt' or os.environ.get('DISPLAY'),'Tk display needed')
class WorkQueueDesktopTests(unittest.TestCase):
    def setUp(self):
        import desktop_app
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        for patcher in (patch.object(desktop_app,'STATE',Path(temp.name)/'state'),
                        patch.object(DeepThorTDesktop,'_refresh_inventory',lambda self:None)):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.app=DeepThorTDesktop()
        self.addCleanup(self.app._quit)

    def test_work_queue_keeps_same_row_when_planning_fails(self):
        app=self.app
        plan=app.conversations.submit(app.current_chat,app._project_key(),'draft_plan','Build in a sample workspace')
        app.conversations.change(plan,'running','Reviewing section')
        app.active_conversation=plan
        app.tabs.select(1)
        app._refresh_jobs()
        key=f'plan:{plan}'
        app.job_tree.selection_set(key)
        app.conversations.change(plan,'failed','Artifact assessment failed. No build was queued.')
        app.active_conversation=None
        app._refresh_jobs()
        self.assertEqual(app.job_tree.selection(),(key,))
        self.assertEqual(app.job_tree.item(key,'values')[0],'failed')
        self.assertIn('No build was queued',app.job_tree.item(key,'values')[-1])
        import tkinter as tk
        with patch.object(tk.Menu,'tk_popup',autospec=True) as popup, \
                patch.object(app.job_tree,'identify_row',return_value=key):
            app._job_row_menu(SimpleNamespace(y=15,x_root=0,y_root=0))
            menu=popup.call_args.args[0]
            self.assertEqual(menu.entrycget(0,'label'),'Open original chat')

    def test_work_queue_right_click_cancels_a_visible_planning_request(self):
        app=self.app
        plan=app.conversations.submit(app.current_chat,app._project_key(),'draft_plan','Build a separate sample')
        app.conversations.change(plan,'running','Reviewing the brief')
        app.active_conversation=plan
        app.tabs.select(1)
        app._refresh_jobs()
        key=f'plan:{plan}'
        self.assertTrue(app.job_tree.exists(key))
        self.assertIn('_job_row_menu',app.job_tree.bind('<Button-3>'))
        import tkinter as tk
        # Windows CI can have no mapped pixel area. Supply the clicked row
        # rather than assuming fixed coordinates on its virtual desktop.
        with patch.object(tk.Menu,'tk_popup',autospec=True) as popup, \
                patch.object(app.job_tree,'identify_row',return_value=key):
            self.assertEqual(app._job_row_menu(SimpleNamespace(y=15,x_root=0,y_root=0)),'break')
            popup.assert_called_once()
            menu=popup.call_args.args[0]
            self.assertEqual(menu.entrycget(0,'label'),'Cancel planning request')
            menu.invoke(0)
        self.assertEqual(app.conversations.get(plan)['state'],'cancelled')
        self.assertFalse(app.job_tree.exists(key))
