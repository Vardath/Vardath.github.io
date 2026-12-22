"""Separate permanent society reasoning while software work is active."""
import json
import unittest
from deepthort_local.janus_counsel import LocalCounsel
from deepthort_local.workflow_attention import choose,finish,advice,run_once
from tests import test_memory_duty_v47 as previous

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
    def test_active_independent_stage_drives_supervisory_focus_and_delivery(self):
        from deepthort_local.task_graph import TaskGraphStore
        from deepthort_local.project_authority import issue_grant
        from deepthort_local.project_assignments import ProjectAssignments
        from deepthort_local.workflow_attention import fit_production_context
        f=self.f
        plan=[{'path':'first.py','description':'First independent stage; depends-on: none'},
              {'path':'second.py','description':'Second independent stage; depends-on: none'}]
        req=f.chats.submit(f.chat,f.project,'draft_plan',f.original)
        draft=f.chats.save_draft(req,plan)
        f.chats.change(req,'responded','Draft ready',response='Plan ready')
        ident=f.jobs.submit_approved_build(f.project,f.chat,f.original,plan,'draft:'+str(draft))
        self.assertTrue(f.chats.approve(draft,ident))
        f.jobs.cancel(f.job)
        job=f.jobs.get(ident);steps=f.jobs.steps(ident)
        graph=TaskGraphStore(f.root/'task-graph.sqlite3');graph.create(job,steps)
        grants=f.root/'grants';issue_grant(grants,job,steps)
        store=ProjectAssignments(graph)
        f.jobs.change(ident,'running','Production')
        before=choose(f.jobs.path,'sentinel')
        self.assertIn('first.py',before['focus'])
        attempt,_=store.begin(f.jobs.get(ident),steps,steps[1],f.original,[],grants,enabled=True)
        self.assertIsNone(finish(f.jobs.path,'sentinel',before,response()))
        actual=choose(f.jobs.path,'sentinel')
        self.assertEqual(actual['assignment']['attempt'],attempt)
        self.assertEqual(actual['upcoming'][0]['path'],'second.py')
        self.assertIn('second.py',actual['focus'])
        self.assertIsNotNone(finish(f.jobs.path,'sentinel',actual,response('Second stage risk')))
        self.assertEqual(advice(f.jobs.path,ident,f.original,before['focus']),'')
        text=advice(f.jobs.path,ident,f.original,actual['focus'],budget=600)
        self.assertIn('Second stage risk',text)
        # No historical memory is required to deliver actual peer advice.
        self.assertIn('Second stage risk',fit_production_context('',text,'',600))
        self.assertEqual(fit_production_context('',text,'',20),'')
        store.abandon(attempt)
        self.assertEqual(advice(f.jobs.path,ident,f.original,actual['focus']),'')
 
    def test_repair_claim_keeps_exact_prior_supervisory_advice(self):
        from deepthort_local.workflow_attention import recovery_context
        from deepthort_local.recovery_council import reframe
        f=self.f
        for step in f.jobs.steps(f.job):f.jobs.set_step(step['id'],'saved','Produced')
        f.jobs.change(f.job,'waiting_repair','Observed failed test')
        packet=choose(f.jobs.path,'sentinel')
        self.assertEqual(packet['identity']['phase'],'waiting_repair')
        self.assertIsNotNone(finish(f.jobs.path,'sentinel',packet,response()))
        f.jobs.change(f.job,'running','Claimed repair',allowed=('waiting_repair',))
        # Ordinary phase-bound advice correctly rejects the old key.
        self.assertEqual(advice(f.jobs.path,f.job,f.original,packet['focus']),'')
        context=recovery_context(f.jobs.path,f.job,f.original)
        self.assertIn('SENTINEL',context)
        self.assertIn('Check the actual saved owner field',context)
        self.assertLessEqual(len(context),600)
        calls=[]
        class Council:
            def _run(self,client,**kw):
                calls.append(kw)
                return 'Inspect ownership loading.' if kw['role']=='JANUS_REFRAME' else 'ACCEPT'
        result=reframe(Council(),None,session='repair',project=f.project,original=f.original,
            source_section=f.original,focus='Repair failed test',observed='source',
            feedback='AssertionError',revision=1,supervision=context)
        self.assertTrue(result['accepted'])
        self.assertTrue(all(context in call['prompt'] for call in calls))
        self.assertEqual(recovery_context(f.jobs.path,f.job,'Different requirement'),'')
        # A change of progress cannot cross the phase-only handoff.
        f.jobs.set_step(f.jobs.steps(f.job)[0]['id'],'planned','Changed state')
        self.assertEqual(recovery_context(f.jobs.path,f.job,f.original),'')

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
        from tests.test_corrective_coordination_v50 import CorrectiveCoordinationTests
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

    def test_corrective_outcome_uses_stable_test_of_exact_saved_bytes(self):
        import sys
        from tests.test_corrective_coordination_v50 import CorrectiveCoordinationTests
        from deepthort_local.corrective_coordination import approved,requeue,consume
        from deepthort_local.project_assignment_probe import fixture_receipt
        from deepthort_local.project_authority import record_file
        from deepthort_local.workflow_attention import evidence
        from deepthort_local.regression_guard import capture
        from deepthort_local.semantic_reconciliation import capture_verified_sources
        f=CorrectiveCoordinationTests();f.setUp();self.addCleanup(f.doCleanups)
        f.propose_and_review()
        self.assertTrue(requeue(f.jobs,approved(f.jobs.path)[0],validate=lambda item:True))
        queued=f.jobs.get(f.ident)
        f.jobs.change(f.ident,'running','Processing',allowed=('queued',))
        attempt,contract=f.begin()
        consume(f.jobs,queued,contract,attempt=attempt)
        job=f.jobs.get(f.ident);steps=f.jobs.steps(f.ident);step=steps[0]
        plan=json.dumps({'path':step['path'],'description':step['description']},ensure_ascii=False)
        source='owner = None\n'
        f.store.review(attempt,'plan',plan,fixture_receipt(f.original,plan))
        f.store.review(attempt,'code',source,fixture_receipt(f.original,source))
        f.store.seal(attempt,source)
        lease=f.graph.begin_action(job,steps,'write',f"file:{step['id']}")
        f.store.commit(attempt,job,steps,step,f.original,[],f.grants,source,lease,enabled=True)
        (f.project/step['path']).write_bytes(source.encode())
        saved=record_file(f.grants,job,steps,step,enabled=True)
        f.graph.record_artifact(job,steps,step,saved['sha256'])
        f.store.saved(attempt,f.ident,saved['sha256'])
        f.graph.finish_action(lease,f.ident,'saved')
        f.jobs.set_step(step['id'],'saved','Source saved')
        f.jobs.change(f.ident,'waiting_verification','Awaiting tests')
        job=f.jobs.get(f.ident);steps=f.jobs.steps(f.ident)
        cmd=[sys.executable,'-m','unittest','discover','-v']
        scope={'job_id':f.ident,'project':str(f.project),'protected':[step['path']]}
        before=capture(scope)
        execution={'regression_scope':scope,'regression_before':before,'regression_after':before,
                   'argv':cmd,'lines':['Test failed'],'truncated':False}
        self.assertTrue(f.graph.ready_to_test(job,steps,cmd))
        lease=f.graph.begin_action(job,steps,'test','verify')
        f.graph.finish_action(lease,f.ident,'failed')
        f.graph.test_finished(job,steps,False,assurance='failed',lease=lease,execution=execution,exit_code=1)
        packet=choose(f.jobs.path,'sentinel')
        result=packet['corrections'][0]['retry_outcome']
        self.assertEqual(result['project_test']['status'],'not_accepted')
        self.assertEqual(result['project_test']['exit_code'],1)
        self.assertFalse(result['project_test']['correction_proven'])
        self.assertIn('Historical project test of matching artifact',evidence(f.jobs.path,packet))
        # New source bytes invalidate attribution to the old correction.
        (f.project/step['path']).write_bytes(b'owner = 42\n')
        from deepthort_local.project_authority import _sha
        f.graph.record_repaired_artifact(job,steps,step,_sha(f.project/step['path']))
        fresh=choose(f.jobs.path,'sentinel')
        self.assertEqual(fresh['corrections'][0]['retry_outcome']['status'],'saved_receipt_no_longer_matches')
        self.assertIsNone(fresh['corrections'][0]['retry_outcome']['project_test'])
        self.assertIsNone(finish(f.jobs.path,'sentinel',packet,response()))

    def test_admitted_worker_choice_is_durable_and_scope_bound(self):
        from tests.test_corrective_coordination_v50 import CorrectiveCoordinationTests
        from deepthort_local.workflow_attention import evidence
        from deepthort_local.job_queue import JobStore
        from deepthort_local.project_assignments import ProjectAssignments
        f=CorrectiveCoordinationTests();f.setUp();self.addCleanup(f.doCleanups)
        old=choose(f.jobs.path,'sentinel')
        decision={'step_id':f.step['id'],'reason':'Owner interface must precede integration','origin':'implementation'}
        attempt,contract=f.store.begin(f.jobs.get(f.ident),f.jobs.steps(f.ident),f.step,
            f.original,[],f.grants,enabled=True,selection=decision)
        self.assertIsNone(finish(f.jobs.path,'sentinel',old,response()))
        from deepthort_local.development_cycle import DevelopmentCycleStore
        from deepthort_local.interrupted_build import resume_interrupted
        from deepthort_local.source_checkpoints import SourceCheckpoints
        checkpoints=SourceCheckpoints(f.root/'source-checkpoints')
        checkpoints.capture(f.jobs.get(f.ident),f.jobs.steps(f.ident),'approval_baseline',baseline=True)
        cycles=DevelopmentCycleStore(f.root/'cycles.sqlite3')
        reopened=JobStore(f.jobs.path)
        ProjectAssignments(f.graph)
        # The real restart hold requires an explicit, scoped owner choice
        # and matching on-disk evidence. Generic queue Resume must not bypass it.
        self.assertEqual(reopened.get(f.ident)['state'],'paused')
        self.assertTrue(reopened.restart_choice_pending(f.ident))
        self.assertIsNone(choose(reopened.path,'sentinel'))
        self.assertFalse(reopened.resume(f.ident))
        self.assertIsNone(resume_interrupted(reopened,f.graph,checkpoints,cycles,f.grants,enabled=True))
        receipt=resume_interrupted(reopened,f.graph,checkpoints,cycles,f.grants,
                                   enabled=True,owner_choice=f.ident)
        self.assertEqual(receipt,{'job_id':f.ident,'saved':0,'planned':1})
        # The desktop clears the choice receipt only after recovery succeeds.
        reopened.clear_restart_choice(f.ident)
        self.assertFalse(reopened.restart_choice_pending(f.ident))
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
