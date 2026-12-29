from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest import TestCase
from unittest.mock import Mock, patch

from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.simple_ui.controller import SimpleWorkspace
from deepthort_local.triad_profiles import RECEPTIONIST_PROFILE, model_path

class SimpleWorkspaceOriginal(TestCase):
    def test_new_composer_forwards_exact_multiline_text_to_original_controller(self):
        from desktop_app import DeepThorTDesktop
        calls=[]
        class Controller:
            def _queue_input(self,mode,*,prompt_override):
                return DeepThorTDesktop._queue_input(self,mode,prompt_override=prompt_override)
            def _project_key(self):return 'p'
        with TemporaryDirectory() as folder:
            store=ConversationStore(Path(folder)/'state.sqlite3')
            owner=Controller()
            owner.__dict__.update(input=Mock(),current_chat='c',attachments=[],
                imported_spec_source=None,conversations=store,node_ready=True,
                _clear_imported_specification=Mock(),_reload_chat=Mock(),
                _render_reply_notice=Mock(),status=Mock(),active_job=None,
                active_conversation=None)
            view=SimpleWorkspace.__new__(SimpleWorkspace)
            view.owner=owner
            view.refresh=Mock(side_effect=lambda:calls.append('refresh'))
            message='Receptionist, ask the team to build the local example.\n\nKeep the trailing text Ɐ.\n'
            view.submit(message)
            rows=store.thread('c')
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['prompt'],message)
            self.assertEqual(rows[0]['state'],'pending')
            self.assertEqual(calls,['refresh'])
            owner.input.get.assert_not_called()

    def test_progress_question_reads_running_original_job_and_never_queues_for_team(self):
        from desktop_app import DeepThorTDesktop
        with TemporaryDirectory() as folder:
            store=ConversationStore(Path(folder)/'state.sqlite3')
            job={'id':18,'project':'p','chat_id':'chat','state':'running','mode':'build','detail':'Testing reports'}
            owner=SimpleNamespace(input=Mock(),current_chat='chat',attachments=[],
                imported_spec_source=None,conversations=store,active_job=18,active_conversation=None,
                jobs=SimpleNamespace(get=lambda ident:job if ident==18 else None,
                    steps=lambda ident:[{'path':'report.py','state':'saved'},{'path':'tests.py','state':'planned'}]),
                _project_key=lambda:'p',_direct_chat_notice=Mock())
            with patch('deepthort_local.interactive_chat.discussion_only',side_effect=AssertionError('not chat inference')):
                DeepThorTDesktop._queue_input(owner,'chat',
                    prompt_override='Receptionist, can you check the actual progress of the build?')
            reply=owner._direct_chat_notice.call_args.args[1]
            self.assertIn('Job #18 (running): Testing reports',reply)
            self.assertIn('1/2 planned files saved',reply)
            self.assertEqual(store.thread('chat'),[])

    def test_receptionist_checkpoint_migrates_without_overwriting_old_models(self):
        self.assertEqual(RECEPTIONIST_PROFILE[1:3],('OpenVINO/Qwen3-4B-int4-ov',
                                                   'b467368d16b75df14055562fe927ae8e1f15f7ef'))
        self.assertEqual(model_path('receptionist').name,'receptionist-qwen3-4b')
        self.assertNotEqual(model_path('receptionist'),model_path('sentinel'))
        self.assertNotEqual(model_path('receptionist'),model_path('memory'))

    def test_plain_approved_process_host_runs_once_without_recursive_cognition(self):
        import sys
        from approved_process_host import ApprovedProcessHost
        with TemporaryDirectory() as folder:
            root=Path(folder)
            out=root/'approved.txt'
            host=ApprovedProcessHost(root/'actions.sqlite3',root/'jobs.sqlite3')
            job=host.store.add_approved_action(argv=[sys.executable,'-c',
                f'from pathlib import Path;Path({str(out)!r}).write_text("proof")'],
                cwd=root,kind='verification',label='Approved synthetic proof',user_approved=True)
            with patch.object(host.store,'tick',side_effect=AssertionError('no recursive cognition')):
                host.run(once=True)
                host.run(once=True)
            self.assertEqual(out.read_text(),'proof')
            self.assertEqual(host.store.action(job)['status'],'succeeded')
            self.assertEqual(host.store.status()['cycle'],0)
            self.assertEqual(host.store.recommendations(10),[])

    def test_new_receptionist_direct_answer_does_not_return_a_thinking_trace(self):
        from triad_openvino_worker import final_text,thinking_enabled
        self.assertFalse(thinking_enabled('receptionist',256))
        self.assertEqual(final_text('receptionist','<think>draft</think>Tested reply'),'Tested reply')
        with self.assertRaisesRegex(ValueError,'before a final answer'):
            final_text('receptionist','<think>unfinished')

    def test_bigger_front_model_does_not_raise_the_memory_worker_or_global_limits(self):
        from deepthort_local.triad_job import dedicated_worker_limit
        self.assertEqual(dedicated_worker_limit('memory'),3*1024**3)
        self.assertEqual(dedicated_worker_limit('receptionist'),5*1024**3)
        with self.assertRaises(ValueError):
            dedicated_worker_limit('unknown')

    def test_model_health_poll_does_not_claim_legacy_advice_or_start_cognition(self):
        from desktop_app import DeepThorTDesktop
        node=Mock()
        node.poll.return_value=None
        ready={'listen':True,'ready':True}
        owner=SimpleNamespace(node=node,_quitting=False,_council_health_checking=False,
              events=Mock(),after=Mock(),instruction_inbox=Mock(),council_ready=False)
        owner._plain_model_status_tick=lambda:DeepThorTDesktop._plain_model_status_tick(owner)
        with patch('desktop_app.council_health',return_value=ready), patch('desktop_app.threading.Thread') as thread:
            thread.side_effect=lambda **opts:SimpleNamespace(start=opts['target'])
            DeepThorTDesktop._plain_model_status_tick(owner)
        owner.instruction_inbox.claim.assert_not_called()
        owner.events.put.assert_called_once_with(('council_health',ready))
        self.assertIs(owner.council_node,node)
        self.assertTrue(owner._council_health_checking)
        owner.after.assert_called_once_with(3600,owner._plain_model_status_tick)

    def test_six_distinct_checkpoints_preserve_roles_with_no_role_reusing_front_weights(self):
        from deepthort_local.triad_profiles import ALL_PROFILES
        from deepthort_local.creative_profile import REPO,REVISION
        rows=[(p[1],p[2]) for p in ALL_PROFILES.values()]+[(REPO,REVISION)]
        self.assertEqual(len(rows),6)
        self.assertEqual(len(set(rows)),6)
        self.assertEqual(ALL_PROFILES['implementation'][1],'OpenVINO/Qwen2.5-Coder-7B-Instruct-int4-ov')
        self.assertTrue(ALL_PROFILES['sentinel'][1].startswith('HarmenWessels/granite'))

    def test_approved_process_health_rejects_stale_paused_and_mismatched_receipts(self):
        import json,os,time
        from approved_process_host import ApprovedProcessHost,observed_health
        with TemporaryDirectory() as folder:
            root=Path(folder)
            host=ApprovedProcessHost(root/'actions.sqlite3',root/'jobs.sqlite3')
            host._heartbeat()
            process=Mock(pid=os.getpid());process.poll.return_value=None
            passed=observed_health(root,process,host.store)
            self.assertEqual(passed['status'],'passed',passed)
            self.assertIn('not proof',passed['detail'])
            host.store.set_paused(True)
            self.assertEqual(observed_health(root,process,host.store)['status'],'blocked')
            host.store.set_paused(False)
            process.pid+=1
            self.assertEqual(observed_health(root,process,host.store)['status'],'blocked')
            process.pid-=1
            check=observed_health(root,process,host.store,clock=lambda:time.time()+60)
            self.assertEqual(check['status'],'blocked')

    def test_original_launcher_prefers_install_owned_python_but_keeps_legacy_fallback(self):
        root=Path(__file__).resolve().parents[1]
        launcher=(root/'START TRIAD.cmd').read_text(encoding='utf-8')
        trusted=launcher.index('runtime\\desktop-python\\python.exe')
        system=launcher.index('for %%V')
        self.assertLess(trusted,system)
        self.assertIn('if not exist "%COBBLE_DESKTOP_PY%" goto external',launcher)
        self.assertIn('"%COBBLE_DESKTOP_PY%" -E "%~dp0desktop_launcher.py"',launcher)
        self.assertIn('exit /b 1',launcher[trusted:system])
