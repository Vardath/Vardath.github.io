import os
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import patch, Mock

class ReadyQueueDispatch(unittest.TestCase):
    @unittest.skipUnless(os.name=='nt' or os.environ.get('DISPLAY'), 'Requires graphical desktop')
    def test_global_pause_button_restored_on_desktop_reopen(self):
        import desktop_app as mod
        from deepthort_local.project_queue import QueuePolicy
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'state'
            with patch.object(mod,'STATE',root),patch.object(mod.DeepThorTDesktop,'_refresh_inventory',lambda self:None),patch.object(mod.messagebox,'showerror'),patch.object(mod.messagebox,'showinfo'):
                ui=mod.DeepThorTDesktop()
                try:
                    self.assertFalse(ui.queue_paused)
                    ui._toggle_queue()
                    self.assertTrue(ui.queue_paused)
                    self.assertTrue(QueuePolicy(root/'project-task-priority.sqlite3').paused())
                finally:ui._quit()
                ui=mod.DeepThorTDesktop()
                try:
                    self.assertTrue(ui.queue_paused)
                    self.assertEqual(ui.pause_queue.cget('text'),'Resume queue')
                    ui._toggle_queue()
                    self.assertFalse(ui.queue_paused)
                    self.assertFalse(QueuePolicy(root/'project-task-priority.sqlite3').paused())
                finally:ui._quit()

    @unittest.skipUnless(os.name=='nt' or os.environ.get('DISPLAY'), 'Requires graphical desktop')
    def test_explicit_model_stop_survives_desktop_reopen(self):
        import desktop_app as mod
        from deepthort_local.project_queue import QueuePolicy
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)/'state'
            with patch.object(mod,'STATE',root),patch.object(mod.DeepThorTDesktop,'_refresh_inventory',lambda self:None),patch.object(mod.messagebox,'showerror'),patch.object(mod.messagebox,'showinfo'):
                ui=mod.DeepThorTDesktop()
                try:
                    self.assertFalse(ui._explicit_model_stop)
                    ui._stop_ai()
                    self.assertTrue(QueuePolicy(root/'project-task-priority.sqlite3').model_stopped())
                finally:ui._quit()
                ui=mod.DeepThorTDesktop()
                try:
                    self.assertTrue(ui._explicit_model_stop)
                    self.assertFalse(ui.queue_paused)
                    with patch.object(mod,'inspect_local_setup',side_effect=AssertionError('Automatic startup must remain stopped')),patch.object(mod.subprocess,'Popen',side_effect=AssertionError('No automatic broker launch')):
                        ui._auto_start_if_installed()
                        ui._start_ai(automatic=True)
                    self.assertIsNone(ui.node)
                    self.assertEqual(ui.model_status.get(),'AI: stopped')
                finally:ui._quit()

    @unittest.skipUnless(os.name=='nt' or os.environ.get('DISPLAY'), 'Requires graphical desktop')
    def test_active_video_continues_under_cooperative_queue_pause(self):
        import threading
        import desktop_app as mod
        from deepthort_local import video_production
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);project=root/'project';project.mkdir()
            entered=threading.Event();release=threading.Event();observed=[]
            def produce(state,request,client,council,*,review,select,cancelled,stage):
                observed.append(cancelled())
                entered.set()
                if not release.wait(5):raise RuntimeError('Test did not release video stage')
                observed.append(cancelled())
                if observed[-1]:raise ValueError('Video cancelled')
                return 'Fixture verified video output'
            with patch.object(mod,'STATE',root/'state'),patch.object(mod.DeepThorTDesktop,'_refresh_inventory',lambda self:None),patch.object(mod.messagebox,'showerror'),patch.object(mod.messagebox,'showinfo'),patch.object(video_production,'produce',side_effect=produce) as run:
                ui=mod.DeepThorTDesktop()
                try:
                    chat=ui.current_chat
                    ident=ui.conversations.submit(chat,str(project),'chat','Make me a video about stars')
                    later=ui.conversations.submit(chat,str(project),'chat','Another request')
                    ui._execute_conversation(ui.conversations.get(ident))
                    self.assertTrue(entered.wait(5))
                    ui._toggle_queue()
                    self.assertTrue(ui.queue_paused)
                    release.set()
                    until=time.monotonic()+5
                    while time.monotonic()<until:
                        ui._handle_events()
                        if ui.conversations.get(ident)['state']!='running':break
                        time.sleep(.03)
                    self.assertEqual(observed,[False,False])
                    self.assertEqual(ui.conversations.get(ident)['state'],'responded',ui.conversations.get(ident)['detail'])
                    self.assertIn('Fixture verified video output',ui.conversations.get(ident)['response'])
                    self.assertEqual(ui.conversations.get(later)['state'],'pending')
                    run.assert_called_once()
                finally:
                    release.set()
                    ui._quit()

    @unittest.skipUnless(os.name=='nt' or os.environ.get('DISPLAY'), 'Requires graphical desktop')
    def test_old_unapproved_chat_moves_to_conversation_not_work_queue(self):
        import desktop_app as mod
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            with patch.object(mod,'STATE',root/'state'),patch.object(mod.DeepThorTDesktop,'_refresh_inventory',lambda self:None), \
                 patch.object(mod.messagebox,'showerror'),patch.object(mod.messagebox,'showinfo'):
                ui=mod.DeepThorTDesktop()
                try:
                    ui.node=type('FakeNode',(),{'poll':lambda self:None,'pid':12345,'terminate':lambda self:None})()
                    ui.node_ready=True
                    ui.node_loading=False
                    ui.client.chat=Mock(side_effect=AssertionError('Granite must not answer ordinary chat'))
                    ui.planner_client.chat=Mock(return_value='Hello from the simulated JANUS model')
                    (root/'old-project').mkdir()
                    ui.disk_gate.gaming=lambda:True
                    queued=ui.jobs.submit(str(root/'old-project'),'chat-previous','chat','Say hello')
                    ui._migrate_unapproved_requests()
                    self.assertEqual(ui.jobs.get(queued)['state'],'cancelled')
                    turn=ui.conversations.next_pending()
                    self.assertEqual(turn['source_job_id'],queued)
                    ui._scheduler_once()
                    self.assertIsNone(ui.active_job)
                    until=time.monotonic()+4
                    while time.monotonic()<until:
                        ui._handle_events()
                        if ui.conversations.get(turn['id'])['state']=='responded':break
                        time.sleep(.05)
                    self.assertEqual(ui.conversations.get(turn['id'])['state'],'responded',ui.conversations.get(turn['id'])['detail'])
                    self.assertEqual(ui.conversations.get(turn['id'])['response'],'Hello from the simulated JANUS model')
                    ui.planner_client.chat.assert_called_once()
                    ui.client.chat.assert_not_called()
                    self.assertEqual(ui.jobs.get(queued)['state'],'cancelled')
                    logs=(root/'state'/'logs'/'desktop.jsonl').read_text()
                    self.assertIn('conversation_dispatch',logs)
                finally:
                    ui._quit()

if __name__=='__main__':unittest.main()
