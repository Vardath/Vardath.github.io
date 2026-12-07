import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch

from deepthort_local.runtime_recovery import db_busy

GIB=1024**3

class RuntimeRecoveryTest(unittest.TestCase):
    def test_desktop_start_attempts_native_broker_without_free_ram_gate(self):
        from desktop_app import DeepThorTDesktop
        app=SimpleNamespace(_explicit_model_stop=False,_quitting=False,
            installing=False,node=None,model_status=Mock(),_set_connection_status=Mock(),
            project_queue=Mock(),_unexpected_model_exits=0,_log=Mock())
        with patch('deepthort_local.triad_job.verify_root_cap',return_value=(36*GIB,2*GIB,40*GIB)),patch(
                'desktop_app.socket.create_connection',side_effect=OSError),patch(
                'desktop_app.triad_ready',return_value=True),patch(
                'desktop_app.subprocess.Popen') as popen,patch('desktop_app.threading.Thread'):
            DeepThorTDesktop._start_ai(app,automatic=True)
        popen.assert_called_once()
        self.assertTrue(app.node_loading)

    def test_desktop_does_not_kill_broker_on_low_physical_ram(self):
        import inspect
        from desktop_app import DeepThorTDesktop
        source=inspect.getsource(DeepThorTDesktop._council_tick)
        self.assertNotIn('windows_memory()',source)
        self.assertNotIn('self.council_node.terminate()',source)

    def test_startup_cap_remains_authoritative_without_physical_reserve(self):
        from triad_server import admission
        with self.assertRaisesRegex(RuntimeError,'app memory cap: 7.00 GiB'):
            admission(7*GIB,25*GIB,40*GIB,int(5.5*GIB))
        admission(36*GIB,10*GIB,40*GIB,int(5.5*GIB))
        admission(36*GIB,2*GIB,40*GIB,int(5.5*GIB))

    def test_real_sqlite_lock_vs_unrelated_database_error(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'db'
            a=sqlite3.connect(path,timeout=0)
            b=sqlite3.connect(path,timeout=0)
            try:
                a.execute('create table t(i int)')
                a.execute('begin exclusive')
                with self.assertRaises(sqlite3.OperationalError) as failure:
                    b.execute('select * from t').fetchall()
                self.assertTrue(db_busy(failure.exception))
            finally:
                b.close();a.close()
        self.assertFalse(db_busy(sqlite3.OperationalError('disk I/O error')))

    def test_janus_skips_a_locked_observation_then_continues(self):
        from janus_worker import JanusWorker
        ui=SimpleNamespace(store=Mock(),jobs_db=Path('/unused'),_stopping=False,
            observe_once=Mock(side_effect=[sqlite3.OperationalError('database is locked'),None]),
            execute_next_approved=Mock())
        ui.execute_next_approved.side_effect=lambda:setattr(ui,'_stopping',True)
        with patch('janus_worker.record'),patch('janus_worker.signal.signal'),patch(
                'janus_worker.time.monotonic',side_effect=[0,2,3]):
            JanusWorker.run(ui,interval=1)
        self.assertEqual(ui.observe_once.call_count,2)
        ui.execute_next_approved.assert_called_once()

    def test_sentinel_survives_one_locked_cycle(self):
        from deepthort_local.watchdog import JanusSentinel
        supervisor=SimpleNamespace(store=Mock(),step=Mock(),shutdown=Mock(),stopping=False,
                                    janus_db=Path('/unused'),loop_interval=1)
        def next_step():
            if supervisor.step.call_count==1:raise sqlite3.OperationalError('database is locked')
            supervisor.stopping=True
        supervisor.step.side_effect=next_step
        with patch('deepthort_local.flight_recorder.record'),patch('signal.signal'),patch(
                'deepthort_local.watchdog.time.monotonic',side_effect=[0,2,3,5]):
            JanusSentinel.run(supervisor)
        self.assertEqual(supervisor.step.call_count,2)
        supervisor.shutdown.assert_called_once()
