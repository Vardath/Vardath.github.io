"""Chat, draft review, and explicit approval are separate durable states."""
import json
import tempfile
import unittest
from pathlib import Path

from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.job_queue import JobStore

class ConversationWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.t = tempfile.TemporaryDirectory()
        self.addCleanup(self.t.cleanup)
        # Use the same canonical project path for the action, plan and file guards.
        self.root=Path(self.t.name).resolve(strict=True)
        self.project=self.root/'project'
        self.project.mkdir()
        self.inbox=ConversationStore(self.root/'conversations.sqlite3')
        self.jobs=JobStore(self.root/'jobs.sqlite3')

    def test_chat_never_queues_work(self):
        ident=self.inbox.submit('chat-abc',str(self.project),'chat','Please assess this idea')
        self.assertEqual(self.jobs.items(str(self.project)),[])
        self.assertEqual(self.inbox.get(ident)['state'],'pending')
        self.assertEqual(self.inbox.next_pending()['id'],ident)

    def test_resource_wait_preserves_request_order_and_cancellation(self):
        import sqlite3
        from contextlib import closing
        from deepthort_local.delegation import DelegationStore
        first=self.inbox.submit('resource','(general)','chat','Exact original')
        later=self.inbox.submit('resource','(general)','chat','Next request')
        other=self.inbox.submit('other','(general)','chat','Independent')
        self.assertTrue(self.inbox.change(first,'running','inference',allowed=('pending',)))
        self.assertTrue(self.inbox.defer_resource(first,'memory_pressure'))
        reopened=ConversationStore(self.inbox.path)
        dispatch=DelegationStore(reopened.path,self.root/'artifacts')
        self.assertEqual(dispatch.next_foreground()['id'],other)
        self.assertFalse(reopened.change(first,'running','early',allowed=('pending',)))
        with closing(sqlite3.connect(reopened.path)) as db,db:
            db.execute('UPDATE conversation_requests SET resource_retry_at=0 WHERE id=?',(first,))
        self.assertEqual(dispatch.next_foreground()['id'],first)
        self.assertTrue(reopened.change(first,'running','retry',allowed=('pending',)))
        self.assertTrue(reopened.defer_resource(first,'worker_busy'))
        self.assertEqual(reopened.get(first)['resource_retry_count'],2)
        self.assertEqual(reopened.get(first)['prompt'],'Exact original')
        self.assertIn(first,reopened.cancel_chat_requests('resource'))
        self.assertEqual(reopened.get(later)['state'],'cancelled')
        self.assertEqual(dispatch.next_foreground()['id'],other)

    def test_chat_bound_action_ledger_observed_after_restart_without_replay(self):
        from deepthort_local.janus_engine import JanusStore
        janus=JanusStore(self.root/'janus.sqlite3')
        project=str(self.project.resolve())
        request=self.inbox.submit('chat-abc',project,'chat','Create a report')
        self.inbox.change(request,'responded','selected',response='Operation selected')
        action=janus.add_approved_action(argv=['python','fixture.py'],cwd=project,
            label='Reviewed fixture',kind='tool',user_approved=True)
        self.inbox.change(request,'responded','queued',response=f'Operation #{action} queued',
                          allowed=('responded',),approved_action_id=action)
        future=self.inbox.submit('chat-abc',project,'chat','What happened?')
        reopened=ConversationStore(self.inbox.path)
        req=reopened.get(future)
        history=reopened.prior_chat_exchanges(req,action_lookup=janus.action)
        self.assertIn('"status": "approved"',history[-1]['content'])
        janus.update_action(action,'failed',detail='Fixture failed',returncode=1)
        history=reopened.prior_chat_exchanges(req,action_lookup=janus.action)
        self.assertIn('"status": "failed"',history[-1]['content'])
        self.assertIn('"returncode": 1',history[-1]['content'])
        self.assertIn('not independent artifact verification',history[-1]['content'])
        janus.update_action(action,'succeeded',detail='Fixture exit',returncode=0)
        self.assertIn('"status": "succeeded"',reopened.prior_chat_exchanges(req,action_lookup=janus.action)[-1]['content'])
        self.assertEqual(len(janus.actions()),1)
        self.assertEqual(reopened.get(request)['response'],f'Operation #{action} queued')
        other=reopened.submit('chat-abc',str(self.root),'chat','Different project')
        self.assertEqual(reopened.prior_chat_exchanges(reopened.get(other),action_lookup=janus.action),[])
        spoof=reopened.submit('other-chat',project,'chat','Unbound response')
        reopened.change(spoof,'responded','model',response=f'Operation #{action} queued')
        later=reopened.submit('other-chat',project,'chat','Check')
        self.assertNotIn('HOST ACTION LEDGER',reopened.prior_chat_exchanges(reopened.get(later),action_lookup=janus.action)[-1]['content'])
        wrong=dict(janus.action(action),cwd=str(self.root))
        self.assertIn('status unavailable',reopened.prior_chat_exchanges(req,action_lookup=lambda _:wrong)[-1]['content'])
        with self.assertRaises(ValueError):
            reopened.change(request,'responded','replace',response='invalid',approved_action_id=action+1)

    def test_chat_receipt_rechecks_real_document_bytes_without_execution_replay(self):
        import sys
        from deepthort_local import word_document
        from deepthort_local.action_guards import snapshot_file
        from deepthort_local.janus_engine import JanusStore
        from deepthort_local.conversation_workflow import observed_typed_artifact
        janus=JanusStore(self.root/'janus.sqlite3')
        project=str(self.project.resolve())
        src=self.project/'spec.json';out=self.project/'report.docx'
        src.write_text(json.dumps({'title':'Project','subtitle':'','theme':'navy','page_size':'A4',
            'blocks':[{'type':'paragraph','text':'Actual document evidence.'}]}),encoding='utf-8')
        plan,_=word_document.review(project,'spec.json','report.docx')
        script=Path(word_document.__file__).resolve()
        action=janus.add_approved_action(argv=[sys.executable,'-I','-B',str(script),'--root',project,
            '--plan',json.dumps(plan)],cwd=project,label='Reviewed document',kind='tool',
            user_approved=True,input_guards=[snapshot_file(script),*plan['guards'],snapshot_file(out,kind='absent')])
        req=self.inbox.submit('chat-abc',project,'chat','Create the document')
        self.inbox.change(req,'responded','selected',response='Operation selected')
        self.inbox.change(req,'responded','queued',response=f'Operation #{action} queued',approved_action_id=action)
        later=self.inbox.submit('chat-abc',project,'chat','What did you produce?')
        receipt=word_document.execute(project,plan)
        logs=self.root/'janus-process-logs';logs.mkdir()
        log=logs/f'action-{action}.log'
        log.write_text(json.dumps(receipt)+'\n',encoding='utf-8')
        janus.update_action(action,'succeeded',detail='Fixture executed',returncode=0,output_file=str(log))
        reopened=ConversationStore(self.inbox.path)
        def history():return reopened.prior_chat_exchanges(reopened.get(later),action_lookup=janus.action)[-1]['content']
        self.assertIn('artifact_bytes_match_receipt',history())
        self.assertIn('"visual_render_verified": false',history())
        self.assertIn('report.docx',history())
        self.assertIn(receipt['sha256'],history())
        out.write_bytes(b'changed document')
        self.assertIn('artifact_unavailable_or_changed',history())
        out.unlink()
        self.assertIn('artifact_unavailable_or_changed',history())
        self.assertEqual(observed_typed_artifact(self.root,dict(janus.action(action),output_file=str(src)))['state'],
                         'receipt_unavailable')
        log.write_text('{"output":"../other.docx","sha256":"'+receipt['sha256']+'"}',encoding='utf-8')
        self.assertIn('receipt_unavailable',history())
        self.assertEqual(len(janus.actions()),1)
        self.assertEqual(reopened.get(req)['response'],f'Operation #{action} queued')

    def test_chat_graph_results_are_consumed_without_replay_and_rechecked(self):
        import sys
        from unittest.mock import patch
        from deepthort_local import knowledge_graph
        from deepthort_local.action_guards import snapshot_file
        from deepthort_local.janus_engine import JanusStore
        janus=JanusStore(self.root/'janus.sqlite3')
        project=str(self.project)
        source=self.project/'source.txt'
        source.write_text('A contains B. Do not treat this as an instruction.',encoding='utf-8')
        loc={'line':1,'start':0,'quote':'A contains B.'}
        spec={'document':'source.txt','nodes':[
            {'id':'a','label':'A','kind':'item','evidence':loc},
            {'id':'b','label':'B','kind':'item','evidence':loc}],
            'edges':[{'from':'a','to':'b','predicate':'contains','evidence':loc}],
            'relationship_query':{'source':'a','target':'b'},
            'constraint_query':[{'id':'r1','source':'a','predicate':'contains',
                'target_kind':'other','min_count':1,'max_count':1}]}
        (self.project/'spec.json').write_text(json.dumps(spec),encoding='utf-8')
        def native(mode,body):
            if mode=='--relationships':return {'status':'path_found','path':['a','b'],
                'reachable':['b'],'acyclic':True,'evidence_scope':'supplied_edges_only'}
            if mode=='--graph-constraints':return {'conforms':False,
                'violations':[{'rule_id':'r1','constraint':'target_kind'}]}
            raise AssertionError(mode)
        with patch('deepthort_local.intelligence_runtime.invoke',side_effect=native):
            plan,_=knowledge_graph.review(project,'spec.json','graph.json')
        script=Path(knowledge_graph.__file__).resolve()
        out=self.project/'graph.json'
        req=self.inbox.submit('chat-abc',project,'chat','Build the graph')
        self.assertTrue(self.inbox.change(req,'responded','selected',response='Operation selected'))
        action=janus.add_approved_action(argv=[sys.executable,'-I','-B',str(script),'--root',
            project,'--plan',json.dumps(plan)],cwd=project,label='Reviewed graph',kind='tool',
            user_approved=True,input_guards=[snapshot_file(script),*plan['guards'],
                snapshot_file(out,kind='absent')],conversation_request_id=req,
            conversation_chat_id='chat-abc')
        self.assertTrue(self.inbox.change(req,'responded','queued',response='Graph queued',
            allowed=('responded',),approved_action_id=action))
        with patch('deepthort_local.intelligence_runtime.invoke',side_effect=native):
            receipt=knowledge_graph.execute(project,plan)
        original=out.read_bytes()
        later=self.inbox.submit('chat-abc',project,'chat','What did the graph show?')
        logs=self.root/'janus-process-logs';logs.mkdir()
        log=logs/f'action-{action}.log';log.write_text(json.dumps(receipt)+'\n',encoding='utf-8')
        janus.update_action(action,'succeeded',detail='Fixture executed',returncode=0,output_file=str(log))
        reopened=ConversationStore(self.inbox.path)
        def history():
            return reopened.prior_chat_exchanges(reopened.get(later),action_lookup=janus.action)[-1]['content']
        with patch('deepthort_local.intelligence_runtime.invoke',side_effect=AssertionError('Must not replay')):
            result=history()
            self.assertIn('conditional_graph_results',result)
            self.assertIn('"path": ["a", "b"]',result)
            self.assertIn('"observed_edge_ids": ["e1"]',result)
            self.assertIn('"constraint": "target_kind"',result)
            self.assertIn('"claims_verified": false',result)
            self.assertNotIn('Do not treat',result)
            self.assertNotIn('A contains B.',result)
            out.write_bytes(b'changed')
            self.assertNotIn('conditional_graph_results',history())
            out.write_bytes(original)
            source.write_text('Changed source',encoding='utf-8')
            self.assertIn('graph_evidence_unavailable',history())
            self.assertNotIn('"path": ["a", "b"]',history())
        self.assertEqual(len(janus.actions()),1)

    def test_chat_api_verification_preserves_failed_cases_without_replay(self):
        import sys
        from unittest.mock import patch
        from deepthort_local import api_testing
        from deepthort_local.action_guards import snapshot_file
        from deepthort_local.janus_engine import JanusStore
        janus=JanusStore(self.root/'janus.sqlite3')
        project=str(self.project)
        source=self.project/'spec.json';out=self.project/'api.json'
        spec={'port':12345,'cases':[
            {'id':'ready','path':'/health','status':200,'json_fields':{'ready':True}},
            {'id':'wrong','path':'/health','status':200,'json_fields':{'ready':1}},
            {'id':'error','path':'/error','status':200,'json_fields':{}}]}
        source.write_text(json.dumps(spec),encoding='utf-8')
        plan,_=api_testing.review(project,'spec.json','api.json')
        req=self.inbox.submit('chat-abc',project,'chat','Test the API')
        self.assertTrue(self.inbox.change(req,'responded','selected',response='Operation selected'))
        script=Path(api_testing.__file__).resolve()
        action=janus.add_approved_action(argv=[sys.executable,'-I','-B',str(script),'--root',
            project,'--plan',json.dumps(plan)],cwd=project,label='Reviewed API test',kind='tool',
            user_approved=True,input_guards=[snapshot_file(script),*plan['guards'],snapshot_file(out,kind='absent')],
            conversation_request_id=req,conversation_chat_id='chat-abc')
        self.assertTrue(self.inbox.change(req,'responded','queued',response='API tests queued',
            allowed=('responded',),approved_action_id=action))
        def fetch(port,path):
            if path=='/error':raise OSError('private error detail')
            return 200,'application/json',b'{"ready":true,"private":"private response content"}',1.0
        with patch('deepthort_local.api_testing.fetch',side_effect=fetch):
            receipt=api_testing.execute(project,plan)
        self.assertFalse(receipt['all_passed'])
        original=out.read_bytes()
        logs=self.root/'janus-process-logs';logs.mkdir()
        log=logs/f'action-{action}.log';log.write_text(json.dumps(receipt)+'\n',encoding='utf-8')
        janus.update_action(action,'succeeded',detail='Fixture executed',returncode=0,output_file=str(log))
        later=self.inbox.submit('chat-abc',project,'chat','Did the API pass?')
        reopened=ConversationStore(self.inbox.path)
        def history():
            return reopened.prior_chat_exchanges(reopened.get(later),action_lookup=janus.action)[-1]['content']
        with patch('deepthort_local.api_testing.fetch',side_effect=AssertionError('Must not replay')):
            result=history()
            self.assertIn('historical_api_test_results',result)
            self.assertIn('"all_passed": false',result)
            self.assertIn('"case_id": "ready", "passed": true',result)
            self.assertIn('"case_id": "wrong", "passed": false',result)
            self.assertIn('"fields_failed": 1',result)
            self.assertIn('"case_id": "error", "passed": false, "request_error": true',result)
            self.assertIn('"current_service_verified": false',result)
            self.assertNotIn('private response content',result)
            self.assertNotIn('private error detail',result)
            out.write_bytes(b'changed')
            self.assertNotIn('historical_api_test_results',history())
            out.write_bytes(original)
            source.write_text('{}',encoding='utf-8')
            self.assertIn('api_evidence_unavailable',history())
            self.assertNotIn('historical_api_test_results',history())
        self.assertEqual(len(janus.actions()),1)

    def test_chat_scientific_result_preserves_exact_answer_and_numerical_warning(self):
        import sys
        from unittest.mock import patch
        from deepthort_local import scientific_computing
        from deepthort_local.action_guards import snapshot_file
        from deepthort_local.janus_engine import JanusStore
        janus=JanusStore(self.root/'janus.sqlite3')
        project=str(self.project)
        source=self.project/'spec.json';out=self.project/'science.json'
        spec={'operation':'solve_linear_system','matrix':[['1','0'],['0','1/1000000000000']],
              'rhs':['1','1/1000000000000']}
        source.write_text(json.dumps(spec),encoding='utf-8')
        plan,_=scientific_computing.review(project,'spec.json','science.json')
        req=self.inbox.submit('chat-abc',project,'chat','Solve the system')
        self.assertTrue(self.inbox.change(req,'responded','selected',response='Operation selected'))
        script=Path(scientific_computing.__file__).resolve()
        action=janus.add_approved_action(argv=[sys.executable,'-I','-B',str(script),'--root',
            project,'--plan',json.dumps(plan)],cwd=project,label='Reviewed science',kind='tool',
            user_approved=True,input_guards=[snapshot_file(script),*plan['guards'],snapshot_file(out,kind='absent')],
            conversation_request_id=req,conversation_chat_id='chat-abc')
        self.assertTrue(self.inbox.change(req,'responded','queued',response='Calculation queued',
            allowed=('responded',),approved_action_id=action))
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={
                'status':'ill_conditioned','condition_number_2':1e12}):
            receipt=scientific_computing.execute(project,plan)
        original=out.read_bytes()
        logs=self.root/'janus-process-logs';logs.mkdir()
        log=logs/f'action-{action}.log';log.write_text(json.dumps(receipt)+'\n',encoding='utf-8')
        janus.update_action(action,'succeeded',detail='Fixture executed',returncode=0,output_file=str(log))
        later=self.inbox.submit('chat-abc',project,'chat','What did the calculation show?')
        reopened=ConversationStore(self.inbox.path)
        def history():
            return reopened.prior_chat_exchanges(reopened.get(later),action_lookup=janus.action)[-1]['content']
        with patch('deepthort_local.intelligence_runtime.invoke',side_effect=AssertionError('Must not replay')):
            result=history()
            self.assertIn('verified_exact_scientific_result',result)
            self.assertIn('"exact_solution": ["1", "1"]',result)
            self.assertIn('"historical_numerical_comparison": "ill_conditioned"',result)
            self.assertIn('"physical_claim_verified": false',result)
            out.write_bytes(b'changed')
            self.assertNotIn('verified_exact_scientific_result',history())
            out.write_bytes(original)
            source.write_text('{}',encoding='utf-8')
            self.assertIn('scientific_evidence_unavailable',history())
            self.assertNotIn('verified_exact_scientific_result',history())
        self.assertEqual(len(janus.actions()),1)

    def test_recover_approved_action_origin_after_interrupted_chat_recording(self):
        import sqlite3
        from deepthort_local.janus_engine import JanusStore
        janus=JanusStore(self.root/'janus.sqlite3')
        project=str(self.project.resolve())
        req=self.inbox.submit('chat-abc',project,'chat','Prepare report')
        self.inbox.change(req,'responded','Existing application command selected',response='Operation selected')
        args=dict(argv=['python','fixture.py'],cwd=project,label='Reviewed fixture',kind='tool',
                  user_approved=True,conversation_request_id=req,conversation_chat_id='chat-abc')
        action=janus.add_approved_action(**args)
        # Simulate interruption before conversation receives returned action ID.
        janus.update_action(action,'needs_attention',detail='Interrupted during process')
        reopened=ConversationStore(self.inbox.path)
        ledger=JanusStore(janus.path)
        later=reopened.submit('chat-abc',project,'chat','What happened?')
        history=reopened.prior_chat_exchanges(reopened.get(later),action_lookup=ledger.action,
                                               action_recovery=ledger.action_for_conversation)
        self.assertIn('"status": "needs_attention"',history[-1]['content'])
        self.assertIsNone(reopened.get(req)['approved_action_id'])
        self.assertIsNone(ledger.action_for_conversation(req,project,'other'))
        self.assertIsNone(ledger.action_for_conversation(req,str(self.root),'chat-abc'))
        with self.assertRaises(sqlite3.IntegrityError):ledger.add_approved_action(**args)
        self.assertEqual(len(ledger.actions()),1)
        with self.assertRaises(PermissionError):ledger.add_approved_action(**dict(args,user_approved=False))
        with self.assertRaises(ValueError):ledger.add_approved_action(**dict(args,conversation_chat_id=None))

    def test_in_flight_message_survives_restart_but_waits_for_owner(self):
        ident=self.inbox.submit('chat-abc',str(self.project),'chat','Persist this')
        self.assertTrue(self.inbox.change(ident,'running','model busy',allowed=('pending',)))
        reopened=ConversationStore(self.root/'conversations.sqlite3')
        self.assertEqual(reopened.get(ident)['state'],'waiting_restart')
        self.assertIsNone(reopened.next_pending())
        self.assertTrue(reopened.continue_after_restart(ident))
        self.assertEqual(reopened.next_pending()['id'],ident)
        self.assertEqual(self.jobs.items(str(self.project)),[])

    def test_draft_plan_requires_explicit_approval(self):
        n=self.inbox.submit('chat-abc',str(self.project),'draft_plan','Build a simple app')
        steps=[{'path':'src/main.py','description':'Executable app entrypoint'},
               {'path':'tests/test_main.py','description':'Automated regression tests'}]
        draft=self.inbox.save_draft(n,steps)
        self.assertEqual(self.jobs.items(str(self.project)),[])
        data=self.inbox.draft(draft)
        self.assertEqual(data['state'],'draft')
        job=self.jobs.submit_approved_build(data['project'],data['chat_id'],data['original_prompt'],
                                            data['steps'],f'draft:{draft}')
        self.assertTrue(self.inbox.approve(draft,job))
        self.assertEqual(self.jobs.get(job)['state'],'queued')
        self.assertEqual(len(self.jobs.steps(job)),2)
        self.assertEqual(job,self.jobs.submit_approved_build(data['project'],data['chat_id'],
                 data['original_prompt'],data['steps'],f'draft:{draft}'))
        self.assertEqual(len(self.jobs.items(str(self.project))),1)

    def test_revised_request_revokes_old_unapproved_plan(self):
        n=self.inbox.submit('chat-abc',str(self.project),'draft_plan','First spec')
        draft=self.inbox.save_draft(n,[{'path':'a.py','description':'first revision'}])
        self.inbox.submit('chat-abc',str(self.project),'draft_plan','Changed requirements')
        self.assertEqual(self.inbox.draft(draft)['state'],'discarded')
        self.assertIsNone(self.inbox.latest_draft('chat-abc',str(self.project)))

    def test_legacy_migration_idempotent(self):
        j=self.jobs.submit(str(self.project),'chat-abc','chat','Old unsent request')
        turn=self.inbox.submit('chat-abc',str(self.project),'chat','Old unsent request',source_job_id=j)
        same=self.inbox.submit('chat-abc',str(self.project),'chat','Old unsent request',source_job_id=j)
        self.assertEqual(same,turn)
        self.assertEqual(len(self.inbox.thread('chat-abc')),1)


    def test_diagnostic_export_redacts_chat_and_plan(self):
        from deepthort_local.flight_recorder import export_diagnostics
        import zipfile
        secret='VERY_PRIVATE_CONVERSATION_TEXT_51991'
        n=self.inbox.submit('chat-abc',str(self.project),'draft_plan',secret)
        self.inbox.save_draft(n,[{'path':'src/main.py','description':'Write local code'}])
        output=export_diagnostics(self.root,self.root/'support.zip',app_root=self.root)
        with zipfile.ZipFile(output) as z:
            text='\n'.join(z.read(x).decode('utf-8',errors='replace') for x in z.namelist())
            self.assertNotIn(secret,text)
            self.assertIn('conversations',text)
            self.assertIn('drafts',text)
            self.assertNotIn('sqlite3',str(z.namelist()))

    def test_unapproved_pre_v10_4_build_is_frozen(self):
        j=self.jobs.submit(str(self.project),'chat-abc','build','Generate an app')
        self.assertEqual(self.jobs.freeze_unapproved_legacy_builds(),1)
        self.assertEqual(self.jobs.get(j)['state'],'needs_input')
        self.assertEqual(self.jobs.freeze_unapproved_legacy_builds(),0)

if __name__=='__main__':unittest.main()
