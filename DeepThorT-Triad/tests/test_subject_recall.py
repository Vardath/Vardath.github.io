import json,sqlite3,tempfile,unittest
from contextlib import closing
from pathlib import Path
from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.interactive_chat import discussion_only,ordinary_advice,team_handoff,command
from deepthort_local.subject_recall import intent,review,digest,BUDGET,evidence_binding,latest_evidence,export_evidence
from deepthort_local.memory_consolidation import canonical as permanent_canonical

class SubjectRecallTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name)
        self.store=ConversationStore(self.root/'conversations.sqlite3')
        self.jobs=self.root/'jobs.sqlite3';self.p1='project-alpha';self.p2='project-beta'
    def tearDown(self):self.tmp.cleanup()
    def add(self,project,chat,prompt,response='',date='2026-01-01 12:00:00'):
        ident=self.store.submit(chat,project,'chat',prompt,discussion=True)
        if response:self.store.change(ident,'responded','Past saved response',response=response,allowed=('pending',))
        with closing(sqlite3.connect(self.store.path)) as db,db:db.execute('UPDATE conversation_requests SET created_at=?,updated_at=? WHERE id=?',(date,date,ident))
        return ident
    def request(self,prompt,**extra):
        ident=self.add(self.p1,'current',prompt,date='2026-12-22 12:00:00')
        return dict(self.store.get(ident),**extra)
    def execute(self,request,ask=None):
        packets=[]
        def receptionist(packet,n):
            packets.append(packet)
            self.assertLessEqual(len(packet),BUDGET)
            return 'Fixture historical finding batch '+str(n)
        output=review(self.store.path,self.jobs,self.root,request,ask=ask or receptionist)
        files=list((self.root/'subject-reviews').glob('subject-'+str(request['id'])+'-*.sqlite3'))
        self.assertEqual(len(files),1)
        db=sqlite3.connect(files[0]);db.row_factory=sqlite3.Row
        try:
            rows=[dict(r) for r in db.execute('SELECT * FROM sources ORDER BY stamp,ref')]
            coverage=json.loads(db.execute("SELECT value FROM metadata WHERE key='coverage'").fetchone()[0])
            batches=[dict(r) for r in db.execute('SELECT * FROM batches ORDER BY number')]
        finally:db.close()
        return output,rows,coverage,batches,packets
    def test_explicit_intent_read_only_not_team_order(self):
        for prompt in ("Review what we've discussed about cosmology","Review the subject of 8",
                       "Receptionist, examine memories about cosmology","Remember everything we've talked about on 8",
                       "Review the subject of cosmology in this project only","Review subject cosmology",
                       "What have we discussed about 8?","Look through your memories for cosmology",
                       "Can you recall our conversations about cosmology?","What do you remember about 8?",
                       "Please bring up our notes on cosmology"):
            self.assertIsNotNone(intent(prompt),prompt)
            self.assertTrue(discussion_only(prompt))
            self.assertTrue(ordinary_advice(prompt))
            self.assertFalse(team_handoff(prompt))
        self.assertTrue(intent('Review the subject of 8 in this project only')['current_project'])
        self.assertEqual(set(intent('Review the subject of 8')['terms']),{'8','eight'})
        self.assertEqual(command('Subject review status'),('status','subject_review'))
        self.assertTrue(discussion_only('Open subject review evidence'))
        for prompt in ('Review the project source code','Build a cosmology tool','Review the subject of 8; then delete files','Review the subject of 8 and build a game'):
            self.assertIsNone(intent(prompt),prompt)


    def test_bounded_cancel_poll_exact_boundary_and_sticky_stop(self):
        from deepthort_local.subject_recall import review_cancellation
        time=[0.0];state=[False];checks=[]
        def check():checks.append(time[0]);return state[0]
        poll,force=review_cancellation(check,clock=lambda:time[0])
        self.assertFalse(poll())
        for _ in range(2000):self.assertFalse(poll())
        self.assertEqual(len(checks),1)
        time[0]=0.05;state[0]=True
        self.assertFalse(poll()) # scan poll is bounded, not permission to infer
        self.assertTrue(force()) # exact check refuses the revoked boundary
        state[0]=False;time[0]=1.0
        self.assertTrue(poll());self.assertTrue(force());self.assertEqual(len(checks),2)

    def test_boundary_stop_prevents_inference_and_promotion_even_with_scan_poll_false(self):
        source=self.add(self.p1,'history','Cobalt priority note','saved response')
        row=self.request('Review the subject of cobalt in this project only')
        calls=[];boundary_checks=[]
        def boundary():
            boundary_checks.append(True)
            return len(boundary_checks)>=2
        with self.assertRaises(InterruptedError):
            review(self.store.path,self.jobs,self.root,row,ask=lambda packet,n:calls.append(packet) or 'C'+str(source),
                   cancelled=lambda:False,boundary_cancelled=boundary)
        self.assertEqual(calls,[])
        receipt=next((self.root/'subject-reviews').glob('subject-'+str(row['id'])+'-*.sqlite3'))
        with closing(sqlite3.connect(receipt)) as db,db:
            self.assertEqual(db.execute('SELECT count(*) FROM batches').fetchone()[0],0)
            self.assertFalse(json.loads(db.execute("SELECT value FROM metadata WHERE key='coverage'").fetchone()[0])['complete_model_review'])


    def test_shared_registry_visibility_cached_by_page_but_rechecked_at_model_boundary(self):
        rows=[]
        for n in range(20000):
            prompt='Unrelated historical note'
            if n==10:prompt='Cobalt primary record'
            rows.append(('registered',self.p1,'chat',prompt,'responded','stored'))
        rows.append(('unregistered',self.p1,'chat','Cobalt hidden record','responded','private'))
        with closing(sqlite3.connect(self.store.path)) as db,db:
            db.executemany('INSERT INTO conversation_requests(chat_id,project,mode,prompt,state,response) VALUES(?,?,?,?,?,?)',rows)
        ident=self.store.submit('current',self.p1,'chat','Review the subject of cobalt',discussion=True)
        row=dict(self.store.get(ident),mobile_discussion=True)
        scope={'route':'shared_projects','project':self.p1,'thread':'current','projects':(self.p1,)}
        visibility_calls=[];packets=[]
        def visible(project,chat):
            visibility_calls.append((project,chat))
            return project==self.p1 and chat=='registered'
        response=review(self.store.path,self.jobs,self.root,row,
            ask=lambda packet,n:packets.append(packet) or 'Cobalt primary record.',
            remote_scope=scope,source_visible=visible)
        self.assertIn('Cobalt primary record',response)
        self.assertNotIn('Cobalt hidden record',''.join(packets))
        # Source scan and later-correction pass each validate at most one chat per page.
        self.assertLess(len(visibility_calls),700)
        self.assertTrue(packets)
        # Removal just after the scan, or after inference begins, cannot
        # authorize a reply or promotion using cached registry visibility.
        for remove_after_inference in (False,True):
            other=self.store.submit('current',self.p1,'chat','Review the subject of cobalt',discussion=True)
            source=dict(self.store.get(other),mobile_discussion=True);allowed=[True];calls=[]
            def verify(project,chat):
                return allowed[0] and project==self.p1 and chat=='registered'
            def progress(**facts):
                if not remove_after_inference and facts.get('complete_scan'):allowed[0]=False
            def ask(packet,n):
                calls.append(packet);allowed[0]=False;return 'Cobalt primary record.'
            with self.assertRaises(InterruptedError):
                review(self.store.path,self.jobs,self.root,source,ask=ask,progress=progress,
                       remote_scope=scope,source_visible=verify)
            self.assertEqual(len(calls),1 if remove_after_inference else 0)
            receipt=next((self.root/'subject-reviews').glob('subject-'+str(other)+'-*.sqlite3'))
            with closing(sqlite3.connect(receipt)) as db,db:
                self.assertEqual(db.execute('SELECT count(*) FROM batches').fetchone()[0],0)

    def test_dedicated_subject_turn_cannot_fall_into_normal_team_lane(self):
        from types import SimpleNamespace
        from deepthort_local.delegation import DelegationStore
        lanes=DelegationStore(self.store.path,self.root/'assets')
        mobile=self.store.submit('phone','p','chat','Review the subject of cobalt',discussion=True)
        with closing(sqlite3.connect(self.store.path)) as db,db:
            db.execute('CREATE TABLE IF NOT EXISTS mobile_request_receipts(request_id INTEGER PRIMARY KEY)')
            if not db.execute('SELECT 1 FROM mobile_request_receipts WHERE request_id=?',(mobile,)).fetchone():
                # The real mobile store has additional immutable receipt fields.
                if len(db.execute('PRAGMA table_info(mobile_request_receipts)').fetchall())==1:
                    db.execute('INSERT INTO mobile_request_receipts VALUES(?)',(mobile,))
                else:
                    columns=[r[1] for r in db.execute('PRAGMA table_info(mobile_request_receipts)')]
                    values={'key':'d'*64+':'+ 'a'*32,'project':'p','chat_id':'phone','prompt':'Review the subject of cobalt','mode':'chat','request_id':mobile}
                    db.execute('INSERT INTO mobile_request_receipts('+','.join(columns)+') VALUES('+','.join('?' for _ in columns)+')',[values[c] for c in columns])
        local=self.store.submit('offscreen','p','chat','Review the subject of cobalt',discussion=True)
        next_work=self.store.submit('another','q','draft_plan','Build the independent test')
        self.assertEqual(lanes.next_foreground()['id'],next_work)
        view=SimpleNamespace(is_removed=lambda p:False,allowed=lambda row:True)
        self.assertEqual(lanes.next_subject(priority=view)['id'],local)
        self.assertIsNone(lanes.next_subject(priority=SimpleNamespace(is_removed=lambda p:True)))
        self.store.change(next_work,'running','Background work remains active')
        self.assertIsNone(lanes.next_foreground())
        self.assertEqual(lanes.next_subject(priority=view)['id'],local)
    def test_entire_retained_history_chronology_numeric_correction_and_sources(self):
        oldest=self.add(self.p1,'old','The number 8 represented a speculative theory.','AI suggested a different interpretation.')
        correction=self.add(self.p1,'old','No, that was only a guess. I changed my view.','Noted.',date='2026-02-01 12:00:00')
        # Over three pages of distracting rows, including near-number matches.
        for n in range(203):self.add(self.p1,'noise','I wrote 18 items and 80 pages.',date='2026-03-01 12:00:00')
        other=self.add(self.p2,'separate','I compared eight in another project.','A historical suggestion.',date='2026-11-01 12:00:00')
        request=self.request('Review the subject of 8')
        answer,rows,coverage,batches,packets=self.execute(request)
        refs={r['ref'] for r in rows}
        self.assertEqual(refs,{'C'+str(oldest),'C'+str(correction),'C'+str(other)})
        self.assertEqual(coverage['conversation_rows_scanned'],206)
        self.assertEqual(coverage['matched_sources'],2)
        self.assertEqual(coverage['context_sources'],1)
        self.assertTrue(coverage['complete_scan'] and coverage['complete_model_review'])
        self.assertEqual([r['stamp'] for r in rows],sorted(r['stamp'] for r in rows))
        self.assertTrue(all(digest(r['record'])==r['record_sha'] for r in rows))
        self.assertIn('I changed my view',''.join(packets))
        self.assertIn('AI suggested',''.join(packets))
        self.assertIn('not a guarantee',answer)
        self.assertIn('C'+str(oldest),answer)
        self.assertTrue(batches and all(json.loads(b['refs']) for b in batches))
    def test_long_history_uses_bounded_read_pages_and_preserves_high_water(self):
        from unittest.mock import patch
        from deepthort_local import subject_recall as recall
        total=20000;rows=[]
        for i in range(total):
            project=self.p1;chat='noise';prompt='I wrote 18 items and 80 pages.'
            if i==10:chat='same';prompt='Cosmology original owner hypothesis.'
            if i in (11,12,17839):chat='same'
            if i==17839:prompt='Actually, I changed my mind about that.'
            if i==19975:chat='second';prompt='Cosmology later primary record.'
            if i==19990:project=self.p2;prompt='Cosmology foreign record.'
            rows.append((chat,project,'chat',prompt,'responded','Synthetic historical reply'))
        with closing(sqlite3.connect(self.store.path)) as db,db:
            db.executemany('INSERT INTO conversation_requests(chat_id,project,mode,prompt,state,response) VALUES(?,?,?,?,?,?)',rows)
        request=self.request('Review the subject of cosmology in this project only')
        count=0;opened=recall.open_read;new_id=None;packets=[]
        def counted(*args):
            nonlocal count
            count+=1
            return opened(*args)
        def progress(**facts):
            nonlocal new_id
            if new_id is None:
                # A newly arriving owner record while the review runs must
                # not appear as though it were part of the requested history.
                new_id=self.add(self.p1,'same','Cosmology future request.')
        def ask(packet,n):
            packets.append(packet)
            return 'Synthetic model boundary; source scope only.'
        with patch.object(recall,'open_read',side_effect=counted):
            answer=recall.review(self.store.path,self.jobs,self.root,request,ask=ask,progress=progress)
        ledger=next((self.root/'subject-reviews').glob('*.sqlite3'))
        with closing(sqlite3.connect(ledger)) as db,db:
            refs={r[0] for r in db.execute('SELECT ref FROM sources')}
            coverage=json.loads(db.execute("SELECT value FROM metadata WHERE key='coverage'").fetchone()[0])
        self.assertEqual(refs,{'C11','C12','C13','C17840','C19976'})
        self.assertEqual(coverage['conversation_rows_scanned'],total-1)
        self.assertTrue(coverage['complete_scan'] and coverage['complete_model_review'])
        self.assertLess(count,400)
        self.assertNotIn('C'+str(new_id),refs)
        self.assertNotIn('foreign record',''.join(packets))
        self.assertNotIn('future request',''.join(packets))
        self.assertIn('I changed my mind',''.join(packets))
    def test_explicit_scope_and_mobile_cannot_widen_scope(self):
        a=self.add(self.p1,'old','Cosmology in alpha')
        local=self.add(self.p1,'current','Cosmology in originating mobile chat')
        b=self.add(self.p2,'private','Cosmology in beta secret')
        request=self.request('Review the subject of cosmology in this project only')
        answer,rows,coverage,batches,packets=self.execute(request)
        refs={r['ref'] for r in rows}
        self.assertIn('C'+str(a),refs)
        self.assertIn('C'+str(local),refs)
        self.assertNotIn('C'+str(b),refs)
        self.assertEqual(coverage['scope'],'current project only')
        request=self.request('Review the subject of cosmology',mobile_discussion=True)
        answer,rows,coverage,batches,packets=self.execute(request)
        refs={r['ref'] for r in rows}
        self.assertNotIn('C'+str(a),refs)
        self.assertIn('C'+str(local),refs)
        self.assertNotIn('C'+str(b),refs)
        self.assertNotIn('beta secret',''.join(packets))
        self.assertEqual(coverage['scope'],'mobile originating conversation only')
    def test_task_and_permanent_notes_with_hashes_and_roles(self):
        with closing(sqlite3.connect(self.jobs)) as db,db:
            db.executescript("""CREATE TABLE jobs(id INTEGER PRIMARY KEY,project TEXT,chat_id TEXT);
                CREATE TABLE task_memory_notes(id INTEGER PRIMARY KEY,job_id INTEGER,role TEXT,focus TEXT,spec_sha TEXT,evidence_sha TEXT,note TEXT,stamp TEXT);""")
            db.execute("INSERT INTO jobs VALUES(1,?,?)",(self.p1,'task'))
            db.execute("INSERT INTO jobs VALUES(2,?,?)",(self.p2,'foreign'))
            db.execute("INSERT INTO task_memory_notes VALUES(1,1,'verification','Cosmology',?,?,'Historical test observation','2026-06-01 12:00:00')",('a'*64,'b'*64))
            db.execute("INSERT INTO task_memory_notes VALUES(2,2,'sentinel','Cosmology',?,?,'Foreign note','2026-06-02 12:00:00')",('c'*64,'d'*64))
        base=self.root/'permanent-memory';base.mkdir()
        note={'id':1,'role':'verification','project':self.p1,'chat_id':'task','spec_sha':'a'*64,'focus':'Cosmology','note':'Retained useful observation'}
        payload={'schema':'permanent-used-note-v1','source':note,'observation':{'id':'N1'},
                 'assessment':{'contribution':'helpful','review_quote':'accepted','review_reason':'accepted in review','id':'N1'}}
        raw=permanent_canonical(payload);seal=digest(raw)
        with closing(sqlite3.connect(base/'knowledge.sqlite3')) as db,db:
            db.execute('CREATE TABLE knowledge(digest TEXT,project TEXT,chat_id TEXT,spec_sha TEXT,note_id INTEGER,payload TEXT,stamp TEXT)')
            db.execute("INSERT INTO knowledge VALUES(?,?,?,?,?,?,'2026-07-01 12:00:00')",(seal,self.p1,'task','a'*64,1,raw))
            db.execute("INSERT INTO knowledge VALUES(?,?,?,?,?,?,'2026-07-01 12:00:00')",('0'*64,self.p1,'task','a'*64,1,raw))
        output,rows,coverage,batches,packets=self.execute(self.request('Review the subject of cosmology in this project only'))
        self.assertEqual({r['ref'] for r in rows},{'N1','P'+seal})
        self.assertEqual(coverage['invalid_permanent_records'],1)
        self.assertIn('Historical observation (verification)',''.join(packets))
        self.assertIn('Reviewed historical observation',''.join(packets))
        self.assertNotIn('Foreign note',''.join(packets))
    def test_later_explicit_correction_and_evidence_binding_export(self):
        first=self.add(self.p1,'old','Cosmology theory of 8')
        for n in range(8):self.add(self.p1,'old','Unrelated conversation '+str(n))
        later=self.add(self.p1,'old','Actually, I changed my mind about that.')
        request=self.request('Review subject cosmology')
        output,rows,coverage,batches,packets=self.execute(request)
        refs={r['ref'] for r in rows}
        self.assertIn('C'+str(first),refs)
        self.assertIn('C'+str(later),refs)
        self.assertEqual(coverage['later_correction_candidates'],1)
        ledger=latest_evidence(self.root,self.store.path,self.p1,'current')
        self.assertIsNotNone(ledger)
        self.assertIsNone(latest_evidence(self.root,self.store.path,self.p2,'current'))
        with self.assertRaises(PermissionError):evidence_binding(ledger,self.p1,'wrong-chat')
        with self.assertRaises(PermissionError):export_evidence(ledger,self.root/'unauthorized.jsonl',self.p2,'current')
        dest=export_evidence(ledger,self.root/'review.jsonl',self.p1,'current')
        records=[json.loads(line) for line in dest.read_text('utf-8').splitlines()]
        self.assertEqual(records[-1],{'type':'end','complete_export':True})
        self.assertEqual({r['ref'] for r in records if r['type']=='source'},refs)
        with self.assertRaises(FileExistsError):export_evidence(ledger,dest,self.p1,'current')
    def test_review_follows_named_primary_source_labels_once_without_recursing(self):
        first=self.add(self.p1,'past','My cosmology uses the label Amber Gate.','It is a hypothesis.')
        for n in range(6):self.add(self.p1,'past','Unrelated garden notes '+str(n))
        second=self.add(self.p1,'past','Amber Gate was later associated with a violet star.','Later thought.')
        # A different spelling and another project must not be silently matched.
        near=self.add(self.p1,'different','Amber Gates is an unrelated brand.')
        foreign=self.add(self.p2,'private','Amber Gate is private.')
        derived=self.add(self.p1,'past','What do you remember about cosmology?',
                         'Subject review: Amber Gate versus made-up material')
        request=self.request('What do you remember about cosmology in this project only?')
        calls=[]
        def ask(packet,n):
            calls.append(packet)
            if '"ref":"C'+str(first)+'"' in packet:return 'The original label was "Amber Gate". SOURCES_USED: C'+str(first)
            if '"ref":"C'+str(second)+'"' in packet:return 'A later thought about Amber Gate. SOURCES_USED: C'+str(second)
            return 'Combined primary-source overview.'
        output,rows,coverage,batches,_=self.execute(request,ask)
        refs={r['ref'] for r in rows}
        self.assertIn('C'+str(first),refs);self.assertIn('C'+str(second),refs)
        self.assertTrue(coverage['alias_sources_added']>=1)
        self.assertEqual(coverage['alias_count'],1)
        self.assertNotIn('C'+str(foreign),refs);self.assertNotIn('C'+str(near),refs)
        self.assertNotIn('C'+str(derived),refs)
        self.assertNotIn('made-up material',' '.join(calls))
        self.assertTrue(coverage['complete_model_review'])
        self.assertIn('Related terminology search added',output)

    def test_no_exact_topic_uses_one_model_search_hint_not_a_fabricated_memory(self):
        first=self.add(self.p1,'past','A fictional automobile needed amber paint.','Historical note')
        foreign=self.add(self.p2,'private','A private automobile detail.')
        request=self.request('What do you remember about vehicles in this project only?')
        stages=[]
        def ask(packet,n):
            stages.append(n)
            if n==0:return '{"search_terms":["automobile","truck"]}'
            return 'The historical automobile had amber paint. SOURCES_USED: C'+str(first)
        output,rows,coverage,batches,_=self.execute(request,ask)
        self.assertEqual(stages,[0,1])
        self.assertEqual(coverage['generated_search_terms_count'],2)
        self.assertEqual({row['ref'] for row in rows},{'C'+str(first)})
        self.assertNotIn('private',output)
        self.assertEqual(coverage['matched_sources'],1)
        self.assertTrue(coverage['complete_model_review'])
        # Unavailable terms never become remembered facts.
        request=self.request('What do you remember about spaceships in this project only?')
        output,rows,coverage,batches,_=self.execute(request,lambda *a:'{"search_terms":["invented label"]}')
        self.assertFalse(rows);self.assertFalse(batches)
        self.assertIn('No matching retained source',output)

    def test_model_failure_keeps_ledger_without_claiming_completion(self):
        self.add(self.p1,'past','Cosmology was a speculative idea')
        def fail(packet,n):raise RuntimeError('synthetic model error')
        output,rows,coverage,batches,_=self.execute(self.request('Review the subject of cosmology'),ask=fail)
        self.assertIn('did not finish',output)
        self.assertTrue(coverage['complete_scan'])
        self.assertFalse(coverage['complete_model_review'])
        self.assertEqual(len(rows),1)
        self.assertFalse(batches)

if __name__=='__main__':unittest.main()
