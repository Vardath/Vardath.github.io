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
        self.assertLess(medium[0],high[0])
        self.assertLess(medium[1],high[1])
        self.assertEqual(managed_slots((32*GIB,16*GIB,40*GIB,MEDIUM_CPU*100)),1)
        self.assertEqual(managed_slots((32*GIB,1*GIB,40*GIB,MEDIUM_CPU*100)),1)
        self.assertEqual(managed_slots((32*GIB,0,40*GIB,MEDIUM_CPU*100)),0)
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

    def test_actual_critical_memory_still_protected(self):
        guard=QuietPressureGuard()
        for gaming in (True,False):
            self.assertEqual(guard.should_preempt(game_active=gaming,cpu_busy_percent=99,ram_available_percent=20),'')
            self.assertIn('RAM',guard.should_preempt(game_active=gaming,cpu_busy_percent=50,ram_available_percent=5))

if __name__=='__main__':unittest.main()
