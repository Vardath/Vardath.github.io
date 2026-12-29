"""GitHub OAuth device authorization for a user-provided registered public client."""
from __future__ import annotations
from dataclasses import dataclass,field
import re
import json
import socket
import ssl
import http.client
import time
from urllib.parse import urlencode
from .website_monitor import PinnedHTTPS,resolve_public,stopped
from .structured_source import strict_json
from .web_search import token_checked
from .github_pull_request import _request
VERIFY='https://github.com/login/device'
SCOPE='read:user'
REPOSITORY_SCOPE='repo'
ACCOUNT_TARGET='JANUS/GitHub/v1/account-oauth'
MAX_RESPONSE=32768
def client_id(v):
    if not isinstance(v,str) or not re.fullmatch(r'[A-Za-z0-9.]{8,100}',v):raise ValueError('Enter registered GitHub OAuth client ID')
    return v
def _post(path,fields,cancelled,*,resolver,connection):
    if path not in ('/login/device/code','/login/oauth/access_token'):raise ValueError('Invalid OAuth endpoint')
    deadline=time.monotonic()+25
    stopped(cancelled,deadline);ip=resolve_public('github.com',resolver);stopped(cancelled,deadline)
    conn=connection('github.com',ip)
    try:
        conn.request('POST',path,body=urlencode(fields).encode('ascii'),headers={'Accept':'application/json',
            'Accept-Encoding':'identity','Content-Type':'application/x-www-form-urlencoded','Connection':'close','User-Agent':'JANUS-device-auth/1'})
        response=conn.getresponse();stopped(cancelled,deadline)
        if response.status!=200 or response.headers.get_content_type()!='application/json' or response.getheader('Content-Encoding','identity').lower()!='identity':
            raise ValueError('OAuth provider refused request')
        data=bytearray()
        while True:
            stopped(cancelled,deadline);part=response.read1(min(8192,MAX_RESPONSE-len(data)+1));stopped(cancelled,deadline)
            if not part:break
            data.extend(part)
            if len(data)>MAX_RESPONSE:raise ValueError('OAuth response exceeds bound')
        result=strict_json(data.decode('utf-8'))
        if not isinstance(result,dict):raise ValueError('Invalid OAuth response')
        return result
    finally:conn.close()
@dataclass(repr=False)
class Session:
    login:str
    account_id:int
    expires:float
    _token:str=field(repr=False)
    scopes:frozenset=field(default_factory=lambda:frozenset((SCOPE,)))
    provider_expires_at:float|None=None
    @property
    def repository_access(self):return REPOSITORY_SCOPE in self.scopes
    def token(self,now=None):
        if not self._token or (time.monotonic() if now is None else now)>=self.expires or (self.provider_expires_at is not None and time.time()>=self.provider_expires_at):
            self.disconnect();raise ValueError('OAuth session expired or disconnected')
        return self._token
    def disconnect(self):self._token=''
def connect(client,display_code,cancelled,*,approved=False,repository_access=False,resolver=socket.getaddrinfo,connection=PinnedHTTPS,clock=time.monotonic,wait=time.sleep):
    if approved is not True:raise PermissionError('Explicit device authorization approval required')
    client=client_id(client)
    if type(repository_access) is not bool:raise ValueError('Invalid repository authorization choice')
    scopes=frozenset((SCOPE,REPOSITORY_SCOPE)) if repository_access else frozenset((SCOPE,))
    def post(path,fields):
        return _post(path,fields,cancelled,resolver=resolver,connection=connection)
    initial=post('/login/device/code',{'client_id':client,'scope':','.join(sorted(scopes))})
    device=initial.get('device_code');token_checked(device)
    user=initial.get('user_code');interval=initial.get('interval');expires=initial.get('expires_in')
    if not isinstance(user,str) or not re.fullmatch(r'[A-Z0-9]{4}-[A-Z0-9]{4}',user) or initial.get('verification_uri')!=VERIFY or type(interval) is not int or not 1<=interval<=30 or type(expires) is not int or not 30<=expires<=1800:
        raise ValueError('Invalid device authorization challenge')
    end=clock()+min(expires,300)
    display_code(user)
    for _ in range(60):
        if cancelled and cancelled():raise ValueError('Authorization cancelled')
        if clock()+interval>=end:raise TimeoutError('Device authorization expired')
        wait(interval)
        if cancelled and cancelled() or clock()>=end:raise TimeoutError('Authorization stopped')
        reply=post('/login/oauth/access_token',{'client_id':client,'device_code':device,'grant_type':'urn:ietf:params:oauth:grant-type:device_code'})
        if 'error' in reply:
            if reply['error']=='authorization_pending':continue
            if reply['error']=='slow_down':
                interval=min(60,interval+5);continue
            raise ValueError('Device authorization refused or expired')
        token=token_checked(reply.get('access_token'))
        if str(reply.get('token_type','')).casefold()!='bearer' or {s.strip() for s in str(reply.get('scope','')).split(',')}!=scopes:
            raise ValueError('Unexpected granted OAuth scope')
        account,_=_request('GET','/user',None,token,cancelled,resolver=resolver,connection=connection,expected=200)
        if not isinstance(account,dict) or not isinstance(account.get('login'),str) or not re.fullmatch(r'[A-Za-z0-9-]{1,39}',account['login']) or type(account.get('id')) is not int or account['id']<=0:
            raise ValueError('Invalid GitHub account identity')
        provider_expiry=None
        if 'expires_in' in reply:
            lifetime=reply['expires_in']
            if type(lifetime) is not int or lifetime<=0:raise ValueError('Invalid provider token lifetime')
            provider_expiry=time.time()+lifetime
        return Session(account['login'],account['id'],clock()+900,token,scopes,provider_expiry)
    raise TimeoutError('Device authorization polling limit')


def _vault(approved,backend):
    if approved is not True:raise PermissionError('Explicit account authorization required')
    from .credential_vault import WindowsVault
    return backend if backend is not None else WindowsVault()

def _identity(login,account_id):
    if not isinstance(login,str) or not re.fullmatch(r'[A-Za-z0-9-]{1,39}',login) or type(account_id) is not int or account_id<=0:
        raise ValueError('Invalid GitHub account identity')

def _record(value):
    if not isinstance(value,dict) or set(value)!={'login','account_id','token','scopes','provider_expires_at'}:raise ValueError('Invalid saved GitHub authorization')
    _identity(value['login'],value['account_id']);token_checked(value['token'])
    scopes=value['scopes'];expiry=value['provider_expires_at']
    if not isinstance(scopes,list) or scopes not in ([SCOPE],sorted((SCOPE,REPOSITORY_SCOPE))):raise ValueError('Invalid saved authorization scope')
    if expiry is not None and (type(expiry) not in (float,int) or not 0<expiry<float('inf')):raise ValueError('Invalid saved provider expiry')
    return value

def saved_available(*,approved=False,backend=None):
    return _vault(approved,backend).get(ACCOUNT_TARGET) is not None

def save_session(session,*,approved=False,backend=None):
    store=_vault(approved,backend)
    if not isinstance(session,Session):raise ValueError('Expected verified GitHub session')
    value=_record({'login':session.login,'account_id':session.account_id,'token':session.token(),
                   'scopes':sorted(session.scopes),'provider_expires_at':session.provider_expires_at})
    store.put(ACCOUNT_TARGET,json.dumps(value,separators=(',',':'),ensure_ascii=True))

class SavedSessionDeferred(RuntimeError):
    """Temporary transport problem; do not discard the stored grant."""

def _temporary_transport(error):
    if isinstance(error,(ssl.SSLError,PermissionError)):return False
    if isinstance(error,socket.gaierror):return error.errno==socket.EAI_AGAIN
    return isinstance(error,(TimeoutError,ConnectionError,http.client.RemoteDisconnected,
                             http.client.IncompleteRead))

def _restore_identity(value,cancelled,*,resolver,connection,wait):
    # Only the read-only identity verification is retried. Never replay an
    # external mutation or restart device authorization.
    for attempt in range(3):
        if cancelled and cancelled():raise ValueError('Authorization cancelled')
        expiry=value['provider_expires_at']
        if expiry is not None and time.time()>=expiry:
            raise ValueError('Provider authorization expired; reconnect')
        try:
            return _request('GET','/user',None,value['token'],cancelled,
                            resolver=resolver,connection=connection,expected=200)
        except (OSError,http.client.HTTPException) as exc:
            if not _temporary_transport(exc):raise
            if cancelled and cancelled():raise ValueError('Authorization cancelled') from None
            if attempt==2:
                raise SavedSessionDeferred('Saved GitHub authorization temporarily unavailable; grant retained') from None
        for _ in range(2**attempt):
            if cancelled and cancelled():raise ValueError('Authorization cancelled')
            wait(1)
    raise AssertionError('Unreachable saved session retry')

def restore_session(cancelled=None,*,approved=False,backend=None,resolver=socket.getaddrinfo,connection=PinnedHTTPS,clock=time.monotonic,wait=time.sleep):
    raw=_vault(approved,backend).get(ACCOUNT_TARGET)
    if raw is None:return None
    try:value=_record(strict_json(raw))
    except (ValueError,TypeError):raise ValueError('Saved GitHub authorization is invalid') from None
    expiry=value['provider_expires_at']
    if expiry is not None and time.time()>=expiry:raise ValueError('Provider authorization expired; reconnect')
    if cancelled and cancelled():raise ValueError('Authorization cancelled')
    account,_=_restore_identity(value,cancelled,resolver=resolver,connection=connection,wait=wait)
    if cancelled and cancelled():raise ValueError('Authorization cancelled')
    if not isinstance(account,dict) or account.get('id')!=value['account_id'] or str(account.get('login','')).casefold()!=value['login'].casefold():
        raise ValueError('Saved GitHub account identity changed')
    _identity(account['login'],account['id'])
    return Session(account['login'],account['id'],clock()+900,value['token'],frozenset(value['scopes']),expiry)

def forget_session(*,approved=False,backend=None):
    return _vault(approved,backend).remove(ACCOUNT_TARGET)
