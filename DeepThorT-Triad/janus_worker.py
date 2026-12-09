"""JANUS's local execution worker, launched as a capped child of DeepThorT.exe.

No model/cloud calls; no shell execution. It observes persistent work and can run
only commands explicitly authorized in the GUI and saved in JanusStore.
"""
from __future__ import annotations
import argparse
import json
import shutil
import os
import signal
import sqlite3
import subprocess
import sys
import time
import hashlib
import threading
from pathlib import Path

from deepthort_local.runtime_recovery import db_busy
from deepthort_local.disk_gate import DiskGate,require_storage
from deepthort_local.janus_engine import JanusStore
from deepthort_local.action_guards import verify_guards
from deepthort_local.state_health import MIN_FREE_BYTES
from deepthort_local.janus_counsel import LocalCounsel
from deepthort_local.job_queue import JobStore
from deepthort_local.flight_recorder import record,install_crash_hooks

# Approved tools have no total elapsed-time expiry. A quiet parent can be
# waiting for productive descendants; elapsed time alone is not a stall.
# Cancellation and measured disk reserve remain authoritative. Process output
# is streamed directly to its durable file, not accumulated in host memory.


def stop_tree(proc: subprocess.Popen) -> None:
    if proc.poll() is not None:return
    if os.name=='nt':
        try:subprocess.run(['taskkill.exe','/T','/F','/PID',str(proc.pid)],timeout=8,
                           stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,check=False,
                           creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0) if os.name=='nt' else 0)
        except (OSError,subprocess.TimeoutExpired):proc.terminate()
    else:
        try:os.killpg(proc.pid,signal.SIGTERM)
        except (ProcessLookupError, PermissionError):proc.terminate()
    try:proc.wait(timeout=6)
    except subprocess.TimeoutExpired:
        proc.kill();proc.wait(timeout=4)


class JanusWorker:
    def __init__(self, state_db: str | Path, jobs_db: str | Path, games_file: str | Path,
                 *, game_probe=None):
        install_crash_hooks(Path(state_db).parent,'janus_worker')
        record(Path(state_db).parent,'janus_worker','worker_initialized',pid=os.getpid())
        self.store=JanusStore(state_db)
        self.jobs_db=Path(jobs_db)
        self.game_gate=DiskGate(game_names_path=games_file,
                                game_flag=Path(state_db).parent/'game-active.flag',
                                game_probe=game_probe)
        self.logs=Path(state_db).parent/'janus-process-logs'
        self.logs.mkdir(parents=True,exist_ok=True)
        self._stopping=False
        self._counsel=LocalCounsel(Path(state_db).parent/'janus-counsel.sqlite3')
        self._counsel_thread=None
        self._last_counsel_attempt=time.monotonic()-300.0
        self._last_self_evaluation=time.monotonic()-60.0

    def observe_once(self) -> dict:
        # Full deterministic 11x7 society cycles continue while the ONNX
        # model is offline. Optional advice never gains execution authority.
        gaming=self.game_gate.gaming()
        state=self.store.tick(self.jobs_db,gaming=gaming)
        if not self._stopping and not state.get('paused'):
            if time.monotonic()-self._last_self_evaluation>=60:
                self._last_self_evaluation=time.monotonic()
                from deepthort_local.self_evaluation import recommend_once
                try:
                    recommend_once(self.store.path.parent,self.store)
                    from deepthort_local.procedure_improvement import stage_once
                    stage_once(Path(__file__).resolve().parent,self.store.path.parent,self.store)
                except (OSError,ValueError,TypeError,KeyError) as exc:
                    record(self.store.path.parent,'janus_worker','self_evaluation_deferred',error_type=type(exc).__name__)
            if not self._consider_worker_reports():
                if not self._consider_live_work():self._consider_local_alternatives(state)
        return state

    def _consider_worker_reports(self):
        from deepthort_local.worker_reports import observe_worker_reports,still_current,counsel_fields
        from deepthort_local.corrective_coordination import (
            proposal_retry_available,propose,note_proposal_rejection,MAX_PROPOSAL_REJECTIONS)
        observed=observe_worker_reports(self.jobs_db)
        reports=observed['reports']+observed['notices']
        if not reports:return False
        seen={r['evidence_key'] for r in self.store.recommendations(40)}
        # Old installs could record the recommendation even on a failed save.
        # Only the corrective store is authoritative for successful dedup.
        structured_report=next((r for r in reports if proposal_retry_available(self.jobs_db,r)),None)
        pending=structured_report or next((r for r in reports if 'worker-'+r['receipt_sha'] not in seen),None)
        if not pending:return False
        if self._counsel_thread is not None and self._counsel_thread.is_alive():return True
        if time.monotonic()-self._last_counsel_attempt<60:return True
        self._last_counsel_attempt=time.monotonic()
        ident=pending['receipt_sha'];key='worker-'+ident
        def coordinate():
            if not still_current(self.jobs_db,ident):return
            try:problem,evidence=counsel_fields(pending,self.jobs_db)
            except (ValueError,OSError):return
            structured=structured_report is not None and proposal_retry_available(self.jobs_db,pending)
            answer=self._counsel.request(society='janus',goal=pending['focus'],problem=problem,
                                         evidence=evidence,worker_report=True,coordination='propose' if structured else '')
            if answer and not self._stopping and not self.store.status()['paused'] and still_current(self.jobs_db,ident):
                if structured:
                    try:
                        try:saved=propose(self.jobs_db,pending,answer)
                        except ValueError:saved=False
                        if saved:
                            self.store.recommend(evidence_key='coordination-propose-'+ident,job_id=pending.get('job_id'),
                                problem=problem,proposal=answer,origin='local_model')
                        elif proposal_retry_available(self.jobs_db,pending):
                            attempts=note_proposal_rejection(self.jobs_db,pending)
                            record(self.store.path.parent,'janus_worker','corrective_proposal_rejected',
                                   job_id=pending.get('job_id'),report_id=ident,attempts=attempts)
                            if attempts==MAX_PROPOSAL_REJECTIONS:
                                self.store.recommend(evidence_key='coordination-exhausted-'+ident,job_id=pending.get('job_id'),
                                    problem=problem,proposal='Correction stopped after five invalid proposals. '
                                    'The job remains blocked; no retry was authorized.',origin='janus')
                    except (OSError,sqlite3.Error) as exc:
                        record(self.store.path.parent,'janus_worker','corrective_proposal_deferred',error_type=type(exc).__name__)
                self.store.recommend(evidence_key=key,job_id=pending.get('job_id'),
                     problem=problem,proposal=answer,origin='local_model')
        self._counsel_thread=threading.Thread(target=coordinate,name='JANUS-worker-coordination',daemon=True)
        self._counsel_thread.start()
        return True

    def _consider_live_work(self):
        """Independent executive reasoning while production is active."""
        if self._counsel_thread is not None and self._counsel_thread.is_alive():return True
        if time.monotonic()-self._last_counsel_attempt<60:return False
        from deepthort_local.workflow_attention import choose,run_once
        from deepthort_local.core_deliberation import choose as choose_core,step as core_step,select_lane
        ordinary=choose(self.jobs_db,'janus')
        core_packet=choose_core(self.jobs_db,'janus')
        lane=select_lane(ordinary,core_packet,getattr(self,'_last_attention_lane',''))
        if not lane:return False
        self._last_attention_lane=lane
        if lane!='core':core_packet=None
        self._last_counsel_attempt=time.monotonic()
        def work():
            stopped=lambda:self._stopping or self.store.status()['paused']
            if core_packet:
                item=core_step(self.jobs_db,'janus',self._counsel,stopped,core_packet)
                if item and not stopped():
                    self.store.recommend(evidence_key='core-'+item['round_sha'],job_id=item['job_id'],
                        problem=item['result']['finding'],proposal=item['result']['guidance'],origin='local_model')
            else:
                item=run_once(self.jobs_db,'janus',self._counsel,stopped)
                if item and item['result']['kind']=='advice' and not stopped():
                    self.store.recommend(evidence_key='attention-'+item['key'],job_id=item['identity']['scope']['job_id'],
                        problem=item['result']['finding'],proposal=item['result']['guidance'],origin='local_model')
        self._counsel_thread=threading.Thread(target=work,name='JANUS-independent-attention',daemon=True)
        self._counsel_thread.start()
        return True

    def _consider_local_alternatives(self, state: dict) -> None:
        if state.get('decision') not in (
              'inspect_failure_and_propose_repair','diagnose_failure_and_propose_alternatives',
              'request_approval_or_guidance'):
            return
        if self._counsel_thread is not None and self._counsel_thread.is_alive():return
        if time.monotonic()-self._last_counsel_attempt<300:return
        # The resident broker, not the presence of another worker's job,
        # determines whether executive neural reasoning can proceed.
        candidates=self.store.recommendations(10)
        current=candidates[0] if candidates else None
        if not current:return
        key='model-'+current['evidence_key']
        if any(a['evidence_key']==key for a in candidates):return
        self._last_counsel_attempt=time.monotonic()
        def work():
            text=self._counsel.request(society='janus',goal=state.get('goal',''),
                 problem=current['problem'],evidence=current['proposal'])
            if text:
                self.store.recommend(evidence_key=key,job_id=current['job_id'],
                     problem=current['problem'],proposal=text,origin='local_model')
        self._counsel_thread=threading.Thread(target=work,name='JANUS-local-reasoning',daemon=True)
        self._counsel_thread.start()

    def _observe_active_process(self):
        # Continue scoped live cognition during a long approved subprocess.
        # Do not run the old generic failure fallback or recursively dispatch.
        try:
            gaming=self.game_gate.gaming()
            state=self.store.tick(self.jobs_db,gaming=gaming)
            if not self._stopping and not state.get('paused'):
                if not self._consider_worker_reports():self._consider_live_work()
        except Exception as exc:
            record(self.jobs_db.parent,'janus_worker','active_process_observation_failed',
                   level='WARNING',error_type=type(exc).__name__)

    def execute_next_approved(self) -> int | None:
        # Before any external action starts, a rolled-back SQLite claim can
        # safely wait for the next tick. Never replay code after launch here.
        try:
            if self.store.status()['paused']:return None
            try:require_storage(self.logs)
            except (OSError,ValueError):return None
            action=self.store.claim_next_action()
        except sqlite3.OperationalError as error:
            if not db_busy(error):raise
            record(self.jobs_db.parent,'janus_worker','action_admission_waiting_for_database',level='WARNING')
            return None
        if action is None:return None
        ident=action['id']
        record(self.jobs_db.parent,'janus_worker','approved_action_claimed',action_id=ident,kind=action['kind'])
        cmd=json.loads(action['argv_json'])
        log_path=self.logs/f'action-{ident}.log'
        try:
            # Recheck approved executable/script/input/output snapshots at the
            # last responsible moment, not only when the user clicked Approve.
            # Old actions contain the default [] and retain historic behavior.
            verify_guards(json.loads(action.get('input_guards_json') or '[]'))
            require_storage(self.logs,action['cwd'])
        except (ValueError, OSError, TypeError, json.JSONDecodeError) as exc:
            reason=f'Approved input changed; process NOT started: {exc}'
            self.store.update_action(ident,'needs_attention',detail=reason)
            self._update_parent_job(action,'needs_input',reason)
            record(self.jobs_db.parent,'janus_worker','approved_preflight_blocked',
                   level='WARNING',action_id=ident,reason=str(exc)[:250])
            return ident
        try:
            with open(log_path,'xb',buffering=0) as logfile:
                flags=getattr(subprocess,'CREATE_NO_WINDOW',0) if os.name=='nt' else 0
                started=time.monotonic()
                proc=subprocess.Popen(cmd,cwd=action['cwd'],stdin=subprocess.DEVNULL,
                    stdout=logfile,stderr=subprocess.STDOUT,shell=False,
                    creationflags=flags,start_new_session=(os.name!='nt'))
                self.store.update_action(ident,'running',detail='Approved process running',
                                         pid=proc.pid,output_file=str(log_path))
                next_observation=started+10.0
                next_disk_check=started+5.0
                while proc.poll() is None:
                    fresh=self.store.action(ident)
                    if fresh is None or fresh['cancel_requested'] or self._stopping:
                        stop_tree(proc)
                        self.store.update_action(ident,'cancelled',detail='User cancellation or engine shutdown',returncode=proc.returncode)
                        return ident
                    if time.monotonic()>=next_disk_check:
                        try:require_storage(self.logs,action['cwd'])
                        except (OSError,ValueError) as exc:
                            stop_tree(proc)
                            reason='Approved process interrupted: '+str(exc)+' Inspect partial effects before retry.'
                            self.store.update_action(ident,'needs_attention',detail=reason,returncode=proc.returncode)
                            self._update_parent_job(action,'needs_input',reason)
                            return ident
                        next_disk_check=time.monotonic()+5.0
                    if time.monotonic()>=next_observation:
                        self._observe_active_process()
                        next_observation=time.monotonic()+10.0
                    time.sleep(.25)
                code=proc.returncode
            status='succeeded' if code==0 else 'failed'
            record(self.jobs_db.parent,'janus_worker','approved_action_finished',action_id=ident,exit_code=code,status=status)
            self.store.update_action(ident,status,detail=f'Approved process exited {code}; read log for evidence',returncode=code)
            if action['kind']=='verification':
                if code==0:
                    self._update_parent_job(action,'complete','Verified: JANUS approved process exited 0; see process log')
                else:
                    self._update_parent_job(action,'needs_input',f'Build verification exited {code}; inspect JANUS process log')
        except Exception as exc:
            record(self.jobs_db.parent,'janus_worker','approved_action_failed',level='ERROR',action_id=ident,
                   error_type=type(exc).__name__,error=str(exc))
            self.store.update_action(ident,'failed',detail=f'Failed to start/run process: {type(exc).__name__}: {exc}')
            self._update_parent_job(action,'needs_input',f'JANUS engine failed: {type(exc).__name__}: {exc}')
        return ident

    def _update_parent_job(self, action: dict, state: str, detail: str) -> None:
        if action['job_id'] is not None:
            JobStore(self.jobs_db).change(int(action['job_id']),state,detail,allowed=('running',))

    def run(self, interval: float = 10.0, *, once: bool = False):
        if not 1 <= interval <= 60:raise ValueError('Interval must be between 1 and 60 seconds')
        self.store.recover_interrupted_actions()
        self.store.append_event('JANUS engine started; local-only cognition and approved process runner')
        def shutdown(*_):self._stopping=True
        signal.signal(signal.SIGTERM,shutdown)
        if hasattr(signal,'SIGINT'):signal.signal(signal.SIGINT,shutdown)
        while not self._stopping:
            try:self.observe_once()
            except sqlite3.OperationalError as error:
                if not db_busy(error):raise
                record(self.jobs_db.parent,'janus_worker','observation_waiting_for_database',level='WARNING')
            else:self.execute_next_approved()
            if once:break
            # The shared resource policy controls admission and CPU capacity.
            # Gaming must not suspend or slow the coordinator heartbeat itself.
            end=time.monotonic()+interval
            while not self._stopping:
                # Read the deadline clock once: it can cross the deadline between
                # two reads, otherwise time.sleep() receives a negative value.
                remaining=end-time.monotonic()
                if remaining<=0:break
                time.sleep(min(.25,remaining))
        self.store.append_event('JANUS engine stopped; durable state preserved')


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--state',required=True)
    p.add_argument('--jobs',required=True)
    p.add_argument('--games',required=True)
    p.add_argument('--interval',type=float,default=10.0)
    p.add_argument('--once',action='store_true')
    a=p.parse_args()
    JanusWorker(a.state,a.jobs,a.games).run(a.interval,once=a.once)

if __name__=='__main__':main()
