"""Gaming is a resource signal, not a work cancellation signal."""
import ast
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock,patch
from deepthort_local.disk_gate import DiskGate
from deepthort_local.resource_policy import AutomaticResources,admission_budget,managed_slots,GIB,MEDIUM_CPU,HIGH_CPU
from deepthort_local.latest_acceptance import guarded_native_probe
from deepthort_local.quiet_playtest import QuietPressureGuard
import threading

class GameResourceProgress(unittest.TestCase):
    def test_game_reduces_budget_and_admits_work_when_memory_exists(self):
        policy=AutomaticResources()
        self.assertEqual(policy.choose(True,16*GIB,40*GIB),MEDIUM_CPU)
        medium=admission_budget(32*GIB,16*GIB,40*GIB,MEDIUM_CPU*100)
        high=admission_budget(32*GIB,16*GIB,40*GIB,HIGH_CPU*100)
        self.assertEqual(medium[0],high[0])
        self.assertLess(medium[1],high[1])
        self.assertEqual(managed_slots((32*GIB,16*GIB,40*GIB,MEDIUM_CPU*100)),1)
        self.assertEqual(managed_slots((32*GIB,1*GIB,40*GIB,MEDIUM_CPU*100)),1)
        self.assertEqual(managed_slots((32*GIB,0,40*GIB,MEDIUM_CPU*100)),0)
    def test_active_language_roles_can_use_idle_cpu_capacity(self):
        from deepthort_local.resource_policy import native_role_threads,native_thread_budget
        for role in ('janus','sentinel','implementation'):
            self.assertEqual(native_role_threads(role,4),2)
            self.assertEqual(native_role_threads(role,8),2)
            self.assertEqual(native_role_threads(role,2),2)
            self.assertEqual(native_role_threads(role,16),4)
            self.assertEqual(native_role_threads(role,1),1)
        for cpus in (1,2,4,8,16):
            self.assertEqual(native_role_threads('memory',cpus),native_thread_budget(cpus))
            for role in ('janus','sentinel','implementation','memory'):
                self.assertLessEqual(native_role_threads(role,cpus),cpus)
        with self.assertRaises(ValueError):native_role_threads('unknown',4)
        self.assertEqual((MEDIUM_CPU,HIGH_CPU),(50,85))
        self.assertEqual(managed_slots((32*GIB,16*GIB,40*GIB,MEDIUM_CPU*100)),1)

    def test_copy_is_not_stalled_by_game_flag(self):
        with tempfile.TemporaryDirectory() as t:
            root=Path(t);g=DiskGate(game_names_path=root/'games.txt',game_flag=root/'game.flag',game_probe=lambda:True)
            self.assertTrue(g.gaming())
            (root/'source').write_bytes(b'abc')
            with patch('deepthort_local.disk_gate.time.sleep') as sleep:
                g.copy_file(root/'source',root/'target')
            self.assertEqual((root/'target').read_bytes(),b'abc')
            self.assertTrue(all(c.args[0]<.1 for c in sleep.call_args_list))
    def test_native_check_executes_and_reports_actual_failure(self):
        stop=threading.Event();probe=Mock(return_value={'status':'failed','detail':'real fault'})
        self.assertEqual(guarded_native_probe(probe,cancelled=stop,gaming=lambda:True)['status'],'failed')
        probe.assert_called_once()
        stop.set()
        self.assertEqual(guarded_native_probe(probe,cancelled=stop,gaming=lambda:True)['status'],'cancelled')
    def test_desktop_game_signal_not_used_as_veto(self):
        root=Path(__file__).resolve().parents[1]
        source=(root/'desktop_app.py').read_text(encoding='utf-8')
        ast.parse(source)
        calls=[line for line in source.splitlines() if 'self.disk_gate.gaming()' in line]
        self.assertTrue(calls)
        self.assertTrue(all(any(marker in line for marker in ('Detected game','games=self.disk_gate.gaming()','game=self.disk_gate.gaming()','gaming=lambda:self.disk_gate.gaming()')) for line in calls),calls)
        self.assertNotIn("if games else",source)
        self.assertNotIn("not games and",source)
        worker=(root/'janus_worker.py').read_text(encoding='utf-8')
        ast.parse(worker)
        self.assertNotIn('if self.game_gate.gaming()',worker)
        self.assertNotIn('or self.game_gate.gaming()',worker)
        self.assertNotIn('if not gaming and',worker)
    def test_sentinel_and_outbox_do_not_suspend_reasoning_or_findings(self):
        root=Path(__file__).resolve().parents[1]/'deepthort_local'
        for name in ('watchdog.py','interface_outbox.py'):
            source=(root/name).read_text(encoding='utf-8')
            ast.parse(source)
            self.assertNotIn("not observation['game_detected']",source)
            self.assertNotIn("if observation.get('game_detected')",source)
            self.assertNotIn("or state['paused'] or gaming",source)

    def test_specialist_dialogs_and_hosts_do_not_block_for_game_detection(self):
        root=Path(__file__).resolve().parents[1]/'deepthort_local'
        for path in root.glob('*_dialog.py'):
            source=path.read_text(encoding='utf-8')
            ast.parse(source)
            self.assertNotIn('.disk_gate.gaming()',source,path.name)
        for name in ('remote_computer_control.py','virtual_computer.py','vm_isolation_probe.py','gpu_text_inference.py','os_sandbox_probe.py'):
            source=(root/name).read_text(encoding='utf-8')
            ast.parse(source)
            self.assertNotIn('gaming.gaming()',source,name)

    def test_native_resource_rejection_retries_only_inference_packet(self):
        import io,json
        from urllib.error import HTTPError
        from deepthort_local.client import LocalModelClient
        from deepthort_local.triad_profiles import MODEL_ID
        from deepthort_local.triad_errors import WorkerFailure
        with tempfile.TemporaryDirectory() as folder:
            client=LocalModelClient(Path(folder)/'sessions.sqlite3')
            packets=[]
            def open_packet(request,timeout):
                packets.append(request.data)
                if len(packets)<3:
                    code='worker_busy' if len(packets)==1 else 'memory_pressure'
                    raise HTTPError(request.full_url,500,'Resource pressure',{},
                                    io.BytesIO(json.dumps({'code':code}).encode()))
                return io.BytesIO(json.dumps({'model':MODEL_ID,'triad_role':'implementation',
                    'choices':[{'message':{'content':'actual reply'},'finish_reason':'stop'}]}).encode())
            opener=Mock();opener.open.side_effect=open_packet
            with patch('urllib.request.build_opener',return_value=opener), \
                 patch('deepthort_local.client.time.sleep') as sleep:
                self.assertEqual(client.chat('resource','Exact user request',max_tokens=512),'actual reply')
                self.assertEqual(sleep.call_count,20)
            self.assertEqual(len(set(packets)),1)
            self.assertEqual([row['content'] for row in client.history('resource')],['Exact user request','actual reply'])
            opener.open.side_effect=lambda req,timeout: (_ for _ in ()).throw(
                HTTPError(req.full_url,500,'Invalid',{},io.BytesIO(b'{"code":"context_limit"}')))
            opener.open.reset_mock()
            with patch('urllib.request.build_opener',return_value=opener), \
                 patch('deepthort_local.client.time.sleep') as sleep:
                with self.assertRaises(HTTPError) as failure:client.chat('invalid','Keep exact prompt')
                self.assertEqual(json.loads(failure.exception.read())['code'],'context_limit')
                opener.open.assert_called_once();sleep.assert_not_called()
            self.assertEqual(client.history('invalid'),[])
            opener.open.side_effect=lambda req,timeout: (_ for _ in ()).throw(
                HTTPError(req.full_url,500,'Busy',{},io.BytesIO(b'{"code":"worker_busy"}')))
            opener.open.reset_mock()
            stopped=threading.Event()
            with patch('urllib.request.build_opener',return_value=opener), \
                 patch('deepthort_local.client.time.sleep',side_effect=lambda _:stopped.set()):
                with self.assertRaises(WorkerFailure):client.chat('cancel','Keep exact prompt',cancelled=stopped.is_set)
            opener.open.assert_called_once()
            self.assertEqual(client.history('cancel'),[])

    def test_actual_critical_memory_still_protected(self):
        guard=QuietPressureGuard()
        for gaming in (True,False):
            self.assertEqual(guard.should_preempt(game_active=gaming,cpu_busy_percent=99,ram_available_percent=20),'')
            self.assertIn('RAM',guard.should_preempt(game_active=gaming,cpu_busy_percent=50,ram_available_percent=5))

if __name__=='__main__':unittest.main()
