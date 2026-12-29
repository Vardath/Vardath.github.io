"""Protected native OpenVINO CPU workers, independent recovery, no swapping."""
import json
import os
import secrets
import socket
import threading
import time
from contextlib import ExitStack,nullcontext
from http.server import BaseHTTPRequestHandler,ThreadingHTTPServer
from urllib.request import Request,build_opener,ProxyHandler
from urllib.error import HTTPError
from deepthort_local.triad_errors import WorkerFailure,http_failure,synthetic
from deepthort_local.role_inbox import RoleInbox,serial_rank
from deepthort_local.unattended_work import INFERENCE_SECONDS,STARTUP_SECONDS,local_opener,supervised_response
from deepthort_local.adaptive_admission import capacity,admission_ready,commit_capacity
from deepthort_local.agent_doctrine import VERSION as DOCTRINE_VERSION
from deepthort_local.inference_metrics import measured
from deepthort_local import private_trace
from deepthort_local.triad_profiles import ROOT,PROFILES,ALL_PROFILES,MEMORY_PROFILE,memory_installed,RECEPTIONIST_PROFILE,receptionist_installed,MODEL_ID,model_path,runtime_path,ready,total_weights,installed_files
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

def memory_final_recovery(body,role):
    enabled=body.get('memory_final_retry',False)
    if type(enabled) is not bool or (enabled and role!='memory'):
        raise ValueError('Invalid memory final recovery flag')
    return enabled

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
    gib=2**30
    if cap<need:
        raise RuntimeError(f'AI startup blocked by the app memory cap: {cap/gib:.2f} GiB cap; '
                           f'{need/gib:.2f} GiB needed for three models.')
    # Physical free RAM is not commit. The inherited job enforces allocation limits.
def free_port():
    with socket.socket() as s:
        s.bind(('127.0.0.1',0));return s.getsockname()[1]
def request(port,path,key,body=None,timeout=2):
    req=Request(f'http://127.0.0.1:{port}'+path,
        data=json.dumps(body).encode() if body is not None else None,
        headers={'Authorization':'Bearer '+key,'Content-Type':'application/json'})
    try:
        opener=local_opener() if timeout is None else build_opener(ProxyHandler({}))
        with opener.open(req,timeout=timeout) as r:
            return json.loads(r.read(2_000_000))
    except HTTPError as error:
        raise http_failure(error,include_detail=bool(body and synthetic(body.get('model'),body.get('messages')))) from None

class GenerationText(str):
    """String-compatible result carrying observed native completion evidence."""
    def __new__(cls,text,generation):
        result=super().__new__(cls,text)
        result.generation=dict(generation) if isinstance(generation,dict) else {}
        return result

MEMORY_INSTANCES=1
MEMORY_DUTIES=('active','long_term')


def hosted_distinct_memory_mode(root=ROOT,*,env=None,platform=None):
    # Never activate an experimental second process on an owner's installation
    # merely because a local environment variable is present. The existing
    # pinned diagnostic verifier owns all disposable-host and path checks.
    env=os.environ if env is None else env
    flag=env.get('COBBLE_CI_DISTINCT_MEMORY_BROKER')
    if flag is None:return False
    if flag!='1':raise ValueError('Invalid distinct Memory broker test flag')
    from ci_native_distinct_memory import diagnostic_profile
    diagnostic_profile('memory',root,'long_term',env=env,platform=platform)
    return True


class Pool:
    def __init__(self,*,resource_sample=None,resource_capacity=capacity,commit_sample=None,distinct_memory=False):
        if type(distinct_memory) is not bool:raise ValueError('Invalid distinct Memory mode')
        self.distinct_memory=distinct_memory
        self.memory_instance_count=2 if distinct_memory else MEMORY_INSTANCES
        self.resource_sample=resource_sample
        self.resource_capacity=resource_capacity
        self.commit_sample=commit_sample
        self.commit_slots=None
        self.resource_slots=0 if resource_sample is not None else 4
        self.resource_sample_at=-float('inf')
        self.children={};self.memory_child=None;self.memory_children={};self.memory_stage='not installed';self.locks={r:RoleInbox(r,allow_memory_queue=r=='memory') for r in ALL_PROFILES}
        self.memory_inboxes={0:self.locks['memory']}
        if distinct_memory:self.memory_inboxes[1]=RoleInbox('memory',allow_memory_queue=True)
        self.memory_busy=set();self.memory_completed={}
        self.memory_attempted={};self.memory_failed={};self.memory_last_error={};self.memory_empty_answers={}
        self.memory_stacks={};self.memory_restart_count={};self.memory_retry_at={}
        self.memory_restart_state={};self.memory_restart_enabled=False
        self.role_stacks={};self.role_restart_count={};self.role_retry_at={}
        self.role_restart_state={};self.role_restart_enabled=False;self.receptionist_configured=False
        self.admission_lock=threading.Condition()
        self.generating=set()
        self.generation_receipts={}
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
        self.receptionist_configured=receptionist_installed()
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
        for role in tuple(PROFILES)+(('receptionist',) if self.receptionist_configured else ()):
            with self.admission_lock:
                child=self.children.get(role)
                if (role in self.generating or (child is not None and child[3]())
                        or self.role_restart_state.get(role)=='cleanup_unconfirmed'
                        or now<self.role_retry_at.get(role,0)):
                    continue
                # Loading a receptionist consumes model-group headroom even
                # before its first reply. Drain *all* admitted generations
                # before restoring it, not only the memory worker. Reserve the
                # drain under the same lock used by generation admission so
                # continuous team traffic cannot starve front-desk recovery.
                if role=='receptionist' and self.generating:
                    self.role_restart_state[role]='restart_draining'
                    self.admission_lock.notify_all()
                    continue
                self.children.pop(role,None)
                old=self.role_stacks.pop(role,None)
                self.role_restart_state[role]='restarting'
                self.admission_lock.notify_all()
            if old is not None:
                try:old.close()
                except (OSError,RuntimeError):
                    with self.admission_lock:
                        self.role_restart_state[role]='cleanup_unconfirmed'
                        self.admission_lock.notify_all()
                    print(role,'cleanup not confirmed; replacement withheld',flush=True)
                    continue
            attempt=self.role_restart_count.get(role,0)+1
            self.role_restart_count[role]=attempt
            try:
                # Current job commit, retaining the original aggregate cap and checkpoint.
                memory_specialist_admission()
                self.launch_role(role,self.role_group,self.role_logs)
                print(role,'restored (restart attempt',attempt,')',flush=True)
            except (OSError,RuntimeError,ValueError,KeyError,TypeError) as exc:
                with self.admission_lock:
                    self.role_restart_state[role]='restart_blocked'
                    self.admission_lock.notify_all()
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
        for index in range(self.memory_instance_count):
            try:
                memory_specialist_admission()
                self.memory_stage=f'loading memory instance {index+1}/{self.memory_instance_count}'
                self.launch_memory_instance(index,group,logs)
            except (OSError,RuntimeError,ValueError,KeyError,TypeError) as exc:
                self.memory_restart_state[index]='startup_blocked'
                self.memory_retry_at[index]=time.monotonic()+15
                failures.append(f'{index+1}: {type(exc).__name__}')
                print(f'Memory instance {index+1} blocked: {str(exc)[:400]}',flush=True)
        count=len(self.memory_children)
        self.memory_stage=f'{count}/{self.memory_instance_count} resident'+('; blocked '+', '.join(failures) if failures else '')

    def launch_memory_instance(self,index,group,logs):
        if type(index) is not int or not 0<=index<self.memory_instance_count:
            raise ValueError('Memory worker slot is not configured' if self.distinct_memory else 'Only one production Memory worker is configured')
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

    def supervise_memory(self,now=None):
        """Restore missing slots independently, with measured admission and backoff.

        Called only by the broker owner loop. Never close a child handle while
        a request owns that slot, or replace a live process. No duplicate
        worker on unconfirmed cleanup. A failed restart preserves other roles.
        """
        from deepthort_local.triad_job import memory_specialist_admission
        if not self.memory_restart_enabled or not self.ready:return
        now=time.monotonic() if now is None else now
        for index in range(self.memory_instance_count):
            with self.admission_lock:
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
                    expected_revision=None;launch_context=nullcontext()
                    if self.distinct_memory and role=='memory' and instance is not None:
                        from unittest.mock import patch
                        from ci_native_distinct_memory import diagnostic_profile
                        duty=MEMORY_DUTIES[instance]
                        _,expected_revision=diagnostic_profile(role,ROOT,duty)
                        launch_context=patch.dict(os.environ,{'COBBLE_CI_DISTINCT_MEMORY_INSTANCE':duty})
                    # Scope this hosted diagnostic environment to child launch,
                    # not inference, later requests or another model process.
                    with launch_context:
                        _,alive=trial.enter_context(child_server(command(role,port,key,candidate.context),
                            ROOT,logs/(f'triad-memory-{instance+1}-native.log' if instance is not None else f'triad-{role}-native.log'),group=group,memory_specialist=role in ('memory','receptionist')))
                    # Model loading may take hours under the shared cap.
                    # Use a renewable native activity window, not elapsed
                    # time since process creation. Health requests remain bounded.
                    from deepthort_local.unattended_work import ActivityWatch
                    watch=ActivityWatch(alive,idle=STARTUP_SECONDS)
                    while True:
                        if not self.ready and not all(c[3]() for c in self.children.values()):
                            raise RuntimeError('Existing resident worker stopped during cache admission')
                        if not alive():raise RuntimeError('Worker exited: '+alive.failure())
                        watch.check('Native '+role+' startup')
                        try:
                            value=request(port,'/health',key)
                            actual_pid=value.get('pid')
                            if (value.get('status')=='ok' and value.get('role')==role
                                    and value.get('backend')=='native-openvino-ir-cpu' and alive.member(actual_pid)
                                    and value.get('context_tokens')==candidate.context
                                    and value.get('kv_blocks')==candidate.blocks
                                    and (expected_revision is None or value.get('diagnostic_checkpoint_revision')==expected_revision)):
                                with self.admission_lock:self.cache_profiles[role]=candidate
                                stack.enter_context(trial.pop_all())
                                return port,key,actual_pid,alive
                        except (OSError,ValueError):pass
                        time.sleep(1)
            except (OSError,RuntimeError,ValueError) as error:
                if candidate.context==BASE_CONTEXT or (not self.ready and not all(c[3]() for c in self.children.values())):
                    raise
                print('Expanded cache startup failed:',role,type(error).__name__,
                      '; trying next smaller admitted profile',flush=True)
        raise RuntimeError('No protected cache profile started')

    def memory_workers(self):
        # Default remains one actual shared worker. Only a disposable hosted
        # flag enables the candidate second, separately pinned checkpoint.
        child=self.memory_children.get(0) or self.memory_child
        workers={0:child} if child is not None else {}
        if self.distinct_memory and self.memory_children.get(1) is not None:
            workers[1]=self.memory_children[1]
        return workers

    def memory_ready(self):
        with self.admission_lock:return any(c[3]() for c in self.memory_workers().values())

    def memory_slot(self,lane=None):
        if lane is not None and lane not in MEMORY_DUTIES:
            raise WorkerFailure('invalid_request','Unknown Memory duty')
        return 1 if self.distinct_memory and lane=='long_term' else 0

    def claim_memory(self,lane=None):
        index=self.memory_slot(lane)
        with self.admission_lock:
            child=self.memory_workers().get(index)
            if child is None or not child[3]():raise WorkerFailure('worker_exit')
            if index in self.memory_busy:raise WorkerFailure('worker_busy','Memory worker is occupied')
            self.memory_busy.add(index)
            self.memory_attempted[index]=self.memory_attempted.get(index,0)+1
            return index,child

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
            return self.ready and all(r in self.children and self.children[r][3]() for r in PROFILES)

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
            if self.commit_sample is not None:
                try:self.commit_slots=commit_capacity(self.commit_sample())
                except Exception:self.commit_slots=1
                self.resource_slots=min(self.resource_slots,self.commit_slots)
            self.resource_sample_at=now
        return min(1,self.resource_slots) if self.serial_memory_mode else self.resource_slots

    @staticmethod
    def _report_ci_memory_commit(child,stage,*,role='memory'):
        # Sandbox fixture only. A missed sample must never change inference.
        if (os.environ.get('GITHUB_ACTIONS')!='true'
                or os.environ.get('RUNNER_OS')!='Windows'
                or os.environ.get('COBBLE_CI_TRACE_MEMORY_JOBS')!='1'):
            return
        try:
            state=child[3].job_commit()
            if role not in ('memory','receptionist','implementation'):return
            label={'memory':'CI_MEMORY_JOB_COMMIT ','receptionist':'CI_RECEPTIONIST_JOB_COMMIT ',
                   'implementation':'CI_IMPLEMENTATION_JOB_COMMIT '}[role]
            print(label+json.dumps({'stage':stage,**state},sort_keys=True),flush=True)
        except (AttributeError,OSError,RuntimeError,TypeError,ValueError):
            return

    def _generate(self,role,messages,tokens,memory_index=None,memory_child=None,*,memory_final_retry=False):
        # All four text roles are required workers. Recall runs independently,
        # with a lower initial rank but the same bounded aging as other calls.
        # Admission waits occur in the caller's own thread, never the GUI.
        from deepthort_local.role_inbox import check_waiter
        slot=role if memory_index is None else f'memory:{memory_index}'
        def rank(ticket,now):
            stamp,seq,key=ticket
            return serial_rank((stamp,seq,'memory' if key.startswith('memory:') else key),now)
        with measured(ROOT/'state',role,'admission',budget_tokens=tokens), self.admission_lock:
            check_waiter()
            if not self.role_ready(role):raise WorkerFailure('worker_exit')
            self.serial_sequence+=1
            ticket=(time.monotonic(),self.serial_sequence,slot)
            self.serial_waiters.append(ticket)
            try:
                while True:
                    slots=self._slots_locked()
                    waiters=self.serial_waiters
                    # Leave one already-admitted slot open for the dedicated
                    # front desk. Never add a slot or bypass protected serial
                    # mode, measured headroom, or the shared Windows job cap.
                    if slots>=2 and self.role_ready('receptionist'):
                        team_active=len(self.generating-{'receptionist'})
                        if team_active>=slots-1:
                            waiters=[w for w in waiters if w[2]=='receptionist']
                    receptionist_loading=self.role_restart_state.get('receptionist') in ('restart_draining','restarting')
                    if not receptionist_loading and admission_ready(self.generating,waiters,ticket,slots,rank,time.monotonic()):
                        break
                    check_waiter()
                    if not self.role_ready(role):raise WorkerFailure('worker_exit')
                    self.admission_lock.wait(.5)
                check_waiter()
                if not self.role_ready(role):raise WorkerFailure('worker_exit')
                self.generating.add(slot)
                self.generation_receipts[slot]={'request_id':ticket[1],'role':role,
                    'started':time.monotonic(),'max_tokens':tokens}
            finally:
                self.serial_waiters.remove(ticket)
                self.admission_lock.notify_all()
        try:
            check_waiter()
            child=memory_child if role=='memory' else self.children[role]
            if child is None or not child[3]():raise WorkerFailure('worker_exit')
            port,key,pid,alive=child
            trace_id=private_trace.context.get()
            if trace_id:
                private_trace.record(ROOT/'state','broker_to_worker',trace_id=trace_id,sender='broker',
                    recipient=role,worker_pid=pid,memory_instance=None if memory_index is None else memory_index+1)
            packet={'model':role,'messages':messages,'max_tokens':tokens,'temperature':0,'stream':False}
            if memory_final_retry:packet['memory_final_retry']=True
            if memory_index is not None:self._report_ci_memory_commit(child,'before_worker')
            elif role in ('receptionist','implementation'):self._report_ci_memory_commit(child,'before_worker',role=role)
            result=supervised_response(lambda:request(port,'/v1/chat/completions',key,
                packet,timeout=INFERENCE_SECONDS),alive)
            if result.get('model')!=role:raise ValueError('Worker role mismatch')
            answer=result['choices'][0]['message']['content']
            if not isinstance(answer,str) or not answer.strip():raise ValueError('Model returned no final text')
            if not child[3]():raise WorkerFailure('worker_exit')
            generation=result.get('generation',{})
            if trace_id:
                private_trace.record(ROOT/'state','worker_to_broker',trace_id=trace_id,sender=role,recipient='broker',
                    worker_pid=pid,memory_instance=None if memory_index is None else memory_index+1,answer=answer)
            if memory_index is not None:
                with self.admission_lock:self.memory_completed[memory_index]=self.memory_completed.get(memory_index,0)+1
            if role in ('receptionist','implementation'):self._report_ci_memory_commit(child,'after_worker',role=role)
            return GenerationText(answer,generation)
        except WorkerFailure as error:
            if memory_index is not None:self._report_ci_memory_commit(child,'worker_error')
            elif role in ('receptionist','implementation') and 'child' in locals():self._report_ci_memory_commit(child,'worker_error',role=role)
            if error.code=='memory_pressure':
                with self.admission_lock:
                    if not self.serial_memory_mode:
                        self.serial_memory_mode=True
                        self.set_stage('Native memory pressure; protected serial generation for this session')
            raise
        finally:
            with self.admission_lock:
                self.generating.discard(slot)
                self.generation_receipts.pop(slot,None)
                self.admission_lock.notify_all()
    def infer(self,role,messages,tokens,*,memory_lane=None,memory_final_retry=False):
        with measured(ROOT/'state',role,'broker',budget_tokens=tokens):
            return self._infer(role,messages,tokens,memory_lane=memory_lane,memory_final_retry=memory_final_retry)
    def _infer(self,role,messages,tokens,*,memory_lane=None,memory_final_retry=False):
        from deepthort_local.role_inbox import check_waiter
        check_waiter()
        if not self.role_ready(role):raise WorkerFailure('worker_exit')
        if role=='memory':
            # Default shares one capped inbox. The hosted distinct candidate
            # has one bounded inbox per actual checkpoint; a failed lane never
            # silently dispatches to the other model.
            with self.memory_inboxes[self.memory_slot(memory_lane)]:
                check_waiter()
                index,child=self.claim_memory(memory_lane)
                try:
                    result=(self._generate(role,messages,tokens,index,child,memory_final_retry=True)
                            if memory_final_retry else self._generate(role,messages,tokens,index,child))
                    with self.admission_lock:self.memory_last_error.pop(index,None)
                    return result
                except Exception as error:
                    from deepthort_local.triad_errors import error_record
                    code=error_record(error)['code'] if child[3]() else 'worker_exit'
                    with self.admission_lock:
                        self.memory_failed[index]=self.memory_failed.get(index,0)+1
                        self.memory_last_error[index]=code
                        if code=='empty_answer':
                            self.memory_empty_answers[index]=self.memory_empty_answers.get(index,0)+1
                    raise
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
            now=time.monotonic()
            # Only actual admitted worker requests have start and budget facts.
            # A held role lock or waiting admission ticket is not generation.
            generations=[{'request_id':r['request_id'],'role':r['role'],'slot':slot,
                          'elapsed_seconds':max(0,int(now-r['started'])),
                          'max_tokens':r['max_tokens']}
                         for slot,r in self.generation_receipts.items() if slot in active]
            generations.sort(key=lambda r:r['request_id'])
            port_roles=('janus','sentinel') if council else ('implementation',)
            current=next((r for r in generations if r['role'] in port_roles),None)
            port_busy=any(self.locks[r].locked() for r in port_roles)
            slots=self._slots_locked();waiting=len(self.serial_waiters)
            workers=self.memory_workers()
            memory_rows=[{'instance':i+1,'duty':MEMORY_DUTIES[i] if self.distinct_memory else 'shared','pid':c[2] if c and c[3]() else None,'resident':bool(c and c[3]()),
                          'busy':i in self.memory_busy,'generating':f'memory:{i}' in active,
                          'attempted':self.memory_attempted.get(i,0),
                          'completed':self.memory_completed.get(i,0),
                          'failed':self.memory_failed.get(i,0),
                          'last_error':self.memory_last_error.get(i),
                          'empty_answers':self.memory_empty_answers.get(i,0),
                          'restart_attempts':self.memory_restart_count.get(i,0),
                          'restart_state':self.memory_restart_state.get(i)}
                         for i,c in ([(i,workers.get(i)) for i in range(self.memory_instance_count)]
                                     if self.memory_restart_enabled else sorted(workers.items()))]
            if self.distinct_memory:
                from ci_native_distinct_memory import CANDIDATE_REVISION
                for row in memory_rows:
                    row['revision']=MEMORY_PROFILE[2] if row['instance']==1 else CANDIDATE_REVISION
                    row['queue_waiting']=self.memory_inboxes[row['instance']-1].waiting()
            resident=[r for r in memory_rows if r['resident']]
            memory_count=len(resident)
            full_ready=self.healthy()
            roles=PROFILES if self.ready else (r for r in self.children if r in PROFILES)
            models={}
            for r in roles:
                c=self.children.get(r)
                live=bool(c and c[3]())
                models[r]={'name':PROFILES[r][0],'pid':c[2] if live else None,
                           'resident':live,'busy':self.locks[r].locked(),'generating':r in active,
                           'restart_attempts':self.role_restart_count.get(r,0),
                           'restart_state':self.role_restart_state.get(r)}
            front=self.children.get('receptionist')
            receptionist_live=bool(front and front[3]())
            receptionist={'name':RECEPTIONIST_PROFILE[0],'pid':front[2] if receptionist_live else None,
                'resident':receptionist_live,'busy':self.locks['receptionist'].locked(),
                'generating':'receptionist' in active,'installed':self.receptionist_configured,
                'stage':self.role_restart_state.get('receptionist','waiting to load' if self.receptionist_configured else 'Install AI required')}
            cache={r:p.receipt() for r,p in self.cache_profiles.items()
                   if r in self.children or (r=='memory' and self.memory_ready())}
        from deepthort_local.triad_profiles import smoke_generation_status
        return {'model':MODEL_ID,'backend':'native-openvino-ir-cpu','offline':True,'ready':full_ready,
            'model_smoke_generation':{r:smoke_generation_status(r,ROOT) for r in ALL_PROFILES},
            'role':'council' if council else 'implementation','pid':os.getpid(),
            'phase':'ready' if full_ready else 'loading','stage':self.stage if full_ready or not self.ready else 'Independent role recovery; full team not ready',
            'inference_busy':port_busy,'active_generations':generations,
            'inference_request_id':current['request_id'] if current else None,
            'inference_elapsed_seconds':current['elapsed_seconds'] if current else (None if port_busy else 0),
            'inference_max_tokens':current['max_tokens'] if current else None,
            'loading_seconds':int((self.ready_at if self.ready_at is not None else time.monotonic())-self.started),'stalled':False,'error':None,
            'serial_memory_mode':serial,'memory_retries':retries,
            'admission_slots':slots,'admission_waiting':waiting,'commit_admission_slots':self.commit_slots,
            'doctrine_version':DOCTRINE_VERSION,'role_queue_depths':{r:(sum(box.waiting() for box in self.memory_inboxes.values()) if r=='memory' else box.waiting()) for r,box in self.locks.items()},
            'worker_commit_limit_bytes':self.worker_commit_limit,'control_reserve_bytes':CONTROL_RESERVE_BYTES,
            'cache_profiles':cache,
            'memory_model':{'name':MEMORY_PROFILE[0],'revision':MEMORY_PROFILE[2],
                'resident':bool(resident),'pid':resident[0]['pid'] if resident else None,
                'busy':bool(resident) and all(r['busy'] for r in resident),
                'generating':any(r['generating'] for r in resident),'stage':(f'{memory_count}/{self.memory_instance_count} resident' if self.ready else self.memory_stage),
                'configured_instances':self.memory_instance_count,'resident_instances':memory_count,'instances':memory_rows,
                'recall_scopes':['active','long_term','useful']},
            'models':models,'receptionist_model':receptionist}

def completion_envelope(answer,role):
    """Serialize the same successful answer in HTTP and the isolated control."""
    generation=getattr(answer,'generation',{})
    reason='length' if generation.get('budget_observed') is True and generation.get('finish_reason')=='length' else 'stop'
    return {'model':MODEL_ID,'triad_role':role,
            'choices':[{'message':{'role':'assistant','content':str(answer)},'finish_reason':reason}],
            'generation':generation}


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
            if self.path!='/v1/chat/completions':return self.reply(404,{'error':'Not found'})
            if not pool.serving():return self.reply(503,{'error':'All three models not ready','code':'worker_busy','detail':'Broker not serving; request not dispatched'})
            trace_id=None
            try:
                size=int(self.headers.get('Content-Length','0'))
                from deepthort_local.context_compaction import MAX_TRANSPORT_BYTES
                if not 1<=size<=MAX_TRANSPORT_BYTES:raise ValueError('Invalid request length')
                body=json.loads(self.rfile.read(size))
                role,messages,tokens=validate(body,'janus' if council else 'implementation')
                lane=body.get('memory_lane')
                recover=memory_final_recovery(body,role)
                if lane is not None and (role!='memory' or lane not in MEMORY_DUTIES):raise ValueError('Invalid Memory duty')
                from deepthort_local.role_inbox import request_waiter,peer_disconnected
                trace_id=self.headers.get('X-Cobble-Trace-Id','')
                if not private_trace.ID.fullmatch(trace_id):trace_id=None
                if private_trace.active(ROOT/'state'):
                    if trace_id is None:
                        import uuid
                        trace_id=uuid.uuid4().hex
                        private_trace.record(ROOT/'state','direct_broker_request',trace_id=trace_id,recipient=role,messages=messages)
                    private_trace.record(ROOT/'state','broker_received',trace_id=trace_id,recipient=role,memory_lane=lane)
                else:trace_id=None
                with private_trace.linked_request(trace_id),request_waiter(lambda:peer_disconnected(self.connection)):
                    options={}
                    if lane is not None:options['memory_lane']=lane
                    if recover:options['memory_final_retry']=True
                    answer=pool.infer(role,messages,tokens,**options)
                self.reply(200,completion_envelope(answer,role))
            except WorkerFailure as e:
                if trace_id:private_trace.record(ROOT/'state','broker_refused',trace_id=trace_id,code=e.code)
                self.reply(500,{'error':e.code,'code':e.code,'detail':e.detail})
            except Exception as e:
                if trace_id:private_trace.record(ROOT/'state','broker_failure',trace_id=trace_id,error_type=type(e).__name__)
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
        from deepthort_local.triad_job import observe_root_commit
        pool=Pool(resource_sample=lambda:verify_root_cap(include_cpu=True),resource_capacity=managed_slots,commit_sample=observe_root_commit,
                  distinct_memory=hosted_distinct_memory_mode())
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
