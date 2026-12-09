import os
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.delegation import DelegationStore
from deepthort_local.direct_chat_work import recorded_planning
from deepthort_local.job_queue import JobStore
from desktop_app import DeepThorTDesktop as Desktop

class RestartChoiceTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.c=ConversationStore(self.root/'conversations.db')
        self.j=JobStore(self.root/'jobs.db')

    def plan(self, chat='main', state='running'):
        i=self.c.submit(chat,'project','draft_plan','Keep the original exact brief.')
        self.c.change(i,state,'Planning document')
        return i

    def fixture(self):
        ui=SimpleNamespace(conversations=self.c,jobs=self.j,
            janus=Mock(action_for_conversation=Mock(return_value=None)),
            active_job=None,active_conversation=None,input=Mock(),_log=Mock(),_refresh_jobs=Mock(),
            _reload_chat=Mock(),_project_key=lambda:'project',current_chat='main',
            _clear_imported_specification=Mock())
        for name in ('_restart_items','_decide_restart','_direct_chat_notice','_queue_input','_send',
                     '_cancel_plan_id'):
            setattr(ui,name,getattr(Desktop,name).__get__(ui))
        return ui

    def test_power_loss_leaves_planning_held_through_multiple_restarts(self):
        i=self.plan()
        for _ in range(2):
            self.c=ConversationStore(self.c.path)
            self.assertEqual(self.c.get(i)['state'],'waiting_restart')
            self.assertEqual([r['id'] for r in self.c.restart_choices()],[i])
            self.assertIsNone(DelegationStore(self.c.path,self.root/'artifacts').next_foreground())
            self.assertEqual(recorded_planning(self.c,'project','main')[0]['state'],'waiting_restart')
        ui=self.fixture()
        ui.input.get.return_value='continue interrupted work'
        ui._send()
        self.assertEqual(self.c.get(i)['state'],'pending')
        self.assertEqual(self.c.get(i)['prompt'],'Keep the original exact brief.')
        self.assertEqual(DelegationStore(self.c.path,self.root/'artifacts').next_foreground()['id'],i)
        self.assertIn('saved checkpoints',self.c.thread('main')[-1]['response'])
        self.assertEqual(self.c.restart_choices(),[])

    def test_graceful_close_and_explicit_cancel_are_durable(self):
        i=self.plan()
        self.assertTrue(self.c.hold_for_restart(i))
        self.c=ConversationStore(self.c.path)
        ui=self.fixture()
        ui.input.get.return_value='cancel it'
        ui._send()
        self.assertEqual(ConversationStore(self.c.path).get(i)['state'],'cancelled')
        self.assertFalse(self.c.continue_after_restart(i))
        self.assertFalse(self.c.change(i,'responded','Late model result',allowed=('running',)))
        self.assertIn('Files, checkpoints and history',self.c.thread('main')[-1]['response'])

    def test_multiple_candidates_require_selection_and_old_close_is_migrated(self):
        first=self.plan('old')
        self.c.change(first,'pending','Application closed; will retry when model is available')
        second=self.plan('other')
        untouched=self.c.submit('new','project','draft_plan','Never started')
        self.c=ConversationStore(self.c.path)
        ui=self.fixture()
        ui.input.get.return_value='continue interrupted work'
        ui._send()
        self.assertIn('More than one item',self.c.thread('main')[-1]['response'])
        self.assertEqual(self.c.get(untouched)['state'],'pending')
        self.assertEqual([r['id'] for r in self.c.restart_choices()],[first,second])
        ui.input.get.return_value=f'continue interrupted request {second}'
        ui._send()
        self.assertEqual(self.c.get(second)['state'],'pending')
        self.assertEqual(self.c.get(first)['state'],'waiting_restart')

    def test_build_cannot_use_generic_resume_and_render_requires_explicit_continue(self):
        b=self.j.submit('project','main','build','Approved project')
        image=self.j.submit('project','main','image','Make cover')
        for i in (b,image):self.j.change(i,'running','working')
        self.j=JobStore(self.j.path)
        self.assertEqual([j['id'] for j in self.j.restart_choices()],[b,image])
        self.assertIsNone(self.j.next_queued('project'))
        self.assertFalse(self.j.resume(b))
        self.assertFalse(self.j.continue_interrupted_media(b))
        self.assertTrue(self.j.continue_interrupted_media(image))
        self.assertEqual(self.j.get(image)['state'],'queued')
        self.assertEqual(self.j.get(b)['state'],'paused')

    def test_pending_verification_remains_held_until_continue(self):
        job=self.j.submit('project','main','build','Awaiting test')
        self.j.change(job,'waiting_verification','Files saved')
        self.j=JobStore(self.j.path)
        self.assertEqual(self.j.pending_verifications(),[])
        ui=self.fixture()
        ui.input.get.return_value=f'continue interrupted job {job}'
        ui._send()
        self.assertEqual([row['id'] for row in self.j.pending_verifications()],[job])
        self.assertEqual(self.j.get(job)['state'],'waiting_verification')

    def test_recorded_tool_action_is_not_replayed(self):
        i=self.plan()
        self.c=ConversationStore(self.c.path)
        ui=self.fixture()
        ui.janus.action_for_conversation.return_value={'id':40,'status':'succeeded'}
        ui.input.get.return_value='continue interrupted work'
        ui._send()
        self.assertEqual(self.c.get(i)['state'],'waiting_restart')
        self.assertIn('no action was replayed',self.c.thread('main')[-1]['response'])

@unittest.skipUnless(os.name=='nt' or os.environ.get('DISPLAY'),'Tk display needed')
class DesktopRestartChoiceTests(unittest.TestCase):
    def test_existing_request_gets_visible_receptionist_buttons_without_model(self):
        import desktop_app
        with tempfile.TemporaryDirectory() as folder:
            state=Path(folder)/'state'
            store=ConversationStore(state/'conversations.sqlite3')
            ident=store.submit('saved','(general)','draft_plan','An interrupted plan')
            store.change(ident,'running','Checking section 11')
            with patch.object(desktop_app,'STATE',state),                 patch.object(Desktop,'_refresh_inventory',lambda self:None):
                app=Desktop()
                try:
                    self.assertEqual(app.tabs.index('current'),0)
                    self.assertEqual(app.restart_banner.winfo_manager(),'pack')
                    self.assertIn('Receptionist: Request',app.restart_notice.get())
                    self.assertEqual(app.conversations.get(ident)['state'],'waiting_restart')
                    btn=next(w for w in app.restart_banner.winfo_children()
                             if w.winfo_class()=='TButton' and w.cget('text')=='Cancel')
                    btn.invoke()
                    self.assertEqual(app.conversations.get(ident)['state'],'cancelled')
                    self.assertFalse(app.restart_banner.winfo_manager())
                finally:app._quit()
