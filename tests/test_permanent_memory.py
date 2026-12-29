import json,sqlite3,tempfile,unittest
from contextlib import closing
from pathlib import Path
from deepthort_local.job_queue import JobStore
from deepthort_local.task_memory import sha
from deepthort_local.memory_consolidation import PREFIX,canonical,recall_group
from deepthort_local.memory_governor import HEADER,ensure_schema
from deepthort_local.permanent_memory import location,promote_review,scoped_records

class PermanentMemoryTests(unittest.TestCase):
    def test_exact_review_promotion_scope_idempotence_and_integrity(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve()
            jobs=JobStore(root/'jobs.sqlite3')
            project=str(root/'project');spec=sha('original')
            job=jobs.submit(project,'chat','plan','original')
            note=PREFIX+canonical({'test':'suite.test_example','baseline':sha('baseline'),'status':'failed'})
            jobs.remember(job,'verification','Named test suite.test_example',spec,sha('receipt'),note)
            with jobs._conn() as db:
                db.row_factory=sqlite3.Row
                row=db.execute('SELECT * FROM task_memory_notes').fetchone()
                entry=recall_group(db,row,project,'chat',spec)
                context=HEADER+canonical(entry)+'\n'
                ensure_schema(db)
                review=sha('review')
                db.execute("""INSERT INTO task_memory_reviews
                  (project,chat_id,job_id,scope,phase,spec_sha,focus_sha,packet_sha,review_sha,status,selected,context_sha,candidate_count)
                  VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                  (project,'chat',job,'scope','phase',spec,sha('focus'),sha('packet'),review,'reviewed',
                   json.dumps([entry['id']]),sha(context),1))
            self.assertEqual(promote_review(jobs.path,sha('unknown'),context),0)
            self.assertEqual(promote_review(jobs.path,review,context+'changed'),0)
            self.assertFalse(location(jobs.path).exists())
            self.assertEqual(promote_review(jobs.path,review,context),1)
            self.assertEqual(promote_review(jobs.path,review,context),0)
            rows=list(scoped_records(jobs.path,project,'chat',spec))
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]['source']['note'],note)
            self.assertEqual(rows[0]['observation'],entry)
            self.assertEqual(list(scoped_records(jobs.path,project,'other',spec)),[])
            self.assertEqual(list(scoped_records(jobs.path,project,'chat',sha('other spec'))),[])
            with jobs._conn() as db:
                self.assertEqual(db.execute('SELECT count(*) FROM task_memory_notes').fetchone()[0],1)
            with closing(sqlite3.connect(location(jobs.path))) as db, db:
                db.execute("UPDATE knowledge SET payload='{}'")
            with self.assertRaises(ValueError):list(scoped_records(jobs.path,project,'chat',spec))

    def test_shared_recall_prefers_retained_and_keeps_general_fallback(self):
        from deepthort_local.memory_governor import retrieve,prioritize_retained
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();jobs=JobStore(root/'jobs.sqlite3')
            project=str(root/'project');spec=sha('original')
            job=jobs.submit(project,'chat','plan','original')
            name='suite.test_ownership'
            note=PREFIX+canonical({'test':name,'baseline':sha('baseline'),'status':'passed'})
            jobs.remember(job,'verification','Named test '+name,spec,sha('receipt'),note)
            with jobs._conn() as db:
                db.row_factory=sqlite3.Row
                row=db.execute('SELECT * FROM task_memory_notes').fetchone()
                entry=recall_group(db,row,project,'chat',spec)
                context=HEADER+canonical(entry)+'\n';review=sha('review')
                ensure_schema(db)
                db.execute("""INSERT INTO task_memory_reviews
                    (project,chat_id,job_id,scope,phase,spec_sha,focus_sha,packet_sha,review_sha,status,selected,context_sha,candidate_count)
                    VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)""",
                    (project,'chat',job,'scope','phase',spec,sha('focus'),sha('packet'),review,'reviewed',
                    json.dumps([entry['id']]),sha(context),1))
            self.assertEqual(promote_review(jobs.path,review,context),1)
            jobs.remember(job,'verification','ownership docking clearance',spec,sha('other'),'ownership docking clearance failed')
            args=dict(project=project,chat_id='chat',original='original',focus='ownership docking clearance',job_id=job)
            rows=retrieve(jobs.path,**args)
            self.assertEqual(rows[0],entry)
            self.assertEqual(len(rows),2)
            self.assertEqual(rows.preferred_ids,{entry['id']})
            self.assertEqual(prioritize_retained(list(reversed(rows)),rows),rows)
            reopened=JobStore(jobs.path)
            self.assertEqual(retrieve(reopened.path,**args,read_only=True),rows)
            for override in ({'project':str(root/'other')},{'chat_id':'other'}):
                with self.assertRaisesRegex(ValueError,'different project or chat'):
                    retrieve(reopened.path,**dict(args,**override),read_only=True)
            fallback=retrieve(jobs.path,**dict(args,focus='docking clearance'))
            self.assertEqual(len(fallback),1)
            self.assertFalse(fallback.preferred_ids)
            self.assertIn('docking clearance failed',fallback[0]['observation'])
            with jobs._conn() as db:
                db.execute('UPDATE task_memory_notes SET note=? WHERE id=?',('Changed historical record',int(entry['id'][1:])))
            changed=retrieve(jobs.path,**args)
            self.assertFalse(changed.preferred_ids)
            self.assertNotIn(entry,changed)

    def test_actual_use_assessment_not_relevance_and_no_duplicate(self):
        from deepthort_local.permanent_memory import assess_review_use
        from deepthort_local.memory_governor import retrieve
        from unittest.mock import Mock
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();jobs=JobStore(root/'jobs.sqlite3')
            project=str(root/'project');original='Preserve docking clearance';spec=sha(original)
            job=jobs.submit(project,'chat','plan',original)
            jobs.remember(job,'verification','docking clearance',spec,sha('prior'),'Docking clearance failed when owner was absent.')
            entry=retrieve(jobs.path,project=project,chat_id='chat',original=original,focus='docking clearance',job_id=job)[0]
            context=HEADER+canonical(entry)+'\n'
            council=Mock()
            args=dict(project=project,chat_id='chat',original=original,session='s',focus='docking clearance',
                memory=context,chunk='Check owner before docking',answer='ACCEPT\nPrior clearance failure supports the owner check.',
                review_identity=sha('review'),portion=0)
            council._run.return_value='{"useful":[]}'
            self.assertEqual(assess_review_use(jobs.path,council,None,**args),0)
            self.assertFalse(location(jobs.path).exists())
            verdict=dict(id=entry['id'],review_quote='Prior clearance failure supports the owner check.',
                         contribution='The prior failure informed the explicit owner check.')
            council._run.return_value=json.dumps({'useful':[dict(verdict,review_quote='Invented excerpt that never appeared.')]})
            self.assertEqual(assess_review_use(jobs.path,council,None,**args),0)
            council._run.return_value=json.dumps({'useful':[verdict]})
            self.assertEqual(assess_review_use(jobs.path,council,None,**args),1)
            self.assertEqual(assess_review_use(jobs.path,council,None,**dict(args,review_identity=sha('later'))),0)
            rows=list(scoped_records(jobs.path,project,'chat',spec))
            self.assertEqual(len(rows),1);self.assertEqual(rows[0]['assessment']['contribution'],verdict['contribution'])
            recalled=retrieve(jobs.path,project=project,chat_id='chat',original=original,focus='docking clearance',job_id=job)
            self.assertEqual(recalled.preferred_ids,{entry['id']})
            self.assertEqual(assess_review_use(jobs.path,council,None,**dict(args,chat_id='other')),0)


    def test_six_month_negative_recall_maintenance_preserves_active_and_findings(self):
        from deepthort_local.memory_duty import MemoryDuty,maintain_negative_recall
        from deepthort_local.intelligence_calendar import expected
        import zlib
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve()
            jobs=JobStore(root/'jobs.sqlite3')
            duties=MemoryDuty(jobs.path,lambda job:None)
            anchor=1796083200
            due=expected(anchor,anchor,6)
            # Minimal exact persisted request schema; no UI or model startup.
            with closing(sqlite3.connect(root/'conversations.sqlite3')) as c,c:
                c.executescript("""CREATE TABLE conversation_requests(id INTEGER PRIMARY KEY,
                    project TEXT,chat_id TEXT,prompt TEXT,state TEXT);
                    CREATE TABLE project_drafts(project TEXT,state TEXT);
                    CREATE TABLE scheduled_conversations_v1(project TEXT,state TEXT);""")
                for n,name in enumerate(('finished','active','scheduled'),1):
                    c.execute('INSERT INTO conversation_requests VALUES(?,?,?,?,?)',
                              (n,name,'chat','original','responded'))
                c.execute("INSERT INTO scheduled_conversations_v1 VALUES('scheduled','scheduled')")
            ids=[]
            for name in ('finished','active','scheduled'):
                job=jobs.submit(name,'chat','plan','original');ids.append(job)
                with jobs._conn() as db:
                    db.execute("UPDATE jobs SET approval_key=?,state=? WHERE id=?",
                               ('draft:'+str(job),'paused' if name=='active' else 'complete',job))
            # Establish a genuinely used permanent record and a separate
            # ordinary historical observation before performing real maintenance.
            from deepthort_local.permanent_memory import assess_review_use
            from deepthort_local.memory_governor import retrieve
            from unittest.mock import Mock
            spec=sha('original')
            jobs.remember(ids[0],'verification','docking clearance',spec,sha('prior'),
                          'Docking clearance failed when owner was absent.')
            args=dict(project='finished',chat_id='chat',original='original',
                      focus='docking clearance')
            entry=retrieve(jobs.path,**args)[0]
            council=Mock()
            reason='Prior clearance failure supports the owner check.'
            council._run.return_value=json.dumps({'useful':[dict(
                id=entry['id'],review_quote=reason,
                contribution='The prior failure informed the explicit owner check.')]})
            self.assertEqual(assess_review_use(jobs.path,council,None,
                project='finished',chat_id='chat',original='original',session='s',
                focus='docking clearance',memory=HEADER+canonical(entry)+'\n',
                chunk='Check owner before docking',answer='ACCEPT\n'+reason,
                review_identity=sha('review'),portion=0),1)
            jobs.remember(ids[0],'verification','docking clearance hatch',spec,sha('other'),
                          'Hatch clearance requires an independent check.')
            before=retrieve(jobs.path,**args)
            self.assertEqual(before[0],entry)
            self.assertEqual(len(before),2)
            self.assertEqual(before.preferred_ids,{entry['id']})
            permanent_before=list(scoped_records(jobs.path,'finished','chat',spec))
            with closing(sqlite3.connect(duties.path)) as db,db:
                for n,(job,name) in enumerate(zip(ids,('finished','active','scheduled')),1):
                    scope=dict(project=name,chat_id='chat',job_id=job,request_id=n,
                               spec_sha=sha('original'),job_sha=sha('original'),approval_key='draft:'+str(job))
                    for outcome in ('no_relevant_evidence','findings'):
                        work=sha(name+outcome)
                        findings=[] if outcome=='no_relevant_evidence' else [{'id':'N1'}]
                        record=dict(work_id=work,scope=scope,focus='historical',phase='anticipatory_recall',
                                    outcome=outcome,findings=findings)
                        db.execute('INSERT INTO memory_duties_v47 VALUES(?,?,?,?,?,?,?,?,?,?)',
                                   (work,job,n,canonical(scope),'historical','anticipatory_recall',
                                    outcome,canonical(findings),sha(canonical(record)),anchor))
            self.assertEqual(maintain_negative_recall(jobs.path,now=anchor)['due'],due)
            self.assertEqual(maintain_negative_recall(jobs.path,now=due-1)['status'],'not_due')
            from unittest.mock import patch
            # The same due occurrence remains pending on storage pressure;
            # neither the source records nor the recovery table may change.
            with patch('deepthort_local.disk_gate.require_storage',
                       side_effect=ValueError('Storage pressure')):
                with self.assertRaisesRegex(ValueError,'Storage pressure'):
                    maintain_negative_recall(jobs.path,now=due,batch=1)
            with closing(sqlite3.connect(duties.path)) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM memory_duties_v47').fetchone()[0],6)
                self.assertEqual(db.execute('SELECT COUNT(*) FROM negative_recall_recovery_u10').fetchone()[0],0)
                self.assertEqual(db.execute('SELECT due FROM negative_recall_maintenance_u10').fetchone()[0],due)
                size=db.execute('PRAGMA page_size').fetchone()[0]
                before_pages=db.execute('PRAGMA page_count').fetchone()[0]*size
                before_free=db.execute('PRAGMA freelist_count').fetchone()[0]*size
            result=maintain_negative_recall(jobs.path,now=due,batch=1)
            self.assertEqual(result['removed'],1)
            with closing(sqlite3.connect(duties.path)) as db:
                self.assertEqual(result['allocated_bytes'],db.execute('PRAGMA page_count').fetchone()[0]*size)
                self.assertEqual(result['reusable_bytes'],db.execute('PRAGMA freelist_count').fetchone()[0]*size)
            self.assertEqual(result['allocated_bytes_delta'],result['allocated_bytes']-before_pages)
            self.assertEqual(result['reusable_bytes_delta'],result['reusable_bytes']-before_free)
            # A reopened call completes the same occurrence, not a second wipe.
            complete=maintain_negative_recall(jobs.path,now=due)
            self.assertEqual(complete['status'],'complete')
            self.assertEqual(complete['retained_duty_records'],5)
            self.assertEqual(complete['retained_negative_duty_records'],2)
            self.assertEqual(complete['retained_positive_duty_records'],3)
            self.assertEqual(complete['protected_pending_duties'],0)
            self.assertEqual(complete['retained_recovery_batches'],1)
            self.assertEqual(maintain_negative_recall(jobs.path,now=due)['status'],'not_due')
            with closing(sqlite3.connect(duties.path)) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM memory_duties_v47').fetchone()[0],5)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM memory_duties_v47 WHERE outcome='findings'").fetchone()[0],3)
                body=db.execute('SELECT body FROM negative_recall_recovery_u10').fetchone()[0]
                recovered=zlib.decompress(body).decode('utf-8')
                self.assertEqual(sha(recovered),result['recovery_sha'])
                self.assertEqual(json.loads(recovered)[0]['job_id'],ids[0])

            # The actual protected cleanup leaves permanent knowledge and
            # ordinary authoritative history available to both retrieval modes.
            self.assertEqual(list(scoped_records(jobs.path,'finished','chat',spec)),permanent_before)
            self.assertEqual(retrieve(jobs.path,**args,read_only=True),before)
            self.assertEqual(retrieve(jobs.path,**args),before)
            # Simulate a disposable general term-index rebuild independently
            # of the real cleanup, not deletion of original project evidence.
            with jobs._conn() as db:
                db.execute('DELETE FROM memory_term_index_v23')
                db.execute('INSERT OR IGNORE INTO memory_term_dirty_v23 SELECT id FROM task_memory_notes')
            archive_only=retrieve(jobs.path,**args,read_only=True)
            self.assertEqual(list(archive_only),[entry])
            self.assertEqual(archive_only.preferred_ids,{entry['id']})
            self.assertEqual(retrieve(jobs.path,**args),before)


            # Copies survive the current sweep and remain through the next
            # six-month boundary. A corrupt copy must not be silently retired.
            later=expected(anchor,due,6)
            self.assertEqual(maintain_negative_recall(jobs.path,now=later-1)['status'],'not_due')
            with closing(sqlite3.connect(duties.path)) as db,db:
                db.execute('UPDATE negative_recall_recovery_u10 SET body=?',(b'corrupt',))
            with self.assertRaisesRegex(ValueError,'retirement deferred'):
                maintain_negative_recall(jobs.path,now=later)
            with closing(sqlite3.connect(duties.path)) as db,db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM negative_recall_recovery_u10').fetchone()[0],1)
                db.execute('UPDATE negative_recall_recovery_u10 SET body=?',(body,))
            retired=maintain_negative_recall(jobs.path,now=later,batch=1)
            self.assertEqual(retired['recovery_copies_retired'],1)
            self.assertEqual(retired['removed'],0)
            second=maintain_negative_recall(jobs.path,now=later)
            self.assertEqual(second['status'],'complete')
            third=expected(anchor,later,6)
            self.assertEqual(second['due'],third)
            with closing(sqlite3.connect(duties.path)) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM negative_recall_recovery_u10').fetchone()[0],0)
                self.assertEqual(db.execute('SELECT COUNT(*) FROM memory_duties_v47').fetchone()[0],5)
            # A shutdown spanning more than one recurrence must not skip
            # intermediate cutoffs. The still-paused and scheduled projects
            # retain their records throughout simulated multi-year work.
            fourth=expected(anchor,third,6)
            fifth=expected(anchor,fourth,6)
            sixth=expected(anchor,fifth,6)
            with closing(sqlite3.connect(duties.path)) as db,db:
                scope=dict(project='finished',chat_id='chat',job_id=ids[0],request_id=1,
                           spec_sha=sha('original'),job_sha=sha('original'),approval_key='draft:'+str(ids[0]))
                work=sha('later negative')
                record=dict(work_id=work,scope=scope,focus='later historical',
                            phase='anticipatory_recall',outcome='no_relevant_evidence',findings=[])
                db.execute('INSERT INTO memory_duties_v47 VALUES(?,?,?,?,?,?,?,?,?,?)',
                           (work,ids[0],1,canonical(scope),'later historical','anticipatory_recall',
                            'no_relevant_evidence','[]',sha(canonical(record)),third+1))
            # First overdue sweep must not erase records after its cutoff,
            # and must leave the following missed occurrence due.
            self.assertEqual(maintain_negative_recall(jobs.path,now=fifth+1)['due'],fourth)
            with closing(sqlite3.connect(duties.path)) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM memory_duties_v47 WHERE work_id=?',(work,)).fetchone()[0],1)
            removed=maintain_negative_recall(jobs.path,now=fifth+1)
            self.assertEqual(removed['removed'],1)
            self.assertEqual(removed['due'],fourth)
            self.assertEqual(maintain_negative_recall(jobs.path,now=fifth+1)['due'],fifth)
            self.assertEqual(maintain_negative_recall(jobs.path,now=fifth+1)['recovery_copies_retired'],1)
            self.assertEqual(maintain_negative_recall(jobs.path,now=fifth+1)['due'],sixth)
            self.assertEqual(maintain_negative_recall(jobs.path,now=fifth+1)['status'],'not_due')
            with closing(sqlite3.connect(duties.path)) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM memory_duties_v47').fetchone()[0],5)
                self.assertEqual(db.execute("SELECT COUNT(*) FROM memory_duties_v47 WHERE outcome='findings'").fetchone()[0],3)
            self.assertEqual(list(scoped_records(jobs.path,'finished','chat',spec)),permanent_before)
            self.assertEqual(retrieve(jobs.path,**args),before)


    def test_maintenance_runs_on_existing_memory_scan_and_defers_contention(self):
        from unittest.mock import patch
        from deepthort_local.memory_duty import MemoryDuty
        from deepthort_local.intelligence_calendar import expected
        with tempfile.TemporaryDirectory() as td:
            jobs=JobStore(Path(td).resolve()/'jobs.sqlite3')
            now=[1796083200]
            due=expected(now[0],now[0],6)
            duty=MemoryDuty(jobs.path,lambda job:None,clock=lambda:now[0])
            with patch.object(duty,'_discover',return_value=[]), \
                 patch('deepthort_local.memory_duty.maintain_negative_recall',
                       side_effect=[{'status':'not_due','due':due,'removed':0},
                                    sqlite3.OperationalError('database is locked'),
                                    {'status':'batch','due':due,'removed':1},
                                    {'status':'complete','due':expected(due,due,6),'removed':0}]) as maintain:
                self.assertEqual(duty.scan(),[])
                self.assertEqual(maintain.call_count,1)
                now[0]=due-1
                self.assertEqual(duty.scan(),[])
                self.assertEqual(maintain.call_count,1)
                now[0]=due
                self.assertEqual(duty.scan(),[])
                self.assertEqual(maintain.call_count,2)
                self.assertEqual(duty.scan(),[])
                self.assertEqual(maintain.call_count,2)
                now[0]+=300
                self.assertEqual(duty.scan(),[])
                self.assertEqual(maintain.call_count,3)
                now[0]+=300
                self.assertEqual(duty.scan(),[])
                self.assertEqual(maintain.call_count,4)
                self.assertEqual(duty.scan(),[])
                self.assertEqual(maintain.call_count,4)


    def test_superseded_empty_conversation_recall_only_is_maintained(self):
        from deepthort_local.memory_duty import MemoryDuty,maintain_negative_recall
        from deepthort_local.intelligence_calendar import expected
        from deepthort_local.conversation_memory import _ensure
        from deepthort_local.agent_contract import canonical_sha
        import zlib
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve()
            jobs=JobStore(root/'jobs.sqlite3')
            duties=MemoryDuty(jobs.path,lambda job:None)
            anchor=1796083200
            due=expected(anchor,anchor,6)
            with closing(sqlite3.connect(root/'conversations.sqlite3')) as db,db:
                db.executescript("""CREATE TABLE conversation_requests(id INTEGER PRIMARY KEY,
                    project TEXT,chat_id TEXT,prompt TEXT,state TEXT,mode TEXT);
                    CREATE TABLE project_drafts(project TEXT,state TEXT);
                    CREATE TABLE scheduled_conversations_v1(project TEXT,state TEXT);""")
                for n,project in ((1,'finished'),(2,'finished'),(3,'finished'),
                                  (4,'active'),(5,'active')):
                    db.execute('INSERT INTO conversation_requests VALUES(?,?,?,?,?,?)',
                               (n,project,'chat','original','responded','chat'))
            job=jobs.submit('active','chat','plan','original')
            with jobs._conn() as db:
                db.execute("UPDATE jobs SET state='paused' WHERE id=?",(job,))
            with closing(sqlite3.connect(duties.path)) as db,db:
                _ensure(db)
                for n,project in ((1,'finished'),(2,'finished'),(3,'finished'),(4,'active')):
                    key=sha(str(n))
                    identity=dict(id=n,project=project,chat_id='chat',mode='chat',prompt_sha=sha('original'))
                    body=dict(key=key,identity=identity,section_sha=None,
                              selected=[{'id':'valuable'}] if n==2 else [])
                    db.execute('INSERT INTO conversation_memory_v66 VALUES(?,?,?,?,?)',
                               (key,n,canonical(body),canonical_sha(body),anchor))
            self.assertEqual(maintain_negative_recall(jobs.path,now=anchor)['due'],due)
            result=maintain_negative_recall(jobs.path,now=due)
            self.assertEqual(result['removed'],1)
            self.assertEqual(maintain_negative_recall(jobs.path,now=due)['status'],'complete')
            with closing(sqlite3.connect(duties.path)) as db:
                self.assertEqual([x[0] for x in db.execute('SELECT request_id FROM conversation_memory_v66 ORDER BY request_id')],[2,3,4])
                saved=db.execute('SELECT body FROM negative_recall_recovery_u10').fetchone()[0]
                raw=zlib.decompress(saved).decode('utf-8')
                self.assertEqual(sha(raw),result['recovery_sha'])
                self.assertEqual(json.loads(raw)[0]['request_id'],1)
            later=expected(anchor,due,6)
            retired=maintain_negative_recall(jobs.path,now=later)
            self.assertEqual(retired['recovery_copies_retired'],1)
            self.assertEqual(maintain_negative_recall(jobs.path,now=later)['status'],'complete')
            with closing(sqlite3.connect(root/'conversations.sqlite3')) as db:
                self.assertEqual(db.execute('SELECT COUNT(*) FROM conversation_requests').fetchone()[0],5)
