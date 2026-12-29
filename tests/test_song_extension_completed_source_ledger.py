import sqlite3,unittest
from deepthort_local.verified_music.completed_source_ledger import register,candidates
from deepthort_local.verified_music.extension_request import Source
from deepthort_local.verified_music.source_binding import canonical,digest

class LedgerTests(unittest.TestCase):
    def setUp(self):
        self.db=sqlite3.connect(':memory:');self.db.execute('create table conversation_requests(id integer primary key,project text,chat_id text,prompt text,state text,mode text)')
        self.request=dict(id=1,project='p',chat_id='c',prompt='Compose a song for 10 seconds.',mode='chat')
        self.db.execute('insert into conversation_requests values(?,?,?,?,?,?)',(1,'p','c',self.request['prompt'],'running','chat'))
        h=digest(canonical(dict(id=1,project='p',chat_id='c',prompt_sha256=digest(self.request['prompt'].encode()),seconds=10)).encode())
        self.source=Source(1,'p','c','Test','cobble-original',10,h,'a'*64)
        self.evidence=dict(source_request_id=1,scope_sha256=h,completed_receipt_sha256='a'*64,semantic_musical_audit_verified=True)
    def register(self):register(self.db,self.request,self.source,self.evidence)
    def complete(self):self.db.execute("update conversation_requests set state='responded'")
    def test_only_after_completion(self):
        self.register();self.assertEqual(candidates(self.db,'p','c',before_id=2),[])
        self.complete();self.assertEqual(candidates(self.db,'p','c',before_id=2),[(self.source,self.evidence)])
    def test_scoped(self):
        self.register();self.complete()
        for p,c,i in [('q','c',2),('p','d',2),('p','c',1)]:self.assertEqual(candidates(self.db,p,c,before_id=i),[])
    def test_idempotent(self):self.register();self.register()
    def test_changed_evidence_not_overwritten(self):
        self.register();self.evidence['other']='altered'
        with self.assertRaises(ValueError):self.register()
    def test_unverified(self):
        self.evidence['semantic_musical_audit_verified']=False
        with self.assertRaises(ValueError):self.register()
    def test_wrong_job_state(self):
        self.complete()
        with self.assertRaises(ValueError):self.register()
    def test_nonchat_rejected(self):
        self.db.execute("update conversation_requests set mode='draft_plan'")
        with self.assertRaises(ValueError):self.register()
    def test_changed_mode_not_discovered(self):
        self.register();self.complete();self.db.execute("update conversation_requests set mode='draft_plan'")
        self.assertEqual(candidates(self.db,'p','c',before_id=2),[])
    def test_changed_prompt(self):
        self.register();self.complete();self.db.execute("update conversation_requests set prompt='other'")
        with self.assertRaises(ValueError):candidates(self.db,'p','c',before_id=2)
    def test_changed_scope(self):
        self.register();self.complete();self.db.execute("update conversation_requests set chat_id='foreign'")
        self.assertEqual(candidates(self.db,'p','c',before_id=2),[])

if __name__=='__main__':unittest.main()
