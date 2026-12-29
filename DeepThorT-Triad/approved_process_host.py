"""Run only original Cobble's already authorized actions, with no model cycle."""
from pathlib import Path
import argparse
import json
import os
import signal
import sqlite3
import time

from janus_worker import JanusWorker
from deepthort_local.janus_engine import JanusStore
from deepthort_local.flight_recorder import install_crash_hooks, record
from deepthort_local.runtime_recovery import db_busy


class ApprovedProcessHost:
    # Preserve the exact original guarded execution, receipt and parent-job
    # logic. Do not instantiate or inherit its cognitive worker or its coach.
    execute_next_approved=JanusWorker.execute_next_approved
    _update_parent_job=JanusWorker._update_parent_job

    def __init__(self,state,jobs):
        self.store=JanusStore(state)
        self.jobs_db=Path(jobs)
        self.logs=Path(state).parent/'janus-process-logs'
        self.logs.mkdir(parents=True,exist_ok=True)
        self._stopping=False

    def _heartbeat(self):
        folder=self.store.path.parent
        target=folder/'approved-process-heartbeat.json'
        temp=folder/f'.approved-process-heartbeat-{os.getpid()}.tmp'
        try:
            temp.write_text(json.dumps({'pid':os.getpid(),'epoch':time.time(),
                                       'mode':'approved-process-only'}),encoding='ascii')
            os.replace(temp,target)
        except OSError:
            try:temp.unlink()
            except OSError:pass

    def _observe_active_process(self):
        # Cancellation, disk reserve and exit evidence are still checked by
        # the original execution method. Renew process-only health evidence.
        self._heartbeat()

    def run(self,interval=2.0,*,once=False):
        if not 0<interval<=60:raise ValueError('Invalid approved-process poll interval')
        self.store.recover_interrupted_actions()
        self.store.append_event('Approved process host started with no model or society')
        def stop(*_):self._stopping=True
        signal.signal(signal.SIGTERM,stop)
        signal.signal(signal.SIGINT,stop)
        while not self._stopping:
            self._heartbeat()
            try:self.execute_next_approved()
            except sqlite3.OperationalError as error:
                if not db_busy(error):raise
                record(self.jobs_db.parent,'approved_process','admission_waiting_for_database',level='WARNING')
            if once:break
            end=time.monotonic()+interval
            while not self._stopping:
                left=end-time.monotonic()
                if left<=0:break
                time.sleep(min(.25,left))
        self.store.append_event('Approved process host stopped')


def observed_health(state,proc,store,*,clock=time.time):
    if proc is None or proc.poll() is not None:
        return {'status':'blocked','detail':'The approved process host is not running.'}
    try:
        source=Path(state)/'approved-process-heartbeat.json'
        if source.stat().st_size>4096:raise ValueError('Unrecognized heartbeat')
        note=json.loads(source.read_text(encoding='ascii'))
        if note.get('pid')!=proc.pid or note.get('mode')!='approved-process-only':
            raise ValueError('Unrecognized process identity')
        age=clock()-note['epoch']
        if not -2<=age<=30:raise ValueError('Heartbeat is stale')
        stopped=store.status().get('paused')
    except (AttributeError,KeyError,TypeError,ValueError,OSError,sqlite3.Error):
        return {'status':'blocked','detail':'Current heartbeat for this approved process host is unavailable.'}
    evidence={'approved_process_pid':proc.pid,'age_seconds':round(age,2),'mode':note['mode'],'queue_paused':bool(stopped)}
    if stopped:return {'status':'blocked','detail':'Approved process queue is paused.','evidence':evidence}
    return {'status':'passed','detail':'Approved process host is live. This is not proof a tool or build ran.',
            'evidence':evidence}

def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--state',required=True,type=Path)
    parser.add_argument('--jobs',required=True,type=Path)
    args=parser.parse_args()
    if os.name!='nt':raise SystemExit('Run the production process host under the Cobble launcher on Windows')
    from deepthort_local.triad_job import verify_root_cap
    verify_root_cap(include_cpu=True)
    install_crash_hooks(args.state.parent,'approved_process')
    ApprovedProcessHost(args.state,args.jobs).run()

if __name__=='__main__':main()
