"""Bind an owner's uploaded audio snapshot to the original conversation row.

Staged host-only adapter. Call submit_capture in the same transaction as the
authenticated new conversation insert, before committing or queuing work.
Never expose this adapter as a model-selected tool. No arbitrary file fetch.
"""
from __future__ import annotations
import os, secrets
from .wav_intake import capture, verify, _binding, _canonical, _digest, _root
DDL = """CREATE TABLE IF NOT EXISTS attached_audio_source_receipts (
 request_id INTEGER PRIMARY KEY REFERENCES conversation_requests(id),
 project TEXT NOT NULL, chat_id TEXT NOT NULL,
 binding_sha256 TEXT NOT NULL, receipt_sha256 TEXT NOT NULL,
 source_sha256 TEXT NOT NULL, target_frames INTEGER NOT NULL,
 capture_nonce TEXT NOT NULL UNIQUE)"""
def ensure(db):
    db.execute(DDL)

def has_bound_receipt(db,request_id):
    # Pure read; older databases without the table remain unchanged.
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='attached_audio_source_receipts'").fetchone() is None:
        return False
    return db.execute('SELECT 1 FROM attached_audio_source_receipts WHERE request_id=?',(request_id,)).fetchone() is not None

def _authoritative_row(db,request,recognize,allowed):
    if '_host_capture_nonce' in request:
        raise ValueError('Cannot supply host-only capture nonce')
    request_id=request.get('id')
    if type(request_id) is not int or request_id<1:
        raise ValueError('Invalid request identity')
    row=db.execute("""SELECT id,project,chat_id,mode,prompt,attachments,state,source_job_id
        FROM conversation_requests WHERE id=?""",(request_id,)).fetchone()
    if row is None:
        raise ValueError('Original owner submission unavailable')
    names=('id','project','chat_id','mode','prompt','attachments','state','source_job_id')
    trusted=dict(zip(names,row))
    if trusted['state'] not in allowed or trusted['source_job_id'] is not None:
        raise ValueError('Audio source is not bound to an active original chat submission')
    _,binding,_=_binding(trusted,recognize)
    _,supplied,_=_binding(request,recognize)
    if binding!=supplied:
        raise ValueError('Request differs from original conversation row')
    return trusted,binding

def _values(receipt):
    b=receipt['binding']
    return (b['request_id'],b['project'],b['chat_id'],_digest(_canonical(b)),
            _digest(_canonical(receipt)),receipt['sha256'],receipt['target_frames'],b['host_capture_nonce'])

def submit_capture(db,state,request,recognize):
    """Called only within trusted authenticated submission transaction."""
    if not db.in_transaction:
        raise ValueError('Audio capture must be bound before the submission commits')
    ensure(db)
    trusted,binding=_authoritative_row(db,request,recognize,{'pending'})
    prior=db.execute('SELECT * FROM attached_audio_source_receipts WHERE request_id=?',
                     (binding['request_id'],)).fetchone()
    if prior is not None:
        return verify_bound(db,state,trusted,recognize,allowed={'pending'})
    # A new private nonce is generated for every *new* transaction, including
    # after rollback reuses an integer ID. No prior orphan can be adopted.
    trusted={**trusted,'_host_capture_nonce':secrets.token_hex(16)}
    _,scoped_binding,_=_binding(trusted,recognize)
    root=_root(state,scoped_binding)
    if os.path.lexists(root/'receipt.json') or os.path.lexists(root/'source.wav'):
        raise ValueError('Unexpected host capture identity collision')
    path,receipt=capture(state,trusted,recognize)
    db.execute('INSERT INTO attached_audio_source_receipts VALUES(?,?,?,?,?,?,?,?)',_values(receipt))
    return path,receipt

def verify_bound(db,state,request,recognize,*,allowed=frozenset({'running'})):
    """Only an active authoritative host row and independent DB receipt may use the snapshot."""
    trusted,binding=_authoritative_row(db,request,recognize,allowed)
    if not has_bound_receipt(db,binding['request_id']):
        raise ValueError('No trusted submission-time audio receipt')
    prior=db.execute('SELECT * FROM attached_audio_source_receipts WHERE request_id=?',
                     (binding['request_id'],)).fetchone()
    if prior is None:
        raise ValueError('No trusted submission-time audio receipt')
    trusted={**trusted,'_host_capture_nonce':prior[7]}
    path,receipt=verify(state,trusted,recognize)
    if tuple(prior)!=_values(receipt):
        raise ValueError('Audio snapshot differs from trusted submission-time receipt')
    return path,receipt
