"""Original registry/store shared chat scope contracts; no personal project or native model."""
import json,sqlite3,tempfile,unittest
from contextlib import closing
from unittest.mock import patch
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from bridge import b64,sha  # compatibility shim adds original desktop package to sys.path
from deepthort_local.mobile_controller import MobileController
from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.job_queue import ChatRegistry,JobStore
from deepthort_local.team_delegation import TeamDelegationStore
from deepthort_local.project_queue import View,QueuePolicy

class App:
    def __init__(self,root):
        self.chats=ChatRegistry(root/'tabs.sqlite3')
        self.conversations=ConversationStore(root/'chat.sqlite3')
        self.jobs=JobStore(root/'jobs.sqlite3')
        self.project_queue=QueuePolicy(root/'priority.sqlite3')
        self.delegations=TeamDelegationStore(self.conversations.path,root/'creative')
        self.current_chat='untouched desktop selection'
        self.input='unsent desktop draft'
    def _chat_work_control(self,prompt):
        self._direct_chat_notice(prompt,'Receptionist: actual scoped fixture status')
        return True

class SharedChat(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();root=Path(self.tmp.name)
        self.app=App(root);self.private=root/'private'
        # Hold a strong reference to every mobile database connection. This
        # catches any missing explicit close even on platforms where an open
        # file can be unlinked and garbage collection would hide the defect.
        self.mobile_connections=[]
        connect=sqlite3.connect
        mobile_db=(self.private/'mobile.sqlite3').resolve()
        class TrackedConnection(sqlite3.Connection):
            explicitly_closed=False
            def close(self):
                super().close()
                self.explicitly_closed=True
        def tracked_connect(database,*args,**kwargs):
            if Path(database).resolve()!=mobile_db:return connect(database,*args,**kwargs)
            if 'factory' in kwargs:raise AssertionError('Unexpected mobile database factory')
            result=connect(database,*args,factory=TrackedConnection,**kwargs)
            self.mobile_connections.append(result)
            return result
        sqlite_patch=patch.object(sqlite3,'connect',side_effect=tracked_connect)
        sqlite_patch.start();self.addCleanup(sqlite_patch.stop)
        self.p1=str(root/'Authorised');self.p2=str(root/'Not authorised')
        self.chat=self.app.chats.create(self.p1,'Existing desktop chat')
        self.other=self.app.chats.create(self.p2,'Private project chat')
        self.controller=MobileController(self.app,self.private,'127.0.0.1',self.p1,port=0)
        self.host=self.controller.bridge
        self.device=self.pair([self.p1])
        self.token=sha(self.p1.encode());self.other_token=sha(self.p2.encode())
    def pair(self,projects):
        private=ec.generate_private_key(ec.SECP256R1())
        key=private.public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
        device=self.host.pair({'public_key':b64(key),'code':self.host.new_code(projects)})['device']
        if not hasattr(self,'keys'):self.keys={}
        self.keys[device]=private
        return device
    def tearDown(self):
        self.controller.stop()
        self.assertTrue(self.mobile_connections)
        for index,connection in enumerate(self.mobile_connections):
            with self.subTest(mobile_connection=index):
                # The HTTPS handlers own their own connections. Observe the
                # successful close on the creating thread instead of calling
                # a SQLite method from the teardown thread (which raises the
                # unrelated thread-affinity error even after closure).
                self.assertTrue(connection.explicitly_closed,'SQLite handle was not explicitly closed')
        self.tmp.cleanup()
    def send(self,key,prompt,kind='chat',thread=None,project=None):
        return self.host.shared_submit(self.device,{'project':project or self.token,'thread':self.chat if thread is None else thread,
             'prompt':prompt,'kind':kind,'request_id':key})
    def history(self,thread=None,project=None,**extra):
        return self.host.shared_history(self.device,{'project':project or self.token,'thread':thread or self.chat,**extra})
    def desktop(self,chat,project,prompt,response):
        ident=self.app.conversations.submit(chat,project,'chat',prompt,discussion=True)
        self.app.conversations.change(ident,'responded','Desktop',response=response,allowed=('pending',))
        return ident
    def test_viewer_epoch_changes_after_same_key_pairing_and_revoke(self):
        device=self.device
        first=self.host.shared_projects(device)['pairing_epoch']
        self.assertRegex(first,r'^[0-9a-f]{64}$')
        pub=self.keys[device].public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
        self.assertEqual(self.host.pair({'public_key':b64(pub),'code':self.host.new_code([self.p1])})['device'],device)
        self.assertNotEqual(first,self.host.shared_projects(device)['pairing_epoch'])
        self.host.revoke_all()
        with self.assertRaises(PermissionError):self.host.shared_projects(device)

    def test_existing_original_chat_both_directions_and_local_draft(self):
        self.desktop(self.chat,self.p1,'Desktop idea','Desktop response')
        self.desktop(self.other,self.p2,'Sensitive unrelated conversation','Unrelated response')
        self.assertEqual(self.host.shared_projects(self.device)['projects'][0]['id'],self.token)
        self.assertEqual(self.host.shared_threads(self.device,{'project':self.token})['threads'][0]['id'],self.chat)
        self.assertEqual(self.history()['exchanges'][0]['response'],'Desktop response')
        self.send('a'*32,'What if we write a silver forest story?')
        self.controller.tick()
        rows=self.app.conversations.thread(self.chat)
        self.assertEqual(len(rows),2)
        self.assertTrue(self.app.conversations.discussion_chat(rows[-1]['id']))
        self.assertEqual(self.app.current_chat,'untouched desktop selection')
        self.assertEqual(self.app.input,'unsent desktop draft')
        candidate=self.controller.next_discussion(View({}, {},paused=True))
        self.assertEqual(candidate['id'],rows[-1]['id'])
        self.app.conversations.change(rows[-1]['id'],'responded','Native model fixture',response='Silver forest story',allowed=('pending',))
        self.desktop(self.chat,self.p1,'Desktop followup','Shared followup')
        self.assertEqual([r['response'] for r in self.history()['exchanges']],['Desktop response','Silver forest story','Shared followup'])
        self.send('a'*32,'What if we write a silver forest story?');self.controller.tick()
        self.assertEqual(len(self.app.conversations.thread(self.chat)),3)
    def test_scope_forgery_and_legacy_pair_no_shared_access(self):
        with self.assertRaises(PermissionError):self.history(project=self.other_token,thread=self.other)
        with self.assertRaises(PermissionError):self.history(thread=self.other)
        with self.assertRaises(PermissionError):self.send('b'*32,'Forgery',thread=self.other)
        with self.assertRaises(PermissionError):self.host.shared_threads(self.device,{'project':self.other_token})
        legacy=self.pair([])
        self.assertEqual(self.host.shared_projects(legacy)['projects'],[]);self.assertRegex(self.host.shared_projects(legacy)['pairing_epoch'],r'^[0-9a-f]{64}$')
        with self.assertRaises(PermissionError):self.host.shared_history(legacy,{'project':self.token,'thread':self.chat})
    def test_creation_reopen_idempotence_and_scope_binding(self):
        self.send('c'*32,'New story','create',thread='');self.controller.tick()
        receipt=self.host.shared_result(self.device,{'project':self.token,'request_id':'c'*32})
        new=receipt['conversation']
        self.assertEqual(receipt['state'],'accepted')
        self.assertIn((new,'New story'),self.app.chats.list(self.p1))
        self.send('c'*32,'New story','create',thread='');self.controller.tick()
        self.assertEqual(sum(x[0]==new for x in self.app.chats.list(self.p1)),1)
        with self.assertRaises(ValueError):self.send('c'*32,'Another title','create',thread='')
        self.app.chats.close(new,self.p1)
        self.assertTrue(self.app.chats.mobile_thread(self.p1,new)['closed'])
        self.send('d'*32,'','reopen',thread=new);self.controller.tick()
        self.assertFalse(self.app.chats.mobile_thread(self.p1,new)['closed'])
        self.send('e'*32,'Status',thread=new);self.controller.tick()
        self.assertEqual(self.history(thread=new)['exchanges'][-1]['response'],'Receptionist: actual scoped fixture status')
        with self.assertRaises(ValueError):self.send('e'*32,'Status',thread=self.chat)
        self.send('f'*32,'Build a Windows app','work',thread=new);self.controller.tick()
        self.assertTrue(self.app.conversations.semantic_owner(self.app.conversations.thread(new)[-1]))
    def test_restart_and_revocation_pending_scope(self):
        self.send('1'*32,'What if we write a story?')
        pin=self.host.pin
        self.controller.stop()
        self.controller=MobileController(self.app,self.private,'127.0.0.1',self.p1,port=0);self.host=self.controller.bridge
        self.assertEqual(self.host.pin,pin)
        self.assertEqual(self.host.shared_projects(self.device)['projects'][0]['id'],self.token)
        self.controller.tick()
        self.assertEqual(len(self.app.conversations.thread(self.chat)),1)
        self.send('2'*32,'A second question')
        self.host.revoke_all();self.controller.tick()
        self.assertEqual(len(self.app.conversations.thread(self.chat)),1)
        with self.assertRaises(PermissionError):self.history()
    def test_signed_shared_https_endpoints(self):
        import ssl,time,secrets,urllib.request,urllib.error
        from cryptography.hazmat.primitives import hashes
        self.host.start()
        context=ssl.create_default_context(cafile=str(self.host.cert))
        def post(path,data,signed=True):
            raw=json.dumps(data,separators=(',',':')).encode()
            headers={'Content-Type':'application/json'}
            if signed:
                stamp=str(int(time.time()));nonce=b64(secrets.token_bytes(32))
                packet=('POST\n'+path+'\n'+self.device+'\n'+stamp+'\n'+nonce+'\n'+sha(raw)).encode('ascii')
                headers.update({'X-Cobble-Device':self.device,'X-Cobble-Time':stamp,'X-Cobble-Nonce':nonce,
                    'X-Cobble-Signature':b64(self.keys[self.device].sign(packet,ec.ECDSA(hashes.SHA256())))})
            request=urllib.request.Request('https://127.0.0.1:'+str(self.host.port)+path,data=raw,headers=headers,method='POST')
            with urllib.request.urlopen(request,context=context,timeout=10) as response:return json.load(response)
        self.assertEqual(post('/projects',{})['projects'][0]['id'],self.token)
        self.assertEqual(post('/threads',{'project':self.token})['threads'][0]['id'],self.chat)
        self.assertEqual(post('/shared-work',{'project':self.token,'thread':self.chat})['work']['counts'],{})
        with self.assertRaises(urllib.error.HTTPError):post('/shared-history',{'project':self.token,'thread':self.other})
        with self.assertRaises(urllib.error.HTTPError):post('/projects',{},False)
    def test_original_scoped_progress_and_pending_approval(self):
        pending=self.app.jobs.submit(self.p1,self.chat,'build','Synthetic requested build')
        self.app.jobs.change(pending,'waiting_approval','Original review required')
        running=self.app.jobs.submit(self.p1,self.chat,'vision','Synthetic rendering')
        self.app.jobs.change(running,'running','Rendering fixture frame')
        private=self.app.jobs.submit(self.p2,self.other,'vision','Private fixture')
        self.app.jobs.change(private,'running','Private unrelated marker')
        req=self.app.conversations.submit(self.chat,self.p1,'draft_plan','Original plan')
        draft=self.app.conversations.save_draft(req,[{'path':'demo.txt','description':'Synthetic plan'}])
        self.app.project_queue.sync([(self.p1,self.chat),(self.p2,self.other)])
        result=self.host.shared_work(self.device,{'project':self.token,'thread':self.chat})
        self.assertEqual(result['work']['counts'],{'running':1,'waiting_approval':1})
        self.assertEqual({r['id'] for r in result['work']['jobs']},{pending,running})
        self.assertNotIn('Private unrelated marker',json.dumps(result))
        plan=result['planning']['requests'][0]
        self.assertEqual((plan['id'],plan['draft_id'],plan['draft_state']),(req,draft,'draft'))
        self.assertIn('approve through the original desktop review',plan['next_action'])
        self.assertTrue(result['policy']['admission_allowed'])
        with self.assertRaises(PermissionError):self.host.shared_work(self.device,{'project':self.other_token,'thread':self.other})
        with self.assertRaises(PermissionError):self.host.shared_work(self.device,{'project':self.token,'thread':self.other})

    def test_cooperative_hold_resume_preserves_jobs_approvals_other_scopes_and_draft(self):
        job=self.app.jobs.submit(self.p1,self.chat,'vision','Synthetic running job')
        self.app.jobs.change(job,'running','Still rendering')
        waiting=self.app.jobs.submit(self.p1,self.chat,'build','Waiting approval')
        self.app.jobs.change(waiting,'waiting_approval','Needs local approval')
        self.app.project_queue.sync([(self.p1,self.chat),(self.p2,self.other)])
        before=[self.app.jobs.get(job),self.app.jobs.get(waiting)]
        self.send('7'*32,'','hold');self.controller.tick()
        receipt=self.host.shared_result(self.device,{'project':self.token,'request_id':'7'*32})
        self.assertEqual(receipt['state'],'accepted')
        self.assertIn('Already running work continues',receipt['detail'])
        self.assertTrue(self.app.project_queue.mobile_scope_state(self.p1,self.chat)['task_held'])
        self.assertTrue(self.app.project_queue.mobile_scope_state(self.p2,self.other)['admission_allowed'])
        self.assertEqual(self.app.conversations.get(receipt['request'])['state'],'responded')
        self.assertIn('Already running work continues',self.history()['exchanges'][-1]['response'])
        self.send('8'*32,'','resume');self.controller.tick()
        self.assertFalse(self.app.project_queue.mobile_scope_state(self.p1,self.chat)['task_held'])
        self.assertEqual([self.app.jobs.get(job),self.app.jobs.get(waiting)],before)
        self.assertEqual(self.app.current_chat,'untouched desktop selection')
        self.assertEqual(self.app.input,'unsent desktop draft')

    def test_queue_control_retry_does_not_reapply_after_desktop_override_and_revocation(self):
        self.app.project_queue.sync([(self.p1,self.chat)])
        self.send('9'*32,'','hold');self.controller.tick()
        receipt=self.host.shared_result(self.device,{'project':self.token,'request_id':'9'*32})
        # Simulate crash after the original policy+receipt commit, before the transport link.
        with closing(sqlite3.connect(self.host.db)) as db,db:
            db.execute("UPDATE shared_requests SET original_id=NULL,result_chat=NULL,result_detail=NULL WHERE device=? AND request_key=?",(self.device,'9'*32))
        self.app.project_queue.hold(self.p1,self.chat,held=False)
        self.controller.tick()
        self.assertFalse(self.app.project_queue.mobile_scope_state(self.p1,self.chat)['task_held'])
        again=self.host.shared_result(self.device,{'project':self.token,'request_id':'9'*32})
        self.assertEqual(receipt,again)
        self.assertEqual(len(self.app.conversations.thread(self.chat)),1)
        with self.assertRaises(ValueError):self.send('9'*32,'','resume')
        self.send('0'*32,'','hold')
        self.host.revoke_all();self.controller.tick()
        self.assertFalse(self.app.project_queue.mobile_scope_state(self.p1,self.chat)['task_held'])
        with self.assertRaises(PermissionError):self.host.shared_work(self.device,{'project':self.token,'thread':self.chat})

    def test_explicit_natural_queue_control_not_team_and_unsupported_stop_honest(self):
        self.app.project_queue.sync([(self.p1,self.chat)])
        job=self.app.jobs.submit(self.p1,self.chat,'vision','Running fixture')
        self.app.jobs.change(job,'running','Still rendering')
        before=self.app.jobs.get(job)
        prompt='Receptionist, hold future work in this conversation'
        self.send('3'*32,prompt);self.controller.tick()
        row=self.app.conversations.thread(self.chat)[-1]
        self.assertEqual(row['prompt'],prompt)
        self.assertTrue(self.app.project_queue.mobile_scope_state(self.p1,self.chat)['task_held'])
        self.assertEqual(row['state'],'responded')
        self.assertFalse(self.app.conversations.semantic_owner(row))
        self.send('4'*32,'Stop current task','work');self.controller.tick()
        self.assertEqual(self.app.jobs.get(job),before)
        row=self.app.conversations.thread(self.chat)[-1]
        self.assertIn('has not stopped',row['response'])
        self.assertFalse(self.app.conversations.semantic_owner(row))
    def test_control_cannot_resume_removed_project_or_global_hold(self):
        self.app.project_queue.sync([(self.p1,self.chat)])
        self.app.project_queue.set_paused(True)
        self.send('5'*32,'','resume');self.controller.tick()
        self.assertFalse(self.app.project_queue.mobile_scope_state(self.p1,self.chat)['admission_allowed'])
        self.assertTrue(self.app.project_queue.paused())
        self.app.project_queue.remove(self.p1)
        self.send('6'*32,'','resume');self.controller.tick()
        receipt=self.host.shared_result(self.device,{'project':self.token,'request_id':'6'*32})
        self.assertEqual(receipt['state'],'failed')
        self.assertTrue(self.app.project_queue.mobile_scope_state(self.p1,self.chat)['project_removed'])

    def test_exact_scope_paginates_without_duplicates(self):
        for n in range(45):self.desktop(self.chat,self.p1,'Prompt '+str(n),'Response '+str(n))
        newest=self.history();old=self.history(before=newest['before'])
        ids=[r['id'] for r in old['exchanges']+newest['exchanges']]
        self.assertEqual(len(ids),45);self.assertEqual(ids,sorted(set(ids)))
if __name__=='__main__':unittest.main()
