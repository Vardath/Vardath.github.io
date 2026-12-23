"""Synthetic subject evidence privacy, with real original stores and paired keys.
Shared review uses exact granted project scope; legacy stays in its conversation.
"""
import json,sqlite3,unittest
from contextlib import closing
from pathlib import Path
from cryptography.hazmat.primitives import serialization
import test_shared_chat
from bridge import b64,sha
from deepthort_local.subject_recall import review,evidence_binding,latest_evidence,export_evidence

class SubjectAccess(test_shared_chat.SharedChat):
    def test_own_review_visible_other_device_and_owner_review_withheld(self):
        # Both devices may read saved chats in p1. Origin device is additionally
        # granted p2, but the interim review still only reads its originating chat.
        device1=self.pair([self.p1,self.p2]);device2=self.pair([self.p1]);self.device=device1
        self.desktop(self.chat,self.p1,'Cobalt primary note: LOCAL-CONTEXT-81','Local response')
        self.desktop(self.other,self.p2,'Cobalt unrelated secret: PRIVATE-P2-999','Unshared primary response')
        owner=self.app.conversations.submit(self.chat,self.p1,'chat','Review what we discussed about cobalt',discussion=True)
        owner_packets=[]
        owner_row=self.app.conversations.get(owner)
        owner_answer=review(self.app.conversations.path,None,Path(self.tmp.name)/'state',owner_row,
            ask=lambda packet,index:owner_packets.append(packet) or 'PRIVATE-P2-999 was observed by owner-local review.')
        self.assertIn('PRIVATE-P2-999',' '.join(owner_packets))
        self.app.conversations.change(owner,'responded','Original owner subject review',response=owner_answer,allowed=('pending',))
        path=latest_evidence(Path(self.tmp.name)/'state',self.app.conversations.path,self.p1,self.chat)
        self.assertIsNotNone(path)
        self.assertFalse(evidence_binding(path,self.p1,self.chat)['remote'])
        exported=export_evidence(path,Path(self.tmp.name)/'owner.jsonl',self.p1,self.chat)
        self.assertIn('PRIVATE-P2-999',exported.read_text())
        self.assertIn('PRIVATE-P2-999',self.app.conversations.get(owner)['response'])
        key='f'*32;prompt='Review what we discussed about cobalt in this project only'
        self.send(key,prompt);self.controller.tick()
        row=self.app.conversations.thread(self.chat)[-1]
        scope=self.host.subject_scope(row,expected_device=device1)
        self.assertEqual(scope['projects'],(self.p1,));self.assertEqual(scope['thread'],self.chat)
        with self.assertRaises(PermissionError):self.host.subject_scope(row,expected_device=device2)
        packets=[];answer=review(self.app.conversations.path,None,Path(self.tmp.name)/'state',row,
            ask=lambda packet,index:packets.append(packet) or 'Cobalt marker LOCAL-CONTEXT-81.')
        self.assertIn('LOCAL-CONTEXT-81',' '.join(packets))
        self.assertNotIn('PRIVATE-P2-999',' '.join(packets))
        self.app.conversations.change(row['id'],'responded','Remote subject review fixture',response=answer,allowed=('pending',))
        data={'project':self.token,'thread':self.chat}
        own=self.host.shared_history(device1,data)['exchanges']
        narrower=self.host.shared_history(device2,data)['exchanges']
        self.assertIn('LOCAL-CONTEXT-81',own[-1]['response'])
        self.assertNotIn('PRIVATE-P2-999',json.dumps(own))
        self.assertEqual(narrower[-1]['prompt'],'[Restricted subject review]')
        self.assertNotIn('LOCAL-CONTEXT-81',narrower[-1]['response'])
        self.assertNotIn('PRIVATE-P2-999',json.dumps(narrower))
        # The ordinary model's history selector cannot reintroduce either
        # derived result into another device's regular reply.
        self.device=device2;self.send('e'*32,'What else do you think?');self.controller.tick()
        follow=self.app.conversations.thread(self.chat)[-1]
        history=self.app.conversations.prior_chat_exchanges(follow)
        self.assertNotIn('PRIVATE-P2-999',json.dumps(history))
        self.assertNotIn('Cobalt marker LOCAL-CONTEXT-81.',json.dumps(history))
        self.assertIn('Cobalt primary note',json.dumps(history))
        recent=self.app.conversations.recent_chat_exchange(self.chat,self.p1,before_id=follow['id'])
        self.assertNotIn('LOCAL-CONTEXT-81',recent['response'])
        self.assertIn('Derived subject review',recent['response'])
        # Re-pair same key after revocation: previous epoch must never revive.
        self.host.revoke_all()
        with self.assertRaises(PermissionError):self.host.shared_history(device1,data)
        pub=self.keys[device1].public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
        self.assertEqual(self.host.pair({'public_key':b64(pub),'code':self.host.new_code([self.p1])})['device'],device1)
        with self.assertRaises(PermissionError):self.host.subject_scope(row,expected_device=device1)
        self.assertNotIn('Cobalt marker LOCAL-CONTEXT-81.',json.dumps(self.host.shared_history(device1,data)))
        self.assertIn('PRIVATE-P2-999',self.app.conversations.get(owner)['response']) # local evidence unchanged

    def test_shared_project_snapshot_recall_restart_and_reduction(self):
        mine=self.pair([self.p1,self.p2]);narrow=self.pair([self.p1]);self.device=mine
        first=self.desktop(self.chat,self.p1,'Cobalt owner first scope marker','Local response')
        second=self.desktop(self.other,self.p2,'Cobalt granted second scope marker','Local response')
        p3=str(Path(self.tmp.name)/'unshared');third_chat=self.app.chats.create(p3,'Unshared')
        self.desktop(third_chat,p3,'Cobalt forbidden third scope marker','Private response')
        self.desktop('unregistered',self.p2,'Cobalt forbidden unregistered marker','Private response')
        self.send('7'*32,'Review the subject of cobalt');self.controller.tick()
        row=self.app.conversations.thread(self.chat)[-1];scope=self.host.subject_scope(row)
        self.assertEqual(scope['projects'],tuple(sorted((self.p1,self.p2))))
        self.controller.stop()
        from deepthort_local.mobile_controller import MobileController
        self.controller=MobileController(self.app,self.private,'127.0.0.1',self.p1,port=0);self.host=self.controller.bridge
        self.assertEqual(self.host.subject_scope(row),scope)
        packets=[]
        def ask(packet,index):
            packets.append(packet)
            return 'C'+str(first)+' C'+str(second)+' Cobalt granted second scope marker'
        def cancelled():
            try:self.host.subject_scope(row);return False
            except PermissionError:return True
        answer=review(self.app.conversations.path,self.app.jobs.path,Path(self.tmp.name)/'state',row,ask=ask,cancelled=cancelled,
            remote_scope=scope,source_visible=self.host.subject_source_visible,
            promote_remote=lambda ledger:self.host.promote_subject(row,self.app.jobs.path,ledger,cancelled))
        joined=' '.join(packets)
        self.assertIn('Cobalt owner first scope marker',joined);self.assertIn('Cobalt granted second scope marker',joined)
        self.assertNotIn('forbidden third scope',joined);self.assertNotIn('forbidden unregistered',joined)
        path=latest_evidence(Path(self.tmp.name)/'state',self.app.conversations.path,self.p1,self.chat)
        self.assertEqual(evidence_binding(path,self.p1,self.chat)['shared_projects'],list(scope['projects']))
        self.app.conversations.change(row['id'],'responded','Remote subject review fixture',response=answer,allowed=('pending',))
        data={'project':self.token,'thread':self.chat}
        self.assertIn('granted second scope marker',json.dumps(self.host.shared_history(mine,data)))
        self.assertNotIn('granted second scope marker',json.dumps(self.host.shared_history(narrow,data)))
        from deepthort_local.permanent_memory import preferred_conversation_refs
        self.assertIn(second,preferred_conversation_refs(self.app.jobs.path,self.p2,self.other,row['id']+1,{'cobalt'}))
        # Synthetic change to persisted grants models a narrower local policy.
        with closing(sqlite3.connect(self.host.db)) as db,db:
            db.execute('DELETE FROM shared_grants WHERE device=? AND project=?',(mine,self.p2))
        with self.assertRaises(PermissionError):self.host.subject_scope(row)
        self.assertNotIn('granted second scope marker',json.dumps(self.host.shared_history(mine,data)))
        self.assertIn('granted second scope marker',self.app.conversations.get(row['id'])['response'])

    def test_old_shared_admission_cannot_expand_on_upgrade(self):
        self.device=self.pair([self.p1,self.p2])
        self.desktop(self.chat,self.p1,'Cobalt original room marker','Local response')
        second_chat=self.app.chats.create(self.p1,'Other shared room')
        self.desktop(second_chat,self.p1,'Cobalt new scope must not appear','Local response')
        self.send('4'*32,'Review the subject of cobalt');self.controller.tick()
        row=self.app.conversations.thread(self.chat)[-1]
        with closing(sqlite3.connect(self.host.db)) as db,db:
            db.execute("UPDATE mobile_subject_admissions SET route='shared',projects_json=? WHERE device=? AND request_key=?",(json.dumps([self.p1]),self.device,'4'*32))
        scope=self.host.subject_scope(row);self.assertEqual(scope['route'],'shared')
        packets=[]
        review(self.app.conversations.path,None,Path(self.tmp.name)/'state',row,
            ask=lambda packet,index:packets.append(packet) or 'Original room marker',
            remote_scope=scope,source_visible=self.host.subject_source_visible)
        self.assertIn('Cobalt original room marker',' '.join(packets))
        self.assertNotIn('new scope must not appear',' '.join(packets))

    def test_revoked_pending_review_never_enters_original_store(self):
        self.send('d'*32,'Review the subject of cobalt')
        # Explicit re-pair invalidates old admission even when project is the same.
        pub=self.keys[self.device].public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
        self.host.pair({'public_key':b64(pub),'code':self.host.new_code([self.p1])})
        self.controller.tick()
        self.assertEqual(self.app.conversations.thread(self.chat),[])
        self.assertEqual(self.host.shared_result(self.device,{'project':self.token,'request_id':'d'*32})['state'],'failed')

    def test_subject_cancellation_revalidates_after_inference(self):
        self.desktop(self.chat,self.p1,'Cobalt marker is primary context','Observed context')
        self.send('b'*32,'Review the subject of cobalt');self.controller.tick()
        row=self.app.conversations.thread(self.chat)[-1]
        def cancelled():
            try:self.host.subject_scope(row);return False
            except PermissionError:return True
        def ask(packet,index):
            self.assertIn('Cobalt marker',packet)
            self.host.revoke_all()
            return 'This post-revocation result must never be delivered'
        with self.assertRaises(InterruptedError):
            review(self.app.conversations.path,None,Path(self.tmp.name)/'state',row,ask=ask,cancelled=cancelled)
        with self.assertRaises(PermissionError):self.host.subject_scope(row)
        path=latest_evidence(Path(self.tmp.name)/'state',self.app.conversations.path,self.p1,self.chat)
        with closing(sqlite3.connect(path)) as db,db:
            self.assertEqual(db.execute('SELECT count(*) FROM batches').fetchone()[0],0)
            coverage=json.loads(db.execute("SELECT value FROM metadata WHERE key='coverage'").fetchone()[0])
        self.assertFalse(coverage['complete_model_review'])

    def test_paired_useful_promotion_keeps_original_scope_and_epoch(self):
        from deepthort_local.permanent_memory import preferred_conversation_refs
        mine=self.device
        local=self.desktop(self.chat,self.p1,'Cobalt owner note: LOCAL','Local response')
        foreign=self.desktop(self.other,self.p2,'Cobalt private other project','Other response')
        second=self.pair([self.p1]);self.device=second
        self.send('1'*32,'Cobalt other device statement');self.controller.tick()
        other=self.app.conversations.thread(self.chat)[-1]
        self.app.conversations.change(other['id'],'responded','Fixture',response='Other',allowed=('pending',))
        self.device=mine;self.send('2'*32,'Cobalt own mobile statement');self.controller.tick()
        own=self.app.conversations.thread(self.chat)[-1]
        self.app.conversations.change(own['id'],'responded','Fixture',response='Own',allowed=('pending',))
        self.send('3'*32,'Review the subject of cobalt');self.controller.tick()
        row=self.app.conversations.thread(self.chat)[-1]
        jobs=self.app.jobs.path
        def ask(packet,n):
            return ', '.join('C'+str(i) for i in (local,foreign,other['id'],own['id']) if ('"ref":"C'+str(i)+'"') in packet)
        def cancelled():
            try:self.host.subject_scope(row,expected_device=mine);return False
            except PermissionError:return True
        answer=review(self.app.conversations.path,jobs,Path(self.tmp.name)/'state',row,
            ask=ask,cancelled=cancelled,promote_remote=lambda ledger:self.host.promote_subject(row,jobs,ledger,cancelled))
        self.assertIn('2 new exact source records retained',answer)
        self.assertEqual(set(preferred_conversation_refs(jobs,self.p1,self.chat,row['id']+1,{'cobalt'})),{local,own['id']})
        self.assertEqual(preferred_conversation_refs(jobs,self.p2,self.other,row['id']+1,{'cobalt'}),{})
        # Previously approved promotion remains local, but revoked pairing
        # cannot add more records, even after the same phone is paired again.
        self.host.revoke_all()
        with self.assertRaises(InterruptedError):
            self.host.promote_subject(row,jobs,None,cancelled)
        self.assertEqual(set(preferred_conversation_refs(jobs,self.p1,self.chat,row['id']+1,{'cobalt'})),{local,own['id']})

    def test_legacy_scope_and_revoked_epoch(self):
        legacy=self.pair([]);key='c'*32;prompt='Review the subject of cobalt'
        self.host.chat(legacy,{'prompt':prompt,'request_id':key,'kind':'chat'});self.controller.tick()
        chat=self.controller.chat_id(legacy);row=self.app.conversations.thread(chat)[0]
        self.assertEqual(self.host.subject_scope(row,expected_device=legacy)['projects'],(self.p1,))
        self.app.conversations.change(row['id'],'responded','Legacy subject fixture',response='Subject review: OWN-LEGACY-ONLY',allowed=('pending',))
        self.assertIn('OWN-LEGACY-ONLY',json.dumps(self.host.history(legacy)))
        self.assertNotIn('OWN-LEGACY-ONLY',json.dumps(self.host.history(self.device)))
        pub=self.keys[legacy].public_key().public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
        self.host.pair({'public_key':b64(pub),'code':self.host.new_code([])})
        self.assertNotIn('OWN-LEGACY-ONLY',json.dumps(self.host.history(legacy)))

if __name__=='__main__':unittest.main()
