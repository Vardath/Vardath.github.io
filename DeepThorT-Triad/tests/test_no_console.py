"""Regression coverage for focus-stealing watchdog/game polling."""
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from deepthort_local import disk_gate, win_cpu_cap


class NoConsolePollingTests(unittest.TestCase):
    def test_native_process_match_casefold_without_spawning_tasklist(self):
        with patch.object(disk_gate.os, 'name', 'nt'):
            with patch.object(disk_gate, '_windows_process_names',
                              return_value=frozenset({'explorer.exe', 'rimworldwin64.exe'})) as scan:
                self.assertTrue(disk_gate.games_running(frozenset({'rimworldwin64.exe'})))
                self.assertFalse(disk_gate.games_running(frozenset({'x4.exe'})))
                self.assertEqual(scan.call_count, 2)

    def test_process_inspection_error_selects_conservative_resource_profile(self):
        with patch.object(disk_gate.os, 'name', 'nt'):
            with patch.object(disk_gate, '_windows_process_names', side_effect=OSError('blocked')):
                self.assertTrue(disk_gate.games_running(frozenset({'x4.exe'})))

    def test_empty_game_configuration_still_detects_known_game_library(self):
        with patch.object(disk_gate.os,'name','nt'):
            with patch.object(disk_gate,'_windows_process_names',return_value=frozenset({'explorer.exe',':known-game-library:'})):
                self.assertTrue(disk_gate.games_running(frozenset()))
            with patch.object(disk_gate,'_windows_process_names',return_value=frozenset({'explorer.exe'})):
                self.assertFalse(disk_gate.games_running(frozenset()))

    def test_gaming_detection_uses_short_cache_and_flag(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d)
            flag=base/'game-active.flag'
            checks=[]
            def probe():
                checks.append(1)
                return False
            gate=disk_gate.DiskGate(game_flag=flag, game_names_path=base/'games',game_probe=probe)
            self.assertFalse(gate.gaming())
            self.assertFalse(gate.gaming())
            self.assertEqual(len(checks),1)
            flag.touch()
            self.assertTrue(gate.gaming())

    def test_supervised_console_program_receives_no_window_flag(self):
        # CreateProcessW flags in the actual resource-capped launcher.
        from inspect import getsource
        self.assertEqual(win_cpu_cap.CREATE_NO_WINDOW,0x08000000)
        self.assertIn('CREATE_SUSPENDED | IDLE_PRIORITY_CLASS | CREATE_NO_WINDOW,',
                      getsource(win_cpu_cap.run_capped))

    @unittest.skipUnless(os.name=='nt','Native Windows byte-range lock')
    def test_launcher_owner_excludes_peer_and_releases_after_crash(self):
        import subprocess
        import sys
        from desktop_launcher import installation_owner
        from inspect import getsource
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            source=Path(__file__).resolve().parents[1]
            command=[sys.executable,'-c',
                'from desktop_launcher import installation_owner; import sys; from pathlib import Path; '
                'owner=installation_owner(Path(sys.argv[1])); print(owner.__enter__(),flush=True); '
                'sys.stdin.read(); owner.__exit__(None,None,None)',str(root)]
            with installation_owner(root) as owned:
                self.assertTrue(owned)
                peer=subprocess.run(command,cwd=source,input='',capture_output=True,text=True,timeout=15)
                self.assertEqual(peer.returncode,0,peer.stderr)
                self.assertEqual(peer.stdout.strip(),'False')
            child=subprocess.Popen(command,cwd=source,stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
            try:
                self.assertEqual(child.stdout.readline().strip(),'True')
                with installation_owner(root) as owned:self.assertFalse(owned)
                child.kill();child.wait(timeout=15)
                with installation_owner(root) as owned:self.assertTrue(owned)
                self.assertTrue((root/'state'/'desktop-owner.lock').exists())
            finally:
                if child.poll() is None:child.kill();child.wait(timeout=15)
                for pipe in (child.stdin,child.stdout,child.stderr):pipe.close()

    def test_no_command_shell_dependency_in_background_game_detection(self):
        from inspect import getsource
        source=getsource(disk_gate.games_running)+getsource(disk_gate._windows_process_names)
        self.assertNotIn('subprocess.',source)
        self.assertNotIn('tasklist.exe',source.replace('tasklist.exe, PowerShell, cmd.exe',''))

if __name__=='__main__':unittest.main()
