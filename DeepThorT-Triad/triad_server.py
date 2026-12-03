"""Protected native OpenVINO CPU workers, independent recovery, no swapping."""
import json
import os
import secrets
import socket
import threading
import time
from contextlib import ExitStack
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.request import Request,build_opener,ProxyHandler
from urllib.error import HTTPError
from deepthort_local.triad_errors import WorkerFailure,http_failure,synthetic
from deepthort_local.role_inbox import RoleInbox,serial_rank
from deepthort_local.adaptive_admission import capacity,admission_ready
from deepthort_local.agent_doctrine import VERSION as DOCTRINE_VERSION
from deepthort_local.inference_metrics import measured
from deepthort_local.triad_profiles import ROOT,PROFILES,ALL_PROFILES,MEMORY_PROFILE,memory_installed,MODEL_ID,model_path,runtime_path,ready,total_weights,installed_files
from deepthort_local.triad_job import verify_root_cap,child_server,model_group,worker_budget,CONTROL_RESERVE_BYTES

def validate(body,default):
    if not isinstance(body,dict) or body.get('model',MODEL_ID)!=MODEL_ID or body.get('stream',False):
        raise ValueError('Invalid model request')
    role=body.get('triad_role',default)
    if role not in ALL_PROFILES:raise ValueError('Unknown role')
    messages=body.get('messages')
    from deepthort_local.context_compaction import MAX_TRANSPORT_CHARS
    if not isinstance(messages,list) or not messages:raise ValueError('Invalid messages')
    if any(not isinstance(m,dict) or m.get('role') not in ('system','user','assistant') or
           not isinstance(m.get('content'),str) for m in messages):
        raise ValueError('Invalid message')
    if sum(len(m['content']) for m in messages)>MAX_TRANSPORT_CHARS or messages[-1]['role']!='user':
        raise ValueError('Context exceeds bounded profile')
    tokens=body.get('max_tokens',96)
    from deepthort_local.context_compaction import MAX_REQUEST_OUTPUT_TOKENS
    if type(tokens) is not int or not 1<=tokens<=MAX_REQUEST_OUTPUT_TOKENS:raise ValueError('Invalid token limit')
    return role,[{'role':m['role'],'content':m['content']} for m in messages],tokens

def command(role,port,key,context=None):
    if role not in ALL_PROFILES:raise ValueError('Unknown role')
    argv=[str(runtime_path()),'-I',str(ROOT/'triad_openvino_worker.py'),role,str(port),key]
    if context is not None:
        from deepthort_local.kv_cache_policy import valid_context
        if not valid_context(role,context):raise ValueError('Invalid worker context')
        argv.append(str(context))
    return argv

def admission(cap,available,total,weights):
    # Minimum allowance for all weights plus modest runtime overhead.
    # OS cap remains authoritative; runtime/KV allocation may still fail.
    need=weights+1536*1024**2+CONTROL_RESERVE_BYTES
    if cap<need or available<need+total//10:
        raise RuntimeError(f'Three resident models need at least {need/2**30:.2f} GiB headroom; job cap {cap/2**30:.2f} GiB. No model swapping or fallback.')
def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0));return s.getsockname()[1]
def request(port,path,key,body=None,timeout=2):
    req=Request(f'http://127.0.0.1:{port}'+path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
    try:
        with build_opener(ProxyHandler({})).open(req,timeout=timeout) as r:
            return json.loads(r.read(2_000_000))
    except HTTPError as error:
        raise http_failure(error,include_detail=bool(body and synthetic(body.get('model'),body.get('messages')))) from None

class GenerationText(str):
    """String-compatible result carrying observed native completion evidence."""
    def __new__(cls,text,generation):
        result=super().__new__(cls,text)
        result.generation=dict(generation) if isinstance(generation,dict) else {}
        return result

MEMORY_INSTANCES=4

class Pool:
    def __init__(self,*,resource_sample=None,resource_capacity=capacity):
        self.resource_sample=resource_sample
        self.resource_capacity=resource_capacity
        self.resource_slots=0 if resource_sample is not None else 4
        self.resource_sample_at=-float('inf')
        self.children={};self.memory_child=None;self.memory_children={};self.memory_stage='not installed';self.locks={r:RoleInbox(r) for r in ALL_PROFILES}
        self.memory_cursor=0;self.memory_busy=set();self.memory_completed={}
        self.memory_attempted={};self.memory_failed={};self.memory_last_error={}
        self.memory_stacks={};self.memory_restart_count={};self.memory_retry_at={}
        self.memory_restart_state={};self.memory_restart_enabled=False
        self.creative_lease=None;self.creative_lease_until=0
        self.role_stacks={};self.role_restart_count={};self.role_retry_at={}
        self.role_restart_state={};self.role_restart_enabled=False
        self.admission_lock=threading.Condition()
        self.generating=set()
        self.serial_waiters=[]
        self.serial_sequence=0
        # Start protected. Enable parallel requests only after the compact
        # workers are all resident in the verified shared memory group.
        # A classified allocation failure restores serial mode for this session.
        self.serial_memory_mode=True
        self.worker_commit_limit=0
        self.memory_retries=0
        self.cache_profiles={}
        self.stage='Checking combined memory';self.started=time.monotonic();self.ready_at=None;self.ready=False
    def set_stage(self,message):
        self.stage=message;print(message,flush=True)
    def start(self,stack):
        cap,available,total=verify_root_cap()
        weights=total_weights()
        self.set_stage(f'Triad memory: job cap {cap/2**30:.2f} GiB; free RAM {available/2**30:.2f} GiB; weights {weights/2**30:.2f} GiB')
        admission(cap,available,total,weights)
        group,self.worker_commit_limit=stack.enter_context(model_group())
        logs=ROOT/'state'/'logs'
        self.set_stage('Checking installed native OpenVINO CPU runtime')
        with child_server([str(runtime_path()),'-I',str(ROOT/'triad_openvino_worker.py'),'--probe'],ROOT,logs/'triad-runtime-version.log',group=group) as (_,alive):
            deadline=time.monotonic()+120
            while alive() and time.monotonic()<deadline:time.sleep(.25)
            if alive():raise RuntimeError('OpenVINO CPU probe timed out')
            if alive.code()!=0:raise RuntimeError('OpenVINO probe failed: '+alive.failure())
        from deepthort_local.kv_cache_policy import installed_profiles
        try:self.cache_profiles=installed_profiles(verify_root_cap(include_cpu=True))
        except (OSError,ValueError,RuntimeError):self.cache_profiles={}
        # Sequential initialization, simultaneous resident model processes.
        self.role_group=group;self.role_logs=logs
        self.role_restart_enabled=True
        stack.callback(self.close_role_workers)
        for role,p in PROFILES.items():
            self.set_stage('Loading '+role+': '+p[0])
            self.launch_role(role,group,logs)
        # The fifth intelligent model is independent of the three required
        # baseline workers. Never discard working language models if it fails.
        if memory_installed():
            self.memory_stage='checking resource admission'
            try:
                self.start_memory(stack,group,logs)
            except (OSError,RuntimeError,ValueError,KeyError,TypeError) as exc:
                self.memory_stage='blocked: '+type(exc).__name__
                print('Memory specialist deferred: '+str(exc)[:500],flush=True)
        self.activate_resident_pool()

    def launch_role(self,role,group,logs):
        with ExitStack() as trial:
            child=self.start_cached_worker(trial,group,logs,role)
            with self.admission_lock:
                self.role_stacks[role]=trial.pop_all()
                self.children[role]=child
                self.role_restart_state[role]='resident'
                self.admission_lock.notify_all()

    def close_role_workers(self):
        with self.admission_lock:
            self.role_restart_enabled=False
            stacks=list(self.role_stacks.values())
            self.role_stacks.clear()
            self.children.clear()
        with ExitStack() as cleanup:
            for child_stack in stacks:cleanup.callback(child_stack.close)

    def supervise_roles(self,now=None):
        """Owner-only recovery; retain live peers, original group and cache policy."""
        from deepthort_local.triad_job import memory_specialist_admission
        if not self.ready or not self.role_restart_enabled:return
        now=time.monotonic() if now is None else now
        for role in PROFILES:
            with self.admission_lock:
                child=self.children.get(role)
                if (role in self.generating or (child is not None and child[3]())
                        or self.role_restart_state.get(role)=='cleanup_unconfirmed'
                        or now<self.role_retry_at.get(role,0)):
                    continue
                self.children.pop(role,None)
                old=self.role_stacks.pop(role,None)
                self.role_restart_state[role]='restarting'
                self.admission_lock.notify_all()
            if old is not None:
                try:old.close()
                except (OSError,RuntimeError):
                    with self.admission_lock:self.role_restart_state[role]='cleanup_unconfirmed'
                    print(role,'cleanup not confirmed; replacement withheld',flush=True)
                    continue
            attempt=self.role_restart_count.get(role,0)+1
            self.role_restart_count[role]=attempt
            try:
                # Conservative measured 3 GiB + reserve floor, retaining the
                # original aggregate Windows job cap and checkpoint.
                memory_specialist_admission()
                self.launch_role(role,self.role_group,self.role_logs)
                print(role,'restored (restart attempt',attempt,')',flush=True)
            except (OSError,RuntimeError,ValueError,KeyError,TypeError) as exc:
                with self.admission_lock:self.role_restart_state[role]='restart_blocked'
                print(role,'restart deferred:',type(exc).__name__,flush=True)
            finally:
                self.role_retry_at[role]=time.monotonic()+min(120,5*2**min(attempt,5))
            break

    def start_memory(self,stack,group,logs):
        # Keep the same inherited hard cap and original worker group. A
        # separate child cleanup/commit cap prevents a runaway memory worker.
        from deepthort_local.triad_job import memory_specialist_admission
        self.memory_restart_enabled=True
        self.memory_group=group;self.memory_logs=logs
        if stack is not None:stack.callback(self.close_memory_workers)
        failures=[]
        for index in range(MEMORY_INSTANCES):
            try:
                memory_specialist_admission()
                self.memory_stage=f'loading memory instance {index+1}/{MEMORY_INSTANCES}'
                self.launch_memory_instance(index,group,logs)
            except (OSError,RuntimeError,ValueError,KeyError,TypeError) as exc:
                self.memory_restart_state[index]='startup_blocked'
                self.memory_retry_at[index]=time.monotonic()+15
                failures.append(f'{index+1}: {type(exc).__name__}')
                print(f'Memory instance {index+1} blocked: {str(exc)[:400]}',flush=True)
        count=len(self.memory_children)
        self.memory_stage=f'{count}/{MEMORY_INSTANCES} resident'+('; blocked '+', '.join(failures) if failures else '')

    def launch_memory_instance(self,index,group,logs):
        # Each slot owns its child cleanup stack, not the baseline worker stack.
        with ExitStack() as trial:
            child=self.start_cached_worker(trial,group,logs,'memory',instance=index)
            with self.admission_lock:
                self.memory_stacks[index]=trial.pop_all()
                self.memory_children[index]=child
                if index==0:self.memory_child=child
                self.memory_restart_state[index]='resident'
                self.admission_lock.notify_all()

    def close_memory_workers(self):
        with self.admission_lock:
            self.memory_restart_enabled=False
            stacks=list(self.memory_stacks.values())
            self.memory_stacks.clear()
        with ExitStack() as cleanup:
            for child_stack in stacks:cleanup.callback(child_stack.close)

    def creative_reservation(self,action,lease,now=None):
        # Only the authenticated local broker can change residency. The owner
        # loop performs cleanup; inference threads never close worker handles.
        import re
        if action not in ('acquire','release') or not isinstance(lease,str) or not re.fullmatch(r'[0-9a-f]{32}',lease):
            raise ValueError('Invalid creative reservation')
        now=time.monotonic() if now is None else now
        with self.admission_lock:
            if self.creative_lease and now>=self.creative_lease_until:
                self.creative_lease=None
            if action=='acquire':
                if self.creative_lease not in (None,lease):return False
                if not self.ready or not self.memory_restart_enabled:return False
                self.creative_lease=lease
                self.creative_lease_until=now+1500
            elif self.creative_lease==lease:
                self.creative_lease=None
                self.creative_lease_until=0
            self.admission_lock.notify_all()
            return True

    def creative_reservation_active(self,now=None):
        now=time.monotonic() if now is None else now
        with self.admission_lock:
            if self.creative_lease and now>=self.creative_lease_until:
                self.creative_lease=None
                self.creative_lease_until=0
            return self.creative_lease is not None

    def yield_extra_memory(self,now=None):
        # Called only in the owner loop. Preserve the two primary recall
        # instances; wait for any claimed extra instance to finish naturally.
        with self.admission_lock:
            if not self.creative_reservation_active(now):return
            if not all(i in self.memory_children and self.memory_children[i][3]() for i in (0,1)):return
            pending=[]
            for index in (3,2):
                child=self.memory_children.get(index)
                if (index in self.memory_busy or f'memory:{index}' in self.generating
                        or child is None or index not in self.memory_stacks):continue
                old=self.memory_stacks.pop(index)
                self.memory_children.pop(index,None)
                self.memory_restart_state[index]='yielding_to_gemma'
                pending.append((index,old))
            self.admission_lock.notify_all()
        for index,old in pending:
            try:old.close()
            except (OSError,RuntimeError):
                with self.admission_lock:self.memory_restart_state[index]='cleanup_unconfirmed'
                print(f'Memory instance {index+1} creative yield cleanup unconfirmed',flush=True)
            else:
                with self.admission_lock:
                    self.memory_restart_state[index]='yielded_to_gemma'
                    self.memory_retry_at.pop(index,None)
                print(f'Memory instance {index+1} temporarily released for Gemma',flush=True)

    def supervise_memory(self,now=None):
        """Restore missing slots independently, with measured admission and backoff.

        Called only by the broker owner loop. Never close a child handle while
        a request owns that slot, or replace a live process. No duplicate
        worker on unconfirmed cleanup. A failed restart preserves other roles.
        """
        from deepthort_local.triad_job import memory_specialist_admission
        if not self.memory_restart_enabled or not self.ready:return
        now=time.monotonic() if now is None else now
        self.yield_extra_memory(now)
        for index in range(MEMORY_INSTANCES):
            with self.admission_lock:
                if index>=2 and self.creative_reservation_active(now):continue
                child=self.memory_children.get(index)
                if (index in self.memory_busy or (child is not None and child[3]())
                        or self.memory_restart_state.get(index)=='cleanup_unconfirmed'
                        or now<self.memory_retry_at.get(index,0)):
                    continue
                # Detach under the same lock used by admission and health.
                self.memory_children.pop(index,None)
                if index==0:self.memory_child=None
                old=self.memory_stacks.pop(index,None)
                self.memory_restart_state[index]='restarting'
                if child is not None:self.memory_last_error[index]='worker_exit'
            if old is not None:
                try:old.close()
                except (OSError,RuntimeError):
                    with self.admission_lock:self.memory_restart_state[index]='cleanup_unconfirmed'
                    print(f'Memory instance {index+1} cleanup not confirmed; replacement withheld',flush=True)
                    continue
            attempt=self.memory_restart_count.get(index,0)+1
            self.memory_restart_count[index]=attempt
            try:
                memory_specialist_admission()
                self.launch_memory_instance(index,self.memory_group,self.memory_logs)
                print(f'Memory instance {index+1} restored (restart attempt {attempt})',flush=True)
            except (OSError,RuntimeError,ValueError,KeyError,TypeError) as exc:
                with self.admission_lock:self.memory_restart_state[index]='restart_blocked'
                detail=str(exc) if isinstance(exc,RuntimeError) and str(exc).startswith('Insufficient measured headroom for independent memory model:') else type(exc).__name__
                print(f'Memory instance {index+1} restart deferred: {detail}',flush=True)
            finally:
                self.memory_retry_at[index]=time.monotonic()+min(120,5*2**min(attempt,5))
            # One admission at a time; do not monopolize the owner loop.
            break

    def start_cached_worker(self,stack,group,logs,role,instance=None):
        from deepthort_local.kv_cache_policy import profile,BASE_CONTEXT,fallback_profiles
        selected=profile(role) if instance is not None else self.cache_profiles.get(role,profile(role))
        options=fallback_profiles(role,selected)
        for candidate in options:
            if not self.ready:self.set_stage(f'Loading {role} with independent {candidate.context}-token cache')
            try:
                with ExitStack() as trial:
                    port=free_port();key=secrets.token_hex(32)
                    _,alive=trial.enter_context(child_server(command(role,port,key,candidate.context),
                        ROOT,logs/(f'triad-memory-{instance+1}-native.log' if instance is not None else f'triad-{role}-native.log'),group=group,memory_specialist=role=='memory'))
                    deadline=time.monotonic()+900
                    while time.monotonic()<deadline:
                        if not self.ready and not all(c[3]() for c in self.children.values()):
                            raise RuntimeError('Existing resident worker stopped during cache admission')
                        if not alive():raise RuntimeError('Worker exited: '+alive.failure())
                        try:
                            value=request(port,'/health',key)
                            actual_pid=value.get('pid')
                            if (value.get('status')=='ok' and value.get('role')==role
                                    and value.get('backend')=='native-openvino-ir-cpu' and alive.member(actual_pid)
                                    and value.get('context_tokens')==candidate.context
                                    and value.get('kv_blocks')==candidate.blocks):
                                with self.admission_lock:self.cache_profiles[role]=candidate
                                stack.enter_context(trial.pop_all())
                                return port,key,actual_pid,alive
                        except (OSError,ValueError):pass
                        time.sleep(1)
                    raise RuntimeError('Worker startup timed out: '+role)
            except (OSError,RuntimeError,ValueError) as error:
                if candidate.context==BASE_CONTEXT or (not self.ready and not all(c[3]() for c in self.children.values())):
                    raise
                print('Expanded cache startup failed:',role,type(error).__name__,
                      '; trying next smaller admitted profile',flush=True)
        raise RuntimeError('No protected cache profile started')

    def memory_workers(self):
        # Legacy single-child callers keep the same logical Memory role.
        return self.memory_children or ({0:self.memory_child} if self.memory_child is not None else {})

    def memory_ready(self):
        with self.admission_lock:return any(c[3]() for c in self.memory_workers().values())

    def claim_memory(self):
        with self.admission_lock:
            workers=self.memory_workers()
            for offset in range(MEMORY_INSTANCES):
                index=(self.memory_cursor+offset)%MEMORY_INSTANCES
                child=workers.get(index)
                if index>=2 and self.creative_reservation_active():continue
                if child is not None and child[3]() and index not in self.memory_busy:
                    self.memory_busy.add(index)
                    self.memory_attempted[index]=self.memory_attempted.get(index,0)+1
                    self.memory_cursor=(index+1)%MEMORY_INSTANCES
                    return index,child
            if not self.memory_ready():raise WorkerFailure('worker_exit')
            raise WorkerFailure('worker_busy','All resident Memory instances are occupied')

    def activate_resident_pool(self):
        if (self.worker_commit_limit<=0 or set(self.children)!=set(PROFILES)
                or not all(c[3]() for c in self.children.values())):
            raise RuntimeError('Parallel admission requires three live protected workers')
        with self.admission_lock:
            self.serial_memory_mode=False
            self.ready_at=time.monotonic()
            self.ready=True
            self.set_stage('All three compact models resident; parallel generation enabled, not yet validated')
    def healthy(self):
        with self.admission_lock:
            return self.ready and set(self.children)==set(PROFILES) and all(c[3]() for c in self.children.values())

    def serving(self):
        # Degraded operation is permitted only after protected startup has
        # installed the independent recovery supervisor. Otherwise preserve
        # the original all-three-worker requirement.
        with self.admission_lock:
            return self.healthy() or (self.ready and self.role_restart_enabled)

    def role_ready(self,role):
        with self.admission_lock:
            if not self.serving():return False
            if role=='memory':return self.memory_ready()
            child=self.children.get(role)
            return bool(child and child[3]())
    def _slots_locked(self):
        # All accesses to admission state occur under the same condition.
        now=time.monotonic()
        if self.resource_sample is not None and now-self.resource_sample_at>=2:
            try:self.resource_slots=self.resource_capacity(self.resource_sample())
            except Exception:self.resource_slots=0
            self.resource_sample_at=now
        return min(1,self.resource_slots) if self.serial_memory_mode else self.resource_slots

    def _generate(self,role,messages,tokens,memory_index=None,memory_child=None):
        # All four text roles are required workers. Recall runs independently,
        # with a lower initial rank but the same bounded aging as other calls.
        # Admission waits occur in the caller's own thread, never the GUI.
        slot=role if memory_index is None else f'memory:{memory_index}'
        def rank(ticket,now):
            stamp,seq,key=ticket
            return serial_rank((stamp,seq,'memory' if key.startswith('memory:') else key),now)
        with measured(ROOT/'state',role,'admission',budget_tokens=tokens), self.admission_lock:
            if not self.role_ready(role):raise WorkerFailure('worker_exit')
            self.serial_sequence+=1
            ticket=(time.monotonic(),self.serial_sequence,slot)
            self.serial_waiters.append(ticket)
            deadline=ticket[0]+600
            try:
                while not admission_ready(self.generating,self.serial_waiters,ticket,self._slots_locked(),rank,time.monotonic()):
                    if not self.role_ready(role):raise WorkerFailure('worker_exit')
                    if time.monotonic()>=deadline:raise WorkerFailure('worker_busy','Measured resource admission wait expired; reschedule')
                    self.admission_lock.wait(.5)
                if not self.role_ready(role):raise WorkerFailure('worker_exit')
                self.generating.add(slot)
            finally:
                self.serial_waiters.remove(ticket)
                self.admission_lock.notify_all()
        try:
            child=memory_child if role=='memory' else self.children[role]
            if child is None or not child[3]():raise WorkerFailure('worker_exit')
            port,key,pid,alive=child
            result=request(port,'/v1/chat/completions',key,
                {'model':role,'messages':messages,'max_tokens':tokens,'temperature':0,'stream':False},timeout=3600)
            if result.get('model')!=role:raise ValueError('Worker role mismatch')
            answer=result['choices'][0]['message']['content']
            if not isinstance(answer,str) or not answer.strip():raise ValueError('Model returned no final text')
            if not child[3]():raise WorkerFailure('worker_exit')
            generation=result.get('generation',{})
            if memory_index is not None:
                with self.admission_lock:self.memory_completed[memory_index]=self.memory_completed.get(memory_index,0)+1
            return GenerationText(answer,generation)
        except WorkerFailure as error:
            if error.code=='memory_pressure':
                with self.admission_lock:
                    if not self.serial_memory_mode:
                        self.serial_memory_mode=True
                        self.set_stage('Native memory pressure; protected serial generation for this session')
            raise
        finally:
            with self.admission_lock:
                self.generating.discard(slot)
                self.admission_lock.notify_all()
    def infer(self,role,messages,tokens):
        with measured(ROOT/'state',role,'broker',budget_tokens=tokens):
            return self._infer(role,messages,tokens)
    def _infer(self,role,messages,tokens):
        if not self.role_ready(role):raise WorkerFailure('worker_exit')
        if role=='memory':
            # Pure inference has no external side effect. Retry once on a distinct
            # surviving worker only when the first process is confirmed exited.
            # Preserve the failed instance's counter; never replay a live request.
            for attempt in range(2):
                index,child=self.claim_memory()
                try:
                    result=self._generate(role,messages,tokens,index,child)
                    with self.admission_lock:self.memory_last_error.pop(index,None)
                    return result
                except Exception as error:
                    from deepthort_local.triad_errors import error_record
                    exited=not child[3]()
                    code='worker_exit' if exited else error_record(error)['code']
                    with self.admission_lock:
                        self.memory_failed[index]=self.memory_failed.get(index,0)+1
                        self.memory_last_error[index]=code
                    if attempt or not exited or not self.role_ready('memory'):
                        raise
                    print(f'Memory instance {index+1} exited during inference; retrying once on a surviving instance',flush=True)
                finally:
                    with self.admission_lock:
                        self.memory_busy.discard(index)
                        self.admission_lock.notify_all()
        with self.locks[role]:
            try:return self._generate(role,messages,tokens)
            except WorkerFailure as error:
                if role=='memory' or error.code!='memory_pressure' or not self.role_ready(role):raise
                with self.admission_lock:
                    self.memory_retries+=1
                print('Native memory pressure:',role,'; retrying once with exclusive generation, all weights resident',flush=True)
                return self._generate(role,messages,tokens)
    def status(self,council):
        with self.admission_lock:
            active=set(self.generating);serial=self.serial_memory_mode;retries=self.memory_retries
            slots=self._slots_locked();waiting=len(self.serial_waiters)
            workers=self.memory_workers()
            memory_rows=[{'instance':i+1,'pid':c[2] if c and c[3]() else None,'resident':bool(c and c[3]()),
                          'busy':i in self.memory_busy,'generating':f'memory:{i}' in active,
                          'attempted':self.memory_attempted.get(i,0),
                          'completed':self.memory_completed.get(i,0),
                          'failed':self.memory_failed.get(i,0),
                          'last_error':self.memory_last_error.get(i),
                          'restart_attempts':self.memory_restart_count.get(i,0),
                          'restart_state':self.memory_restart_state.get(i)}
                         for i,c in ([(i,workers.get(i)) for i in range(MEMORY_INSTANCES)]
                                     if self.memory_restart_enabled else sorted(workers.items()))]
            resident=[r for r in memory_rows if r['resident']]
            memory_count=len(resident)
            full_ready=self.healthy()
            roles=PROFILES if self.ready else self.children
            models={}
            for r in roles:
                c=self.children.get(r)
                live=bool(c and c[3]())
                models[r]={'name':PROFILES[r][0],'pid':c[2] if live else None,
                           'resident':live,'busy':self.locks[r].locked(),'generating':r in active,
                           'restart_attempts':self.role_restart_count.get(r,0),
                           'restart_state':self.role_restart_state.get(r)}
            cache={r:p.receipt() for r,p in self.cache_profiles.items()
                   if r in self.children or (r=='memory' and self.memory_ready())}
        from deepthort_local.triad_profiles import smoke_generation_status
        return {'model':MODEL_ID,'backend':'native-openvino-ir-cpu','offline':True,'ready':full_ready,
            'model_smoke_generation':{r:smoke_generation_status(r,ROOT) for r in ALL_PROFILES},
            'role':'council' if council else 'implementation','pid':os.getpid(),
            'phase':'ready' if full_ready else 'loading','stage':self.stage if full_ready or not self.ready else 'Independent role recovery; full team not ready',
            'inference_busy':any(self.locks[r].locked() for r in (('janus','sentinel') if council else ('implementation',))),
            'loading_seconds':int((self.ready_at if self.ready_at is not None else time.monotonic())-self.started),'stalled':False,'error':None,
            'serial_memory_mode':serial,'memory_retries':retries,
            'admission_slots':slots,'admission_waiting':waiting,
            'creative_reservation_active':self.creative_reservation_active(),
            'doctrine_version':DOCTRINE_VERSION,'role_queue_depths':{r:box.waiting() for r,box in self.locks.items()},
            'worker_commit_limit_bytes':self.worker_commit_limit,'control_reserve_bytes':CONTROL_RESERVE_BYTES,
            'cache_profiles':cache,
            'memory_model':{'name':MEMORY_PROFILE[0],'revision':MEMORY_PROFILE[2],
                'resident':bool(resident),'pid':resident[0]['pid'] if resident else None,
                'busy':bool(resident) and all(r['busy'] for r in resident),
                'generating':any(r['generating'] for r in resident),'stage':(f'{memory_count}/{MEMORY_INSTANCES} resident' if self.ready else self.memory_stage),
                'configured_instances':MEMORY_INSTANCES,'resident_instances':memory_count,'instances':memory_rows},
            'models':models}

def handler(pool,token,council):
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def setup(self):
            self.request.settimeout(30)
            super().setup()
        def reply(self,status,value):
            b=json.dumps(value).encode()
            try:
                self.send_response(status);self.send_header('Content-Type','application/json')
                self.send_header('Content-Length',str(len(b)));self.end_headers();self.wfile.write(b)
            except (ConnectionError,TimeoutError):
                # Client abandoned this loopback connection. A failed response
                # write is not an inference failure; never send a second reply.
                self.close_connection=True
        def authorized(self):
            return secrets.compare_digest(self.headers.get('Authorization',''),'Bearer '+token)
        def do_GET(self):
            if not self.authorized():return self.reply(403,{'error':'Unauthorized'})
            if self.path!='/health':return self.reply(404,{'error':'Not found'})
            self.reply(200,pool.status(council))
        def do_POST(self):
            if not self.authorized():return self.reply(403,{'error':'Unauthorized'})
            if self.path=='/creative-reservation':
                try:
                    size=int(self.headers.get('Content-Length','0'))
                    if not 1<=size<=256:raise ValueError('Invalid reservation size')
                    value=json.loads(self.rfile.read(size))
                    if not isinstance(value,dict) or set(value)!={'action','lease'}:raise ValueError('Invalid reservation')
                    accepted=pool.creative_reservation(value['action'],value['lease'])
                    return self.reply(200 if accepted else 409,{'accepted':accepted})
                except (ValueError,TypeError,KeyError):
                    return self.reply(400,{'error':'Invalid creative reservation'})
            if self.path!='/v1/chat/completions':return self.reply(404,{'error':'Not found'})
            if not pool.serving():return self.reply(503,{'error':'All three models not ready'})
            try:
                size=int(self.headers.get('Content-Length','0'))
                from deepthort_local.context_compaction import MAX_TRANSPORT_BYTES
                if not 1<=size<=MAX_TRANSPORT_BYTES:raise ValueError('Invalid request length')
                role,messages,tokens=validate(json.loads(self.rfile.read(size)),'janus' if council else 'implementation')
                answer=pool.infer(role,messages,tokens)
                generation=getattr(answer,'generation',{})
                reason='length' if generation.get('budget_observed') is True and generation.get('finish_reason')=='length' else 'stop'
                self.reply(200,{'model':MODEL_ID,'triad_role':role,'choices':[{'message':{'role':'assistant','content':str(answer)},'finish_reason':reason}],'generation':generation})
            except WorkerFailure as e:
                self.reply(500,{'error':e.code,'code':e.code,'detail':e.detail})
            except Exception as e:
                self.reply(500,{'error':'native_error','code':'native_error','detail':type(e).__name__})
    return Handler

def main():
    verify_root_cap()
    from deepthort_local.intelligence_mode_readiness import runtime_read_guard
    # Hold the private-runtime lease before checking readiness or launching
    # workers and release only after the resident child stack has unwound.
    # Concurrent intelligence readers remain eligible; mutation must wait.
    with runtime_read_guard(ROOT):
        if not ready():raise SystemExit('Triad weights or runtime missing; install first')
        token=os.environ.get('DEEPTHORT_TRIAD_TOKEN')
        if not token or len(token)<32:raise SystemExit('Use capped desktop launcher')
        from deepthort_local.resource_policy import managed_slots
        pool=Pool(resource_sample=lambda:verify_root_cap(include_cpu=True),resource_capacity=managed_slots)
        # Both compatibility ports must be ours before launching any model.
        with ExitStack() as stack:
            servers=[stack.enter_context(ThreadingHTTPServer(('127.0.0.1',p),handler(pool,token,p==8766))) for p in (8765,8766)]
            for server in servers:
                threading.Thread(target=server.serve_forever,daemon=True).start()
            try:
                pool.start(stack)
                while pool.ready:
                    pool.supervise_roles()
                    pool.supervise_memory()
                    time.sleep(1)
            finally:
                # Stop serving before closing Windows sockets, avoiding misleading
                # serve_forever exceptions during a failed startup.
                pool.ready=False
                for server in servers:server.shutdown()
if __name__=='__main__':main()
