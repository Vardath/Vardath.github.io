"""Owned loopback-only synthetic Cobble chat fixture for Android UI/keystore CI."""
import json,sys,time,threading
from pathlib import Path
from deepthort_local.mobile_transport import MobileBridge
from deepthort_local.mobile_controller import MobileController
from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.job_queue import ChatRegistry
from deepthort_local.team_delegation import TeamDelegationStore

class App:
    def __init__(self,root):
        self.conversations=ConversationStore(root/'chat.sqlite3')
        self.chats=ChatRegistry(root/'tabs.sqlite3')
        self.delegations=TeamDelegationStore(self.conversations.path,root/'creative')
    def _chat_work_control(self,prompt):
        self._direct_chat_notice(prompt,'Receptionist: Synthetic fixture progress 3/5.')
        return True

root=Path(sys.argv[1]);root.mkdir()
app=App(root);controller=MobileController(app,root/'private','127.0.0.1','(general)')
host=controller.bridge;host.start()
shared=app.chats.create('(general)','Owned attachment fixture')
(root/'pair.json').write_text(json.dumps({'pin':host.pin,'code':host.new_code(['(general)'])}),encoding='utf-8')
try:
    while True:
        if (root/'revoke-viewer').is_file() and not (root/'viewer-revoked').exists():
            host.revoke_all()
            (root/'viewer-revoked').write_text('REVOKED\n',encoding='utf-8')
        controller.tick()
        for device in host.paired_devices():
            for row in app.conversations.thread(controller.chat_id(device)):
                if row['state']=='pending' and app.conversations.discussion_chat(row['id']):
                    app.conversations.change(row['id'],'running','Fixture response',allowed=('pending',))
                    app.conversations.change(row['id'],'responded','Fixture response',response='Fixture: Your silver forest idea is saved.',allowed=('running',))
        attached=[]
        import hashlib
        for row in app.conversations.thread(shared):
            for path in json.loads(row['attachments']):
                source=Path(path);attached.append({'name':source.name,'digest':hashlib.sha256(source.read_bytes()).hexdigest()})
        if attached:
            tmp=root/'attachments.tmp';tmp.write_text(json.dumps(attached),encoding='utf-8');tmp.replace(root/'attachments.json')
        time.sleep(.1)
finally:controller.stop()
