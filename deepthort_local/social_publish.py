"""Reviewed Mastodon text publishing and account-bound Windows credential reuse."""
from __future__ import annotations
import hashlib
import json
import sqlite3
from pathlib import Path
from contextlib import closing
import re
import socket
import time
import uuid
from urllib.parse import urlencode
from .gmail_read import token_checked
from .structured_source import strict_json
from .website_monitor import PinnedHTTPS, resolve_public, stopped

HOST='mastodon.social'
ACCOUNT=re.compile(r'[A-Za-z0-9_]{1,30}')
ID=re.compile(r'[0-9]{1,40}')
MAX_RESPONSE=1024*1024

def checked(s):
    if not isinstance(s,dict) or set(s)!={'account','text','visibility'}:
        raise ValueError('Specify exact local account, text and visibility')
    if not isinstance(s['account'],str) or not ACCOUNT.fullmatch(s['account']):
        raise ValueError('Use the mastodon.social username without @')
    text=s['text']
    if not isinstance(text,str) or not text.strip() or len(text)>400 or any(not (c.isprintable() or c=='\n') for c in text):
        raise ValueError('Enter 1–400 printable characters')
    if s['visibility'] not in ('public','unlisted'):
        raise ValueError('Choose public or unlisted visibility')
    return dict(s)

def request(path,token,cancelled,*,body=None,key=None,resolver=socket.getaddrinfo,connection=PinnedHTTPS):
    token_checked(token);deadline=time.monotonic()+25
    if (path,body is None) not in (('/api/v1/accounts/verify_credentials',True),('/api/v1/statuses',False)):
        raise ValueError('Unexpected social API operation')
    stopped(cancelled,deadline);ip=resolve_public(HOST,resolver);stopped(cancelled,deadline)
    conn=connection(HOST,ip)
    headers={'Authorization':'Bearer '+token,'Accept':'application/json','Accept-Encoding':'identity',
             'User-Agent':'JANUS-reviewed-social/1.0','Connection':'close'}
    try:
        if body is None:
            conn.request('GET',path,headers=headers)
        else:
            headers.update({'Content-Type':'application/x-www-form-urlencoded','Idempotency-Key':key})
            conn.request('POST',path,body=body,headers=headers)
        r=conn.getresponse();stopped(cancelled,deadline)
        if r.status!=200 or r.headers.get_content_type()!='application/json' or r.getheader('Content-Encoding','identity').lower()!='identity':
            raise ValueError('Social response refused; no redirects or retry')
        length=r.getheader('Content-Length')
        if length is not None and (not length.isdecimal() or not 0<int(length)<=MAX_RESPONSE):
            raise ValueError('Social response exceeds bound')
        chunks=[];size=0
        while True:
            stopped(cancelled,deadline);part=r.read1(min(32768,MAX_RESPONSE-size+1));stopped(cancelled,deadline)
            if not part:break
            size+=len(part)
            if size>MAX_RESPONSE:raise ValueError('Social response exceeds bound')
            chunks.append(part)
        if not size or (length is not None and size!=int(length)):raise ValueError('Incomplete social response')
        return strict_json(b''.join(chunks).decode('utf-8'))
    finally:conn.close()

def account(s,row):
    if not isinstance(row,dict) or row.get('acct')!=s['account'] or row.get('username')!=s['account'] or not isinstance(row.get('id'),str) or not ID.fullmatch(row['id']):
        raise ValueError('Mastodon account identity mismatch')
    return row['id']

class PostAttempts:
    """Retain the exact reviewed post outcome, including its idempotency key.

    Provider key retention is not assumed to last across an extended outage.
    An unresolved attempt is never replayed automatically.
    """
    def __init__(self,path):
        self.path=Path(path)
        with closing(sqlite3.connect(self.path,timeout=5)) as db,db:
            db.execute("""CREATE TABLE IF NOT EXISTS social_post_attempts(
                id INTEGER PRIMARY KEY, post_sha TEXT NOT NULL,
                operation_key TEXT NOT NULL UNIQUE, phase TEXT NOT NULL,
                provider_id TEXT, created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                updated TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
            db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS social_unresolved_post
                ON social_post_attempts(post_sha) WHERE phase='unresolved'""")

    @staticmethod
    def key(s):
        value=dict(checked(s),host=HOST)
        return hashlib.sha256(json.dumps(value,sort_keys=True,ensure_ascii=True,
                           separators=(',',':')).encode()).hexdigest()

    def unresolved(self,s):
        with closing(sqlite3.connect(self.path,timeout=5)) as db:
            row=db.execute("SELECT id FROM social_post_attempts WHERE post_sha=? AND phase='unresolved'",
                           (self.key(s),)).fetchone()
            return None if row is None else row[0]

    def begin(self,s):
        key=self.key(s);operation_key=uuid.uuid4().hex
        with closing(sqlite3.connect(self.path,timeout=5)) as db,db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute("SELECT 1 FROM social_post_attempts WHERE post_sha=? AND phase='unresolved'",(key,)).fetchone():
                raise ValueError('Previous publication unresolved; inspect account before retry')
            ident=db.execute("INSERT INTO social_post_attempts(post_sha,operation_key,phase) VALUES(?,?,'unresolved')",
                             (key,operation_key)).lastrowid
        return ident,operation_key

    def accepted(self,ident,s,provider_id):
        if not isinstance(provider_id,str) or not ID.fullmatch(provider_id):
            raise ValueError('Invalid provider post ID')
        with closing(sqlite3.connect(self.path,timeout=5)) as db,db:
            if db.execute("""UPDATE social_post_attempts SET phase='accepted',provider_id=?,updated=CURRENT_TIMESTAMP
                   WHERE id=? AND post_sha=? AND phase='unresolved'""",
                   (provider_id,ident,self.key(s))).rowcount!=1:
                raise ValueError('Unconfirmed durable publication receipt; inspect account')

    def reconcile(self,ident,s,*,published,owner_confirmed=False):
        if owner_confirmed is not True or type(published) is not bool:
            raise PermissionError('Explicit owner reconciliation of publication required')
        with closing(sqlite3.connect(self.path,timeout=5)) as db,db:
            return db.execute("""UPDATE social_post_attempts SET phase=?,updated=CURRENT_TIMESTAMP
                   WHERE id=? AND post_sha=? AND phase='unresolved'""",
                   ('owner_reviewed_published' if published else 'owner_reviewed_not_published',
                    ident,self.key(s))).rowcount==1

def publish(s,token,cancelled=None,*,approved=False,resolver=socket.getaddrinfo,connection=PinnedHTTPS,attempts=None):
    if approved is not True:raise PermissionError('Explicit final publishing approval required')
    s=checked(s);token_checked(token)
    def call(path,**kw):
        return request(path,token,cancelled,resolver=resolver,connection=connection,**kw)
    owner=account(s,call('/api/v1/accounts/verify_credentials'))
    body=urlencode({'status':s['text'],'visibility':s['visibility']}).encode('ascii')
    if cancelled and cancelled():raise ValueError('Publication cancelled')
    ident,key=attempts.begin(s) if attempts is not None else (None,uuid.uuid4().hex)
    # One mutation only. Errors after sending are uncertain, never retried.
    result=call('/api/v1/statuses',body=body,key=key)
    if not isinstance(result,dict) or not isinstance(result.get('id'),str) or not ID.fullmatch(result['id']) or result.get('visibility')!=s['visibility'] or account(s,result.get('account'))!=owner:
        raise ValueError('Post receipt unverified; inspect account before any retry')
    if attempts is not None:attempts.accepted(ident,s,result['id'])
    return {'schema':'janus-mastodon-post-v1','host':HOST,'account':s['account'],'account_id':owner,
            'post_id':result['id'],'visibility':s['visibility'],'requested_text_sha256':hashlib.sha256(s['text'].encode()).hexdigest(),
            'provider_accepted':True,'rendered_text_verified':False,'reach_verified':False,'automatic_retry':False}

def credential_target(username):
    if not isinstance(username,str) or not ACCOUNT.fullmatch(username):
        raise ValueError('Choose exact Mastodon account')
    return 'JANUS/Mastodon/v1/'+HOST+'/'+username.casefold()+'/publish'

def save_authorization(username,token,cancelled=None,*,approved=False,backend=None):
    """Verify the account before retaining its owner-approved grant; no post."""
    if approved is not True:raise PermissionError('Explicit account authorization required')
    from .credential_vault import WindowsVault
    name=credential_target(username);token_checked(token)
    account({'account':username},request('/api/v1/accounts/verify_credentials',token,cancelled))
    stopped(cancelled,time.monotonic()+1)
    store=backend if backend is not None else WindowsVault()
    store.put(name,token)

def saved_authorization(username,*,approved=False,backend=None):
    if approved is not True:raise PermissionError('Explicit credential use required')
    from .credential_vault import WindowsVault
    name=credential_target(username)
    secret=(backend if backend is not None else WindowsVault()).get(name)
    return None if secret is None else token_checked(secret)

def forget_authorization(username,*,approved=False,backend=None):
    if approved is not True:raise PermissionError('Explicit credential removal required')
    from .credential_vault import WindowsVault
    return (backend if backend is not None else WindowsVault()).remove(credential_target(username))
