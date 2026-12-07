import sqlite3
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch

from deepthort_local.runtime_recovery import GIB, PressureHold, db_busy

class RuntimeRecoveryTest(unittest.TestCase):
    def test_ram_protection_never_loops_on_reclaimed_memory(self):
        hold=PressureHold()
        hold.stop(7,40*GIB,12*GIB)
        self.assertIn('13.00 GiB',hold.message((40*GIB,12*GIB)))
        self.assertFalse(hold.automatic_allowed((40*GIB,12*GIB),100))
        self.assertFalse(hold.automatic_allowed((40*GIB,14*GIB),101))
        self.assertFalse(hold.automatic_allowed((40*GIB,12*GIB),122))
        self.assertFalse(hold.automatic_allowed((40*GIB,14*GIB),123))
        self.assertTrue(hold.automatic_allowed((40*GIB,14*GIB),143))
        hold.launched(automatic=True)
        hold.stop(8,40*GIB,14*GIB)
        self.assertFalse(hold.automatic_allowed((40*GIB,22*GIB),300))
        self.assertIn('press Start AI',hold.message((40*GIB,22*GIB)))

    def test_desktop_wont_spawn_a_broker_during_pressure_hold(self):
        from desktop_app import DeepThorTDesktop
        hold=PressureHold()
        hold.stop(7,40*GIB,12*GIB)
        hold.pid=None
        app=SimpleNamespace(_model_pressure=hold,_explicit_model_stop=False,_quitting=False,
            installing=False,node=None,model_status=Mock(),_set_connection_status=Mock())
        with patch('desktop_app.windows_memory',return_value=(40*GIB,12*GIB)),patch(
                'desktop_app.subprocess.Popen') as popen:
            DeepThorTDesktop._start_ai(app,automatic=True)
        popen.assert_not_called()
        app.model_status.set.assert_called_once_with('AI: waiting for memory')
        self.assertIn('Queued requests are preserved',app._set_connection_status.call_args.args[0])

    def test_admission_reports_exact_limiter_without_changing_threshold(self):
        from triad_server import admission
        with self.assertRaisesRegex(RuntimeError,'app memory cap: 7.00 GiB'):
            admission(7*GIB,25*GIB,40*GIB,int(5.5*GIB))
        with self.assertRaisesRegex(RuntimeError,'10.00 GiB free; 12.00 GiB needed including 4.00'):
            admission(36*GIB,10*GIB,40*GIB,int(5.5*GIB))
        admission(36*GIB,12*GIB,40*GIB,int(5.5*GIB))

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
