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
        self.code=None;self.code_until=0;self.server=None;self.thread=None
        with closing(sqlite3.connect(self.db)) as db,db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS devices (id TEXT PRIMARY KEY, pub BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS nonces (device TEXT, nonce TEXT, expires INTEGER, PRIMARY KEY(device,nonce));
                CREATE TABLE IF NOT EXISTS mobile_inbox (device TEXT, request_key TEXT, prompt TEXT, kind TEXT, original_id INTEGER, PRIMARY KEY(device,request_key));
            """)
    def new_code(self):
        with self.lock:
            self.code=secrets.token_urlsafe(32);self.code_until=time.monotonic()+300
            return self.code
    def revoke_all(self):
        with self.lock,closing(sqlite3.connect(self.db)) as db,db:
            db.execute('DELETE FROM devices');db.execute('DELETE FROM nonces')
            db.execute('DELETE FROM mobile_inbox WHERE original_id IS NULL')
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
            self.code=None;self.code_until=0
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
                    messages.append({'role':'assistant','content':row['response'][:10000],'state':state,'request_id':key})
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
        with self.lock,closing(sqlite3.connect(self.db)) as db,db:
            if not db.execute('SELECT 1 FROM devices WHERE id=?',(device,)).fetchone():raise PermissionError('Device revoked')
            old=db.execute('SELECT prompt,kind,original_id FROM mobile_inbox WHERE device=? AND request_key=?',(device,key)).fetchone()
            if old:
                if old[:2]!=(prompt,kind):raise ValueError('Request identity reused with different content')
                return {'request_id':key,'accepted':True}
            if db.execute('SELECT count(*) FROM mobile_inbox WHERE device=? AND original_id IS NULL',(device,)).fetchone()[0]>=32:
                raise BlockingIOError('Mobile inbox full')
            db.execute('INSERT INTO mobile_inbox(device,request_key,prompt,kind) VALUES(?,?,?,?)',(device,key,prompt,kind))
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
            original=submit(row[0],row[1])
            db.execute('UPDATE mobile_inbox SET original_id=? WHERE device=? AND request_key=?',(original,device,key))
            return original
    def paired_devices(self):
        with self.lock,closing(sqlite3.connect(self.db)) as db:
            return [r[0] for r in db.execute('SELECT id FROM devices')]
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
                    if self.path not in ('/pair','/chat','/history'):self.reply(404,{});return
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
