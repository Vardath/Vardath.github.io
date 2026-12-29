import io
import json
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from unittest.mock import patch
from urllib.error import HTTPError
from triad_server import Pool
from deepthort_local.triad_job import worker_budget,CONTROL_RESERVE_BYTES
from deepthort_local.triad_profiles import PROFILES
from deepthort_local.triad_errors import WorkerFailure,http_failure,native_error,WORDS
from deepthort_local.triad_acceptance import smoke

def make_pool():
    p=Pool();p.ready=True
    p.children={r:(10,'secret',i+10,lambda:True) for i,r in enumerate(PROFILES)}
    return p

class TriadInferenceRecovery(unittest.TestCase):
    def test_native_classification(self):
        self.assertEqual(native_error(RuntimeError('std::bad_alloc')),'memory_pressure')
        self.assertEqual(native_error(RuntimeError('wrong shape')),'native_error')
    def test_receptionist_generation_error_classification_is_scoped(self):
        from deepthort_local.triad_errors import worker_error_code
        error=RuntimeError('native runtime assertion')
        self.assertEqual(worker_error_code(error,'receptionist','native_generation'),'native_generation_error')
        self.assertEqual(worker_error_code(error,'memory','native_generation'),'native_error')
        self.assertEqual(worker_error_code(error,'receptionist','tokenization'),'native_error')
        self.assertEqual(worker_error_code(RuntimeError('out of memory'),'receptionist','native_generation'),'memory_pressure')
    def test_http_error_payload(self):
        e=HTTPError('http://localhost',500,'failure',{},io.BytesIO(b'{"code":"memory_pressure","detail":"bad_alloc"}'))
        f=http_failure(e,include_detail=True)
        self.assertEqual(f.code,'memory_pressure')
        self.assertEqual(f.detail,'bad_alloc')
    def test_classified_conversation_failure_does_not_expose_native_details(self):
        from deepthort_local.triad_errors import conversation_failure,CODES
        for code in CODES:
            text=conversation_failure(WorkerFailure(code,'private prompt or credential'))
            self.assertTrue(text.startswith(code+':'))
            self.assertIn('Original request retained',text)
            self.assertNotIn('private prompt',text)
        self.assertEqual(native_error(RuntimeError('Native inference produced no text')),'empty_answer')

    def test_native_startup_renews_on_activity_beyond_old_hour(self):
        from contextlib import ExitStack,contextmanager
        from pathlib import Path
        from deepthort_local.unattended_work import ActivityWatch
        from deepthort_local.kv_cache_policy import profile
        p=make_pool()
        clock=[0];cleaned=[];health_calls=[]
        class Child:
            def __call__(self):return True
            def activity(self):return (clock[0],0,0)
            def member(self,pid):return pid==44
        @contextmanager
        def child(*args,**kwargs):
            try:yield 43,Child()
            finally:cleaned.append(True)
        candidate=profile('janus')
        def health(*args,**kwargs):
            health_calls.append(clock[0])
            if clock[0]<7200:raise ConnectionRefusedError()
            return {'status':'ok','role':'janus','backend':'native-openvino-ir-cpu',
                    'pid':44,'context_tokens':candidate.context,'kv_blocks':candidate.blocks}
        def advance(seconds):clock[0]+=600
        with patch('triad_server.child_server',child),patch('triad_server.request',side_effect=health),patch('triad_server.time.sleep',side_effect=advance),patch('deepthort_local.unattended_work.ActivityWatch',side_effect=lambda alive,**kw:ActivityWatch(alive,clock=lambda:clock[0],interval=0,**kw)):
            with ExitStack() as stack:
                result=p.start_cached_worker(stack,None,Path('.'),'janus')
                self.assertEqual(result[2],44)
                self.assertGreater(clock[0],3600)
                self.assertFalse(cleaned)
                self.assertEqual(p.cache_profiles['janus'],candidate)
        self.assertEqual(cleaned,[True])

    def test_native_startup_stall_releases_trial_before_retry(self):
        from contextlib import ExitStack,contextmanager
        from pathlib import Path
        from deepthort_local.unattended_work import ActivityWatch
        p=make_pool();clock=[0];cleaned=[]
        class Child:
            def __call__(self):return True
            def activity(self):return (0,0,0)
        @contextmanager
        def child(*args,**kwargs):
            try:yield 43,Child()
            finally:cleaned.append(True)
        def advance(seconds):clock[0]+=600
        with patch('triad_server.child_server',child),patch('triad_server.request',side_effect=ConnectionRefusedError()),patch('triad_server.time.sleep',side_effect=advance),patch('deepthort_local.unattended_work.ActivityWatch',side_effect=lambda alive,**kw:ActivityWatch(alive,clock=lambda:clock[0],interval=0,**kw)):
            with ExitStack() as stack:
                with self.assertRaisesRegex(TimeoutError,'no observed native CPU/I/O progress'):
                    p.start_cached_worker(stack,None,Path('.'),'janus')
                self.assertEqual(cleaned,[True])
        self.assertGreaterEqual(clock[0],3600)

    def test_baseline_recovery_keeps_live_peers_and_strict_readiness(self):
        from contextlib import ExitStack
        p=make_pool()
        p.role_restart_enabled=True;p.role_group=None;p.role_logs=None
        live={'sentinel':True};closed=[]
        p.children['sentinel']=(20,'key',44,lambda:live['sentinel'])
        old=ExitStack();old.callback(lambda:closed.append('sentinel'))
        p.role_stacks['sentinel']=old
        original={r:c for r,c in p.children.items() if r!='sentinel'}
        live['sentinel']=False
        self.assertFalse(p.healthy())
        self.assertTrue(p.role_ready('janus'))
        self.assertFalse(p.role_ready('sentinel'))
        self.assertFalse(p.status(False)['ready'])
        with patch('triad_server.request',return_value={'model':'janus','choices':[{'message':{'content':'ok'}}]}):
            self.assertEqual(p.infer('janus',[],2),'ok')
        with self.assertRaises(WorkerFailure):p.infer('sentinel',[],2)
        replacement=(21,'key',45,lambda:True)
        with patch('deepthort_local.triad_job.memory_specialist_admission') as admit, patch.object(p,'start_cached_worker',return_value=replacement) as launch:
            p.generating.add('sentinel')
            p.supervise_roles()
            admit.assert_not_called()
            p.generating.clear()
            p.supervise_roles()
            self.assertEqual(launch.call_count,1)
            self.assertEqual(closed,['sentinel'])
            self.assertEqual(p.children['sentinel'],replacement)
            self.assertTrue(p.healthy())
            self.assertEqual(p.status(False)['models']['sentinel']['restart_attempts'],1)
            self.assertEqual({r:p.children[r] for r in original},original)
            p.supervise_roles()
            self.assertEqual(launch.call_count,1)
        p.close_role_workers()

    def test_receptionist_recovery_waits_for_native_memory_generation(self):
        p=make_pool()
        p.role_restart_enabled=True;p.receptionist_configured=True;p.role_group=None;p.role_logs=None
        with patch('deepthort_local.triad_job.memory_specialist_admission'), patch.object(p,'launch_role') as launch:
            p.generating.add('memory:0')
            p.supervise_roles(now=0)
            launch.assert_not_called()
            p.generating.clear()
            p.supervise_roles(now=0)
            self.assertEqual(launch.call_args.args[0],'receptionist')

    def test_receptionist_recovery_drains_existing_team_generation(self):
        p=make_pool()
        p.role_restart_enabled=True;p.receptionist_configured=True;p.role_group=None;p.role_logs=None
        with patch('deepthort_local.triad_job.memory_specialist_admission'), patch.object(p,'launch_role') as launch:
            for role in ('implementation','janus','sentinel'):
                p.generating={role}
                p.supervise_roles(now=0)
                launch.assert_not_called()
                self.assertEqual(p.role_restart_state['receptionist'],'restart_draining')
            p.generating.clear()
            p.supervise_roles(now=0)
            launch.assert_called_once()
            self.assertEqual(launch.call_args.args[0],'receptionist')

    def test_team_waits_during_receptionist_drain_and_start_then_resumes(self):
        for state in ('restart_draining','restarting'):
            with self.subTest(state=state):
                p=make_pool()
                p.role_restart_state['receptionist']=state
                reply={'model':'implementation','choices':[{'message':{'content':'ok'}}]}
                waiting=threading.Event()
                original=p.admission_lock.wait
                def wait(timeout):
                    waiting.set()
                    return original(timeout)
                with patch.object(p.admission_lock,'wait',side_effect=wait), patch('triad_server.request',return_value=reply) as request:
                    with ThreadPoolExecutor(1) as pool:
                        future=pool.submit(p.infer,'implementation',[],2)
                        try:
                            self.assertTrue(waiting.wait(2))
                            request.assert_not_called()
                        finally:
                            with p.admission_lock:
                                p.role_restart_state['receptionist']='restart_blocked'
                                p.admission_lock.notify_all()
                        self.assertEqual(future.result(timeout=2),'ok')

    def test_memory_waits_for_receptionist_start_but_not_after_blocked_restart(self):
        p=make_pool()
        p.memory_child=(20,'memory-key',54,lambda:True)
        p.role_restart_state['receptionist']='restarting'
        reply={'model':'memory','choices':[{'message':{'content':'ok'}}]}
        waiting=threading.Event()
        original=p.admission_lock.wait
        def wait(timeout):
            waiting.set()
            return original(timeout)
        with patch.object(p.admission_lock,'wait',side_effect=wait), patch('triad_server.request',return_value=reply) as request:
            with ThreadPoolExecutor(1) as pool:
                future=pool.submit(p.infer,'memory',[],2,memory_lane='active')
                try:
                    self.assertTrue(waiting.wait(2))
                    request.assert_not_called()
                finally:
                    with p.admission_lock:
                        p.role_restart_state['receptionist']='restart_blocked'
                        p.admission_lock.notify_all()
                self.assertEqual(future.result(timeout=2),'ok')

    def test_baseline_restart_blocked_and_cleanup_unconfirmed(self):
        from contextlib import ExitStack
        p=make_pool();p.role_restart_enabled=True;p.role_group=None;p.role_logs=None
        p.children['sentinel']=(20,'key',44,lambda:False)
        p.role_stacks['sentinel']=ExitStack()
        with patch('deepthort_local.triad_job.memory_specialist_admission',side_effect=RuntimeError('headroom')) as admit, patch.object(p,'start_cached_worker') as launch:
            p.supervise_roles(now=0)
            self.assertEqual(p.role_restart_state['sentinel'],'restart_blocked')
            self.assertFalse(p.healthy())
            self.assertTrue(p.role_ready('janus'))
            p.supervise_roles(now=0)
            self.assertEqual(admit.call_count,1)
            launch.assert_not_called()
        p.role_retry_at.clear()
        p.children['sentinel']=(20,'key',44,lambda:False)
        old=ExitStack()
        def cleanup():raise RuntimeError('unconfirmed')
        old.callback(cleanup);p.role_stacks['sentinel']=old
        with patch('deepthort_local.triad_job.memory_specialist_admission') as admit:
            p.supervise_roles();p.supervise_roles()
            admit.assert_not_called()
            self.assertEqual(p.role_restart_state['sentinel'],'cleanup_unconfirmed')
        p.close_role_workers()

    def test_memory_retry_exclusive_and_resident(self):
        p=make_pool();answer={'model':'implementation','choices':[{'message':{'content':'ok'}}]}
        with patch('triad_server.request',side_effect=[WorkerFailure('memory_pressure'),answer]) as req:
            self.assertEqual(p.infer('implementation',[],2),'ok')
            self.assertEqual(req.call_count,2)
        self.assertTrue(p.healthy())
        self.assertTrue(p.serial_memory_mode)
        self.assertEqual(p.memory_retries,1)
        self.assertEqual(p.generating,set())
    def test_no_unlimited_retry_or_nonmemory_retry(self):
        for code,n in [('memory_pressure',2),('native_error',1)]:
            p=make_pool()
            with patch('triad_server.request',side_effect=WorkerFailure(code)) as req:
                with self.assertRaises(WorkerFailure):p.infer('janus',[],2)
                self.assertEqual(req.call_count,n)
            self.assertEqual(p.generating,set())
    def test_memory_exit_does_not_replay_on_an_extra_worker(self):
        from triad_server import Pool
        from deepthort_local.triad_errors import WorkerFailure
        pool=Pool()
        alive=[True,True]
        pool.memory_children={i:(i,'key',i+10,lambda i=i:alive[i]) for i in range(2)}
        calls=[]
        def generate(role,messages,tokens,index,child):
            calls.append(index)
            if index==0:
                alive[0]=False
                raise WorkerFailure('transport_error')
            return 'valid selection'
        with patch.object(pool,'healthy',return_value=True), patch.object(pool,'_generate',side_effect=generate):
            with self.assertRaises(WorkerFailure):pool._infer('memory',[],10)
        self.assertEqual(calls,[0])
        self.assertEqual(pool.memory_last_error,{0:'worker_exit'})
        self.assertEqual(pool.memory_failed,{0:1})
        self.assertFalse(pool.memory_busy)

    def test_memory_live_transport_error_not_replayed(self):
        from triad_server import Pool
        from deepthort_local.triad_errors import WorkerFailure
        pool=Pool()
        pool.memory_children={i:(i,'key',i+10,lambda:True) for i in range(2)}
        with patch.object(pool,'healthy',return_value=True), patch.object(pool,'_generate',side_effect=WorkerFailure('transport_error')) as run:
            with self.assertRaises(WorkerFailure):
                pool._infer('memory',[],10)
            self.assertEqual(run.call_count,1)
        self.assertFalse(pool.memory_busy)

    def test_real_loopback_client_recovers_after_worker_reappears(self):
        import tempfile
        from pathlib import Path
        from http.server import ThreadingHTTPServer
        from triad_server import handler
        from deepthort_local.client import LocalModelClient
        p=make_pool();p.ready=False;p.role_restart_enabled=True
        live=threading.Event()
        p.children['janus']=(20,'key',44,live.is_set)
        delays=[]
        def tick(seconds):
            delays.append(seconds)
            if len(delays)==1:p.ready=True
            if len(delays)==6:live.set()
        response={'model':'janus','choices':[{'message':{'content':'recovered'}}]}
        with tempfile.TemporaryDirectory() as tmp, ThreadingHTTPServer(('127.0.0.1',0),handler(p,'secret',True)) as http:
            thread=threading.Thread(target=http.serve_forever,daemon=True)
            thread.start()
            try:
                client=LocalModelClient(Path(tmp)/'sessions.sqlite3',
                    base_url='http://127.0.0.1:'+str(http.server_port),role='janus')
                with patch.dict('os.environ',{'DEEPTHORT_TRIAD_TOKEN':'secret'}),patch('triad_server.request',return_value=response) as native,patch('deepthort_local.client.time.sleep',side_effect=tick):
                    self.assertEqual(client.chat('recovery','exact original'),'recovered')
                    native.assert_called_once()
                    self.assertEqual(native.call_args.args[3]['messages'][-1]['content'],'exact original')
                self.assertEqual(len(delays),20)
                self.assertEqual([row['content'] for row in client.history('recovery')],['exact original','recovered'])
                self.assertFalse(p.serial_waiters)
                self.assertFalse(p.generating)
            finally:
                http.shutdown()
                thread.join(2)

    def test_disconnected_http_waiters_release_both_queues(self):
        import socket,time
        from http.server import ThreadingHTTPServer
        from triad_server import handler
        from deepthort_local.triad_profiles import MODEL_ID
        p=make_pool()
        p.serial_memory_mode=True
        def wait_for(predicate):
            deadline=time.monotonic()+5
            while not predicate() and time.monotonic()<deadline:time.sleep(.01)
            self.assertTrue(predicate())
        body=json.dumps({'model':MODEL_ID,'triad_role':'janus',
            'messages':[{'role':'user','content':'fixture'}],'max_tokens':2}).encode()
        wire=(f'POST /v1/chat/completions HTTP/1.0\r\nAuthorization: Bearer secret\r\nContent-Length: {len(body)}\r\n\r\n').encode()+body
        answer={'model':'janus','choices':[{'message':{'content':'ok'}}]}
        with ThreadingHTTPServer(('127.0.0.1',0),handler(p,'secret',False)) as http:
            thread=threading.Thread(target=http.serve_forever,daemon=True)
            thread.start()
            try:
                with patch('triad_server.request',return_value=answer) as native:
                    # Role queue: the original holder must remain active.
                    with p.locks['janus']:
                        with socket.create_connection(http.server_address,timeout=2) as peer:
                            peer.sendall(wire)
                            wait_for(lambda:p.locks['janus'].waiting()==1)
                        wait_for(lambda:p.locks['janus'].waiting()==0)
                        self.assertTrue(p.locks['janus'].locked())
                    # Shared queue: a different active role must stay untouched.
                    with p.admission_lock:p.generating.add('implementation')
                    with socket.create_connection(http.server_address,timeout=2) as peer:
                        peer.sendall(wire)
                        wait_for(lambda:len(p.serial_waiters)==1)
                    wait_for(lambda:not p.serial_waiters and not p.locks['janus'].locked())
                    self.assertEqual(p.generating,{'implementation'})
                    native.assert_not_called()
                    with p.admission_lock:
                        p.generating.clear()
                        p.admission_lock.notify_all()
                    # A fresh authorized call still dispatches normally.
                    self.assertEqual(p.infer('janus',[],2),'ok')
                    native.assert_called_once()
            finally:
                http.shutdown()
                thread.join(2)

    def test_peer_probe_does_not_consume_pending_bytes(self):
        import socket,time
        from deepthort_local.role_inbox import peer_disconnected
        a,b=socket.socketpair()
        with a,b:
            self.assertFalse(peer_disconnected(a))
            b.sendall(b'pending')
            self.assertFalse(peer_disconnected(a))
            self.assertEqual(a.recv(7),b'pending')
            b.close()
            deadline=time.monotonic()+2
            while not peer_disconnected(a) and time.monotonic()<deadline:time.sleep(.01)
            self.assertTrue(peer_disconnected(a))

    def test_serial_mode_waits_for_native_generation(self):
        p=make_pool();p.serial_memory_mode=True
        entered=threading.Event();release=threading.Event();second=threading.Event()
        def request(port,path,key,body,timeout):
            role=body['model']
            if role=='janus':
                entered.set()
                if not release.wait(4):raise RuntimeError('test timeout')
            else:second.set()
            return {'model':role,'choices':[{'message':{'content':'ok'}}]}
        with patch('triad_server.request',side_effect=request):
            a=threading.Thread(target=p.infer,args=('janus',[],2));b=threading.Thread(target=p.infer,args=('sentinel',[],2))
            a.start()
            try:
                self.assertTrue(entered.wait(2));b.start()
                self.assertFalse(second.wait(.1))
            finally:
                release.set();a.join(4)
                if b.ident:b.join(4)
            self.assertTrue(second.is_set())
    def test_acceptance_records_individual_and_concurrent_errors(self):
        p=make_pool()
        def ask(role,word):
            if role=='janus':raise WorkerFailure('native_error','fixed synthetic detail')
            return word
        result,overlap=smoke(lambda:p.status(False),ask,p.status(False)['pid'],threading.Event())
        self.assertEqual(result['status'],'failed')
        self.assertEqual(result['evidence']['individual_results']['janus']['error']['code'],'native_error')
        self.assertEqual(result['evidence']['concurrent_results']['janus']['error']['detail'],'fixed synthetic detail')
        self.assertFalse(overlap)

    def test_serial_recovery_does_not_certify_concurrency(self):
        p=make_pool();p.serial_memory_mode=True
        result,overlap=smoke(lambda:p.status(False),lambda role,word:word,p.status(False)['pid'],threading.Event())
        self.assertEqual(result['status'],'passed')
        self.assertTrue(result['evidence']['serial_memory_mode'])
        self.assertFalse(overlap)

    def test_protected_by_default(self):
        p=make_pool()
        self.assertTrue(p.serial_memory_mode)
        self.assertEqual(p.status(False)['control_reserve_bytes'],1024**3)
    def test_parallel_requires_protected_resident_pool(self):
        p=make_pool();p.ready=False
        with self.assertRaises(RuntimeError):p.activate_resident_pool()
        p.worker_commit_limit=8*1024**3
        p.children.pop('sentinel')
        with self.assertRaises(RuntimeError):p.activate_resident_pool()
        self.assertFalse(p.ready)
        self.assertTrue(p.serial_memory_mode)

    def test_all_three_roles_can_generate_in_parallel(self):
        p=make_pool();p.ready=False;p.worker_commit_limit=8*1024**3
        p.activate_resident_pool()
        self.assertFalse(p.serial_memory_mode)
        barrier=threading.Barrier(3)
        def request(port,path,key,body,timeout):
            barrier.wait(timeout=5)
            with p.admission_lock:
                self.assertEqual(p.generating,set(PROFILES))
            barrier.wait(timeout=5)
            return {'model':body['model'],'choices':[{'message':{'content':body['model']}}]}
        with patch('triad_server.request',side_effect=request):
            with ThreadPoolExecutor(max_workers=3) as executor:
                futures={r:executor.submit(p.infer,r,[],2) for r in PROFILES}
                self.assertEqual({r:f.result(timeout=10) for r,f in futures.items()},{r:r for r in PROFILES})
        self.assertTrue(p.healthy())
        self.assertFalse(p.serial_memory_mode)
        self.assertEqual(p.generating,set())

    def test_parallel_pressure_falls_back_with_explicit_status(self):
        p=make_pool();p.ready=False;p.worker_commit_limit=8*1024**3
        p.activate_resident_pool()
        answer={'model':'janus','choices':[{'message':{'content':'ok'}}]}
        with patch('triad_server.request',side_effect=[WorkerFailure('memory_pressure'),answer]):
            self.assertEqual(p.infer('janus',[],2),'ok')
        self.assertTrue(p.serial_memory_mode)
        self.assertIn('protected serial generation',p.stage)
        self.assertEqual(p.memory_retries,1)
        self.assertTrue(p.healthy())

    def test_worker_budget_preserves_control_reserve(self):
        self.assertEqual(worker_budget(14*1024**3),13*1024**3)
        with self.assertRaises(RuntimeError):worker_budget(CONTROL_RESERVE_BYTES)
