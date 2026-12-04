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
