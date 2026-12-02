"""Independent Memory observes persisted conversations, including general chat."""
import json
import tempfile
import unittest
from pathlib import Path
from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.conversation_memory import run_once,advice,observations

class RecallTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name);self.jobs=self.root/'jobs.sqlite3'
        self.chats=ConversationStore(self.root/'conversations.sqlite3')
    def past(self,chat,project,text):
        ident=self.chats.submit(chat,project,'chat',text)
        self.chats.change(ident,'responded','Responded',response='Assistant claim not user evidence')
        return ident
    def test_general_chat_and_isolation(self):
        old=self.past('same','(general)','The synthesizer should use a triangle oscillator.')
        self.past('other','(general)','The synthesizer should use a saw oscillator.')
        self.past('same','project','The synthesizer should use a pulse oscillator.')
        ident=self.chats.submit('same','(general)','chat','Which oscillator should my synthesizer use?')
        calls=[]
        def select(key,prompt,tokens):
            calls.append(prompt)
            return json.dumps({'keep':['C'+str(old)],'reason':'Relevant prior preference'})
        for _ in range(8):
            run_once(self.jobs,select)
            if advice(self.jobs,self.chats.get(ident)):break
        result=advice(self.jobs,self.chats.get(ident))
        self.assertIn('triangle oscillator',result)
        self.assertNotIn('saw oscillator',result)
        self.assertNotIn('pulse oscillator',result)
        self.assertNotIn('Assistant claim',result)
        self.assertEqual(len(calls),1)
        self.assertEqual(observations(self.jobs)[0]['recipients'],['janus','sentinel'])
        self.assertNotIn('triangle',json.dumps(observations(self.jobs)))
        self.chats.submit('same','(general)','chat','A newer synthesizer request')
        self.assertEqual(advice(self.jobs,self.chats.get(ident)),'')
    def test_resource_and_schema_errors_resume_without_invented_recall(self):
        import sqlite3
        from contextlib import closing
        from deepthort_local.triad_errors import WorkerFailure
        old=self.past('same','(general)','Use triangle oscillator.')
        ident=self.chats.submit('same','(general)','chat','Choose oscillator.')
        calls=[]
        def select(key,prompt,tokens):
            calls.append((key,prompt,tokens))
            if len(calls)==1:raise WorkerFailure('memory_pressure')
            if len(calls)==2:return '{"keep":["invented"],"reason":"bad"}'
            return json.dumps({'keep':['C'+str(old)],'reason':'Prior choice'})
        dbpath=self.root/'memory-duty.sqlite3'
        for count,reason in ((1,'inference:memory_pressure'),(2,'selection_schema:ValueError')):
            self.assertIsNone(run_once(self.jobs,select))
            self.assertEqual(advice(self.jobs,self.chats.get(ident)),'')
            self.assertIsNone(run_once(self.jobs,select))
            self.assertEqual(len(calls),count)
            with closing(sqlite3.connect(dbpath)) as db,db:
                self.assertEqual(db.execute('SELECT reason,failures FROM conversation_memory_rejections').fetchone(),(reason,count))
                db.execute('UPDATE conversation_memory_rejections SET retry_at=0')
        self.assertIsNotNone(run_once(self.jobs,select))
        self.assertIn('triangle oscillator',advice(self.jobs,self.chats.get(ident)))
        self.assertEqual(len({c[0] for c in calls}),3)
        self.assertTrue(all(c[2]==384 for c in calls))
        self.assertNotIn('"evidence":',calls[0][1])
        with closing(sqlite3.connect(dbpath)) as db:
            self.assertEqual(db.execute('SELECT count(*) FROM conversation_memory_rejections').fetchone()[0],0)

    def test_superseded_during_recall(self):
        old=self.past('same','(general)','Use triangle oscillator.')
        ident=self.chats.submit('same','(general)','chat','Choose oscillator.')
        def select(*args):
            self.chats.submit('same','(general)','chat','Use a different oscillator.')
            return json.dumps({'keep':['C'+str(old)],'reason':'Previous choice'})
        self.assertIsNone(run_once(self.jobs,select))
        self.assertEqual(advice(self.jobs,self.chats.get(ident)),'')
        self.assertEqual(observations(self.jobs),[])
    def test_unicode_historical_conversation_candidates_preserve_scope_and_source(self):
        from deepthort_local.conversation_memory import _candidates
        old=self.past('same','(general)','Cafe\u0301 Русский हिन्दी 保存')
        self.past('other','(general)','CAFÉ Русский हिन्दी 保存 other chat')
        self.past('same','project','CAFÉ Русский हिन्दी 保存 other project')
        ident=self.chats.submit('same','(general)','chat','CAFÉ Русский हिन्दी 保存')
        rows=_candidates(self.jobs,self.chats.get(ident))
        self.assertEqual([r['id'] for r in rows],['C'+str(old)])
        self.assertEqual(rows[0]['observation'],'Cafe\u0301 Русский हिन्दी 保存')

if __name__=='__main__':unittest.main()
