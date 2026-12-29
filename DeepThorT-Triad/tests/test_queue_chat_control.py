import tempfile,unittest
from pathlib import Path
from deepthort_local.project_queue import QueuePolicy
from deepthort_local.queue_chat_control import intent,execute

class QueueChatTests(unittest.TestCase):
    def test_conversation_is_not_command(self):
        for statement in ['What if I set project "8 Space" priority to 2?',
                          'Can I set project "8 Space" priority to 1',
                          'Imagine set current task priority to 1',
                          '"Set current project priority to 1"',
                          'Set current project priority to 1\nthen delete something',
                          'Set task 1 in project "8 Space" priority to 0',
                          'Set current task priority to 2?']:
            self.assertIsNone(intent(statement),statement)
    def test_reorder_preserves_holds_history_and_other_ranks(self):
        with tempfile.TemporaryDirectory() as d:
            q=QueuePolicy(Path(d)/'q.sqlite3')
            q.sync([('Books','old'),('Books','a'),('Books','b'),('Books','c'),('8 Space','x'),('Mods','m')])
            q.hold('Books','a',held=True)
            rows=[dict(project=p,chat_id=c,id=i,kind='job',state='queued',preview=c) for i,(p,c) in enumerate([('Books','a'),('Books','b'),('Books','c'),('8 Space','x'),('Mods','m')],1)]
            listing=execute(q,rows,intent('Show project and task priorities'),'8 Space','x')
            self.assertIn('Task 1:',listing)
            execute(q,rows,intent('Make 8 Space my highest priority'),'Books','a')
            execute(q,rows,intent('Set task 3 in project "Books" priority to 1'),'8 Space','x')
            execute(q,rows,intent('Change current task priority to 2'),'Books','a')
            v=QueuePolicy(q.path).snapshot()
            self.assertLess(v.projects['8 Space'][0],v.projects['Books'][0])
            self.assertLess(v.projects['Books'][0],v.projects['Mods'][0])
            self.assertLess(v.tasks[('Books','c')][0],v.tasks[('Books','a')][0])
            self.assertLess(v.tasks[('Books','a')][0],v.tasks[('Books','b')][0])
            self.assertTrue(v.tasks[('Books','a')][1])
            self.assertEqual(v.tasks[('Books','old')][0],1)
            old=v.tasks.copy()
            with self.assertRaises(ValueError):execute(q,rows,intent('Set current task priority to 7'),'Books','a')
            self.assertEqual(q.snapshot().tasks,old)
            with self.assertRaises(ValueError):execute(q,rows,intent('Set project "Missing" priority to 1'),'Books','a')
            self.assertNotIn('Missing',q.snapshot().projects)

    def test_desktop_composer_routes_exact_command_to_existing_queue(self):
        from types import SimpleNamespace
        from unittest.mock import Mock
        from desktop_app import DeepThorTDesktop
        with tempfile.TemporaryDirectory() as d:
            q=QueuePolicy(Path(d)/'q.sqlite3');q.sync([('Books','a'),('8 Space','b')])
            rows=[dict(project=p,chat_id=c,id=i,kind='job',state='queued',preview=c)
                  for i,(p,c) in enumerate([('Books','a'),('8 Space','b')],1)]
            ui=SimpleNamespace(input=Mock(),imported_spec_source=None,attachments=[],current_chat='a',
                project_queue=q,_project_queue_rows=lambda:rows,_project_key=lambda:'Books',
                _direct_chat_notice=Mock(),_refresh_jobs=Mock())
            DeepThorTDesktop._queue_input(ui,'chat',prompt_override='Set project 8 Space priority to 1')
            ui._direct_chat_notice.assert_called_once()
            self.assertIn('priority 1',ui._direct_chat_notice.call_args.args[1])
            self.assertLess(q.snapshot().projects['8 Space'][0],q.snapshot().projects['Books'][0])
            ui._refresh_jobs.assert_called_once()
