"""Original registry/store shared chat scope contracts; no personal project or native model."""
import json,tempfile,unittest
from pathlib import Path
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec
from bridge import b64,sha  # compatibility shim adds original desktop package to sys.path
from deepthort_local.mobile_controller import MobileController
from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.job_queue import ChatRegistry
from deepthort_local.team_delegation import TeamDelegationStore
from deepthort_local.project_queue import View

class App:
    def __init__(self,root):
        self.chats=ChatRegistry(root/'tabs.sqlite3')
        self.conversations=ConversationStore(root/'chat.sqlite3')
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
    def tearDown(self):self.controller.stop();self.tmp.cleanup()
    def send(self,key,prompt,kind='chat',thread=None,project=None):
        return self.host.shared_submit(self.device,{'project':project or self.token,'thread':self.chat if thread is None else thread,
             'prompt':prompt,'kind':kind,'request_id':key})
    def history(self,thread=None,project=None,**extra):
        return self.host.shared_history(self.device,{'project':project or self.token,'thread':thread or self.chat,**extra})
    def desktop(self,chat,project,prompt,response):
        ident=self.app.conversations.submit(chat,project,'chat',prompt,discussion=True)
        self.app.conversations.change(ident,'responded','Desktop',response=response,allowed=('pending',))
        return ident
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
        self.assertEqual(self.host.shared_projects(legacy),{'projects':[]})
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
        with self.assertRaises(urllib.error.HTTPError):post('/shared-history',{'project':self.token,'thread':self.other})
        with self.assertRaises(urllib.error.HTTPError):post('/projects',{},False)
    def test_exact_scope_paginates_without_duplicates(self):
        for n in range(45):self.desktop(self.chat,self.p1,'Prompt '+str(n),'Response '+str(n))
        newest=self.history();old=self.history(before=newest['before'])
        ids=[r['id'] for r in old['exchanges']+newest['exchanges']]
        self.assertEqual(len(ids),45);self.assertEqual(ids,sorted(set(ids)))
if __name__=='__main__':unittest.main()
