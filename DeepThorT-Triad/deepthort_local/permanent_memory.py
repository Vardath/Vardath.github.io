"""Separate durable storage for genuinely reviewed historical evidence.

First retention class: named, source-pinned test observations actually delivered
through the existing Sentinel-governed memory path. This module cannot delete
general memory, change task authority, or certify current test behavior.
"""
from __future__ import annotations
import json
from pathlib import Path
import sqlite3
from .task_memory import sha,_open
from .memory_consolidation import parse,recall_group,canonical

def location(jobs_path):
    return Path(jobs_path).resolve().parent/'permanent-memory'/'knowledge.sqlite3'

def _connect(path,*,write=False):
    dest=location(path)
    if write:
        dest.parent.mkdir(parents=True,exist_ok=True)
        db=sqlite3.connect(dest,timeout=10)
    else:
        db=sqlite3.connect(dest.as_uri()+'?mode=ro',uri=True,timeout=.1)
    db.row_factory=sqlite3.Row
    if write:
        db.execute("""CREATE TABLE IF NOT EXISTS knowledge(
            digest TEXT PRIMARY KEY,project TEXT NOT NULL,chat_id TEXT NOT NULL,
            spec_sha TEXT NOT NULL,note_id INTEGER NOT NULL,payload TEXT NOT NULL,
            stamp TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)""")
        db.execute("CREATE INDEX IF NOT EXISTS permanent_scope ON knowledge(project,chat_id,spec_sha,note_id)")
    return db

def promote_review(jobs_path,review_sha,context):
    """Copy only exact, delivered, independently reviewed named observations.

    Existing source notes and review receipts remain authoritative. An
    interruption before archive commit leaves every source row untouched.
    Repeating the same promotion is idempotent. No cleanup occurs here.
    """
    from .memory_governor import HEADER
    if not isinstance(context,str) or not context.startswith(HEADER):return 0
    source=_open(jobs_path)
    records=[]
    try:
        source.execute('BEGIN')
        if not source.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='task_memory_reviews'").fetchone():return 0
        reviews=source.execute("""SELECT * FROM task_memory_reviews
            WHERE review_sha=? AND status='reviewed' AND context_sha=?""",(review_sha,sha(context))).fetchall()
        if len(reviews)!=1:return 0
        review=dict(reviews[0])
        selected=json.loads(review['selected'])
        for line in context[len(HEADER):].splitlines():
            entry=json.loads(line)
            ident=entry.get('id','')
            if (ident not in selected or entry.get('kind')!='historical_verification'
                    or not isinstance(ident,str) or not ident.startswith('N') or not ident[1:].isdigit()):
                continue
            row=source.execute("""SELECT n.*,j.project,j.chat_id FROM task_memory_notes n
                JOIN jobs j ON j.id=n.job_id WHERE n.id=? AND n.role='verification'
                AND j.project=? AND j.chat_id=? AND n.spec_sha=?""",
                (int(ident[1:]),review['project'],review['chat_id'],review['spec_sha'])).fetchone()
            if not row or not parse(row['note']):continue
            if recall_group(source,row,review['project'],review['chat_id'],review['spec_sha'])!=entry:continue
            # Keep the original immutable evidence and reviewed representation;
            # future recall must still label them historical, not current proof.
            payload={'schema':'permanent-named-observation-v1','source':dict(row),
                     'observation':entry,'review_sha':review_sha,
                     'review_context_sha':review['context_sha']}
            records.append((sha(canonical(payload)),review['project'],review['chat_id'],
                            review['spec_sha'],row['id'],canonical(payload)))
    finally:source.close()
    if not records:return 0
    db=_connect(jobs_path,write=True)
    try:
        with db:
            return sum(db.execute("""INSERT OR IGNORE INTO knowledge
                (digest,project,chat_id,spec_sha,note_id,payload) VALUES(?,?,?,?,?,?)""",row).rowcount
                for row in records)
    finally:db.close()

def scoped_records(jobs_path,project,chat_id,spec_sha):
    """Yield sealed records in their original scope; never silently trust edits."""
    if not location(jobs_path).is_file():return
    db=_connect(jobs_path)
    try:
        for row in db.execute("""SELECT * FROM knowledge WHERE project=? AND chat_id=? AND spec_sha=?
                               ORDER BY note_id,digest""",(str(project),chat_id,spec_sha)):
            payload=json.loads(row['payload'])
            if sha(canonical(payload))!=row['digest']:raise ValueError('Permanent memory integrity mismatch')
            s=payload['source']
            if (payload['schema']!='permanent-named-observation-v1'
                    or (s['project'],s['chat_id'],s['spec_sha'],s['id'])!=(str(project),chat_id,spec_sha,row['note_id'])
                    or s['role']!='verification' or not parse(s['note'])):
                raise ValueError('Permanent memory scope or source mismatch')
            yield payload
    finally:db.close()
