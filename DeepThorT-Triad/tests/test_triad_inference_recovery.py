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
    def test_memory_exit_retries_only_once_on_survivor(self):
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
            self.assertEqual(pool._infer('memory',[],10),'valid selection')
        self.assertEqual(calls,[0,1])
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
