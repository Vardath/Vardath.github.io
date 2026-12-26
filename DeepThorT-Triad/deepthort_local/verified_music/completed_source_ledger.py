"""Host-owned original composition ledger in the existing durable conversation database.

Registration belongs at the end of successful original production (before the
host marks the conversation responded). A model reply or arbitrary file is never enough.
Discovery joins against the live authoritative responded conversation and original scope.
"""
from __future__ import annotations
import json
from .extension_request import Source, select_source
from .source_binding import canonical, digest

DDL = '''CREATE TABLE IF NOT EXISTS completed_original_music (
 request_id INTEGER PRIMARY KEY, project TEXT NOT NULL, chat_id TEXT NOT NULL,
 title TEXT NOT NULL, seconds INTEGER NOT NULL, prompt_sha256 TEXT NOT NULL,
 scope_sha256 TEXT NOT NULL, receipt_sha256 TEXT NOT NULL,
 evidence_json TEXT NOT NULL)'''

def ensure(db):
    db.execute(DDL)

def register(db, request, source, evidence):
    """Idempotently bind the exact verified host result while the conversation is running.

    The caller must actually verify source bytes and semantics first. The
    host invokes this directly, not as a general-purpose model tool.
    """
    ensure(db)
    source=select_source([source],project=request['project'],chat_id=request['chat_id'],explicit_request_id=request['id'])
    row=db.execute('SELECT project,chat_id,prompt,state,mode FROM conversation_requests WHERE id=?',(source.request_id,)).fetchone()
    if row is None or tuple(row[:3])!=(request['project'],request['chat_id'],request['prompt']) or row[3]!='running' or row[4]!='chat' or request.get('mode')!='chat':
        raise ValueError('Source registration requires the matching running chat request')
    if (not isinstance(evidence,dict) or evidence.get('semantic_musical_audit_verified') is not True
        or evidence.get('source_request_id')!=source.request_id or evidence.get('scope_sha256')!=source.scope_sha256
        or evidence.get('completed_receipt_sha256')!=source.receipt_sha256):
        raise ValueError('Full original source verification is required')
    prompt_sha=digest(request['prompt'].encode('utf8'))
    scope={'id':source.request_id,'project':source.project,'chat_id':source.chat_id,'prompt_sha256':prompt_sha,'seconds':source.seconds}
    if digest(canonical(scope).encode('utf8'))!=source.scope_sha256:raise ValueError('Source scope digest mismatch')
    values=(source.request_id,source.project,source.chat_id,source.title,source.seconds,prompt_sha,source.scope_sha256,source.receipt_sha256,canonical(evidence))
    old=db.execute('SELECT * FROM completed_original_music WHERE request_id=?',(source.request_id,)).fetchone()
    if old is not None:
        if tuple(old)!=values:raise ValueError('Existing original composition identity differs')
        return
    db.execute('INSERT INTO completed_original_music VALUES(?,?,?,?,?,?,?,?,?)',values)

def candidates(db, project, chat_id, *, before_id):
    """Read only the authorized current conversation, including older requests."""
    if type(before_id) is not int or before_id<1:raise ValueError('Invalid current request ID')
    if not project or project=='(general)' or not chat_id:raise ValueError('Missing source conversation')
    ensure(db)
    rows=db.execute('''SELECT s.request_id,s.project,s.chat_id,s.title,s.seconds,s.scope_sha256,s.receipt_sha256,
        s.prompt_sha256,j.prompt,s.evidence_json FROM completed_original_music s JOIN conversation_requests j ON j.id=s.request_id
        WHERE s.project=? AND s.chat_id=? AND j.project=s.project AND j.chat_id=s.chat_id
          AND j.state='responded' AND j.mode='chat' AND j.id<? ORDER BY j.id''',(project,chat_id,before_id))
    results=[]
    for ident,p,c,title,sec,scope,receipt,prompt_sha,prompt,evidence in rows:
        if digest(prompt.encode('utf8'))!=prompt_sha:raise ValueError('Original source prompt changed')
        data=json.loads(evidence)
        if (data.get('source_request_id')!=ident or data.get('scope_sha256')!=scope or data.get('completed_receipt_sha256')!=receipt
            or data.get('semantic_musical_audit_verified') is not True):raise ValueError('Original ledger evidence changed')
        results.append((Source(ident,p,c,title,'cobble-original',sec,scope,receipt),data))
    return results
