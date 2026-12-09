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
