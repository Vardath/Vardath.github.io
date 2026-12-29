from contextlib import closing
import json,sqlite3,tempfile,unittest
from pathlib import Path
from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.subject_recall import review
from deepthort_local.permanent_memory import location,preferred_conversation_refs,scoped_records
from deepthort_local.conversation_memory import _candidates,terms,run_once,advice

class UsefulSubjectRecall(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.store=ConversationStore(self.root/'conversations.sqlite3')
        self.jobs=self.root/'jobs.sqlite3'
    def tearDown(self):self.tmp.cleanup()
    def add(self,prompt,project='p',chat='thread',response='Saved reply'):
        ident=self.store.submit(chat,project,'chat',prompt,discussion=True)
        if response:self.store.change(ident,'responded','Saved response',response=response,allowed=('pending',))
        return ident
    def review(self,refs,project='p',chat='thread',remote=False):
        ident=self.add('Review the subject of cobalt',project,chat,response='')
        row=dict(self.store.get(ident),mobile_discussion=remote)
        return review(self.store.path,self.jobs,self.root,row,ask=lambda packet,no:
            'Relevant retained references: '+', '.join(r for r in refs if ('"ref":"'+r+'"') in packet))
    def test_deduplicated_source_references_priority_and_fallback(self):
        old=self.add('Cobalt reference: old primary observation.')
        foreign=self.add('Cobalt reference: other scope.',project='foreign')
        self.add('Cobalt reference: nearby uncited note.')
        self.add('Cobalt reference: another recent note.')
        other=self.add('Cobalt reference: ordinary fallback.')
        answer=self.review(['C'+str(old),'C'+str(foreign)])
        self.assertIn('2 new exact source records retained',answer)
        self.assertIn('0 new exact source records retained',self.review(['C'+str(old),'C'+str(foreign)]))
        next_id=self.add('What is our cobalt reference?',response='')
        row=self.store.get(next_id)
        useful=preferred_conversation_refs(self.jobs,'p','thread',next_id,terms(row['prompt']))
        self.assertEqual(set(useful),{old})
        self.assertEqual(set(preferred_conversation_refs(self.jobs,'foreign','thread',next_id,terms(row['prompt']))),{foreign})
        self.assertEqual(preferred_conversation_refs(self.jobs,'p','different',next_id,terms(row['prompt'])),{})
        candidates=_candidates(self.jobs,row)
        self.assertEqual(candidates[0]['id'],'C'+str(old))
        self.assertIn('C'+str(other),[v['id'] for v in candidates])
        self.assertNotIn('C'+str(foreign),[v['id'] for v in candidates])
        calls=[]
        def select(key,prompt,tokens):
            calls.append(prompt)
            return json.dumps({'keep':['C'+str(old)],'reason':'Relevant explicitly recalled source'})
        for _ in range(12):
            run_once(self.jobs,select)
            if advice(self.jobs,row):break
        self.assertIn('old primary observation',advice(self.jobs,row))
        self.assertIn('Useful Memory',calls[-1])
        self.assertLess(calls[-1].find('"id":"C'+str(old)+'"'),calls[-1].find('"id":"C'+str(other)+'"'))
        # Exact original source must still match; stale fingerprints cannot
        # grant priority after edits. No model reply archived as a memory.
        with closing(sqlite3.connect(location(self.jobs))) as db,db:
            self.assertEqual(db.execute('SELECT count(*) FROM useful_conversation_refs').fetchone()[0],2)
        with closing(sqlite3.connect(self.store.path)) as db,db:
            db.execute('UPDATE conversation_requests SET prompt=? WHERE id=?',('Unrelated corrected source.',old))
        self.assertNotIn('C'+str(old),[v['id'] for v in _candidates(self.jobs,row)])
    def test_actual_receptionist_complete_unquoted_source_is_retained(self):
        actual='The cobalt design marker is Amber Gate.'
        source=self.add(actual)
        self.add('Cobalt is discussed in a later unrelated inventory.',project='foreign')
        ident=self.add('Review the subject of cobalt in this project',response='')
        row=self.store.get(ident)
        response=review(self.store.path,self.jobs,self.root,row,ask=lambda packet,no:actual)
        self.assertIn('1 new exact source records retained',response)
        next_id=self.add('What is the cobalt marker?',response='')
        self.assertEqual(set(preferred_conversation_refs(self.jobs,'p','thread',next_id,terms('cobalt marker'))),{source})

    def test_unquoted_complete_source_requires_unique_offered_match(self):
        actual='The cobalt design marker is Amber Gate.'
        first=self.add(actual);second=self.add(actual)
        ident=self.add('Review the subject of cobalt',response='')
        response=review(self.store.path,self.jobs,self.root,self.store.get(ident),ask=lambda packet,no:actual)
        self.assertIn('0 new exact source records retained',response)
        next_id=self.add('What is the cobalt marker?',response='')
        self.assertEqual(preferred_conversation_refs(self.jobs,'p','thread',next_id,terms('cobalt marker')),{})

    def test_explicit_correction_overrides_priority_and_remote_cannot_promote(self):
        old=self.add('Use blue as the cobalt colour.')
        self.assertIn('1 new exact source records retained',self.review(['C'+str(old)]))
        corrected=self.add('Correction: use amber as the cobalt colour, not blue.')
        remote=self.add('Cobalt remote source.')
        self.assertIn('0 new exact source records retained',self.review(['C'+str(remote)],remote=True))
        next_id=self.add('What is the cobalt colour?',response='')
        ids=[v['id'] for v in _candidates(self.jobs,self.store.get(next_id))]
        self.assertIn('C'+str(corrected),ids);self.assertNotIn('C'+str(old),ids)
    def test_task_note_promotion_preserves_scope_and_original_evidence(self):
        with closing(sqlite3.connect(self.jobs)) as db,db:
            db.executescript("""CREATE TABLE jobs(id INTEGER PRIMARY KEY,project TEXT,chat_id TEXT);
               CREATE TABLE task_memory_notes(id INTEGER PRIMARY KEY,job_id INTEGER,role TEXT,focus TEXT,spec_sha TEXT,evidence_sha TEXT,note TEXT,stamp TEXT);""")
            db.execute("INSERT INTO jobs VALUES(1,'p','thread')")
            db.execute("INSERT INTO task_memory_notes VALUES(1,1,'verification','Cobalt',?,?,'Historical test passed','2026-01-01 12:00:00')",('a'*64,'b'*64))
        self.assertIn('1 new exact source records retained',self.review(['N1']))
        self.assertIn('0 new exact source records retained',self.review(['N1']))
        rows=list(scoped_records(self.jobs,'p','thread','a'*64))
        self.assertEqual(len(rows),1);self.assertEqual(rows[0]['source']['evidence_sha'],'b'*64)
        self.assertEqual(list(scoped_records(self.jobs,'foreign','thread','a'*64)),[])
        from deepthort_local.permanent_memory import preferred_entries
        with closing(sqlite3.connect(self.jobs)) as source,source:
            source.row_factory=sqlite3.Row
            ranked=preferred_entries(self.jobs,source,'p','thread','a'*64,{'cobalt'})
        self.assertEqual([v[1] for v in ranked],['N1'])
    def test_numeric_topic_useful_source(self):
        old=self.add('8 is an explicit fictional symbol.')
        ident=self.add('Review the subject of 8',response='')
        result=review(self.store.path,self.jobs,self.root,self.store.get(ident),
            ask=lambda packet,no:'Historical statement C'+str(old))
        self.assertIn('1 new exact source records retained',result)
        rid=self.add('Recall 8',response='')
        self.assertEqual(set(preferred_conversation_refs(self.jobs,'p','thread',rid,terms('8'))),{old})
        self.assertEqual(_candidates(self.jobs,self.store.get(rid))[0]['id'],'C'+str(old))
    def test_unique_exact_quote_fallback_not_ambiguous_or_model_only(self):
        # Native receptionist can produce a good answer but omit citation IDs.
        a=self.add('Cobalt uses Sapphire River in the fictional system.',response='Model only Violet Crown.')
        b=self.add('Cobalt correction: use Amber Gate, not Sapphire River.')
        foreign=self.add('Cobalt separate item.',project='foreign')
        model_only=self.add('An unrelated user question about gardens.',response='The model invented cobalt details.')
        ident=self.add('Review the subject of cobalt',response='')
        result=review(self.store.path,self.jobs,self.root,self.store.get(ident),
            ask=lambda *args:'We discussed "Sapphire River", then corrected it to "Amber Gate". The AI said "Violet Crown". Unknown C999. Model-only note C'+str(model_only))
        self.assertIn('1 new exact source records retained',result)
        self.assertEqual(set(preferred_conversation_refs(self.jobs,'p','thread',ident+1,{'cobalt'})),{b})
        self.assertEqual(preferred_conversation_refs(self.jobs,'foreign','thread',ident+1,{'cobalt'}),{})

    def test_failed_review_no_promotion(self):
        first=self.add('Cobalt primary source.')
        ident=self.add('Review the subject of cobalt',response='')
        def fail(*a):raise RuntimeError('unavailable')
        self.assertIn('did not finish',review(self.store.path,self.jobs,self.root,self.store.get(ident),ask=fail))
        self.assertEqual(preferred_conversation_refs(self.jobs,'p','thread',ident+1,{'cobalt'}),{})

if __name__=='__main__':unittest.main()
