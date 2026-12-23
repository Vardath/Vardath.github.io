"""Tests actual original conversation store and mobile request idempotency."""
import tempfile,unittest
from pathlib import Path
from bridge import MobileBridge,b64
from deepthort_local.mobile_controller import MobileController
from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.job_queue import ChatRegistry
from deepthort_local.team_delegation import TeamDelegationStore
from deepthort_local.project_queue import View
from cryptography.hazmat.primitives import serialization
from cryptography.hazmat.primitives.asymmetric import ec

class App:
    def __init__(self,folder):
        self.conversations=ConversationStore(folder/'chat.sqlite3')
        self.chats=ChatRegistry(folder/'tabs.sqlite3')
        self.delegations=TeamDelegationStore(self.conversations.path,folder/'creative')
    def _chat_work_control(self,prompt):
        self._direct_chat_notice(prompt,'Receptionist: Real status from fixture')
        return True

class ControllerTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.app=App(self.root)
        self.controller=MobileController(self.app,self.root/'private','127.0.0.1','(general)',port=0)
        self.host=self.controller.bridge
        key=ec.generate_private_key(ec.SECP256R1()).public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
        self.device=self.host.pair({'code':self.host.new_code(),'public_key':b64(key)})['device']
    def tearDown(self):self.controller.stop();self.tmp.cleanup()
    def request(self,key,prompt,kind='chat'):
        self.host.chat(self.device,{'request_id':key,'prompt':prompt,'kind':kind})
    def test_main_thread_submission_and_retry_identity(self):
        key='a'*32; self.request(key,'What if we write a tale?'); self.controller.tick()
        rows=self.app.conversations.thread(self.controller.chat_id(self.device))
        self.assertEqual(len(rows),1); self.assertTrue(self.app.conversations.discussion_chat(rows[0]['id']))
        self.assertFalse(self.app.conversations.semantic_owner(rows[0]))
        self.app.conversations.change(rows[0]['id'],'running','Replying',allowed=('pending',))
        self.app.conversations.change(rows[0]['id'],'responded','Reply',response='A tale about stars',allowed=('running',))
        self.request(key,'What if we write a tale?');self.controller.tick()
        self.assertEqual(len(self.app.conversations.thread(rows[0]['chat_id'])),1)
        self.assertEqual(self.host.history(self.device)['messages'][-1]['content'],'A tale about stars')
        # Simulate crash after original submission but before bridge linkage.
        self.assertEqual(self.controller.submit(self.device,key,'What if we write a tale?','chat'),rows[0]['id'])
    def test_status_and_separate_work_lane(self):
        self.request('b'*32,'Status');self.controller.tick()
        self.assertEqual(self.host.history(self.device)['messages'][-1]['content'],'Receptionist: Real status from fixture')
        self.request('c'*32,'I like the idea of a new town.');self.controller.tick()
        row=self.controller.next_discussion(View({}, {},paused=True))
        self.assertTrue(row['mobile_discussion'])
        self.request('d'*32,'Build a Windows app at D:/SyntheticNewApp','work');self.controller.tick()
        rows=self.app.conversations.thread(self.controller.chat_id(self.device))
        self.assertTrue(self.app.conversations.semantic_owner(rows[-1]))
        self.assertFalse(self.app.conversations.discussion_chat(rows[-1]['id']))
    def test_named_app_request_from_ordinary_mobile_chat_keeps_scope(self):
        from deepthort_local.semantic_work import scope
        text='Build an offline spreadsheet editor'
        self.request('6'*32,text);self.controller.tick()
        row=self.app.conversations.thread(self.controller.chat_id(self.device))[-1]
        self.assertEqual(row['prompt'],text)
        self.assertTrue(self.app.conversations.semantic_owner(row))
        self.assertFalse(self.app.conversations.discussion_chat(row['id']))
        self.assertTrue(scope(row['prompt'],r'D:\Cobble',row['project']).allow_fresh)
        self.request('7'*32,'What do you think about a spreadsheet editor?');self.controller.tick()
        row=self.app.conversations.thread(self.controller.chat_id(self.device))[-1]
        self.assertFalse(self.app.conversations.semantic_owner(row))
        self.assertTrue(self.app.conversations.discussion_chat(row['id']))
    def test_history_wire_budget_preserves_complete_newest_exchanges(self):
        import json
        for i in range(24):
            key=f'{i:032x}';self.request(key,'🌊'*2000);self.controller.tick()
            rows=self.app.conversations.thread(self.controller.chat_id(self.device))
            ident=rows[-1]['id']
            self.app.conversations.change(ident,'running','Replying',allowed=('pending',))
            self.app.conversations.change(ident,'responded','Reply',response='🌊'*7000,allowed=('running',))
        messages=self.host.history(self.device)['messages']
        self.assertLessEqual(len(json.dumps({'messages':messages},separators=(',',':')).encode()),240000)
        self.assertEqual(messages[-2]['request_id'],f'{23:032x}')
        self.assertEqual(messages[-1]['request_id'],messages[-2]['request_id'])
        self.assertEqual([row['role'] for row in messages],['user','assistant']*(len(messages)//2))
        self.assertEqual(len(self.app.conversations.thread(self.controller.chat_id(self.device))),24)

    def test_revoked_pending_never_submits_and_other_scope_not_read(self):
        self.request('e'*32,'Discuss a story')
        self.host.revoke_all();self.controller.tick()
        self.assertEqual(self.app.conversations.thread(self.controller.chat_id(self.device)),[])
        other=self.app.conversations.submit('other','(general)','chat','Unrelated')
        self.assertIsNone(self.controller.read(self.device,other))
if __name__=='__main__':unittest.main()
