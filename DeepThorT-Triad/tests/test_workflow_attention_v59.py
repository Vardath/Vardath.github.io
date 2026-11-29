"""Separate permanent society reasoning while software work is active."""
import json
import unittest
from deepthort_local.janus_counsel import LocalCounsel
from deepthort_local.workflow_attention import choose,finish,advice,run_once
import test_memory_duty_v47 as previous

def response(finding='Ownership can be lost during deserialization.'):
    return json.dumps({'kind':'advice','finding':finding,'guidance':'Check the actual saved owner field against the approved requirement.'})

class AttentionTests(unittest.TestCase):
    def setUp(self):
        self.f=previous.MemoryDutyTests();self.f.setUp();self.addCleanup(self.f.doCleanups)
        self.f.jobs.change(self.f.job,'running','Working on the approved code')
    def test_separate_role_leases(self):
        c=LocalCounsel(self.f.root/'janus-counsel.sqlite3')
        self.assertTrue(c._acquire('janus:1'))
        self.assertTrue(c._acquire('sentinel:1'))
        self.assertFalse(c._acquire('janus:2'))
        c._release('janus:1')
        self.assertTrue(c._acquire('janus:2'))
        self.assertFalse(c._acquire('sentinel:2'))
    def test_both_societies_work_independently_during_production(self):
        calls=[]
        class Counsel:
            def request(self,**kw):
                calls.append(kw);return response()
        c=Counsel()
        one=run_once(self.f.jobs.path,'janus',c,lambda:False)
        two=run_once(self.f.jobs.path,'sentinel',c,lambda:False)
        self.assertEqual(one['key'],two['key'])
        self.assertFalse(one['authority']);self.assertFalse(two['verified'])
        self.assertEqual([x['society'] for x in calls],['janus','sentinel'])
        self.assertTrue(all(x['initiative'] for x in calls))
        self.assertIn(self.f.original,calls[0]['evidence'])
        self.assertIn('Independent peer findings',calls[1]['evidence'])
        self.assertIn('Ownership can be lost',calls[1]['evidence'])
        self.assertIsNone(choose(self.f.jobs.path,'janus'))
        self.assertIsNone(choose(self.f.jobs.path,'sentinel'))
        focus=one['identity']['focus']
        args=(self.f.jobs.path,self.f.job,self.f.original,focus)
        self.assertIn('JANUS independent',advice(*args,budget=1200))
        self.assertIn('SENTINEL independent',advice(*args,budget=1200))
        self.assertNotIn('SENTINEL independent',advice(*args,recipient='sentinel'))
        self.assertEqual(self.f.jobs.get(self.f.job)['state'],'running')
        self.f.jobs.set_step(self.f.jobs.steps(self.f.job)[0]['id'],'saved','Produced')
        self.assertEqual(advice(*args),'')
        self.assertIsNotNone(choose(self.f.jobs.path,'janus'))
    def test_live_supervision_recovers_exact_amendment_lineage_after_restart(self):
        from deepthort_local.workflow_attention import evidence
        from deepthort_local.conversation_workflow import ConversationStore
        from deepthort_local.job_queue import JobStore
        f=self.f
        first=f.chats.amend_project(f.chat,f.project,'Retain original ownership; preserve crew assignments. '+'Earlier scope. '*180)
        newest='Do not alter turrets or their loadouts.'
        second=f.chats.amend_project(f.chat,f.project,newest)
        effective=f.chats.get(second)['prompt']
        steps=[{'path':'ship.py','description':'Preserve ship ownership during loading'}]
        draft=f.chats.save_draft(second,steps)
        f.chats.change(second,'responded','Draft ready',response='Plan ready')
        job=f.jobs.submit_approved_build(f.project,f.chat,effective,steps,'draft:'+str(draft))
        self.assertTrue(f.chats.approve(draft,job))
        # Reopen both durable stores; no in-memory dialogue is required.
        chats=ConversationStore(f.root/'conversations.sqlite3')
        jobs=JobStore(f.root/'jobs.sqlite3')
        packet=choose(jobs.path,'sentinel')
        self.assertEqual(packet['bound']['job_id'],job)
        self.assertEqual(packet['lineage']['root'],f.original)
        self.assertEqual([r['request_id'] for r in packet['lineage']['history']],[first,second])
        observed=evidence(jobs.path,packet)
        self.assertIn(newest,observed[:1900])
        self.assertIn(f.original,observed[:1900])
        self.assertIn('preserve all unaffected requirements',observed)
        # A changed intermediate record must invalidate the live review,
        # even when the approved effective prompt itself is unchanged.
        with chats._db() as db:
            db.execute("UPDATE specification_amendments SET parent_request_id=? WHERE request_id=?",(f.request,second))
        self.assertIsNone(finish(jobs.path,'sentinel',packet,response()))
        self.assertIsNone(choose(jobs.path,'sentinel'))

    def test_reviewed_decisions_survive_restart_and_invalidate_old_review(self):
        from test_corrective_coordination_v50 import CorrectiveCoordinationTests
        from deepthort_local.workflow_attention import evidence
        from deepthort_local.corrective_coordination import approved,requeue,consume
        from deepthort_local.job_queue import JobStore
        f=CorrectiveCoordinationTests();f.setUp();self.addCleanup(f.doCleanups)
        item=f.propose_and_review()
        reopened=JobStore(f.jobs.path)
        packet=choose(reopened.path,'sentinel')
        self.assertEqual(packet['bound']['job_id'],f.ident)
        self.assertEqual(len(packet['corrections']),1)
        decision=packet['corrections'][0]
        self.assertEqual(decision['report_id'],item['receipt_sha'])
        self.assertEqual(decision['state'],'approved')
        self.assertFalse(decision['authority'])
        self.assertFalse(decision['verified'])
        observed=evidence(reopened.path,packet)
        self.assertIn('The approved file obligation already specifies the owner field.',observed)
        self.assertIn('Same scope and owner requirement, no new dependency or permission.',observed)
        self.assertIn('not user amendments or proof of success',observed)
        self.assertTrue(requeue(reopened,approved(reopened.path)[0],validate=lambda item:True))
        self.assertIsNone(finish(reopened.path,'sentinel',packet,response()))
        queued=reopened.get(f.ident)
        reopened.change(f.ident,'running','Processing local job',allowed=('queued',))
        attempt,contract=f.begin()
        with self.assertRaises(ValueError):consume(reopened,queued,contract,attempt='wrong-attempt')
        consume(reopened,queued,contract,attempt=attempt)
        fresh=choose(reopened.path,'sentinel')
        self.assertEqual(fresh['corrections'][0]['state'],'consumed')
        self.assertEqual(fresh['corrections'][0]['observed_step_state'],'planned')
        self.assertEqual(fresh['corrections'][0]['retry_outcome']['attempt'],attempt)
        self.assertEqual(fresh['corrections'][0]['retry_outcome']['status'],'assigned')
        self.assertFalse(fresh['corrections'][0]['retry_outcome']['runtime_verified'])
        # A later same-contract attempt must not be mistaken for the retry.
        other,_=f.begin()
        abandoned=choose(reopened.path,'sentinel')
        self.assertEqual(abandoned['corrections'][0]['retry_outcome']['attempt'],attempt)
        self.assertEqual(abandoned['corrections'][0]['retry_outcome']['status'],'abandoned')
        self.assertIsNone(finish(reopened.path,'sentinel',fresh,response()))
        self.assertFalse(fresh['corrections'][0]['verified'])
        # Invalid receipts must not become a supervisory finding.
        with reopened._conn() as db:
            db.execute("UPDATE corrective_assignments_v50 SET verdict_sha='invalid'")
        self.assertIsNone(finish(reopened.path,'sentinel',fresh,response()))
        self.assertIsNone(choose(reopened.path,'sentinel'))

    def test_admitted_worker_choice_is_durable_and_scope_bound(self):
        from test_corrective_coordination_v50 import CorrectiveCoordinationTests
        from deepthort_local.workflow_attention import evidence
        from deepthort_local.job_queue import JobStore
        from deepthort_local.project_assignments import ProjectAssignments
        f=CorrectiveCoordinationTests();f.setUp();self.addCleanup(f.doCleanups)
        old=choose(f.jobs.path,'sentinel')
        decision={'step_id':f.step['id'],'reason':'Owner interface must precede integration','origin':'implementation'}
        attempt,contract=f.store.begin(f.jobs.get(f.ident),f.jobs.steps(f.ident),f.step,
            f.original,[],f.grants,enabled=True,selection=decision)
        self.assertIsNone(finish(f.jobs.path,'sentinel',old,response()))
        reopened=JobStore(f.jobs.path)
        ProjectAssignments(f.graph)
        # Interrupted jobs pause on startup; supervision resumes only when eligible.
        self.assertEqual(reopened.get(f.ident)['state'],'paused')
        self.assertIsNone(choose(reopened.path,'sentinel'))
        self.assertTrue(reopened.resume(f.ident))
        fresh=choose(reopened.path,'sentinel')
        self.assertEqual(fresh['selections'][0]['attempt'],attempt)
        self.assertEqual(fresh['selections'][0]['choice'],decision)
        self.assertFalse(fresh['selections'][0]['verified'])
        self.assertIn(decision['reason'],evidence(reopened.path,fresh))
        # Invalid target cannot create an admitted assignment.
        with self.assertRaises(ValueError):
            f.store.begin(reopened.get(f.ident),reopened.steps(f.ident),f.step,
                f.original,[],f.grants,enabled=True,selection=dict(decision,step_id=999))
        with f.graph._db() as db:
            db.execute("UPDATE worker_selection_v62 SET receipt_sha='invalid'")
        self.assertIsNone(finish(reopened.path,'sentinel',fresh,response()))
        self.assertIsNone(choose(reopened.path,'sentinel'))

    def test_no_finding_and_stale_or_cancelled_scope(self):
        packet=choose(self.f.jobs.path,'janus')
        empty=json.dumps({'kind':'none','finding':'','guidance':''})
        result=finish(self.f.jobs.path,'janus',packet,empty)
        self.assertIsNotNone(result)
        self.assertIsNone(choose(self.f.jobs.path,'janus'))
        self.assertEqual(advice(self.f.jobs.path,self.f.job,self.f.original,packet['focus']),'')
        self.f.jobs.cancel(self.f.job)
        self.assertIsNone(finish(self.f.jobs.path,'sentinel',packet,response()))
        self.assertIsNone(choose(self.f.jobs.path,'sentinel'))
if __name__=='__main__':unittest.main()
