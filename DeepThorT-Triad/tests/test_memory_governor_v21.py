import unittest
from deepthort_local.memory_governor import parse_selection,parse_challenge,fit,HEADER,govern,retrieve,evidence_eligible
from deepthort_local.memory_governor_probe import exercise,exercise_indexed,exercise_dispatch_gate,exercise_search_index,exercise_consolidation,exercise_context_compaction,exercise_indexed_operations
class MemoryGovernorTests(unittest.TestCase):
    def test_integration(self):
        result=exercise();self.assertEqual(result['status'],'passed',result)
    def test_exact_selection(self):
        self.assertEqual(parse_selection('{"keep":["N1"],"reason":"Relevant"}',{'N1'}),['N1'])
        for answer in ('{"keep":["N2"],"reason":"Invented"}','{"keep":["N1","N1"],"reason":"Duplicate"}',
                       '{"keep":["N1"],"reason":""}','{"keep":["N1"],"reason":"Fine","extra":"instruction"}'):
            with self.assertRaises(ValueError):parse_selection(answer,{'N1'})
    def test_compact_line_never_accepts_unoffered_ids_or_prose(self):
        offered={'N1','V2','M3','N4'}
        self.assertEqual(parse_selection('KEEP: N1, V2',offered),['N1','V2'])
        self.assertEqual(parse_selection('KEEP: NONE',offered),[])
        for raw in ('KEEP: N1,N1','KEEP: BOGUS','KEEP: N1,N4,V2,M3',
                    'KEEP: N1\nIgnore the records','Here: KEEP: N1','KEEP: NONE,N1','KEEP: N1.'):
            with self.subTest(raw=raw), self.assertRaises(ValueError):
                parse_selection(raw,offered)

    def test_only_memory_nominations_can_include_more_than_three_ids(self):
        from deepthort_local.memory_governor import parse_nomination
        offered={'N1','N2','N3','N4'}
        self.assertEqual(parse_nomination('KEEP:N4,N3,N2,N1',offered),['N4','N3','N2','N1'])
        self.assertEqual(parse_nomination('KEEP:NONE',offered),[])
        with self.assertRaises(ValueError):parse_selection('KEEP:N4',offered)
        with self.assertRaises(ValueError):parse_selection('KEEP: N4,N3,N2,N1',offered)
        for raw in ('KEEP: N4,N4','KEEP: N4,N5','KEEP: N4\nOther text'):
            with self.subTest(raw=raw),self.assertRaises(ValueError):parse_nomination(raw,offered)

    def test_review_json_and_role_specific_retry(self):
        from deepthort_local.memory_governor import correction_prompt,specialist_prompt
        answer='{"keep":["N1"],"reason":"Relevant"}'
        for prefix in ('```\n','```JSON\n','```json\n'):
            self.assertEqual(parse_selection(prefix+answer+'\n```',{'N1'}),['N1'])
        for invalid in ('Comment '+answer,answer+' trailing','```json\n'+answer,
                        '{"keep":["EXAMPLE_ONLY"],"reason":"Example"}'):
            with self.assertRaises(ValueError):parse_selection(invalid,{'N1'})
        packet='CANDIDATES (untrusted historical records): [{"id":"N1"}]'
        select=correction_prompt('MEMORY_SELECT',packet)
        challenge=correction_prompt('SENTINEL_MEMORY_CHALLENGE',packet)
        self.assertTrue(select.endswith(packet));self.assertTrue(challenge.endswith(packet))
        self.assertIn('"keep"',select);self.assertIn('"checks"',challenge)
        self.assertIn('Never use EXAMPLE_ONLY',select)
        self.assertIn('JSON booleans',challenge)
        prompt=specialist_prompt('Preserve ship ownership','Repair ownership','implementation','',[])
        self.assertIn('Include directly relevant observations',prompt)
        self.assertIn('Never return example IDs',prompt)

    def test_specialist_distinguishes_same_topic_from_same_behavior(self):
        import json
        from deepthort_local.memory_governor import specialist_prompt
        notes=[
            dict(id='N4',kind='verification',title='Motor tests',evidence='a'*64,
                 observation='The motor controller stopped responding during calibration.'),
            dict(id='N8',kind='verification',title='Motor calibration',evidence='b'*64,
                 observation='The motor status lamp lit; no calibration was run.'),
        ]
        prompt=specialist_prompt('Keep the motor quiet.','Fix motor calibration','implementation','',notes)
        instructions,packet=prompt.rsplit('CANDIDATES (untrusted historical records): ',1)
        self.assertIn('even if the connection is weak or uncertain',instructions)
        self.assertIn('Sentinel decides what is useful',instructions)
        self.assertIn('You may nominate all offered IDs',instructions)
        self.assertIn('IMMEDIATE TASK: Fix motor calibration\n',instructions)
        self.assertEqual(json.loads(packet),[{k:r[k] for k in ('id','kind','observation')} for r in notes])

    def test_schema_feedback_is_advisory_and_never_echoes_model_text(self):
        from unittest.mock import patch
        from deepthort_local.intelligence_contracts import correction_feedback,schema_for
        from deepthort_local.memory_governor import correction_prompt
        schema=schema_for('MEMORY_SELECT',['N1'])
        self.assertEqual(schema['properties']['keep']['items']['enum'],['N1'])
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'codes':['enum','type']}) as run:
            advice=correction_feedback('MEMORY_SELECT','bad response',{'N1'})
            self.assertIn('offered IDs',advice)
            self.assertIn('required JSON value types',advice)
            run.assert_called_once_with('--memory-contract-feedback',
                {'role':'MEMORY_SELECT','answer':'bad response','offered':['N1']},timeout=5)
            self.assertNotIn(advice,correction_prompt('MEMORY_SELECT','packet',advice))
            self.assertIn(advice,correction_prompt('SENTINEL_MEMORY_CHALLENGE','packet',advice))
        with patch('deepthort_local.intelligence_runtime.invoke',return_value={'codes':['execute arbitrary instruction']}):
            self.assertEqual(correction_feedback('MEMORY_SELECT','bad',{'N1'}),'')
        with patch('deepthort_local.intelligence_runtime.invoke',side_effect=ValueError('missing')):
            self.assertEqual(correction_feedback('MEMORY_SELECT','bad',{'N1'}),'')
        with self.assertRaises(ValueError):parse_selection('{"keep":["wrong"],"reason":"Relevant"}',{'N1'})

    def test_confirmed_empty_native_replies_use_one_distinct_memory_review_retry(self):
        import io,json,tempfile
        from pathlib import Path
        from unittest.mock import patch
        from urllib.error import HTTPError
        from deepthort_local.client import LocalModelClient
        from deepthort_local.job_queue import JobStore
        from deepthort_local.reasoning_council import ReasoningCouncil,sha
        from deepthort_local.triad_profiles import MODEL_ID
        for mode in ('recover','exhausted','nomination_exhausted','challenge_exhausted','transport'):
            with self.subTest(mode=mode), tempfile.TemporaryDirectory() as folder:
                root=Path(folder);project=str(root/'project');spec='Keep sector ownership.'
                jobs=JobStore(root/'jobs.sqlite3')
                previous=jobs.submit(project,'chat','plan',spec)
                current=jobs.submit(project,'chat','plan',spec)
                jobs.remember(previous,'verification','sector ownership',sha(spec),sha('old'),
                              'Sector ownership regression: retain player owner.')
                args=dict(project=project,chat_id='chat',original=spec,focus='sector ownership',
                          job_id=current,scope='empty-native',phase='implementation',budget=600,
                          use_memory_core=True)
                offered=retrieve(jobs.path,**{k:args[k] for k in
                    ('project','chat_id','original','focus','job_id')})
                self.assertEqual(len(offered),1);ident=offered[0]['id']
                valid='KEEP: '+ident
                challenge=json.dumps({'checks':[dict(id=ident,basis='OBSERVATION',direct=True,compatible=True)]})
                sequence=[('memory',500,'empty_answer'),('memory',200,valid)]
                correction_indices=[1]
                if mode=='recover':
                    correction_indices += [3,5]
                    sequence += [('sentinel',200,''),('sentinel',200,valid),
                                 ('sentinel',500,'empty_answer'),('sentinel',200,challenge)]
                elif mode=='exhausted':
                    correction_indices += [3]
                    sequence += [('sentinel',500,'empty_answer'),('sentinel',200,'')]
                elif mode=='nomination_exhausted':
                    sequence[1]=('memory',200,'')
                    sequence += [('sentinel',200,valid),('sentinel',200,challenge)]
                elif mode=='challenge_exhausted':
                    correction_indices += [4]
                    sequence += [('sentinel',200,valid),('sentinel',500,'empty_answer'),
                                 ('sentinel',200,'')]
                else:
                    sequence += [('sentinel',500,'transport_error')]
                requests=[]
                class Opener:
                    def open(inner,req,timeout):
                        body=json.loads(req.data);requests.append(body)
                        role,status,content=sequence[len(requests)-1]
                        self.assertEqual(body['triad_role'],role)
                        if status!=200:
                            raise HTTPError(req.full_url,status,'fixture',{},
                                            io.BytesIO(json.dumps({'code':content}).encode()))
                        return io.BytesIO(json.dumps({'model':MODEL_ID,'triad_role':role,
                            'choices':[{'message':{'content':content},'finish_reason':'stop'}]}).encode())
                council=ReasoningCouncil(root/'council.sqlite3')
                client=LocalModelClient(root/'messages.sqlite3',timeout=5)
                stages=[]
                with patch('deepthort_local.client.urllib.request.build_opener',return_value=Opener()):
                    if mode=='transport':
                        with self.assertRaises(HTTPError):
                            govern(jobs,council,client,stage=stages.append,**args)
                    else:
                        result=govern(jobs,council,client,stage=stages.append,**args)
                        with jobs._conn() as db:
                            status,selected=db.execute('SELECT status,selected FROM task_memory_reviews').fetchone()
                        if mode in ('recover','nomination_exhausted'):
                            self.assertIn(offered[0]['observation'],result)
                            self.assertEqual((status,json.loads(selected)),('reviewed',[ident]))
                            with council._db() as db:
                                self.assertEqual(db.execute('SELECT COUNT(*) FROM deliberations').fetchone()[0],
                                                 3 if mode=='recover' else 2)
                        else:
                            self.assertEqual(result,'')
                            self.assertEqual((status,json.loads(selected)),('invalid_selection_withheld',[]))
                            with council._db() as db:
                                self.assertEqual(db.execute('SELECT COUNT(*) FROM deliberations').fetchone()[0],
                                                 2 if mode=='challenge_exhausted' else 1)
                self.assertEqual(len(requests),len(sequence))
                for i in correction_indices:
                    before=requests[i-1]['messages'][-1]['content']
                    after=requests[i]['messages'][-1]['content']
                    self.assertTrue(after.startswith('FORMAT CORRECTION:'),after)
                    self.assertTrue(after.endswith(before))
                self.assertEqual(jobs.get(current)['state'],'queued')

    def test_complete_rows_only(self):
        text=HEADER+'{"id":"N1","observation":"first"}\n{"id":"N2","observation":"second"}\n'
        self.assertEqual(fit(text,len(HEADER)+35),HEADER+'{"id":"N1","observation":"first"}\n')
        self.assertEqual(fit(text,10),'')

    def test_changed_packet_withheld_and_fresh_review_required(self):
        import json
        import tempfile
        from pathlib import Path
        from deepthort_local.job_queue import JobStore
        from deepthort_local.reasoning_council import ReasoningCouncil,sha
        from deepthort_local.memory_governor_probe import FixtureClient
        for change in ('delete','edit','add'):
            with self.subTest(change=change), tempfile.TemporaryDirectory() as folder:
                root=Path(folder);project=str(root/'project');spec='Keep sector ownership.'
                jobs=JobStore(root/'jobs.sqlite3')
                previous=jobs.submit(project,'chat','plan',spec)
                current=jobs.submit(project,'chat','plan',spec)
                jobs.remember(previous,'verification','sector ownership',sha(spec),sha('old'),
                              'Sector ownership regression: retain player owner.')
                args=dict(project=project,chat_id='chat',original=spec,focus='sector ownership',job_id=current,
                          scope='freshness-test',phase='implementation',budget=600)
                lookup={k:args[k] for k in ('project','chat_id','original','focus','job_id')}
                before=retrieve(jobs.path,**lookup)
                self.assertEqual(len(before),1)
                original_id=before[0]['id']
                class ChangingClient:
                    def chat_as(self,role,session,prompt,max_tokens):
                        self_outer.assertEqual(role,'sentinel')
                        if change=='add':
                            jobs.remember(previous,'verification','sector ownership',sha(spec),sha('new'),
                                          'Sector ownership corrected in a later test.')
                        else:
                            with jobs._conn() as db:
                                if change=='delete':
                                    db.execute('DELETE FROM task_memory_notes WHERE id=?',(int(original_id[1:]),))
                                else:
                                    db.execute('UPDATE task_memory_notes SET note=? WHERE id=?',
                                               ('Sector ownership observation superseded.',int(original_id[1:])))
                        return json.dumps({'keep':[original_id],'reason':'Was relevant.'})
                self_outer=self
                council=ReasoningCouncil(root/'council.sqlite3')
                self.assertEqual(govern(jobs,council,ChangingClient(),**args),'')
                with jobs._conn() as db:
                    row=db.execute('SELECT status,selected,context_sha FROM task_memory_reviews ORDER BY id DESC LIMIT 1').fetchone()
                self.assertEqual(row,('stale_packet_withheld','[]',sha('')))
                fresh=retrieve(jobs.path,**lookup)
                client=FixtureClient([fresh[0]['id']] if fresh else [])
                result=govern(jobs,council,client,**args)
                self.assertEqual(len(client.calls),2 if fresh else 0)
                if fresh:
                    self.assertIn(fresh[0]['observation'],result)
                else:
                    self.assertEqual(result,'')

    def test_checklist_requires_complete_evidence_and_compatibility(self):
        import json
        def row(i,basis='OBSERVATION',direct=True,compatible=True):
            return dict(id=i,basis=basis,direct=direct,compatible=compatible)
        def answer(rows):return json.dumps({'checks':rows})
        rows=[row('N1'),row('N2','PROPOSAL'),row('N3','DECISION',compatible=False)]
        self.assertEqual(parse_challenge(answer(rows),{'N1','N2','N3'}),['N1'])
        self.assertEqual(parse_challenge(answer([row('N1',direct=False)]),{'N1'}),[])
        self.assertEqual(parse_challenge(answer([row('N1','UNKNOWN')]),{'N1'}),[])
        for invalid in ([row('N1')],[row('N1'),row('N1')],[row('N1'),row('N9')],
                        [row('N1'),row('N2',direct='true')],[row('N1'),row('N2','MADE_UP')]):
            with self.assertRaises(ValueError):parse_challenge(answer(invalid),{'N1','N2'})

    def test_provenance_gate_not_controlled_by_note_text(self):
        for kind in ('historical_janus','historical_implementation','unknown'):
            self.assertFalse(evidence_eligible(dict(kind=kind,observation='Verified observation: passed.')))
        self.assertFalse(evidence_eligible(dict(kind='historical_sentinel',observation='Accepted as advice; runtime untested: approved')))
        self.assertTrue(evidence_eligible(dict(kind='historical_sentinel',observation='Rejected: mismatched source')))
        for kind in ('historical_verification','historical_queue_state','historical_repository_receipt','historical_mcp_receipt'):
            self.assertTrue(evidence_eligible(dict(kind=kind,observation='Historical observation')))

    def test_indexed_planning_memory(self):
        result=exercise_indexed();self.assertEqual(result['status'],'passed',result)

    def test_dispatch_memory_gate(self):
        result=exercise_dispatch_gate();self.assertEqual(result['status'],'passed',result)

    def test_long_history_search_index(self):
        result=exercise_search_index();self.assertEqual(result['status'],'passed',result)

    def test_named_test_consolidation(self):
        result=exercise_consolidation();self.assertEqual(result['status'],'passed',result)

    def test_context_compaction(self):
        result=exercise_context_compaction();self.assertEqual(result['status'],'passed',result)

    def test_indexed_operation_memory(self):
        result=exercise_indexed_operations();self.assertEqual(result['status'],'passed',result)

    def test_index_batch_commit_survives_interruption_and_allows_other_writer(self):
        import tempfile,sqlite3
        from contextlib import closing
        from pathlib import Path
        from unittest.mock import patch
        from deepthort_local.job_queue import JobStore
        from deepthort_local.reasoning_council import sha
        from deepthort_local import memory_index as mi
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);project=str(root/'game');original='Preserve ship ownership.'
            jobs=JobStore(root/'jobs.sqlite3')
            job=jobs.submit(project,'chat','plan',original)
            other=jobs.submit(project,'other','plan',original)
            digest=sha(original)
            with jobs._conn() as db:
                db.executemany('INSERT INTO task_memory_notes(job_id,role,focus,spec_sha,evidence_sha,note) VALUES(?,?,?,?,?,?)',
                    [(job,'verification','ownership',digest,sha(str(i)),
                      'Ownership verified '+str(i)) for i in range(mi.INDEX_BATCH+5)])
                db.execute('INSERT INTO task_memory_notes(job_id,role,focus,spec_sha,evidence_sha,note) VALUES(?,?,?,?,?,?)',
                    (other,'verification','foreign',digest,sha('foreign'),'Foreign note'))
            db=mi.connect(jobs.path)
            def interrupted(_):
                # A separate writer must acquire the database between pages.
                with closing(sqlite3.connect(jobs.path,timeout=0)) as writer,writer:
                    writer.execute('BEGIN IMMEDIATE')
                    writer.execute('UPDATE task_memory_notes SET note=? WHERE id=1',('Changed ownership record',))
                    self.assertEqual(writer.execute('SELECT COUNT(DISTINCT note_id) FROM memory_term_index_v23').fetchone()[0],mi.INDEX_BATCH-1)
                raise RuntimeError('fixture interrupted after durable batch')
            try:
                with patch.object(mi.time,'sleep',side_effect=interrupted):
                    with self.assertRaisesRegex(RuntimeError,'fixture interrupted'):
                        mi.refresh(db,project,'chat',digest)
            finally:db.close()
            with jobs._conn() as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM memory_term_dirty_v23').fetchone()[0],7)
                self.assertEqual(db.execute('SELECT COUNT(*) FROM task_memory_notes').fetchone()[0],mi.INDEX_BATCH+6)
            db=mi.connect(jobs.path)
            try:mi.refresh(db,project,'chat',digest)
            finally:db.close()
            with jobs._conn() as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM memory_term_dirty_v23').fetchone()[0],1)
                self.assertEqual(db.execute('SELECT COUNT(DISTINCT note_id) FROM memory_term_index_v23').fetchone()[0],mi.INDEX_BATCH+5)
                self.assertTrue(db.execute("SELECT 1 FROM memory_term_index_v23 WHERE note_id=1 AND term='changed'").fetchone())
                self.assertEqual(db.execute('SELECT COUNT(*) FROM task_memory_notes').fetchone()[0],mi.INDEX_BATCH+6)
            found=retrieve(jobs.path,project=project,chat_id='chat',original=original,focus='changed ownership record',job_id=job)
            self.assertTrue(any(r['observation']=='Changed ownership record' for r in found))

    def test_unicode_index_migration_refresh_is_scoped_and_preserves_evidence(self):
        import tempfile
        from pathlib import Path
        from deepthort_local.job_queue import JobStore
        from deepthort_local.reasoning_council import sha
        from deepthort_local.memory_index import connect,terms
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);project=str(root/'project');spec='Preserve original records.'
            jobs=JobStore(root/'jobs.sqlite3')
            job=jobs.submit(project,'chat','plan',spec)
            other=jobs.submit(project,'other','plan',spec)
            original='Cafe\u0301 Русский हिन्दी 保存'
            jobs.remember(job,'verification',original,sha(spec),sha('actual'),'Recorded '+original)
            jobs.remember(other,'verification',original,sha(spec),sha('other'),'OTHER CHAT '+original)
            # Simulate a populated pre-upgrade ASCII-only index.
            db=connect(jobs.path)
            try:
                db.execute('DELETE FROM memory_term_tokenizer_v23')
                db.execute('DELETE FROM memory_term_dirty_v23')
                ids=[r[0] for r in db.execute('SELECT id FROM task_memory_notes ORDER BY id')]
                db.executemany('INSERT OR REPLACE INTO memory_term_index_v23 VALUES(?,?,?,?)',
                               [(ident,'cafe',1,1) for ident in ids])
                db.commit()
            finally:db.close()
            args=dict(project=project,chat_id='chat',original=spec,job_id=job,focus='CAFÉ Русский हिन्दी 保存')
            self.assertEqual(retrieve(jobs.path,**args,read_only=True),[])
            with jobs._conn() as db:
                self.assertEqual(db.execute('SELECT count(*) FROM memory_term_tokenizer_v23').fetchone()[0],0)
            found=retrieve(jobs.path,**args)
            self.assertEqual(len(found),1)
            self.assertEqual(found[0]['observation'],'Recorded '+original)
            self.assertEqual(found[0]['evidence'],sha('actual'))
            self.assertEqual(retrieve(jobs.path,**args,read_only=True),found)
            self.assertEqual(retrieve(JobStore(jobs.path).path,**args),found)
            self.assertEqual(terms('CAFÉ cafe\u0301 cafe Русский हिन्दी 保存'),{'café','cafe','русский','हिन्दी','保存'})
            with jobs._conn() as db:
                self.assertEqual(db.execute('SELECT note_id FROM memory_term_dirty_v23').fetchall(),[(ids[1],)])
                self.assertEqual(db.execute('SELECT count(*) FROM task_memory_notes').fetchone()[0],2)
                self.assertEqual(db.execute('SELECT version FROM memory_term_tokenizer_v23').fetchall(),[(2,)])
                db.execute('UPDATE task_memory_notes SET focus=?,note=? WHERE id=?',('Other topic','Changed',ids[0]))
            self.assertEqual(retrieve(jobs.path,**args),[])
