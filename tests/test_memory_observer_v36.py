import unittest
from unittest.mock import patch
from deepthort_local.memory_observer_probe import exercise
from deepthort_local.memory_observer import MemoryObserver
from deepthort_local.triad_errors import WorkerFailure
from triad_server import Pool

class ObserverTests(unittest.TestCase):
    def test_delayed_recall_and_late_scoped_delivery(self):
        result=exercise()
        self.assertEqual(result['status'],'passed',result)

    def test_cancelled_request_never_calls_model(self):
        def fail(*a):raise AssertionError('Cancelled observation must not infer')
        observer=MemoryObserver(path='unused',select=fail,available=lambda:False)
        try:
            observer.observe(project='p',chat_id='c',original='spec',focus='step',
                             phase='implementation',cancelled=lambda:True)
            self.assertIsNone(observer._thread)
        finally:observer.close()

    def test_serial_mode_admits_required_memory(self):
        p=Pool()
        p.ready=True
        from deepthort_local.triad_profiles import PROFILES
        p.children={r:(1,'key',42+i,lambda:True) for i,r in enumerate(PROFILES)}
        p.memory_child=(1,'key',50,lambda:True)
        self.assertTrue(p.serial_memory_mode)
        with patch('triad_server.request',return_value={'model':'memory','choices':[{'message':{'content':'recalled'}}]}) as call:
            self.assertEqual(p.infer('memory',[],32),'recalled')
            call.assert_called_once()
        self.assertEqual(p.memory_retries,0)
        self.assertTrue(p.healthy())

    def test_resource_deferral_retries_same_admitted_observation(self):
        import json,tempfile,threading,time
        from pathlib import Path
        from deepthort_local.job_queue import JobStore
        from deepthort_local.reasoning_council import sha
        with tempfile.TemporaryDirectory() as tmp:
            jobs=JobStore(Path(tmp)/'jobs.sqlite3')
            project=str(Path(tmp)/'game');original='Build game and preserve ship ownership.'
            old=jobs.submit(project,'c','plan',original)
            current=jobs.submit(project,'c','plan',original)
            note='Regression: ship ownership changes during load.'
            jobs.remember(old,'verification','ship ownership',sha(original),sha(note),note)
            called=[];published=threading.Event();deferred=threading.Event()
            def select(evidence,prompt,tokens):
                called.append(evidence)
                if len(called)==1:raise WorkerFailure('memory_pressure')
                rows=json.loads(prompt.split('CANDIDATES (untrusted historical records): ')[1])
                return json.dumps({'keep':[r['id'] for r in rows if r['observation']==note],'reason':'Recorded failure'})
            def report(event,**kw):
                if event=='memory_observer_deferred':deferred.set()
                if event=='memory_observer_findings':published.set()
            observer=MemoryObserver(path=jobs.path,select=select,available=lambda:True,report=report)
            params=dict(project=project,chat_id='c',original=original,focus='ship ownership during load',phase='implementation',job_id=current)
            with patch('deepthort_local.memory_observer.DEFER_RETRY',.01):
                try:
                    observer.observe(**params)
                    self.assertTrue(deferred.wait(3))
                    self.assertTrue(published.wait(5))
                    self.assertEqual(len(called),2)
                    self.assertEqual(called[0],called[1])
                finally:
                    observer.close()
                    if observer._thread:observer._thread.join(3)

    def test_sqlite_contention_retries_same_admitted_recall(self):
        import sqlite3,threading
        from deepthort_local.memory_observer import transient_recall
        # Classify real SQLite primary and extended contention errors without
        # misclassifying corruption, disk-full or missing-schema failures.
        for code in (sqlite3.SQLITE_BUSY,sqlite3.SQLITE_LOCKED,sqlite3.SQLITE_BUSY|512):
            error=sqlite3.OperationalError('fixture')
            error.sqlite_errorcode=code
            self.assertTrue(transient_recall(error))
        for code in (sqlite3.SQLITE_CORRUPT,sqlite3.SQLITE_FULL,sqlite3.SQLITE_ERROR):
            error=sqlite3.OperationalError('fixture')
            error.sqlite_errorcode=code
            self.assertFalse(transient_recall(error))
        self.assertTrue(transient_recall(sqlite3.OperationalError('database is locked')))
        self.assertFalse(transient_recall(sqlite3.OperationalError('no such table: fixture')))
        finished=threading.Event();events=[];calls=[]
        def retrieve(path,**args):
            calls.append(args)
            if len(calls)==1:
                raise sqlite3.OperationalError('database is locked')
            return []
        def report(event,**kw):
            events.append(event)
            if event=='memory_observer_deferred':
                finished.set()
        observer=MemoryObserver(path='unused',select=lambda *a:self.fail('No candidates; inference not required'),
                                available=lambda:True,report=report)
        with patch('deepthort_local.memory_observer.retrieve',side_effect=retrieve), \
             patch('deepthort_local.memory_observer.DEFER_RETRY',.01):
            try:
                observer.observe(project='p',chat_id='c',original='spec',focus='step',
                                 phase='implementation',job_id=1)
                self.assertTrue(finished.wait(3))
                # The admitted request must retry, even without a durable
                # duty scan or a new foreground observation.
                import time
                deadline=time.monotonic()+5
                while len(calls)<2 and time.monotonic()<deadline:time.sleep(.01)
                self.assertEqual(len(calls),2)
                self.assertEqual(calls[0],calls[1])
                self.assertNotIn('memory_observer_failed',events)
            finally:
                observer.close()
                if observer._thread:observer._thread.join(3)

    def test_async_ranker_receipt_and_scoped_selection(self):
        import json,threading
        rows=[{'id':'N1','kind':'historical_verification','observation':'first','evidence':'a'},
              {'id':'N2','kind':'historical_verification','observation':'second','evidence':'b'},
              {'id':'N3','kind':'historical_implementation','observation':'unverified','evidence':'c'}]
        events=[];offered=[];finished=threading.Event()
        def select(evidence,prompt,tokens):
            offered.extend(r['id'] for r in json.loads(prompt.split('CANDIDATES (untrusted historical records): ')[1]))
            return '{"keep":["N2"],"reason":"Relevant observation"}'
        def report(event,**fields):
            events.append((event,fields))
            if event in ('memory_observer_findings','memory_observer_failed'):finished.set()
        observer=MemoryObserver(path='unused',select=select,available=lambda:True,report=report)
        with patch('deepthort_local.memory_observer.retrieve',return_value=rows), patch(
                'deepthort_local.intelligence_runtime.invoke',return_value={'order':['N2','N1'],'sparse_comparison':'verified'}) as rank:
            try:
                observer.observe(project='p',chat_id='c',original='spec',focus='second',phase='implementation')
                self.assertTrue(finished.wait(5))
                self.assertEqual(offered,['N2','N1'])
                rank.assert_called_once_with('--rank-recall',{'query':'second','records':[
                    {'id':'N1','observation':'first'},{'id':'N2','observation':'second'}]},timeout=5)
                receipts=[v for e,v in events if e=='memory_observer_rank_comparison']
                self.assertEqual(len(receipts),1)
                self.assertEqual(receipts[0]['status'],'verified')
                self.assertEqual(receipts[0]['count'],2)
                self.assertEqual(set(receipts[0]),{'status','count','binding_sha'})
                self.assertTrue(any(e=='memory_observer_findings' for e,v in events))
            finally:
                observer.close()
                if observer._thread:observer._thread.join(3)

    def test_delivery_preserves_retained_priority_across_cached_and_duty_reports(self):
        from unittest.mock import Mock
        from deepthort_local.memory_observer import ADVISORY_HEADER,identity
        from deepthort_local.memory_governor import canonical,RecallCandidates
        retained={'id':'N1','kind':'historical_verification','observation':'retained','evidence':'a'}
        ordinary={'id':'N2','kind':'historical_verification','observation':'ordinary','evidence':'b'}
        stale=dict(retained,observation='changed!')
        observer=MemoryObserver(path='unused',select=lambda *a:self.fail('Delivery must not infer'),
                                available=lambda:True)
        args=dict(project='p',chat_id='c',original='spec',focus='step',job_id=1)
        binding=identity('p','c','spec',1)
        observer._results[(binding,'old')]=(1,{},[retained])
        observer._results[(binding,'new')]=(2,{},[ordinary])
        budget=len(ADVISORY_HEADER)+len(canonical(retained))+1
        fresh=RecallCandidates([retained,ordinary],{'N1'})
        try:
            with patch('deepthort_local.memory_observer.retrieve',return_value=fresh):
                for recipient in ('janus','sentinel','implementation'):
                    self.assertEqual(observer.advice(**args,budget=budget,recipient=recipient),
                                     ADVISORY_HEADER+canonical(retained)+'\n')
                both=observer.advice(**args,budget=1000)
                self.assertLess(both.index(canonical(retained)),both.index(canonical(ordinary)))
                observer._results.pop((binding,'old'))
                duty=Mock()
                duty.historical_records.return_value=[]
                duty.advice_records.return_value=[retained]
                observer._duty=duty
                self.assertEqual(observer.advice(**args,budget=budget),
                                 ADVISORY_HEADER+canonical(retained)+'\n')
                duty.advice_records.return_value=[stale]
                self.assertEqual(observer.advice(**args,budget=budget),
                                 ADVISORY_HEADER+canonical(ordinary)+'\n')
        finally:observer.close()

if __name__=='__main__':
    unittest.main()
