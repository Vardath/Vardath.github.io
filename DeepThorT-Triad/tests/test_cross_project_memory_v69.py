"""V69: cross-project history is labelled and never promoted to authority."""
import json
import tempfile
import unittest
from pathlib import Path
from contextlib import closing
import sqlite3
from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.conversation_memory import run_once,advice,indexed_advice,_packet
from deepthort_local.specification_library import SpecificationIndex,sha
from deepthort_local.memory_governor import fit
from deepthort_local.memory_observer import ADVISORY_HEADER

class CrossProjectMemoryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.jobs=self.root/'jobs.sqlite3'
        self.chats=ConversationStore(self.root/'conversations.sqlite3')
        self.source=self.chats.submit('old','older','draft_plan','Preserve serialized vessel ownership using a regression test.')
        self.chats.change(self.source,'responded','Historical plan',response='Assistant claim is not evidence')
        self.ident=self.chats.submit('new','newer','draft_plan','Implement serialized vessel ownership with regression tests.')
    def select(self,key,prompt,tokens):
        return json.dumps({'keep':['X'+str(self.source)],'reason':'Transferable ownership regression test'})
    def test_cross_project_selected_and_labelled(self):
        for _ in range(4):
            run_once(self.jobs,self.select)
        req=self.chats.get(self.ident)
        result=advice(self.jobs,req)
        self.assertIn('cross_project_example_not_requirement',result)
        self.assertIn('serialized vessel ownership',result)
        self.assertNotIn('Assistant claim',result)
        with closing(sqlite3.connect(self.chats.path)) as db,db:
            db.execute('UPDATE conversation_requests SET prompt=? WHERE id=?',('Changed historical text',self.source))
        self.assertEqual(advice(self.jobs,req),'')
    def test_indexed_section_recall_and_bounded_fit(self):
        original='Unrelated background information. '*110+'\nImplement serialized vessel ownership with regression tests.'
        ident=self.chats.submit('new','newer','draft_plan',original)
        index=SpecificationIndex(self.root/'specification_index.sqlite3')
        index.index(ident,original)
        with closing(sqlite3.connect(index.path)) as db,db:
            db.execute("UPDATE specification_sections SET steps_json='[]' WHERE request_id=? AND ordinal=0",(ident,))
        row=index.next_section(ident,original)
        self.assertIsNotNone(row)
        packet=_packet(self.jobs,ident)
        self.assertEqual(packet['section_sha'],row['sha256'])
        for _ in range(4):run_once(self.jobs,self.select)
        req=self.chats.get(ident)
        scoped=ADVISORY_HEADER+json.dumps({'id':'local','observation':'Historical scoped test'})+'\n'
        context=indexed_advice(self.jobs,req,row['text'],scoped,budget=600)
        self.assertIn('cross_project_example_not_requirement',context)
        self.assertIn('Historical scoped test',context)
        self.assertEqual(fit(context,600),context)
        self.assertEqual(indexed_advice(self.jobs,req,'invented section'), '')
        self.assertEqual(indexed_advice(self.jobs,req,row['text'],budget=10),'')
        self.assertEqual(fit(scoped,600),scoped)
    def test_recall_deeper_exact_historical_excerpt(self):
        from deepthort_local.conversation_memory import _candidates, _scope
        historical='Unrelated background. '*40+'Preserve serialized vessel ownership using a regression test.'
        with closing(sqlite3.connect(self.chats.path)) as db,db:
            db.execute('UPDATE conversation_requests SET prompt=? WHERE id=?',(historical,self.source))
        row=_scope(self.jobs,self.ident)
        candidate=next(x for x in _candidates(self.jobs,row) if x['id']=='X'+str(self.source))
        self.assertGreater(candidate['source_offset'],0)
        start=candidate['source_offset']
        self.assertEqual(candidate['observation'],historical[start:start+400])
        for _ in range(4):run_once(self.jobs,self.select)
        self.assertIn('serialized vessel ownership',advice(self.jobs,self.chats.get(self.ident),budget=1000))
        with closing(sqlite3.connect(self.chats.path)) as db,db:
            db.execute('UPDATE conversation_requests SET prompt=? WHERE id=?',
                       (historical.replace('serialized vessel ownership','different unrelated subject'),self.source))
        self.assertEqual(advice(self.jobs,self.chats.get(self.ident),budget=1000),'')
    def test_cross_excerpt_bounds_and_ties(self):
        from deepthort_local.conversation_memory import _cross_excerpt, CROSS_SOURCE_CHARS
        words={'vessel','ownership'}
        hit=_cross_excerpt('x'*CROSS_SOURCE_CHARS+' vessel ownership',words)
        self.assertIsNotNone(hit)
        self.assertIn('vessel ownership',hit[2])
        self.assertEqual(_cross_excerpt('vessel ownership '+'x '*300+' vessel ownership',words)[1],0)
    def test_verified_example_uses_completed_bound_named_test_not_user_claim(self):
        import sys
        import subprocess
        from deepthort_local.job_queue import JobStore
        from deepthort_local.task_graph import TaskGraphStore
        from deepthort_local.regression_guard import capture
        from deepthort_local.test_execution_trace import build_trace,receipt
        from deepthort_local.semantic_reconciliation import capture_verified_sources
        from deepthort_local.verification_evidence import assess_verification,attach_verification
        from deepthort_local.diagnostic_evidence import save_snapshot
        from deepthort_local.conversation_memory import _verified_example,_candidates,_scope
        old=self.root/'old';new=self.root/'new';old.mkdir();new.mkdir()
        jobs=JobStore(self.jobs)
        original='REQ-1. Vessel ownership survives serialization.'
        req=self.chats.submit('old-evidence',str(old),'draft_plan',original)
        plan=[{'path':'ownership.py','description':'Serialize and restore vessel ownership'},
              {'path':'test_ownership.py','description':'Test vessel ownership; verifies: REQ-1'}]
        draft=self.chats.save_draft(req,plan)
        self.chats.change(req,'responded','Draft ready',response='Plan ready')
        ident=jobs.submit_approved_build(str(old),'old-evidence',original,plan,'draft:'+str(draft))
        self.assertTrue(self.chats.approve(draft,ident))
        job=jobs.get(ident);steps=jobs.steps(ident)
        graph=TaskGraphStore(self.root/'task-graph.sqlite3');graph.create(job,steps)
        file=old/'test_ownership.py'
        (old/'ownership.py').write_text('import json\ndef restore_owner(vessel):\n    return json.loads(json.dumps(vessel))["owner"]\n',encoding='utf-8')
        file.write_text('import unittest\nfrom ownership import restore_owner\nclass TestVessel(unittest.TestCase):\n    def test_vessel_ownership(self):\n        self.assertEqual(restore_owner({"owner":"player"}),"player")\n',encoding='utf-8')
        scope={'job_id':ident,'project':str(old),'protected':['ownership.py','test_ownership.py']}
        hashes=capture(scope)
        for step in steps:
            graph.record_artifact(job,steps,step,hashes[step['path']])
            jobs.set_step(step['id'],'saved','Saved approved source')
        steps=jobs.steps(ident)
        jobs.change(ident,'waiting_verification','Verification')
        job=jobs.get(ident)
        argv=[sys.executable,'-m','unittest','discover','-v']
        self.assertTrue(graph.ready_to_test(job,steps,argv))
        lease=graph.begin_action(job,steps,'test','verify')
        run=subprocess.run(argv,cwd=old,capture_output=True,text=True,timeout=10)
        lines=(run.stdout+run.stderr).splitlines()
        execution={'argv':argv,'regression_scope':scope,'regression_before':hashes,
                   'regression_after':capture(scope),'lines':lines,'truncated':False}
        trace=build_trace(job,steps,original,execution,run.returncode)
        check=assess_verification(argv,run.returncode,lines)
        self.assertTrue(check['accepted'])
        check['named_tests']=receipt(trace,check,argv)
        snap=attach_verification(capture_verified_sources(old,steps),check,argv)
        self.assertTrue(save_snapshot(self.root/'test-execution-traces'/f'job-{ident}.json',trace))
        graph.finish_action(lease,ident,'passed')
        graph.test_finished(job,steps,True,source_evidence=snap,assurance='python_tests_passed',lease=lease,execution=execution,exit_code=0,named_trace=trace)
        jobs.change(ident,'complete','Verified',result=json.dumps(snap))
        request=self.chats.submit('new-evidence',str(new),'draft_plan','Implement vessel ownership regression test.')
        row=_scope(self.jobs,request)
        candidates=_candidates(self.jobs,row)
        item=next(x for x in candidates if x['id']=='V'+str(ident))
        self.assertEqual(item['kind'],'cross_project_test_observation')
        self.assertIn('test_vessel_ownership',item['observation'])
        self.assertEqual(_verified_example(self.jobs,ident,row,expected=item),item)
        def select(key,prompt,tokens):
            offered=json.loads(prompt.split('CANDIDATES: ')[1])
            return json.dumps({'keep':[x['id'] for x in offered if x['id']==item['id']],'reason':'Historical technical test'})
        for _ in range(8):run_once(self.jobs,select)
        self.assertIn('historical_test_observation_not_current_proof',advice(self.jobs,self.chats.get(request)))
        # Real approved target: independent production recall, durable report,
        # foreground consumption by both roles, and no foreign source rescan.
        from deepthort_local.memory_duty import MemoryDuty,observe_memory_duties
        from deepthort_local.memory_governor import retrieve,evidence_eligible
        from deepthort_local.memory_observer import MemoryObserver
        from unittest.mock import patch
        target_prompt=row['prompt']
        target_plan=[{'path':'ownership.py','description':'Implement vessel ownership regression test'}]
        target_draft=self.chats.save_draft(request,target_plan)
        self.chats.change(request,'responded','Draft ready',response='Plan ready')
        target_job=jobs.submit_approved_build(str(new),'new-evidence',target_prompt,target_plan,'draft:'+str(target_draft))
        self.assertTrue(self.chats.approve(target_draft,target_job))
        duty=MemoryDuty(self.jobs,lambda job:(request,target_prompt))
        packet=next(p for p in duty.scan() if p['job_id']==target_job)
        args={k:packet[k] for k in ('project','chat_id','original','focus','job_id')}
        candidate=next(x for x in retrieve(self.jobs,**args) if x['id']==item['id'])
        self.assertTrue(evidence_eligible(candidate))
        self.assertFalse(any(x['id']==item['id'] for x in retrieve(self.jobs,**dict(args,focus='music playback'))))
        duty.complete(packet,[candidate])
        # An actual completed Sentinel review uses the foreign verified test;
        # selection alone is not enough to promote it.
        from deepthort_local.permanent_memory import assess_review_use,scoped_records,location
        from deepthort_local.memory_governor import HEADER,canonical
        from unittest.mock import Mock
        council=Mock()
        review_args=dict(**args,session='actual-use',memory=HEADER+canonical(candidate)+'\n',
            chunk='Implement ownership serialization regression',
            answer='ACCEPT\nHistorical ownership test informed the explicit regression check.',
            review_identity='example-use',portion=0)
        council._run.return_value='{"useful":[]}'
        self.assertEqual(assess_review_use(self.jobs,council,None,**review_args),0)
        self.assertFalse(location(self.jobs).exists())
        council._run.return_value=json.dumps({'useful':[dict(id=candidate['id'],
            review_quote='Historical ownership test informed the explicit regression check.',
            contribution='The named historical test informed ownership regression coverage.')]})
        self.assertEqual(assess_review_use(self.jobs,council,None,**review_args),1)
        self.assertEqual(assess_review_use(self.jobs,council,None,**review_args),0)
        from deepthort_local.task_memory import sha
        archived=list(scoped_records(self.jobs,str(new),'new-evidence',sha(target_prompt)))
        self.assertEqual(len(archived),1)
        self.assertEqual(archived[0]['observation'],candidate)
        with patch('deepthort_local.test_execution_trace.live_observation',side_effect=AssertionError('Foreign source rescan')):
            retained=retrieve(self.jobs,**args,read_only=True)
            self.assertIn(candidate,retained)
            self.assertIn(candidate['id'],retained.preferred_ids)
        self.assertFalse(retrieve(self.jobs,**dict(args,focus='music playback'),read_only=True).preferred_ids)
        obs=MemoryObserver(path=self.jobs,select=lambda *a:self.fail('Foreground inference'),available=lambda:False)
        obs.start_duty(duty)
        self.addCleanup(obs.close)
        with patch('deepthort_local.test_execution_trace.live_observation',side_effect=AssertionError('Foreign source rescan')):
            for role in ('implementation','sentinel'):
                self.assertIn('test_vessel_ownership',obs.advice(**args,recipient=role))
            self.assertTrue(observe_memory_duties(self.jobs,job_id=target_job)['reports'])
        self.assertFalse(obs.advice(**dict(args,focus='music playback')))
        file.write_text(file.read_text(encoding='utf-8')+'# Changed\n',encoding='utf-8')
        self.assertFalse(any(x['id']==item['id'] for x in _candidates(self.jobs,row)))
        with closing(sqlite3.connect(self.jobs)) as db,db:
            db.execute("UPDATE jobs SET result='{}' WHERE id=?",(ident,))
        self.assertEqual(advice(self.jobs,self.chats.get(request)),'')
        self.assertNotIn(candidate['id'],retrieve(self.jobs,**args,read_only=True).preferred_ids)
        self.assertEqual(obs.advice(**args,recipient='implementation'),'')
        self.assertFalse(observe_memory_duties(self.jobs,job_id=target_job)['reports'])
    def test_cross_scope_malformed_rows_fail_closed_and_sqlite_rows_work(self):
        from deepthort_local.conversation_memory import _cross_allowed,_candidates,_scope
        for row in ({},{'mode':'draft_plan'},{'project':'example'},
                    {'mode':'draft_plan','project':None},{'mode':'draft_plan','project':''},
                    {'mode':'draft_plan','project':'   '},{'mode':'draft_plan','project':' (general) '},
                    {'mode':'draft_plan','project':123},{'mode':'chat','project':'example'},None):
            self.assertIs(_cross_allowed(row),False)
        self.assertIs(_cross_allowed({'mode':'draft_plan','project':'example'}),True)
        with closing(sqlite3.connect(self.chats.path)) as db,db:
            db.row_factory=sqlite3.Row
            row=db.execute("SELECT 'draft_plan' AS mode,'example' AS project").fetchone()
            self.assertIs(_cross_allowed(row),True)
            self.assertIs(_cross_allowed(db.execute("SELECT 'draft_plan' AS mode").fetchone()),False)
            db.execute("UPDATE conversation_requests SET project=' ' WHERE id=?",(self.source,))
        candidates=_candidates(self.jobs,_scope(self.jobs,self.ident))
        self.assertFalse(any(x['id']=='X'+str(self.source) for x in candidates))
    def test_general_and_non_planning_scope_not_expanded(self):
        from deepthort_local.conversation_memory import _candidates,_scope
        for project,mode in [('(general)','draft_plan'),('new','chat')]:
            ident=self.chats.submit('different-chat',project,mode,'serialized vessel ownership regression')
            self.assertFalse(any(x['id'].startswith('X') for x in _candidates(self.jobs,_scope(self.jobs,ident))))
    def test_semantic_reranking_preserves_scope_slots_and_candidate_identity(self):
        from unittest.mock import patch
        from deepthort_local.memory_reranking import rerank
        items=[{'id':'C1','kind':'historical_user_statement','observation':'car engine'},
               {'id':'X2','kind':'cross_project_user_statement','observation':'orchard harvest'},
               {'id':'C3','kind':'historical_user_statement','observation':'automobile engine'},
               {'id':'X4','kind':'cross_project_user_statement','observation':'vehicle road'}]
        result={'documents':[{'id':'d'+str(i),'cosine_similarity':s} for i,s in enumerate([.1,.2,.8,.9])]}
        with patch('deepthort_local.memory_reranking.fit',return_value=result):
            ranked=rerank('engine',items)
        self.assertEqual([x['id'] for x in ranked],['C3','X4','C1','X2'])
        self.assertEqual([x['kind'] for x in ranked],[x['kind'] for x in items])
        self.assertEqual(items[0]['id'],'C1')
    def test_semantic_reranking_actual_corpus_and_fallback(self):
        from deepthort_local.memory_reranking import rerank
        items=[{'id':'C'+str(i),'kind':'historical_user_statement','observation':v}
               for i,v in enumerate(['apple fruit orchard harvest','car vehicle road engine',
                                     'pear fruit orchard harvest','automobile vehicle road engine'])]
        ranked=rerank('car vehicle engine',items)
        self.assertEqual({x['id'] for x in ranked},{x['id'] for x in items})
        self.assertIn(ranked[0]['id'],{'C1','C3'})
        self.assertEqual(rerank('unseenword',items),items)
        self.assertEqual(rerank('car',items[:3]),items[:3])
        self.assertEqual(rerank('car',[items[0]]*4),[items[0]]*4)
if __name__=='__main__':unittest.main()


