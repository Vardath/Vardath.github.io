"""Google desktop OAuth: explicit browser consent, PKCE, account-bound durable refresh."""
from __future__ import annotations
import base64
import hashlib
import hmac
import json
import re
import secrets
import socket
import time
import webbrowser
from http.server import BaseHTTPRequestHandler,HTTPServer
from pathlib import Path
from urllib.parse import urlencode,urlsplit,parse_qs
from .credential_vault import WindowsVault
from .website_monitor import PinnedHTTPS,resolve_public,stopped
from .structured_source import strict_json
from .gmail_read import EMAIL,token_checked
AUTH_URL='https://accounts.google.com/o/oauth2/v2/auth'
TOKEN_HOST='oauth2.googleapis.com'
TOKEN_PATH='/token'
SCOPE_ROOT='https://www.googleapis.com/auth/'
SCOPES={
    'drive':(SCOPE_ROOT+'drive.readonly',),
    'gmail_read':(SCOPE_ROOT+'gmail.readonly',),
    'gmail_send':(SCOPE_ROOT+'gmail.readonly',SCOPE_ROOT+'gmail.send'),
    'gmail_modify':(SCOPE_ROOT+'gmail.modify',),
}

def target(account,purpose):
    if not isinstance(account,str) or not EMAIL.fullmatch(account) or purpose not in SCOPES:
        raise ValueError('Invalid Google account or operation')
    return 'JANUS/Google/v1/'+hashlib.sha256(account.casefold().encode()).hexdigest()+'/'+purpose

def client_config(value):
    if not isinstance(value,dict) or not isinstance(value.get('installed'),dict):
        raise ValueError('Select a registered Google Desktop app OAuth client JSON')
    row=value['installed'];ident=row.get('client_id');secret=row.get('client_secret','')
    if not isinstance(ident,str) or not re.fullmatch(r'[A-Za-z0-9._-]{8,200}\.apps\.googleusercontent\.com',ident):
        raise ValueError('Invalid Google Desktop app client ID')
    if not isinstance(secret,str) or (secret and not re.fullmatch(r'[A-Za-z0-9._~-]{8,256}',secret)):
        raise ValueError('Invalid Google Desktop app client secret')
    return {'client_id':ident,'client_secret':secret}

def load_client(path):
    with Path(path).open('rb') as f:raw=f.read(32769)
    if len(raw)>32768:raise ValueError('OAuth client configuration too large')
    try:return client_config(strict_json(raw.decode('utf-8')))
    except (ValueError,UnicodeError,TypeError):raise ValueError('Invalid registered Desktop app OAuth client configuration') from None

def _secret(value):
    if not isinstance(value,str) or not re.fullmatch(r'[!-~]{8,2048}',value):
        raise ValueError('Invalid Google refresh credential')
    return value

def _config(value):
    if not isinstance(value,dict) or set(value)!={'client_id','client_secret'}:
        raise ValueError('Invalid Google client configuration')
    return client_config({'installed':value})

def _vault(backend):
    return backend if backend is not None else WindowsVault()

def saved(account,purpose,*,backend=None):
    return _vault(backend).get(target(account,purpose)) is not None

def connected_accounts(purpose,*,backend=None):
    """Discover account identities from previously authorized purpose-bound grants."""
    if purpose not in SCOPES:raise ValueError('Invalid Google operation')
    store=_vault(backend);out=set()
    for name in store.names('JANUS/Google/v1/'):
        if not name.endswith('/'+purpose):continue
        try:
            row=strict_json(store.get(name) or '')
            account=row['account']
            if (set(row)=={'account','purpose','client','refresh_token'} and row['purpose']==purpose
                    and target(account,purpose)==name):
                _config(row['client']);_secret(row['refresh_token']);out.add(account.casefold())
        except (ValueError,TypeError,KeyError,AttributeError):continue
    return sorted(out)

def forget(account,purpose,*,approved=False,backend=None):
    if approved is not True:raise PermissionError('Authorization removal requires owner approval')
    return _vault(backend).remove(target(account,purpose))

def _post(fields,cancelled,*,resolver=socket.getaddrinfo,connection=PinnedHTTPS):
    deadline=time.monotonic()+25
    stopped(cancelled,deadline);ip=resolve_public(TOKEN_HOST,resolver);stopped(cancelled,deadline)
    conn=connection(TOKEN_HOST,ip)
    try:
        conn.request('POST',TOKEN_PATH,body=urlencode(fields).encode('ascii'),headers={
            'Accept':'application/json','Content-Type':'application/x-www-form-urlencoded',
            'Accept-Encoding':'identity','Connection':'close','User-Agent':'DeepThorTriad-OAuth/1'})
        response=conn.getresponse();stopped(cancelled,deadline)
        if response.status!=200 or response.headers.get_content_type()!='application/json' or response.getheader('Content-Encoding','identity').lower()!='identity':
            raise ValueError('Google authorization refused or expired')
        chunks=[];size=0
        while True:
            stopped(cancelled,deadline);part=response.read1(min(4096,32769-size));stopped(cancelled,deadline)
            if not part:break
            chunks.append(part);size+=len(part)
            if size>32768:raise ValueError('Invalid Google authorization response')
        value=strict_json(b''.join(chunks).decode('utf-8'))
        if not isinstance(value,dict):raise ValueError('Invalid Google authorization response')
        return value
    finally:conn.close()

def _validate_reply(reply,purpose,*,initial):
    if not isinstance(reply,dict) or str(reply.get('token_type','')).casefold()!='bearer':
        raise ValueError('Google did not issue a bearer authorization')
    if initial or 'scope' in reply:
        if not isinstance(reply.get('scope'),str) or set(reply['scope'].split())!=set(SCOPES[purpose]):
            raise ValueError('Google did not grant the requested exact scopes')
    return token_checked(reply.get('access_token'))

def verify_account(account,purpose,access,cancelled):
    if purpose=='drive':
        from .drive_storage import fetch,identity
        identity({'account':account},fetch('/about?fields=user(emailAddress)',access,cancelled))
    else:
        from .gmail_read import BASE,request,profile
        result,_=request(BASE+'/profile?fields=emailAddress',access,cancelled,
                         resolver=socket.getaddrinfo,connection=PinnedHTTPS)
        profile({'account':account},result)

def _wait_code(config,account,purpose,cancelled,open_browser):
    verifier=secrets.token_urlsafe(64);state=secrets.token_urlsafe(32)
    challenge=base64.urlsafe_b64encode(hashlib.sha256(verifier.encode('ascii')).digest()).decode('ascii').rstrip('=')
    result={}
    class Handler(BaseHTTPRequestHandler):
        def log_message(self,*_):pass
        def setup(self):
            self.request.settimeout(2)
            super().setup()
        def do_GET(self):
            parts=urlsplit(self.path);query=parse_qs(parts.query,max_num_fields=20)
            match=parts.path=='/' and hmac.compare_digest(query.get('state',[''])[0],state)
            if match:
                codes=query.get('code',[])
                if len(codes)==1 and 'error' not in query and 1<=len(codes[0])<=2048 and codes[0].isascii():
                    result['code']=codes[0]
                else:result['error']=True
            body=(b'Authorization received. Return to DeepThorTriad.' if match else b'Not the expected authorization response.')
            self.send_response(200 if match else 400);self.send_header('Content-Type','text/plain; charset=utf-8')
            self.send_header('Cache-Control','no-store');self.send_header('Content-Length',str(len(body)))
            self.end_headers();self.wfile.write(body)
    with HTTPServer(('127.0.0.1',0),Handler) as server:
        server.timeout=.25
        redirect='http://127.0.0.1:'+str(server.server_port)+'/'
        url=AUTH_URL+'?'+urlencode({'client_id':config['client_id'],'redirect_uri':redirect,'response_type':'code',
            'scope':' '.join(SCOPES[purpose]),'access_type':'offline','prompt':'consent','login_hint':account,
            'state':state,'code_challenge':challenge,'code_challenge_method':'S256'})
        if not open_browser(url):raise ValueError('Could not open Google sign-in')
        deadline=time.monotonic()+300
        while not result:
            stopped(cancelled,deadline);server.handle_request()
        stopped(cancelled,deadline)
    if 'code' not in result:raise ValueError('Google authorization was declined')
    return result['code'],verifier,redirect

def _fields(config):
    return {k:v for k,v in config.items() if v}

def connect(account,purpose,config,cancelled,*,approved=False,backend=None,open_browser=webbrowser.open,
            wait_code=_wait_code,post=_post,verify=verify_account):
    if approved is not True:raise PermissionError('Owner approval required to connect Google')
    name=target(account,purpose);config=_config(config)
    store=_vault(backend)
    code,verifier,redirect=wait_code(config,account,purpose,cancelled,open_browser)
    reply=post(dict(_fields(config),code=code,code_verifier=verifier,redirect_uri=redirect,grant_type='authorization_code'),cancelled)
    access=_validate_reply(reply,purpose,initial=True);refresh=_secret(reply.get('refresh_token'))
    verify(account,purpose,access,cancelled)
    if cancelled and cancelled():raise ValueError('Google authorization cancelled')
    record={'account':account.casefold(),'purpose':purpose,'client':config,'refresh_token':refresh}
    store.put(name,json.dumps(record,ensure_ascii=True,separators=(',',':')))
    return access

def refresh(account,purpose,cancelled,*,approved=False,backend=None,post=_post,verify=verify_account):
    if approved is not True:raise PermissionError('Owner approval required to use Google authorization')
    name=target(account,purpose);store=_vault(backend);raw=store.get(name)
    if raw is None:return None
    try:
        record=strict_json(raw)
        if not isinstance(record,dict) or set(record)!={'account','purpose','client','refresh_token'} or record['account']!=account.casefold() or record['purpose']!=purpose:
            raise ValueError('Stored authorization identity mismatch')
        config=_config(record['client']);credential=_secret(record['refresh_token'])
    except (ValueError,TypeError,KeyError):raise ValueError('Stored Google authorization invalid') from None
    reply=post(dict(_fields(config),refresh_token=credential,grant_type='refresh_token'),cancelled)
    access=_validate_reply(reply,purpose,initial=False)
    verify(account,purpose,access,cancelled)
    if cancelled and cancelled():raise ValueError('Google authorization cancelled')
    if 'refresh_token' in reply:
        record['refresh_token']=_secret(reply['refresh_token'])
        store.put(name,json.dumps(record,ensure_ascii=True,separators=(',',':')))
    return access
