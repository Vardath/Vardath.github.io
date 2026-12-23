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
host=controller.bridge
original_history=host.history
poll_delay_lock=threading.Lock()
def history_with_owned_delay(device):
    with poll_delay_lock:
        delay=(root/'delay-poll-history').is_file() and not (root/'poll-history-started').exists()
        if delay:
            if (root/'poll-send-clicked').exists():
                raise AssertionError('Foreground click was not inside actual signed history wait')
            (root/'poll-history-started').write_text('SIGNED HISTORY STARTED\n',encoding='utf-8')
    if delay:
        deadline=time.monotonic()+20
        while not (root/'poll-send-clicked').is_file():
            if time.monotonic()>=deadline:raise TimeoutError('Foreground click missing during signed history wait')
            time.sleep(.05)
        (root/'poll-history-released').write_text('RELEASED AFTER FOREGROUND CLICK\n',encoding='utf-8')
    return original_history(device)
host.history=history_with_owned_delay
host.start()
shared=app.chats.create('(general)','Owned attachment fixture')
(root/'pair.json').write_text(json.dumps({'pin':host.pin,'code':host.new_code(['(general)'])}),encoding='utf-8')
try:
    outage_deadline=None
    original_pairing=None
    while True:
        if (root/'drop-viewer-bridge').is_file() and not (root/'viewer-bridge-dropped').exists():
            # Drop only the disposable signed HTTPS listener, not xrdp or
            # Android's network. No stored pairing or certificate is changed.
            original_pairing=(host.port,host.pin,sorted(host.paired_devices()))
            if not original_pairing[2]:raise AssertionError('No actual paired device before outage')
            host.stop()
            if host.server is not None:raise AssertionError('Owned bridge did not stop')
            import socket
            with socket.socket(socket.AF_INET,socket.SOCK_STREAM) as probe:
                probe.settimeout(2)
                if probe.connect_ex(('127.0.0.1',original_pairing[0]))==0:
                    raise AssertionError('Owned signed listener still reachable')
            outage_deadline=time.monotonic()+60
            (root/'viewer-bridge-dropped').write_text('STOPPED\n',encoding='utf-8')
        if outage_deadline is not None:
            if time.monotonic()>=outage_deadline:raise TimeoutError('Owned bridge recovery signal missing')
            if (root/'restore-viewer-bridge').is_file():
                host.start()
                if (host.port,host.pin,sorted(host.paired_devices()))!=original_pairing:
                    raise AssertionError('Owned bridge pairing or certificate changed on restart')
                outage_deadline=None
                (root/'viewer-bridge-restored').write_text('RESTORED SAME PAIRING\n',encoding='utf-8')
            else:
                time.sleep(.1)
                continue
        if (root/'revoke-viewer').is_file() and not (root/'viewer-revoked').exists():
            host.revoke_all()
            (root/'viewer-revoked').write_text('REVOKED\n',encoding='utf-8')
        controller.tick()
        for device in host.paired_devices():
            for row in app.conversations.thread(controller.chat_id(device)):
                if row['state']=='pending' and app.conversations.discussion_chat(row['id']):
                    app.conversations.change(row['id'],'running','Fixture response',allowed=('pending',))
                    app.conversations.change(row['id'],'responded','Fixture response',response='Fixture: Your silver forest idea is saved.',allowed=('running',))
        if (root/'poll-history-released').exists():
            matching=[row for device in host.paired_devices()
                for row in app.conversations.thread(controller.chat_id(device))
                if row['prompt']=='What if we keep a copper bell under a waterfall?' and row['state']=='responded']
            if matching:
                if len(matching)!=1:raise AssertionError('Foreground request duplicated')
                if not (root/'poll-foreground-receipt').exists():
                    (root/'poll-foreground-receipt').write_text('EXACTLY ONE REQUEST RESPONDED\n',encoding='utf-8')
        attached=[]
        import hashlib
        for row in app.conversations.thread(shared):
            for path in json.loads(row['attachments']):
                source=Path(path);attached.append({'name':source.name,'digest':hashlib.sha256(source.read_bytes()).hexdigest()})
        if attached:
            tmp=root/'attachments.tmp';tmp.write_text(json.dumps(attached),encoding='utf-8');tmp.replace(root/'attachments.json')
        time.sleep(.1)
finally:controller.stop()
