"""Project-scoped Gmail headers via explicitly authorized desktop OAuth."""
import base64
from hashlib import sha256
from http.server import BaseHTTPRequestHandler, HTTPServer
import json
from pathlib import Path
import re
import secrets
from time import monotonic
from urllib.parse import parse_qs, urlencode, urlsplit
from urllib.request import HTTPRedirectHandler, Request, build_opener

SCOPE='https://www.googleapis.com/auth/gmail.metadata'
AUTH='https://accounts.google.com/o/oauth2/v2/auth'
TOKEN='https://oauth2.googleapis.com/token'
API='https://gmail.googleapis.com/gmail/v1/users/me'
CALLBACK='/oauth2/callback'
KEY=re.compile(r'[A-Za-z0-9_-]{1,210}\.apps\.googleusercontent\.com\Z')
ID=re.compile(r'[a-zA-Z0-9_-]{1,100}\Z')


class NoRedirect(HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def json_request(url,form=None,token=None):
    if not (url==TOKEN or url.startswith(API+'/')):
        raise ValueError('Unknown Google account endpoint')
    data=urlencode(form).encode('ascii') if form is not None else None
    headers={'Accept':'application/json'}
    if data is not None:
        headers['Content-Type']='application/x-www-form-urlencoded'
    if token is not None:
        headers['Authorization']='Bearer '+token
    with build_opener(NoRedirect).open(Request(url,data=data,headers=headers),timeout=12) as response:
        raw=response.read(262145)
    if len(raw)>262144:
        raise ValueError('Unexpectedly large Google response')
    body=json.loads(raw)
    if type(body) is not dict:
        raise ValueError('Unexpected Google response')
    return body


def client_values(path):
    with Path(path).open('rb') as stream:
        raw=stream.read(32769)
    if len(raw)>32768:
        raise ValueError('Choose a downloaded Google Desktop OAuth client configuration')
    payload=json.loads(raw)
    if not isinstance(payload,dict) or set(payload)!={'installed'} or not isinstance(payload['installed'],dict):
        raise ValueError('Choose a Desktop OAuth client JSON file, not a web client or service account')
    desktop=payload['installed']
    key=desktop.get('client_id'); secret=desktop.get('client_secret','')
    if (not isinstance(key,str) or not KEY.fullmatch(key) or not isinstance(secret,str)
            or len(secret)>200 or any(ord(c)<33 or ord(c)>126 for c in secret)):
        raise ValueError('Google Desktop OAuth client credentials are not valid')
    return key,secret


def callback_code(target,expected):
    uri=urlsplit(target)
    if uri.netloc or uri.scheme or uri.path!=CALLBACK or len(uri.query)>6000:
        return None
    payload=parse_qs(uri.query,keep_blank_values=True,max_num_fields=12)
    state=payload.get('state',[])
    if len(state)!=1 or not secrets.compare_digest(state[0],expected):
        return None
    if payload.get('error'):
        return ''
    code=payload.get('code',[])
    if len(code)!=1 or not 1<=len(code[0])<=2048 or any(ord(c)<33 or ord(c)>126 for c in code[0]):
        return None
    return code[0]


def authorize_desktop(client,open_browser,stop,*,transport=json_request,timeout=180):
    client_id,secret=client
    nonce=secrets.token_urlsafe(32)
    verifier=secrets.token_urlsafe(64)
    challenge=base64.urlsafe_b64encode(sha256(verifier.encode()).digest()).decode().rstrip('=')
    result=[]
    class Callback(BaseHTTPRequestHandler):
        def setup(self):
            self.request.settimeout(3)
            super().setup()

        def do_GET(self):
            try:
                code=callback_code(self.path,nonce) if self.headers.get('Host')==f'127.0.0.1:{self.server.server_port}' else None
            except (ValueError,TypeError):
                code=None
            if code is not None:
                result.append(code)
            body=(b'Return to Cobble to see whether the Gmail connection succeeded.' if code is not None else
                  b'This was not the active Cobble authorization request.')
            self.send_response(200 if code is not None else 400)
            self.send_header('Content-Type','text/plain; charset=utf-8')
            self.send_header('Cache-Control','no-store')
            self.send_header('Content-Length',str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self,*_):
            pass
    with HTTPServer(('127.0.0.1',0),Callback) as listener:
        listener.timeout=.25
        redirect=f'http://127.0.0.1:{listener.server_port}{CALLBACK}'
        query={'client_id':client_id,'redirect_uri':redirect,'response_type':'code','scope':SCOPE,
               'state':nonce,'code_challenge':challenge,'code_challenge_method':'S256',
               'access_type':'offline','prompt':'consent select_account'}
        if stop.is_set() or not open_browser(AUTH+'?'+urlencode(query)):
            raise ValueError('Google sign-in was not opened')
        end=monotonic()+timeout
        while not result and not stop.is_set() and monotonic()<end:
            listener.handle_request()
        if stop.is_set() or not result or not result[0]:
            raise ValueError('Google sign-in was not authorized before the window closed or timed out')
    form={'client_id':client_id,'code':result[0],'code_verifier':verifier,'redirect_uri':redirect,
          'grant_type':'authorization_code'}
    if secret:
        form['client_secret']=secret
    if stop.is_set():
        raise ValueError('Google sign-in was cancelled before exchanging the code')
    tokens=transport(TOKEN,form=form)
    if set(str(tokens.get('scope','')).split())!={SCOPE}:
        raise ValueError('Google did not grant exactly the requested Gmail metadata permission')
    refresh=token_value(tokens.get('refresh_token'))
    access=token_value(tokens.get('access_token'))
    if stop.is_set():
        raise ValueError('Google sign-in was cancelled before confirming the account')
    email=identity(transport(API+'/profile',token=access))
    if stop.is_set():
        raise ValueError('Google sign-in was cancelled before saving')
    return {'client_id':client_id,'client_secret':secret,'refresh_token':refresh,'identity':email}


def token_value(value):
    if not isinstance(value,str) or not 1<=len(value)<=2000 or any(ord(c)<33 or ord(c)>126 for c in value):
        raise ValueError('Google did not return a usable authorization token')
    return value


def identity(profile):
    email=profile.get('emailAddress')
    if not isinstance(email,str) or not 3<=len(email)<=254 or '@' not in email or not email.isprintable():
        raise ValueError('Google did not identify the authorized account')
    return email


class GmailMetadata:
    def __init__(self,project,vault,transport=None):
        self.alias='gmail-'+sha256(project.encode()).hexdigest()[:32]
        self.vault=vault
        self.transport=transport or json_request

    def save(self,grant):
        encoded=base64.urlsafe_b64encode(json.dumps(grant,separators=(',',':'),ensure_ascii=True).encode()).decode()
        self.vault.put(self.alias,encoded)
        return grant['identity']

    def revoke(self):
        self.vault.revoke(self.alias)

    def unread_subjects(self):
        if not self.vault.present(self.alias):
            return 'No Gmail metadata grant for this project. Connect Gmail in Project Settings first.'
        try:
            original=self.vault.get(self.alias)
            grant=json.loads(base64.urlsafe_b64decode(original))
            def still_granted():
                if self.vault.get(self.alias)!=original:
                    raise ValueError('Project authorization changed')
            form={k:grant[k] for k in ('client_id','client_secret','refresh_token') if grant.get(k)}
            form['grant_type']='refresh_token'
            still_granted()
            tokens=self.transport(TOKEN,form=form)
            if 'scope' in tokens and set(str(tokens['scope']).split())!={SCOPE}:
                raise ValueError('Gmail scope changed')
            token=token_value(tokens.get('access_token'))
            still_granted()
            if identity(self.transport(API+'/profile',token=token))!=grant['identity']:
                raise ValueError('Google authenticated a different account')
            still_granted()
            listing=self.transport(API+'/messages?'+urlencode([('labelIds','INBOX'),('labelIds','UNREAD'),('maxResults',5)]),token=token)
            messages=listing.get('messages',[])
            if type(messages) is not list or len(messages)>5:
                raise ValueError('Gmail returned an unexpected message list')
            subjects=[]
            for item in messages:
                mid=item.get('id') if type(item) is dict else None
                if not isinstance(mid,str) or not ID.fullmatch(mid):
                    raise ValueError('Gmail returned an unexpected message identifier')
                still_granted()
                fields=urlencode({'format':'metadata','metadataHeaders':'Subject','fields':'payload/headers'})
                message=self.transport(API+'/messages/'+mid+'?'+fields,token=token)
                headers=message.get('payload',{}).get('headers',[])
                subject=next((h.get('value') for h in headers if type(h) is dict and str(h.get('name','')).lower()=='subject'),None)
                clean=''.join(c if c.isprintable() else ' ' for c in subject)[:140].strip() if isinstance(subject,str) else ''
                subjects.append('• '+(clean or '(no subject)'))
            still_granted()
        except (OSError,ValueError,TypeError,AttributeError,KeyError):
            return 'Gmail subjects were not returned. Check the saved account or reconnect in Project Settings. Nothing was changed.'
        return ('Unread inbox subjects (up to five):\n'+'\n'.join(subjects) if subjects else 'Gmail returned no unread inbox messages.')
