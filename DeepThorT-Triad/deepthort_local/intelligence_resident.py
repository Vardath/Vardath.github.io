"""Optional shared, capped native intelligence process for desktop work.

Existing workflows select operations and validate their results. There is no
model-to-shell interface, network listener, new tool authority or package install.
"""
from pathlib import Path
from queue import Queue, Empty
import json
import subprocess
from threading import Event, Lock, Thread

MAX_FRAME = 2 * 1024 * 1024
MAX_RESIDENT_COMMIT = 1024**3
# Proven live tools. Evaluate/tune, media models and browser/account work are
# intentionally not speculative startup imports.
WARM_MODES = ('--rank-recall', '--memory-contract-feedback',
              '--mathematical', '--action-plan')
LIVE_MODES = frozenset(WARM_MODES + (
    '--relationships', '--symbolic', '--rules', '--fuzzy-vocabulary',
    '--rule-text', '--ontology', '--unification', '--default-logic',
    '--boolean-constraints', '--relational-query', '--datalog-query',
    '--resource-simulation', '--parse-schedule-time', '--calendar-recurrence',
    '--cron-recurrence', '--predicate-counterexample', '--verify-refactoring',
    '--structural-source', '--graph-constraints', '--vector-search',
    '--unit-conversion', '--scientific-linear-check', '--change-points',
    '--resource-optimization', '--sequential-drift', '--symbolic-counterexample',
    '--capacity-study', '--bayesian-query', '--causal-discovery'))


def encode(row):
    result=json.dumps(row,allow_nan=False,ensure_ascii=True).encode('ascii')+b'\n'
    if len(result)>MAX_FRAME:raise ValueError('Native intelligence frame too large')
    return result


def decode(raw):
    from .structured_source import strict_json
    if not raw or len(raw)>MAX_FRAME or not raw.endswith(b'\n'):
        raise ValueError('Native intelligence frame missing or truncated')
    return strict_json(raw.decode('utf-8'))


def _spawn(root):
    from .triad_profiles import runtime_path
    from .triad_job import verify_root_cap
    from .win_cpu_cap import CREATE_NO_WINDOW
    verify_root_cap()
    return subprocess.Popen([str(runtime_path(root)), '-I', '-u',
                             str(root/'intelligence_resident_worker.py')],
                            cwd=root,stdin=subprocess.PIPE,stdout=subprocess.PIPE,
                            stderr=subprocess.DEVNULL,creationflags=CREATE_NO_WINDOW)


def _observe(pid):
    from .process_metrics import sample_process
    info=sample_process(pid) or {}
    return info.get('private_bytes',0)


def _headroom():
    # Reuse the conservative independent-native-worker admission. Root commit,
    # physical headroom and the existing CPU/RAM caps still govern the process.
    from .triad_job import memory_specialist_admission
    memory_specialist_admission()


class Resident:
    def __init__(self,root,*,launch=_spawn,headroom=_headroom,observe=_observe,report=lambda **facts:None):
        self.root=Path(root).resolve()
        self.launch=launch
        self.headroom=headroom
        self.observe=observe
        self.report=report
        self.lock=Lock()
        self.closed=Event()
        self.process=None

    def _close(self):
        p,self.process=self.process,None
        if p is None:return
        try:
            if p.poll() is None:p.kill()
            p.wait(timeout=1)
        except (OSError,subprocess.TimeoutExpired):pass
        for stream in (p.stdin,p.stdout):
            try:
                if stream:stream.close()
            except OSError:pass

    def close(self):
        self.closed.set()
        # Don't delay the GUI on admission or a long native call. The current
        # exchange also sees the event, kills its child and releases the pipe.
        if self.lock.acquire(blocking=False):
            try:self._close()
            finally:self.lock.release()

    def exchange(self,mode,data,*,timeout,warm=False):
        if self.closed.is_set() or mode not in LIVE_MODES or not self.lock.acquire(blocking=False):return None
        try:
            if self.closed.is_set():return None
            try:self.headroom()
            except (OSError,RuntimeError,ValueError):
                self._close()
                self.report(mode=mode,outcome='memory_headroom_deferred')
                return None
            try:
                frame=encode({'mode':mode,'kind':'warm' if warm else 'invoke','data':data})
                reused=self.process is not None and self.process.poll() is None
                if not reused:
                    self._close()
                    self.process=self.launch(self.root)
                p=self.process
                result=Queue(1)
                def io():
                    try:
                        p.stdin.write(frame);p.stdin.flush()
                        result.put(decode(p.stdout.readline(MAX_FRAME+1)))
                    except (OSError,ValueError,TypeError) as error:result.put(error)
                Thread(target=io,daemon=True,name='Cobble-intelligence-pipe').start()
                from time import monotonic
                until=monotonic()+float(timeout)
                while not self.closed.is_set():
                    wait=until-monotonic()
                    if wait<=0:raise TimeoutError('Native intelligence exchange timed out')
                    try:row=result.get(timeout=min(.05,wait));break
                    except Empty:continue
                else:raise OSError('Native intelligence stopped')
                if (not isinstance(row,dict) or set(row)!={'mode','ok','result'}
                    or row['mode']!=mode or row['ok'] is not True
                    or not isinstance(row['result'],dict)):
                    raise ValueError('Native intelligence worker did not verify the operation')
                committed=self.observe(p.pid)
                self.report(mode=mode,outcome='warmed' if warm else 'completed',
                            worker_pid=p.pid,reused=reused,private_commit_bytes=committed)
                if committed>MAX_RESIDENT_COMMIT:
                    self._close()
                    self.report(outcome='evicted_above_resident_budget',private_commit_bytes=committed)
                return row['result']
            except (OSError,RuntimeError,ValueError,TypeError):
                self._close()
                self.report(mode=mode,outcome='unavailable' if warm else 'one_shot_fallback')
                return None
        finally:
            if self.closed.is_set():self._close()
            self.lock.release()

    def maintain(self):
        for mode in WARM_MODES:
            if self.closed.is_set():return
            self.exchange(mode,None,timeout=8,warm=True)
        while not self.closed.wait(20):
            if not self.lock.acquire(blocking=False):continue
            try:
                if self.process is not None:
                    try:self.headroom()
                    except (OSError,RuntimeError,ValueError):
                        self._close()
                        self.report(outcome='evicted_for_memory_headroom')
            finally:
                if self.closed.is_set():self._close()
                self.lock.release()


_active=None

def enable(root,state):
    global _active
    from .triad_profiles import runtime_path
    if not runtime_path(root).is_file():return
    if _active is not None and not _active.closed.is_set():return
    def report(**facts):
        from .private_trace import record
        record(state,'live_intelligence_library',**facts)
    resident=Resident(root,report=report)
    _active=resident
    Thread(target=resident.maintain,daemon=True,name='Cobble-intelligence-warmth').start()


def disable():
    global _active
    resident,_active=_active,None
    if resident is not None:resident.close()


def invoke(mode,data,root,timeout):
    resident=_active
    if resident is None or resident.root!=root:return None
    return resident.exchange(mode,data,timeout=timeout)
