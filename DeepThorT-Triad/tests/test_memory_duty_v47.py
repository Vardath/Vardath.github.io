"""V47: self-initiated memory duties use real local stores, scripted model only."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from deepthort_local.job_queue import JobStore
from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.specification_guard import master_for_job
from deepthort_local.specification_amendments import root_request_for_job
from deepthort_local.memory_duty import MemoryDuty,observe_memory_duties
from deepthort_local.memory_observer import MemoryObserver
from deepthort_local.memory_governor import retrieve
from deepthort_local.reasoning_council import sha

class MemoryDutyTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.project=str(self.root/'game');Path(self.project).mkdir()
        self.original='Create a Python program preserving ship ownership during loading.'
        self.chat='fixture'
        self.jobs=JobStore(self.root/'jobs.sqlite3')
        self.chats=ConversationStore(self.root/'conversations.sqlite3')
        self.old=self.jobs.submit(self.project,self.chat,'plan',self.original)
        self.note='Regression: loading resets player ship ownership.'
        self.jobs.remember(self.old,'verification','ship ownership loading',sha(self.original),sha(self.note),self.note)
        steps=[{'path':'ship.py','description':'Preserve ship ownership during loading'},
               {'path':'test_ship.py','description':'Test ship ownership during loading'}]
        self.request=self.chats.submit(self.chat,self.project,'draft_plan',self.original)
        draft=self.chats.save_draft(self.request,steps)
        self.chats.change(self.request,'responded','Draft ready',response='Plan ready')
        self.job=self.jobs.submit_approved_build(self.project,self.chat,self.original,steps,'draft:'+str(draft))
        self.assertTrue(self.chats.approve(draft,self.job))
        self.duty=MemoryDuty(self.jobs.path,self.resolve)
    def resolve(self,job):
        return root_request_for_job(job,self.chats),master_for_job(job,self.chats,None,None)
    def records(self,packet):
        return [x for x in retrieve(self.jobs.path,project=packet['project'],chat_id=packet['chat_id'],
                original=packet['original'],focus=packet['focus'],job_id=packet['job_id']) if x['observation']==self.note]
    def test_old_advisory_receipt_remains_reachable_across_many_pages(self):
        import sqlite3
        from contextlib import closing
        from unittest.mock import patch
        from deepthort_local.memory_duty import _report_pages,REPORT_PAGE
        packet=self.duty.scan()[0]
        records=self.records(packet)
        self.assertTrue(records)
        self.duty.complete(packet,records)
        with closing(sqlite3.connect(self.duty.path)) as db,db:
            valid=db.execute("SELECT * FROM memory_duties_v47 WHERE outcome='findings'").fetchone()
            self.assertIsNotNone(valid)
            # Hundreds of newer invalid receipt identities, all with the
            # same timestamp, must not hide the older valid observation.
            count=REPORT_PAGE*5+3
            db.executemany("INSERT INTO memory_duties_v47 VALUES(?,?,?,?,?,?,?,?,?,?)",
                           [(f"stale-{i:06d}",*valid[1:8],"invalid",valid[9]+1)
                            for i in range(count)])
        pages=list(_report_pages(self.duty.path,"job_id=? AND outcome='findings'",(self.job,)))
        self.assertEqual(len(pages),count+1)
        self.assertEqual(len({r['work_id'] for r in pages}),count+1)
        self.assertEqual(pages[-1]['work_id'],valid[0])
        current={r['id']:r for r in records}
        self.assertEqual(self.duty.advice_records(project=self.project,chat_id=self.chat,
            original=self.original,job_id=self.job,current=current),records)
        result=observe_memory_duties(self.jobs.path,job_id=self.job,request_id=self.request)
        self.assertEqual(len(result['reports']),1)
        self.assertEqual(result['reports'][0]['receipt_sha'],valid[8])
        # Reopen the same store and prove that no historical rows were evicted.
        reopened=MemoryDuty(self.jobs.path,self.resolve)
        with closing(sqlite3.connect(reopened.path)) as db:
            self.assertEqual(db.execute("SELECT COUNT(*) FROM memory_duties_v47").fetchone()[0],count+1)

    def test_discovers_two_upcoming_steps_and_reconstructs_unfinished_work(self):
        packets=self.duty.scan()
        self.assertEqual(len(packets),2)
        self.assertEqual([p['job_id'] for p in packets],[self.job,self.job])
        self.assertTrue(all(p['phase']=='anticipatory_recall' for p in packets))
        self.duty.complete(packets[0],self.records(packets[0]))
        restarted=MemoryDuty(self.jobs.path,self.resolve)
        pending=restarted.scan()
        self.assertEqual([p['scope'] for p in pending],[packets[1]['scope']])
        self.assertEqual(self.jobs.get(self.job)['state'],'queued')
    def test_lookahead_tracks_actual_assignment_and_dependency_ready_order(self):
        from deepthort_local.task_graph import TaskGraphStore
        from deepthort_local.project_assignments import ProjectAssignments
        from deepthort_local.project_authority import issue_grant
        self.jobs.cancel(self.job)
        plan=[{'path':'consumer.py','description':'Load ownership; depends-on: base.py'},
              {'path':'independent.py','description':'Independent ship ownership; depends-on: none'},
              {'path':'base.py','description':'Ownership data; depends-on: none'}]
        req=self.chats.submit(self.chat,self.project,'draft_plan',self.original)
        draft=self.chats.save_draft(req,plan)
        self.chats.change(req,'responded','Draft ready',response='Plan ready')
        ident=self.jobs.submit_approved_build(self.project,self.chat,self.original,plan,'draft:'+str(draft))
        self.assertTrue(self.chats.approve(draft,ident))
        job=self.jobs.get(ident);steps=self.jobs.steps(ident)
        graph=TaskGraphStore(self.root/'task-graph.sqlite3');graph.create(job,steps)
        grants=self.root/'grants';issue_grant(grants,job,steps)
        store=ProjectAssignments(graph)
        self.jobs.change(ident,'running','Production')
        job=self.jobs.get(ident)
        bound=self.duty._current(job)
        self.assertEqual([s['path'] for s in self.duty._lookahead(job,bound,steps)],
                         ['base.py','independent.py'])
        attempt,_=store.begin(job,steps,steps[1],self.original,[],grants,enabled=True)
        self.assertEqual([s['path'] for s in self.duty._lookahead(job,bound,steps)],
                         ['independent.py','base.py'])
        packets=self.duty.scan()
        self.assertEqual([p['focus'].split(':',1)[0] for p in packets],
                         ['independent.py','base.py'])
        restarted=MemoryDuty(self.jobs.path,self.resolve)
        self.assertEqual({p['scope'] for p in restarted.scan()},{p['scope'] for p in packets})
        store.abandon(attempt)
        self.assertEqual([s['path'] for s in restarted._lookahead(job,bound,steps)],
                         ['base.py','independent.py'])

    def test_self_initiated_recall_reaches_both_role_checkpoints(self):
        calls=[];published=threading.Event()
        def select(evidence,prompt,tokens):
            calls.append(evidence)
            rows=json.loads(prompt.split('CANDIDATES (untrusted historical records): ')[1])
            return json.dumps({'keep':[r['id'] for r in rows if r['observation']==self.note],'reason':'Relevant observed regression'})
        def report(event,**kw):
            if event=='memory_observer_findings':published.set()
        observer=MemoryObserver(path=self.jobs.path,select=select,available=lambda:True,report=report)
        try:
            observer.start_duty(self.duty)
            self.assertTrue(published.wait(5))
            self.assertTrue(calls)
            snapshot=observe_memory_duties(self.jobs.path)
            self.assertTrue(snapshot['available'])
            self.assertTrue(snapshot['reports'])
            self.assertEqual(snapshot['reports'][0]['recipients'],['janus','sentinel'])
            self.assertFalse(snapshot['reports'][0]['authority'])
            self.assertEqual(snapshot['reports'][0]['records'][0]['observation'],self.note)
            args=dict(project=self.project,chat_id=self.chat,original=self.original,job_id=self.job,focus='ship ownership loading')
            self.assertIn(self.note,observer.advice(**args,recipient='janus'))
            self.assertIn(self.note,observer.advice(**args,recipient='sentinel'))
            self.assertFalse(observer.advice(**dict(args,chat_id='different')))
        finally:
            observer.close()
            if observer._thread:observer._thread.join(5)
    def test_scoped_reports_do_not_disappear_behind_other_projects(self):
        from deepthort_local.workflow_attention import choose,finish,evidence
        packet=self.duty.scan()[0]
        self.duty.complete(packet,self.records(packet))
        current=choose(self.jobs.path,'sentinel')
        self.assertEqual(current['bound']['job_id'],self.job)
        self.assertIn(self.note,evidence(self.jobs.path,current))
        self.assertEqual(len(current['memory_findings']),1)
        # Populate four newer valid reports from another project.
        foreign_project=str(self.root/'other');Path(foreign_project).mkdir()
        old=self.jobs.submit(foreign_project,'other','plan',self.original)
        foreign_note='Other project: ship ownership regression.'
        self.jobs.remember(old,'verification','ship ownership loading',sha(self.original),sha(foreign_note),foreign_note)
        for n in range(4):
            req=self.chats.submit('other',foreign_project,'draft_plan',self.original)
            steps=[{'path':f'other{n}.py','description':'Inspect ship ownership loading'}]
            draft=self.chats.save_draft(req,steps)
            self.chats.change(req,'responded','Draft ready',response='Plan ready')
            ident=self.jobs.submit_approved_build(foreign_project,'other',self.original,steps,'draft:'+str(draft))
            self.assertTrue(self.chats.approve(draft,ident))
            for _ in range(10):
                found=[x for x in self.duty.scan() if x['job_id']==ident]
                if found:break
            self.assertTrue(found)
            rows=retrieve(self.jobs.path,project=foreign_project,chat_id='other',
                          original=self.original,focus=found[0]['focus'],job_id=ident)
            self.duty.complete(found[0],[r for r in rows if r['observation']==foreign_note])
        global_reports=observe_memory_duties(self.jobs.path)['reports']
        self.assertEqual(len(global_reports),4)
        self.assertNotIn(self.job,[r['job_id'] for r in global_reports])
        scoped=observe_memory_duties(self.jobs.path,job_id=self.job,request_id=self.request)['reports']
        self.assertEqual(scoped,current['memory_findings'])
        self.assertIn(self.note,evidence(self.jobs.path,choose(self.jobs.path,'sentinel')))
        self.assertEqual(observe_memory_duties(self.jobs.path,job_id=self.job,request_id=999999)['reports'],[])
        with self.jobs._conn() as db:
            db.execute('DELETE FROM task_memory_notes WHERE job_id=?',(self.old,))
        self.assertIsNone(finish(self.jobs.path,'sentinel',current,json.dumps({
            'kind':'advice','finding':'Owner regression','guidance':'Check actual owner'})))
        self.assertFalse(choose(self.jobs.path,'sentinel')['memory_findings'])

    def test_deleted_evidence_and_cancelled_scope_not_delivered(self):
        packet=self.duty.scan()[0]
        self.duty.complete(packet,self.records(packet))
        self.assertTrue(observe_memory_duties(self.jobs.path)['reports'])
        with self.jobs._conn() as db:
            db.execute('DELETE FROM task_memory_notes WHERE job_id=?',(self.old,))
        self.assertEqual(observe_memory_duties(self.jobs.path)['reports'],[])
        self.jobs.cancel(self.job)
        self.assertTrue(packet['cancelled']())
        self.assertEqual(self.duty.scan(),[])
    def test_durable_advice_after_worker_restart_and_scope_change(self):
        packet=self.duty.scan()[0];records=self.records(packet)
        self.duty.complete(packet,records)
        restarted=MemoryDuty(self.jobs.path,self.resolve)
        args=dict(project=self.project,chat_id=self.chat,original=self.original,job_id=self.job,
                  current={x['id']:x for x in records})
        self.assertEqual(restarted.advice_records(**args),records)
        self.assertEqual(restarted.advice_records(**dict(args,original=self.original+' changed')),[])
        self.jobs.cancel(self.job)
        self.assertEqual(restarted.advice_records(**args),[])

if __name__=='__main__':unittest.main()
