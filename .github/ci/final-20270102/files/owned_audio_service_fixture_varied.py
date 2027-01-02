"""Owned offline browser integration fixture, never a live provider adapter.

Exercise browser controls, reviewed credit budget, an idempotent generation
receipt and actual WAV download. No accounts, real credentials or paid calls.
"""
from dataclasses import dataclass, asdict
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import urlparse, parse_qs
import hashlib
import io
import json
import math
import secrets
import struct
import os
import tempfile
import threading
import wave

@dataclass(frozen=True)
class Request:
    prompt: str
    kind: str
    max_credits: int
    request_id: str

    def validate(self):
        if (not isinstance(self.prompt,str) or not 1 <= len(self.prompt) <= 500
                or self.kind not in ('One-shot','Loop')
                or type(self.max_credits) is not int or self.max_credits != 1
                or not isinstance(self.request_id,str) or len(self.request_id) != 32
                or any(c not in '0123456789abcdef' for c in self.request_id)):
            raise ValueError('Exact synthetic generation and one-credit budget required')
        return self

def waveform(kind):
    frames=4000 if kind=='One-shot' else 8000
    out=io.BytesIO()
    with wave.open(out,'wb') as wav:
        wav.setparams((1,2,8000,frames,'NONE','not compressed'))
        wav.writeframes(b''.join(struct.pack('<h',round(3000*math.sin(2*math.pi*660*i/8000))) for i in range(frames)))
    return out.getvalue()

class Ledger:
    def __init__(self, path=None):
        self.lock=threading.Lock()
        self.path=Path(path) if path is not None else None
        self.approved={}
        self.receipts={}
        self.credits=2
        if self.path and self.path.exists():
            saved=json.loads(self.path.read_text())
            self.approved={k:Request(**v).validate() for k,v in saved['approved'].items()}
            self.receipts=saved['receipts']
            self.credits=saved['credits']
            if self.credits != 2-len(self.receipts):raise ValueError('Invalid fixture ledger balance')
            for k,v in self.receipts.items():
                req=self.approved[k]
                data=waveform(req.kind)
                if v['sha256']!=hashlib.sha256(data).hexdigest() or v['prompt']!=req.prompt or v['kind']!=req.kind:
                    raise ValueError('Invalid fixture ledger receipt')

    def persist(self):
        if not self.path:return
        fd,name=tempfile.mkstemp(dir=self.path.parent,prefix='.ledger-')
        try:
            with os.fdopen(fd,'w',encoding='utf-8') as out:
                json.dump({'approved':{k:asdict(v) for k,v in self.approved.items()},
                           'receipts':self.receipts,'credits':self.credits},out,sort_keys=True)
                out.flush()
                os.fsync(out.fileno())
            os.replace(name,self.path)
        finally:
            if os.path.exists(name):os.unlink(name)

    def approve(self,request):
        request.validate()
        with self.lock:
            old=self.approved.get(request.request_id)
            if old and old!=request: raise ValueError('Request identity collision')
            self.approved[request.request_id]=request
            try:self.persist()
            except BaseException:
                if old is None:self.approved.pop(request.request_id)
                raise

    def generate(self,request):
        request.validate()
        with self.lock:
            if self.approved.get(request.request_id)!=request:
                raise ValueError('No exact reviewed request')
            if request.request_id in self.receipts:
                return self.receipts[request.request_id]
            if not self.credits:raise ValueError('Insufficient credits')
            payload=waveform(request.kind)
            self.credits-=1
            receipt={'request_id':request.request_id,'prompt':request.prompt,'kind':request.kind,
                     'credits_used':1,'sha256':hashlib.sha256(payload).hexdigest(),
                     'bytes':len(payload),'provenance':'owned synthetic fixture; no provider rights claimed'}
            self.receipts[request.request_id]=receipt
            try:self.persist()
            except BaseException:
                del self.receipts[request.request_id];self.credits+=1;raise
            return receipt

@contextmanager
def service(ledger):
    token=secrets.token_hex(16)
    mount='/'+token
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*args):pass
        def send(self,code,body,typ='text/html; charset=utf-8',extra=None):
            if isinstance(body,str):body=body.encode()
            self.send_response(code)
            self.send_header('Content-Type',typ)
            self.send_header('Content-Length',str(len(body)))
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Security-Policy',"default-src 'none'; form-action 'self'; base-uri 'none'")
            for k,v in (extra or {}).items():self.send_header(k,v)
            self.end_headers();self.wfile.write(body)
        def signed(self):return self.headers.get('Cookie')==f'owned_fixture={token}'
        def do_GET(self):
            if self.path==mount:
                if not self.signed():
                    return self.send(200,f'<h1>Owned audio fixture</h1><form method=post action="{mount}/session"><button>Open synthetic session</button></form>')
                return self.send(200,f'''<h1>Sound effect studio</h1><p>Test credits remaining: {ledger.credits}</p>
                <form method=post action="{mount}/generate"><label for=p>Effect brief</label><textarea name=prompt id=p required maxlength=500></textarea>
                <label for=k>Playback mode</label><select name=kind id=k><option>One-shot</option><option>Loop</option></select>
                <label for=r>Job identifier</label><input name=request_id id=r required>
                <p>Cost: 1 test credit</p><button>Render effect</button></form>''')
            p=urlparse(self.path)
            if self.signed() and p.path==mount+'/download':
                ident=parse_qs(p.query).get('id',[''])[0]
                receipt=ledger.receipts.get(ident)
                if receipt:
                    return self.send(200,waveform(receipt['kind']),'audio/wav',{'Content-Disposition':'attachment; filename="owned-effect.wav"'})
            self.send(404,'Not found')
        def do_POST(self):
            if self.path==mount+'/session':
                return self.send(303,'',extra={'Location':mount,'Set-Cookie':f'owned_fixture={token}; Path={mount}; HttpOnly; SameSite=Strict'})
            if self.path!=mount+'/generate' or not self.signed():return self.send(403,'No fixture authorization')
            try:
                n=int(self.headers.get('Content-Length','0'))
                if not 0<n<=4096:raise ValueError('Invalid length')
                f=parse_qs(self.rfile.read(n).decode(),strict_parsing=True)
                if set(f)!={'prompt','kind','request_id'} or any(len(v)!=1 for v in f.values()):raise ValueError('Invalid fields')
                req=Request(f['prompt'][0],f['kind'][0],1,f['request_id'][0])
                r=ledger.generate(req)
            except (ValueError,UnicodeError):return self.send(422,'Generation not authorized')
            self.send(200,f'<h1>Generation completed</h1><p>Reference: {r["request_id"]}</p><p>SHA256: {r["sha256"]}</p><p>Credits used: 1</p><a href="{mount}/download?id={r["request_id"]}">Download WAV</a><a href="{mount}">Return to studio</a>')
    server=ThreadingHTTPServer(('127.0.0.1',0),Handler)
    thread=threading.Thread(target=server.serve_forever,daemon=True)
    thread.start()
    try:yield f'http://127.0.0.1:{server.server_port}{mount}'
    finally:server.shutdown();server.server_close();thread.join(2)

def verify_download(path,receipt):
    data=Path(path).read_bytes()
    if len(data)!=receipt['bytes'] or hashlib.sha256(data).hexdigest()!=receipt['sha256']:
        raise ValueError('Downloaded audio does not match receipt')
    with wave.open(io.BytesIO(data),'rb') as src:
        if (src.getnchannels(),src.getsampwidth(),src.getframerate(),src.getnframes())!=(1,2,8000,4000 if receipt['kind']=='One-shot' else 8000):
            raise ValueError('Unexpected WAV format')
    return True

def browser_replay(browser_executable,output):
    from playwright.sync_api import sync_playwright
    ledger=Ledger()
    request=Request('Single short gate latch impact','One-shot',1,secrets.token_hex(16)).validate()
    output=Path(output)
    if output.exists():raise ValueError('Do not overwrite an existing sound')
    with service(ledger) as url,sync_playwright() as p:
        browser=p.chromium.launch(executable_path=str(browser_executable),headless=True,args=['--disable-background-networking','--no-first-run','--no-default-browser-check'])
        ctx=browser.new_context(accept_downloads=True)
        ctx.route('**/*',lambda route:route.continue_() if route.request.url==url or route.request.url.startswith(url+'/') else route.abort())
        page=ctx.new_page()
        page.goto(url)
        page.get_by_role('button',name='Open synthetic session',exact=True).click()
        page.get_by_role('heading',name='Sound effect studio',exact=True).wait_for()
        # Browser controls must be discovered and found by actual accessible labels.
        assert page.get_by_text('Cost: 1 test credit',exact=True).is_visible()
        def populate():
            page.get_by_label('Effect brief',exact=True).fill(request.prompt)
            page.get_by_label('Playback mode',exact=True).select_option(label=request.kind)
            page.get_by_label('Job identifier',exact=True).fill(request.request_id)
        populate()
        # Declined/unapproved attempts cannot debit or produce an asset.
        page.get_by_role('button',name='Render effect',exact=True).click()
        assert page.get_by_text('Generation not authorized').is_visible() and ledger.credits==2
        page.goto(url)
        populate()
        ledger.approve(request)
        page.get_by_role('button',name='Render effect',exact=True).click()
        page.get_by_role('heading',name='Generation completed',exact=True).wait_for()
        receipt=ledger.receipts[request.request_id]
        assert page.get_by_text('SHA256: '+receipt['sha256'],exact=True).is_visible()
        # Simulate process/request continuation: navigate back, exact same ID.
        page.goto(url)
        populate()
        page.get_by_role('button',name='Render effect',exact=True).click()
        page.get_by_role('heading',name='Generation completed',exact=True).wait_for()
        assert ledger.credits==1 and len(ledger.receipts)==1
        with page.expect_download() as event:page.get_by_role('link',name='Download WAV',exact=True).click()
        dl=event.value
        assert dl.suggested_filename=='owned-effect.wav'
        dl.save_as(output)
        verify_download(output,receipt)
        ctx.close();browser.close()
    return {'schema':'owned-audio-service-browser-proof-v1','receipt':receipt,
            'no_unapproved_credit_use':True,'same_id_no_duplicate':True,'download_verified':True,
            'actual_browser':True,'live_service_used':False,'real_credits_used':False}
