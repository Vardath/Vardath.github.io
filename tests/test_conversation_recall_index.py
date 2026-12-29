from contextlib import closing
import sqlite3,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.conversation_recall_index import refresh
from deepthort_local import conversation_memory as memory

class ConversationIndexTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.store=ConversationStore(self.root/'conversations.sqlite3');self.jobs=self.root/'jobs.sqlite3'
    def tearDown(self):self.tmp.cleanup()
    def add(self,prompt,chat='scope',project='p'):
        ident=self.store.submit(chat,project,'chat',prompt,discussion=True)
        self.store.change(ident,'responded','Fixture',response='Recorded answer',allowed=('pending',))
        return ident
    def test_matches_cold_scan_including_dirty_corrections_and_isolation(self):
        old=self.add('Use sapphire as the cobalt name.')
        self.add('Unrelated cobalt private source',project='foreign')
        ordinary=self.add('Cobalt has an ordinary additional detail.')
        for n in range(213):self.add('Unrelated historical bird species ' + str(n))
        current=self.store.submit('scope','p','chat','What is the cobalt name?')
        before=memory._candidates(self.jobs,self.store.get(current))
        self.assertIn('C'+str(old),[r['id'] for r in before])
        # Partial backfill: every unindexed dirty record remains eligible.
        self.assertEqual(refresh(self.store.path,batch=2),2)
        self.assertEqual(memory._candidates(self.jobs,self.store.get(current)),before)
        while refresh(self.store.path,batch=64):pass
        with patch.object(memory,'_cross_excerpt',wraps=memory._cross_excerpt) as lexical:
            indexed=memory._candidates(self.jobs,self.store.get(current))
            self.assertLessEqual(lexical.call_count,2)
        self.assertEqual(indexed,before)
        correction=self.add('Correction: use amber as the cobalt name, not sapphire.')
        later=self.store.submit('scope','p','chat','What is the cobalt name?')
        ids=[r['id'] for r in memory._candidates(self.jobs,self.store.get(later))]
        self.assertIn('C'+str(correction),ids);self.assertNotIn('C'+str(old),ids)
        self.assertIn('C'+str(ordinary),ids)
        # Modify previously irrelevant history: trigger makes it visible before
        # the index worker reaches it. Deletion never grants stale authority.
        with closing(sqlite3.connect(self.store.path)) as db,db:
            changed=db.execute('SELECT id FROM conversation_requests WHERE prompt LIKE ? LIMIT 1',('Unrelated historical%',)).fetchone()[0]
            db.execute("UPDATE conversation_requests SET prompt='Cobalt newly relevant note.' WHERE id=?",(changed,))
        self.assertIn('C'+str(changed),[r['id'] for r in memory._candidates(self.jobs,self.store.get(later))])
        while refresh(self.store.path,batch=64):pass
        with closing(sqlite3.connect(self.store.path)) as db,db:db.execute('DELETE FROM conversation_requests WHERE id=?',(changed,))
        self.assertNotIn('C'+str(changed),[r['id'] for r in memory._candidates(self.jobs,self.store.get(later))])
        reopened=ConversationStore(self.store.path)
        self.assertEqual(memory._candidates(self.jobs,reopened.get(later)),memory._candidates(self.jobs,self.store.get(later)))
    def test_numeric_unicode_and_interrupted_maintenance_preserve_fallback(self):
        a=self.add('8 was linked to blåbær symbols.')
        self.add('18 was unrelated.')
        current=self.store.submit('scope','p','chat','What was eight and blåbær?')
        baseline=memory._candidates(self.jobs,self.store.get(current))
        self.assertEqual([r['id'] for r in baseline],['C'+str(a)])
        self.assertEqual(refresh(self.store.path,lambda:True),0)
        self.assertEqual(memory._candidates(self.jobs,self.store.get(current)),baseline)
        while refresh(self.store.path):pass
        self.assertEqual(memory._candidates(self.jobs,self.store.get(current)),baseline)
        with closing(sqlite3.connect(self.store.path)) as db,db:
            db.execute('DROP TRIGGER conversation_recall_change')
            db.execute("UPDATE conversation_requests SET prompt='eight and blåbær changed' WHERE id=2")
        changed=memory._candidates(self.jobs,self.store.get(current))
        self.assertIn('C2',[r['id'] for r in changed])
        # Missing trigger is treated as an invalid index. Restoring it cannot
        # silently trust terms from a period when invalidation was missing.
        while refresh(self.store.path):pass
        self.assertEqual(memory._candidates(self.jobs,self.store.get(current)),changed)

if __name__=='__main__':unittest.main()
