"""Explicitly started, authenticated Cobble mobile chat transport (no desktop input or elevation)."""
from __future__ import annotations
import base64, datetime, hashlib, hmac, ipaddress, json, re, secrets, sqlite3, ssl, threading, time
from contextlib import closing
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from cryptography import x509
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.x509.oid import NameOID

from . import mobile_attachments as files

from . import mobile_subject_access as subject_access

MAX_BODY=16384
def b64(value): return base64.urlsafe_b64encode(value).rstrip(b'=').decode('ascii')
def unb64(value):
    if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,1024}',value): raise ValueError('Invalid base64')
    return base64.b64decode(value+'='*((-len(value))%4),altchars=b'-_',validate=True)
def sha(value): return hashlib.sha256(value).hexdigest()
def private_ip(value):
    ip=ipaddress.ip_address(value)
    networks=('10.0.0.0/8','172.16.0.0/12','192.168.0.0/16','100.64.0.0/10','127.0.0.0/8')
    if ip.version!=4 or not any(ip in ipaddress.ip_network(n) for n in networks):raise ValueError('Choose a specific private IPv4 LAN or trusted VPN address')
    return ip

def certificate(folder, address):
    """One durable pinned local identity. Changing addresses requires explicit new pairing."""
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    cert_path,key_path=folder/'host.pem',folder/'host-key.pem'
    address=private_ip(address)
    if cert_path.exists()!=key_path.exists():raise ValueError('Incomplete host identity; repair locally before enabling')
    if not cert_path.exists():
        key=ec.generate_private_key(ec.SECP256R1())
        name=x509.Name([x509.NameAttribute(NameOID.COMMON_NAME,'Cobble Mobile local host')])
        now=datetime.datetime.now(datetime.timezone.utc)
        cert=(x509.CertificateBuilder().subject_name(name).issuer_name(name).public_key(key.public_key())
            .serial_number(x509.random_serial_number()).not_valid_before(now-datetime.timedelta(minutes=5))
            .not_valid_after(now+datetime.timedelta(days=365)).add_extension(x509.SubjectAlternativeName([x509.IPAddress(address)]),False)
            .add_extension(x509.BasicConstraints(ca=False,path_length=None),True).sign(key,hashes.SHA256()))
        key_path.write_bytes(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
        cert_path.write_bytes(cert.public_bytes(serialization.Encoding.PEM))
    cert=x509.load_pem_x509_certificate(cert_path.read_bytes())
    if address not in cert.extensions.get_extension_for_class(x509.SubjectAlternativeName).value.get_values_for_type(x509.IPAddress):
        raise ValueError('Host address changed. Disable the bridge and reset identity locally before pairing again.')
    return cert_path,key_path,cert.fingerprint(hashes.SHA256()).hex()

class MobileBridge:
    def __init__(self,folder,address,controller=None,port=8768):
        self.folder=Path(folder);self.address=str(private_ip(address));self.controller=controller
        self.cert,self.key,self.pin=certificate(self.folder,self.address)
        self.db=self.folder/'mobile.sqlite3';self.port=port
        self.lock=threading.RLock();self.chat_lock=threading.Lock()
        self.code=None;self.code_until=0;self.code_projects=();self.server=None;self.thread=None
        with closing(sqlite3.connect(self.db)) as db,db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS devices (id TEXT PRIMARY KEY, pub BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS nonces (device TEXT, nonce TEXT, expires INTEGER, PRIMARY KEY(device,nonce));
                CREATE TABLE IF NOT EXISTS mobile_inbox (device TEXT, request_key TEXT, prompt TEXT, kind TEXT, original_id INTEGER, PRIMARY KEY(device,request_key));
                CREATE TABLE IF NOT EXISTS shared_grants(device TEXT,project TEXT,PRIMARY KEY(device,project));
                CREATE TABLE IF NOT EXISTS shared_requests(device TEXT,request_key TEXT,project TEXT,thread TEXT,prompt TEXT,kind TEXT,original_id INTEGER,result_chat TEXT,error TEXT,PRIMARY KEY(device,request_key));
            """)
            if 'result_detail' not in {r[1] for r in db.execute('PRAGMA table_info(shared_requests)')}:
                db.execute('ALTER TABLE shared_requests ADD COLUMN result_detail TEXT')
            files.schema(db);files.cleanup(db)
        self.upload_slots=threading.BoundedSemaphore(2)
        with closing(sqlite3.connect(self.db)) as db,db:subject_access.schema(db)
    def new_code(self,projects=()):
        with self.lock:
            self.code=secrets.token_urlsafe(32);self.code_until=time.monotonic()+300
            self.code_projects=tuple(dict.fromkeys(projects))
            return self.code
    def revoke_all(self):
        with self.lock,closing(sqlite3.connect(self.db)) as db,db:
            if self.controller:files.cleanup_materialized(db,self.folder,self.controller.app.conversations,revoking=True)
            subject_access.revoke_pair_epochs(db)
            db.execute('DELETE FROM devices');db.execute('DELETE FROM nonces');db.execute('DELETE FROM shared_grants')
            db.execute("DELETE FROM shared_requests WHERE original_id IS NULL AND result_chat IS NULL")
            db.execute('DELETE FROM mobile_inbox WHERE original_id IS NULL')
            files.cleanup(db)
            db.execute('UPDATE mobile_uploads SET body=NULL WHERE request_key IS NOT NULL AND NOT EXISTS(SELECT 1 FROM shared_requests r WHERE r.device=mobile_uploads.device AND r.request_key=mobile_uploads.request_key)')
            self.code=None;self.code_until=0
    def pair(self,data):
        if set(data)!={'code','public_key'}:raise ValueError('Invalid pairing request')
        with self.lock:
            candidate=data.get('code')
            if (not self.code or time.monotonic()>self.code_until or not isinstance(candidate,str)
                or not hmac.compare_digest(candidate,self.code)):raise PermissionError('Pairing rejected')
            pub=unb64(data['public_key']);key=serialization.load_der_public_key(pub)
            if not isinstance(key,ec.EllipticCurvePublicKey) or not isinstance(key.curve,ec.SECP256R1):raise ValueError('Expected P-256 key')
            canonical=key.public_bytes(serialization.Encoding.DER,serialization.PublicFormat.SubjectPublicKeyInfo)
            device=sha(canonical)
            with closing(sqlite3.connect(self.db)) as db,db:
                if db.execute('SELECT count(*) FROM devices').fetchone()[0]>=5 and not db.execute('SELECT 1 FROM devices WHERE id=?',(device,)).fetchone():
                    raise PermissionError('Device limit reached')
                db.execute('INSERT OR IGNORE INTO devices VALUES(?,?)',(device,canonical))
                subject_access.renew_pair_epoch(db,device)
                # Re-pairing locally replaces (never silently expands) shared grants.
                db.execute('DELETE FROM shared_grants WHERE device=?',(device,))
                for project in self.code_projects:
                    db.execute('INSERT OR IGNORE INTO shared_grants VALUES(?,?)',(device,project))
                db.execute("""UPDATE shared_requests SET error='Project grant revoked'
                    WHERE device=? AND original_id IS NULL AND result_chat IS NULL AND error IS NULL
                    AND NOT EXISTS(SELECT 1 FROM shared_grants g WHERE g.device=shared_requests.device AND g.project=shared_requests.project)""",(device,))
                files.cleanup(db)
                db.execute("UPDATE mobile_uploads SET body=NULL WHERE device=? AND request_key IN (SELECT request_key FROM shared_requests WHERE device=? AND error IS NOT NULL)",(device,device))
            self.code=None;self.code_until=0;self.code_projects=()
            return {'device':device}
    def authenticate(self,path,headers,raw):
        device=headers.get('X-Cobble-Device','');stamp=headers.get('X-Cobble-Time','');nonce=headers.get('X-Cobble-Nonce','')
        signature=headers.get('X-Cobble-Signature','')
        if not re.fullmatch(r'[0-9a-f]{64}',device) or not re.fullmatch(r'[0-9]{1,12}',stamp) or not re.fullmatch(r'[A-Za-z0-9_-]{43}',nonce):raise PermissionError('Unauthorized')
        now=int(time.time())
        if abs(now-int(stamp))>90 or len(unb64(nonce))!=32:raise PermissionError('Unauthorized')
        packet=('POST\n'+path+'\n'+device+'\n'+stamp+'\n'+nonce+'\n'+sha(raw)).encode('ascii')
        with self.lock,closing(sqlite3.connect(self.db)) as db,db:
            row=db.execute('SELECT pub FROM devices WHERE id=?',(device,)).fetchone()
            if not row:raise PermissionError('Unauthorized')
            try:serialization.load_der_public_key(row[0]).verify(unb64(signature),packet,ec.ECDSA(hashes.SHA256()))
            except Exception as exc:raise PermissionError('Unauthorized') from exc
            db.execute('DELETE FROM nonces WHERE expires<?',(now,))
            try:db.execute('INSERT INTO nonces VALUES(?,?,?)',(device,nonce,now+181))
            except sqlite3.IntegrityError as exc:raise PermissionError('Replay rejected') from exc
        return device
    def attachment_request_scope(self,request,*,foreground=False):
        """Recheck the precise original mobile attachment receipt and live grant.
        This is not permission to read another project or run an executable."""
        from .subject_recall import open_read
        from .chat_capabilities import interactive_text_attachment
        with self.lock,closing(open_read(self.controller.app.conversations.path)) as original,closing(sqlite3.connect(self.db)) as db:
            device,key=subject_access.original_identity(original,request)
            project=self._grant(db,device,sha(request['project'].encode('utf-8')))
            thread=request['chat_id']
            subject_access.validated_attachment(db,device,key,project,thread)
            receipt=db.execute('SELECT project,thread,prompt,kind,original_id,error FROM shared_requests WHERE device=? AND request_key=?',(device,key)).fetchone()
            if not receipt or tuple(receipt)!=(project,thread,request['prompt'],'chat',request['id'],None):
                raise PermissionError('No exact current shared attachment receipt')
            row=original.execute('SELECT attachments FROM conversation_requests WHERE id=?',(request['id'],)).fetchone()
            if not row or row[0]!=request.get('attachments'):
                raise PermissionError('Original attachment selection changed')
            paths=json.loads(row[0])
            if foreground and not interactive_text_attachment(request['prompt'],paths):
                raise PermissionError('Not a read-only text attachment request')
            uploads=db.execute('SELECT file_id,name,digest,size FROM mobile_uploads WHERE device=? AND project=? AND thread=? AND request_key=? ORDER BY file_id',(device,project,thread,key)).fetchall()
            if not uploads or len(uploads)!=len(paths) or sum(r[3] for r in uploads)>(4800 if foreground else files.MAX_TOTAL):
                raise PermissionError('Attachment selection is missing or outside the byte budget')
            root=self.folder.resolve(strict=True)
            for raw,(file_id,name,digest,size) in zip(paths,uploads):
                expected=root/'attachments'/device/file_id/name
                source=Path(raw)
                if (source!=expected or source.resolve(strict=True)!=expected
                        or not files.regular_private(source) or source.stat().st_size!=size):
                    raise PermissionError('Original mobile attachment changed')
                if foreground:
                    with source.open('rb') as handle:content=handle.read(size+1)
                    if len(content)!=size or sha(content)!=digest:raise PermissionError('Original mobile attachment changed')
            return True

    def attachment_reply_scope(self,request):
        return self.attachment_request_scope(request,foreground=True)

    def subject_scope(self,request,*,expected_device=None):
        """Exact original receipt and current pairing; current chat only."""
        from .subject_recall import open_read
        with self.lock,closing(open_read(self.controller.app.conversations.path)) as original,closing(sqlite3.connect(self.db)) as db:
            device,key=subject_access.original_identity(original,request)
            if expected_device is not None and device!=expected_device:raise PermissionError('Another device owns subject evidence')
            route=db.execute('SELECT route FROM mobile_subject_admissions WHERE device=? AND request_key=?',(device,key)).fetchone()
            if not route:raise PermissionError('No durable subject admission')
            legacy=route[0]=='legacy'
            if legacy and (request['project'],request['chat_id'])!=(self.controller.project,self.controller.chat_id(device)):
                raise PermissionError('Legacy subject scope changed')
            return subject_access.validated(db,device,key,request['project'],request['chat_id'],
                require_original=request['id'],legacy=legacy)
    def subject_source_visible(self,project,chat):
        # Shared-history uses this exact registry predicate (including closed tabs).
        return bool(self.controller and self.controller.app.chats.mobile_thread(project,chat))
    def promote_subject(self,request,jobs_path,ledger,cancelled):
        """Serialize the exact current admission with the local archival write."""
        from .permanent_memory import promote_subject_records
        with self.lock:
            if cancelled():raise InterruptedError('Mobile subject authorization expired')
            scope=self.subject_scope(request)
            return promote_subject_records(jobs_path,self.controller.app.conversations.path,
                ledger,request,cancelled=cancelled,remote_scope=dict(scope,source_visible=self.subject_source_visible))
    def subject_visible(self,device,row,project,chat):
        from .subject_recall import derived_review
        if not derived_review(row['prompt'],row.get('response')):return True
        try:self.subject_scope(dict(row,project=project,chat_id=chat),expected_device=device);return True
        except (OSError,ValueError,TypeError,PermissionError,sqlite3.Error):return False
    def history(self,device):
        with self.lock,closing(sqlite3.connect(self.db)) as db:
            if not db.execute('SELECT 1 FROM devices WHERE id=?',(device,)).fetchone():raise PermissionError('Device revoked')
            rows=db.execute('SELECT request_key,prompt,kind,original_id FROM (SELECT rowid,* FROM mobile_inbox WHERE device=? ORDER BY rowid DESC LIMIT 24) ORDER BY rowid',(device,)).fetchall()
            messages=[]
            for key,prompt,kind,original_id in rows:
                row=self.controller.read(device,original_id) if self.controller and original_id else None
                state=row['state'] if row else 'pending'
                messages.append({'role':'user','content':prompt,'state':state,'request_id':key})
                if row and row.get('response'):
                    response=row['response']
                    from .subject_recall import derived_review
                    if derived_review(prompt,response):
                        if not self.subject_visible(device,dict(row,prompt=prompt,id=original_id,mode='chat'),self.controller.project,self.controller.chat_id(device)):
                            response='[Restricted subject review. Open its evidence on Cobble desktop.]'
                    messages.append({'role':'assistant','content':response[:10000],'state':state,'request_id':key})
            # The Android client enforces a 256 KiB response boundary. Keep
            # complete recent exchanges within a conservative UTF-8 wire budget;
            # older original conversation records remain in the desktop store.
            while len(json.dumps({'messages':messages},separators=(',',':')).encode('utf-8'))>240000:
                key=messages[0]['request_id']
                messages=[row for row in messages if row['request_id']!=key]
            return {'messages':messages}
    def chat(self,device,data):
        if set(data)!={'prompt','request_id','kind'} or not isinstance(data['prompt'],str) or not 1<=len(data['prompt'].strip())<=3200 or not isinstance(data['request_id'],str) or not re.fullmatch(r'[0-9a-f]{32}',data['request_id']) or data['kind'] not in ('chat','work'):
            raise ValueError('Invalid mobile request')
        prompt=data['prompt'].strip();key=data['request_id'];kind=data['kind']
        from .subject_recall import intent as subject_intent
        review=subject_intent(prompt)
        if review and (kind!='chat' or not self.controller):raise ValueError('Subject review needs an ordinary chat')
        with self.lock,closing(sqlite3.connect(self.db)) as db,db:
            if not db.execute('SELECT 1 FROM devices WHERE id=?',(device,)).fetchone():raise PermissionError('Device revoked')
            if db.execute('SELECT 1 FROM shared_requests WHERE device=? AND request_key=?',(device,key)).fetchone():raise ValueError('Request identity already used')
            old=db.execute('SELECT prompt,kind,original_id FROM mobile_inbox WHERE device=? AND request_key=?',(device,key)).fetchone()
            if old:
                if old[:2]!=(prompt,kind):raise ValueError('Request identity reused with different content')
                if review:subject_access.validated(db,device,key,self.controller.project,self.controller.chat_id(device),legacy=True)
                return {'request_id':key,'accepted':True}
            if db.execute('SELECT count(*) FROM mobile_inbox WHERE device=? AND original_id IS NULL',(device,)).fetchone()[0]>=32:
                raise BlockingIOError('Mobile inbox full')
            db.execute('INSERT INTO mobile_inbox(device,request_key,prompt,kind) VALUES(?,?,?,?)',(device,key,prompt,kind))
            if review:subject_access.admit(db,device,key,self.controller.project,self.controller.chat_id(device),prompt,legacy=True)
        return {'request_id':key,'accepted':True}
    def pending(self):
        # main-thread desktop scheduler only; authenticate again before linking
        with self.lock,closing(sqlite3.connect(self.db)) as db:
            return db.execute('SELECT i.device,i.request_key,i.prompt,i.kind FROM mobile_inbox i JOIN devices d ON i.device=d.id WHERE i.original_id IS NULL ORDER BY i.rowid LIMIT 4').fetchall()
    def claim(self,device,key,submit):
        # Hold revocation guard across durable original store insertion. The
        # original receipt transaction makes a crash before linkage retry-safe.
        with self.lock,closing(sqlite3.connect(self.db)) as db,db:
            row=db.execute('SELECT i.prompt,i.kind,i.original_id FROM mobile_inbox i JOIN devices d ON i.device=d.id WHERE i.device=? AND i.request_key=?',(device,key)).fetchone()
            if not row:return
            if row[2] is not None:return row[2]
            from .subject_recall import intent as subject_intent
            if subject_intent(row[0]):
                try:subject_access.validated(db,device,key,self.controller.project,self.controller.chat_id(device),legacy=True)
                except PermissionError:
                    db.execute('DELETE FROM mobile_inbox WHERE device=? AND request_key=? AND original_id IS NULL',(device,key));return None
            original=submit(row[0],row[1])
            db.execute('UPDATE mobile_inbox SET original_id=? WHERE device=? AND request_key=?',(original,device,key))
            return original
    def paired_devices(self):
        with self.lock,closing(sqlite3.connect(self.db)) as db:
            return [r[0] for r in db.execute('SELECT id FROM devices')]
    def _grant(self,db,device,token):
        if not self.controller or not db.execute('SELECT 1 FROM devices WHERE id=?',(device,)).fetchone():
            raise PermissionError('Device revoked')
        if not isinstance(token,str) or not re.fullmatch(r'[0-9a-f]{64}',token):
            raise PermissionError('Unknown project scope')
        for project, in db.execute('SELECT project FROM shared_grants WHERE device=?',(device,)):
            if sha(project.encode('utf-8'))==token:return project
        raise PermissionError('Unknown project scope')

    def shared_projects(self,device):
        with self.lock,closing(sqlite3.connect(self.db)) as db:
            if not db.execute('SELECT 1 FROM devices WHERE id=?',(device,)).fetchone():raise PermissionError('Device revoked')
            if not self.controller:return {'projects':[]}
            projects=[{'id':sha(p.encode('utf-8')),'title':('General' if p=='(general)' else Path(p).name or 'Project')}
                      for p, in db.execute('SELECT project FROM shared_grants WHERE device=? ORDER BY project',(device,))]
            # Opaque epoch only; no credentials or new control endpoint.
            epoch=db.execute('SELECT epoch FROM mobile_pair_epochs WHERE device=?',(device,)).fetchone()
            if not epoch:raise PermissionError('Device pairing expired')
            return {'projects':projects,'pairing_epoch':epoch[0]}

    def shared_threads(self,device,data):
        if set(data)!={'project'}:raise ValueError('Invalid thread list request')
        with self.lock,closing(sqlite3.connect(self.db)) as db:
            project=self._grant(db,device,data['project'])
            return {'threads':self.controller.app.chats.mobile_threads(project)}

    def shared_history(self,device,data):
        if set(data)-{'project','thread','before'} or not {'project','thread'}<=set(data):raise ValueError('Invalid history request')
        before=data.get('before')
        if before is not None and (type(before) is not int or not 1<=before<=2**63-1):raise ValueError('Invalid history cursor')
        with self.lock,closing(sqlite3.connect(self.db)) as db:
            project=self._grant(db,device,data['project']);thread=data['thread']
            if not isinstance(thread,str) or not self.controller.app.chats.mobile_thread(project,thread):raise PermissionError('Unknown conversation')
            rows=self.controller.app.conversations.mobile_history(thread,project,before_id=before,limit=31)
            older=len(rows)>30;rows=rows[-30:]
            def exchange(row):
                item={'id':row['id'],'state':row['state'],'mode':row['mode'],
                      'attachments':[Path(p).name for p in json.loads(row.get('attachments') or '[]')]}
                prompt=row['prompt'];reply=row['response'] or ''
                if not self.subject_visible(device,row,project,thread):
                    prompt='[Restricted subject review]';reply='[Open its evidence on Cobble desktop.]'
                # Keep valid complete exchanges within wire budget. Full source remains in original store.
                return dict(item,prompt=prompt[:12000],response=reply[:12000],
                            truncated=len(prompt)>12000 or len(reply)>12000)
            out=[exchange(r) for r in rows]
            while len(json.dumps({'exchanges':out},ensure_ascii=True,separators=(',',':')).encode('utf-8'))>220000 and len(out)>1:
                older=True;out.pop(0)
            # Worst case single Unicode exchange (12k non-BMP x 2) can exceed budget.
            while out and len(json.dumps({'exchanges':out},ensure_ascii=True).encode('utf-8'))>220000:
                item=out[0];item['prompt']=item['prompt'][:len(item['prompt'])//2];item['response']=item['response'][:len(item['response'])//2];item['truncated']=True
            return {'exchanges':out,'before':out[0]['id'] if older and out else None}

    def shared_work(self,device,data):
        if set(data)!={'project','thread'}:raise ValueError('Invalid scoped work request')
        with self.lock,closing(sqlite3.connect(self.db)) as db:
            project=self._grant(db,device,data['project']);thread=data['thread']
            if not isinstance(thread,str) or not self.controller.app.chats.mobile_thread(project,thread):raise PermissionError('Unknown conversation')
            result=self.controller.shared_work_progress(project,thread)
            # All counts are exact; details and item lists are bounded for Android.
            while len(json.dumps(result,ensure_ascii=True,separators=(',',':')).encode('utf-8'))>220000:
                work=result['work'];planning=result['planning']
                chosen=work if len(work['jobs'])>=len(planning['requests']) else planning
                name='jobs' if chosen is work else 'requests'
                if not chosen[name]:break
                chosen[name].pop();chosen['more']=True
            return result

    def shared_upload(self,device,raw):
        data,body=files.parse(raw)
        with self.lock,closing(sqlite3.connect(self.db)) as db,db:
            project=self._grant(db,device,data.get('project'));thread=data.get('thread')
            row=self.controller.app.chats.mobile_thread(project,thread) if isinstance(thread,str) else None
            if not row or row['closed']:raise PermissionError('Unknown or closed conversation')
            return files.stage(db,device,project,data,body)

    def shared_submit(self,device,data):
        if set(data)-{'project','thread','request_id','prompt','kind','files'} or not {'project','thread','request_id','prompt','kind'}<=set(data):raise ValueError('Invalid shared request')
        attachment_ids=data.get('files',[])
        if not isinstance(attachment_ids,list) or ('files' in data and (not attachment_ids or data.get('kind')!='chat')):
            raise ValueError('Attachments require an ordinary shared chat request')
        if any(not isinstance(f,str) or not re.fullmatch(files.ID,f) for f in attachment_ids):raise ValueError('Invalid attachment identities')
        attachment_ids=sorted(attachment_ids)
        token,thread,key,prompt,kind=(data[k] for k in ('project','thread','request_id','prompt','kind'))
        if (not isinstance(key,str) or not re.fullmatch(r'[0-9a-f]{32}',key) or not isinstance(thread,str)
            or not isinstance(prompt,str) or kind not in ('chat','work','create','reopen','hold','resume')):raise ValueError('Invalid shared request')
        prompt=prompt.strip()
        from .subject_recall import intent as subject_intent
        review=subject_intent(prompt) if kind in ('chat','work') else None
        if review and (kind!='chat' or data.get('files')):raise ValueError('Subject review requires ordinary chat with no attachments')
        if kind=='create':
            if thread or not 1<=len(prompt)<=70:raise ValueError('Invalid chat creation')
        elif kind in ('reopen','hold','resume'):
            if prompt or not thread:raise ValueError('Invalid scoped control')
        elif not 1<=len(prompt)<=3200:raise ValueError('Invalid shared prompt')
        with self.lock,closing(sqlite3.connect(self.db)) as db,db:
            project=self._grant(db,device,token)
            if kind!='create':
                row=self.controller.app.chats.mobile_thread(project,thread)
                if not row:raise PermissionError('Unknown conversation')
                if row['closed'] and kind!='reopen':raise ValueError('Reopen the conversation first')
            # Globally unique request id for this device, immutable across legacy/shared routes.
            if db.execute('SELECT 1 FROM mobile_inbox WHERE device=? AND request_key=?',(device,key)).fetchone():raise ValueError('Request identity already used')
            old=db.execute('SELECT project,thread,prompt,kind FROM shared_requests WHERE device=? AND request_key=?',(device,key)).fetchone()
            if old:
                bound=[r[0] for r in db.execute('SELECT file_id FROM mobile_uploads WHERE device=? AND request_key=? ORDER BY file_id',(device,key))]
                if old!=(project,thread,prompt,kind) or bound!=attachment_ids:raise ValueError('Request identity reused with different content or scope')
                if review:subject_access.validated(db,device,key,project,thread)
                if attachment_ids:subject_access.validated_attachment(db,device,key,project,thread)
                return {'request_id':key,'accepted':True}
            count=db.execute('SELECT count(*) FROM shared_requests WHERE device=? AND original_id IS NULL AND result_chat IS NULL AND error IS NULL',(device,)).fetchone()[0]
            if count>=32:raise BlockingIOError('Shared inbox full')
            if attachment_ids:
                files.bind(db,device,project,thread,key,attachment_ids)
                subject_access.admit_attachment(db,device,key,project,thread)
            db.execute('INSERT INTO shared_requests(device,request_key,project,thread,prompt,kind) VALUES(?,?,?,?,?,?)',(device,key,project,thread,prompt,kind))
            if review:subject_access.admit(db,device,key,project,thread,prompt)
            return {'request_id':key,'accepted':True}

    def shared_result(self,device,data):
        if set(data)!={'project','request_id'} or not isinstance(data.get('request_id'),str) or not re.fullmatch(r'[0-9a-f]{32}',data['request_id']):raise ValueError('Invalid shared receipt')
        with self.lock,closing(sqlite3.connect(self.db)) as db:
            project=self._grant(db,device,data['project'])
            row=db.execute('SELECT original_id,result_chat,error,result_detail FROM shared_requests WHERE device=? AND project=? AND request_key=?',(device,project,data['request_id'])).fetchone()
            if not row:raise PermissionError('Unknown shared receipt')
            return {'state':'failed' if row[2] else 'accepted' if row[0] or row[1] else 'pending','conversation':row[1],'error':row[2],'request':row[0],'detail':row[3]}

    def cleanup_failed_uploads(self):
        if not self.controller:return
        with self.lock,closing(sqlite3.connect(self.db)) as db,db:
            files.cleanup(db)
            files.cleanup_materialized(db,self.folder,self.controller.app.conversations)

    def shared_pending(self):
        with self.lock,closing(sqlite3.connect(self.db)) as db:
            return db.execute('SELECT r.device,r.request_key FROM shared_requests r JOIN shared_grants g ON r.device=g.device AND r.project=g.project JOIN devices d ON d.id=r.device WHERE r.original_id IS NULL AND r.result_chat IS NULL AND r.error IS NULL ORDER BY r.rowid LIMIT 4').fetchall()

    def claim_shared(self,device,key):
        with self.lock,closing(sqlite3.connect(self.db)) as db,db:
            row=db.execute('SELECT r.project,r.thread,r.prompt,r.kind FROM shared_requests r JOIN shared_grants g ON r.device=g.device AND r.project=g.project JOIN devices d ON d.id=r.device WHERE r.device=? AND r.request_key=? AND r.original_id IS NULL AND r.result_chat IS NULL AND r.error IS NULL',(device,key)).fetchone()
            if not row:return
            project,thread,prompt,kind=row
            try:
                if kind in ('hold','resume'):
                    ident,detail=self.controller.apply_queue_control(device,key,project,thread,kind)
                    db.execute('UPDATE shared_requests SET original_id=?,result_chat=?,result_detail=? WHERE device=? AND request_key=?',(ident,thread,detail,device,key))
                    return ident
                if kind=='create':
                    result=self.controller.app.chats.mobile_create_shared(project,device,key,prompt)
                elif kind=='reopen':
                    if not self.controller.app.chats.mobile_thread(project,thread):raise ValueError('Unknown conversation')
                    self.controller.app.chats.reopen(thread,project);result=thread
                else:
                    from .subject_recall import intent as subject_intent
                    if subject_intent(prompt):subject_access.validated(db,device,key,project,thread)
                    if db.execute('SELECT 1 FROM mobile_uploads WHERE device=? AND request_key=?',(device,key)).fetchone():
                        subject_access.validated_attachment(db,device,key,project,thread)
                    allowed=self.controller.app.chats.mobile_thread(project,thread)
                    if not allowed or allowed['closed']:raise ValueError('Conversation no longer open')
                    paths=files.materialize(db,self.folder,device,project,thread,key)
                    result=self.controller.submit(device,key,prompt,kind,project=project,chat=thread,attachments=paths) if paths else self.controller.submit(device,key,prompt,kind,project=project,chat=thread)
            except (ValueError,PermissionError):
                db.execute('UPDATE shared_requests SET error=? WHERE device=? AND request_key=?',('Queue control unavailable; inspect the original queue and conversation scope' if kind in ('hold','resume') else 'Conversation or scope no longer available',device,key));return
            column='result_chat' if kind in ('create','reopen') else 'original_id'
            db.execute('UPDATE shared_requests SET '+column+'=? WHERE device=? AND request_key=?',(result,device,key))
            db.execute('PRAGMA secure_delete=ON')
            db.execute('UPDATE mobile_uploads SET body=NULL WHERE device=? AND request_key=?',(device,key))
            return result
    def authorised_shared_scopes(self):
        with self.lock,closing(sqlite3.connect(self.db)) as db:
            return [row[0] for row in db.execute('SELECT DISTINCT g.project FROM shared_grants g JOIN devices d ON d.id=g.device')]
    def start(self):
        if self.server:raise RuntimeError('Already running')
        bridge=self
        class Server(ThreadingHTTPServer):
            daemon_threads=True
            request_queue_size=8
            limit=threading.BoundedSemaphore(8)
            def process_request(self,request,address):
                if not self.limit.acquire(False):self.shutdown_request(request);return
                try:super().process_request(request,address)
                except BaseException:self.limit.release();raise
            def process_request_thread(self,request,address):
                try:super().process_request_thread(request,address)
                finally:self.limit.release()
            def get_request(self):
                connection,address=super().get_request();connection.settimeout(12)
                try:return self.tls.wrap_socket(connection,server_side=True),address
                except BaseException:connection.close();raise
        class Handler(BaseHTTPRequestHandler):
            def log_message(self,*args):pass # never log pairing secret, messages or signatures
            def reply(self,status,data):
                raw=json.dumps(data,separators=(',',':')).encode('utf-8')
                self.send_response(status); self.send_header('Content-Type','application/json');self.send_header('Cache-Control','no-store')
                self.send_header('Content-Length',str(len(raw)));self.end_headers();self.wfile.write(raw)
            def do_POST(self):
                try:
                    if self.path=='/shared-upload':
                        if not bridge.upload_slots.acquire(False):self.reply(409,{});return
                        try:
                            length=int(self.headers.get('Content-Length','-1'))
                            if not 1<=length<=files.MAX_UPLOAD:raise ValueError('Invalid upload length')
                            deadline=time.monotonic()+60;remaining=length;buffer=bytearray()
                            while remaining:
                                seconds=deadline-time.monotonic()
                                if seconds<=0:raise ValueError('Upload deadline exceeded')
                                self.connection.settimeout(min(12,seconds))
                                chunk=self.rfile.read1(min(65536,remaining))
                                if not chunk:raise ValueError('Incomplete upload')
                                buffer.extend(chunk);remaining-=len(chunk)
                            raw=bytes(buffer);del buffer
                            self.connection.settimeout(12)
                            device=bridge.authenticate(self.path,self.headers,raw)
                            self.reply(200,bridge.shared_upload(device,raw));return
                        finally:bridge.upload_slots.release()
                    if self.path not in ('/pair','/chat','/history','/projects','/threads','/shared-history','/shared-submit','/shared-result','/shared-work'):self.reply(404,{});return
                    length=int(self.headers.get('Content-Length','-1'))
                    if length<0 or length>MAX_BODY:raise ValueError('Invalid length')
                    raw=self.rfile.read(length)
                    if len(raw)!=length:raise ValueError('Incomplete request')
                    data=json.loads(raw)
                    if not isinstance(data,dict):raise ValueError('Invalid payload')
                    if self.path=='/pair':result=bridge.pair(data)
                    else:
                        device=bridge.authenticate(self.path,self.headers,raw)
                        if self.path=='/history':
                            if data:raise ValueError('History requires empty JSON')
                            result=bridge.history(device)
                        elif self.path=='/projects':
                            if data:raise ValueError('Project list requires empty JSON')
                            result=bridge.shared_projects(device)
                        elif self.path=='/threads':result=bridge.shared_threads(device,data)
                        elif self.path=='/shared-history':result=bridge.shared_history(device,data)
                        elif self.path=='/shared-submit':result=bridge.shared_submit(device,data)
                        elif self.path=='/shared-result':result=bridge.shared_result(device,data)
                        elif self.path=='/shared-work':result=bridge.shared_work(device,data)
                        else: result=bridge.chat(device,data)
                    self.reply(200,result)
                except PermissionError:self.reply(403,{})
                except BlockingIOError:self.reply(409,{})
                except (ValueError,TypeError):self.reply(400,{})
                except Exception:self.reply(503,{})
        server=Server((self.address,self.port),Handler)
        ctx=ssl.SSLContext(ssl.PROTOCOL_TLS_SERVER);ctx.minimum_version=ssl.TLSVersion.TLSv1_2
        ctx.load_cert_chain(self.cert,self.key);server.tls=ctx
        self.server=server;self.port=server.server_port
        self.thread=threading.Thread(target=server.serve_forever,daemon=True);self.thread.start()
    def stop(self):
        with self.lock:self.code=None;self.code_until=0
        if self.server:
            self.server.shutdown();self.server.server_close();self.server=None
