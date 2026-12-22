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
    def test_explicit_newer_correction_removes_only_contradicted_candidate(self):
        from deepthort_local.conversation_memory import _packet,_explicit_preference
        old=self.past('same','(general)','Use red as the indicator accent color.')
        other=self.past('same','(general)','Use red as the background color.')
        newest=self.past('same','(general)','Correction: use indigo as the indicator accent color, not red.')
        foreign=self.past('other','(general)','Correction: use gold as the indicator accent color, not indigo.')
        current=self.chats.submit('same','(general)','chat','What accent color and background color should the indicator use?')
        candidates=_packet(self.jobs,current)['candidates'];ids={r['id'] for r in candidates}
        self.assertNotIn('C'+str(old),ids)
        self.assertIn('C'+str(newest),ids);self.assertIn('C'+str(other),ids)
        self.assertNotIn('C'+str(foreign),ids)
        self.assertEqual(self.chats.get(old)['prompt'],'Use red as the indicator accent color.')
        self.assertEqual(_explicit_preference(self.chats.get(newest)['prompt']),('indicator accent color','indigo','red'))
        # Explicit historical lookup must be allowed to see the old record.
        historic=self.chats.submit('same','(general)','chat','What was the indicator accent color before the correction?')
        self.assertIn('C'+str(old),{r['id'] for r in _packet(self.jobs,historic)['candidates']})

    def test_chained_corrections_preserve_unrelated_history_and_reject_old_only_reply(self):
        from deepthort_local.conversation_memory import _packet
        a=self.past('same','(general)','Use red for the indicator accent color.')
        b=self.past('same','(general)','Correction: use indigo for the indicator accent color, not red.')
        c=self.past('same','(general)','Correction: use blue for the indicator accent color, not indigo.')
        unrelated=self.past('same','(general)','Use indigo for the page background color.')
        ident=self.chats.submit('same','(general)','chat','What is the indicator accent color?')
        candidates={r['id'] for r in _packet(self.jobs,ident)['candidates']}
        self.assertNotIn('C'+str(a),candidates);self.assertNotIn('C'+str(b),candidates)
        self.assertIn('C'+str(c),candidates);self.assertIn('C'+str(unrelated),candidates)
        def select(key,prompt,tokens):return json.dumps({'keep':['C'+str(a)],'reason':'stale value'})
        self.assertIsNone(run_once(self.jobs,select))
        self.assertEqual(advice(self.jobs,self.chats.get(ident)),'')
        self.assertIn('not indigo',self.chats.get(c)['prompt'])

    def test_old_derived_advice_is_rebuilt_without_deleting_history(self):
        import sqlite3,time
        from contextlib import closing
        from deepthort_local.conversation_memory import _packet,_ensure,_identity,_focus,_path
        from deepthort_local.agent_contract import canonical_sha
        from deepthort_local.memory_governor import canonical
        from deepthort_local.reasoning_council import sha
        old=self.past('same','(general)','Use red as the indicator accent color.')
        newest=self.past('same','(general)','Correction: use indigo as the indicator accent color, not red.')
        current=self.chats.submit('same','(general)','chat','What indicator accent color should I use?')
        packet=_packet(self.jobs,current)
        original={'id':'C'+str(old),'kind':'historical_user_statement','source_offset':0,
                  'observation':self.chats.get(old)['prompt'],'evidence':sha(self.chats.get(old)['prompt'])}
        legacy_key=canonical_sha([packet['identity'],[original],packet['section_sha']])
        body={'key':legacy_key,'identity':packet['identity'],'section_sha':packet['section_sha'],'selected':[original]}
        with closing(sqlite3.connect(_path(self.jobs))) as db,db:
            _ensure(db);db.execute('INSERT INTO conversation_memory_v66 VALUES(?,?,?,?,?)',(legacy_key,current,canonical(body),canonical_sha(body),time.time()))
        self.assertEqual(advice(self.jobs,self.chats.get(current)),'')
        fixed=run_once(self.jobs,lambda *a:json.dumps({'keep':['C'+str(newest)],'reason':'Current explicit correction'}))
        self.assertEqual(fixed['selected'][0]['id'],'C'+str(newest))
        self.assertIn('indigo',advice(self.jobs,self.chats.get(current)))
        with closing(sqlite3.connect(_path(self.jobs))) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM conversation_memory_v66 WHERE request_id=?',(current,)).fetchone()[0],2)
        self.assertEqual(self.chats.get(old)['prompt'],original['observation'])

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

    def test_observation_paging_keeps_old_valid_receipts_and_deduplicates(self):
        import sqlite3
        from contextlib import closing
        from unittest.mock import patch
        from deepthort_local.conversation_memory import _observation_requests,OBSERVATION_PAGE,_ensure
        old=self.past('same','(general)','Use triangle oscillator.')
        ident=self.chats.submit('same','(general)','chat','Choose oscillator.')
        selected=lambda *args:json.dumps({'keep':['C'+str(old)],'reason':'Prior choice'})
        self.assertIsNotNone(run_once(self.jobs,selected))
        dbpath=self.root/'memory-duty.sqlite3'
        count=OBSERVATION_PAGE*4+5
        with closing(sqlite3.connect(dbpath)) as db,db:
            original=db.execute('SELECT completed FROM conversation_memory_v66 WHERE request_id=?',(ident,)).fetchone()[0]
            # Two revisions per historical request, with tied timestamps.
            # None represents a current valid request in the source store.
            db.executemany('INSERT INTO conversation_memory_v66 VALUES(?,?,?,?,?)',
                [(f'fixture-{i:06d}-{revision}',10000+i,'{}','invalid',original+1)
                 for i in range(count) for revision in range(2)])
        ids=list(_observation_requests(self.jobs))
        self.assertEqual(len(ids),count+1)
        self.assertEqual(len(set(ids)),count+1)
        self.assertEqual(ids[-1],ident)
        result=observations(self.jobs)
        self.assertEqual([r['request_id'] for r in result],[ident])
        # Reopening/upgrading the existing index must not delete receipts.
        with closing(sqlite3.connect(dbpath)) as db,db:
            _ensure(db)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM conversation_memory_v66').fetchone()[0],2*count+1)
        self.assertEqual(observations(self.jobs),result)

    def test_history_scan_releases_read_lock_before_tokenization(self):
        import sqlite3
        from contextlib import closing
        from unittest.mock import patch
        from deepthort_local import conversation_memory as cm
        old=self.past('same','(general)','Use triangle oscillator.')
        count=cm.HISTORY_ID_PAGE*2+3
        with closing(sqlite3.connect(self.chats.path)) as db,db:
            db.executemany("""INSERT INTO conversation_requests
                (chat_id,project,mode,prompt,state) VALUES(?,?,?,?,?)""",
                [('same','(general)','chat',f'Unrelated palette shade {i}','responded')
                 for i in range(count)])
        self.past('other','(general)','Use saw oscillator.')
        ident=self.chats.submit('same','(general)','chat','Choose oscillator.')
        with closing(sqlite3.connect(self.chats.path)) as db:
            db.execute('PRAGMA journal_mode=DELETE')
            db.execute('CREATE TABLE IF NOT EXISTS fixture_writer(value INTEGER)')
            db.commit()
        actual=cm._cross_excerpt
        calls=[]
        def tokenize(text,words,minimum=2):
            # A writer can commit while the Memory worker is processing a
            # historical prompt, including in the oldest page.
            if not calls:
                with closing(sqlite3.connect(self.chats.path,timeout=0)) as writer,writer:
                    writer.execute('INSERT INTO fixture_writer VALUES(1)')
            calls.append(text)
            return actual(text,words,minimum)
        with patch.object(cm,'_cross_excerpt',side_effect=tokenize):
            rows=cm._candidates(self.jobs,self.chats.get(ident))
        self.assertEqual(len(calls),count+1)
        self.assertEqual([r['id'] for r in rows],['C'+str(old)])
        self.assertEqual(rows[0]['observation'],'Use triangle oscillator.')
        with closing(sqlite3.connect(self.chats.path)) as db:
            self.assertEqual(db.execute('SELECT COUNT(*) FROM fixture_writer').fetchone()[0],1)
            self.assertEqual(db.execute('SELECT COUNT(*) FROM conversation_requests').fetchone()[0],count+3)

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
