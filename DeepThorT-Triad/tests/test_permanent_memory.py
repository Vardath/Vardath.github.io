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
            self.assertEqual(retrieve(jobs.path,**args,read_only=True),rows)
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
