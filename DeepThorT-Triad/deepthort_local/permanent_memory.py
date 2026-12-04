"""Separate durable storage for genuinely reviewed historical evidence.

First retention class: named, source-pinned test observations actually delivered
through the existing Sentinel-governed memory path. This module cannot delete
general memory, change task authority, or certify current test behavior.
"""
from __future__ import annotations
import json
from pathlib import Path
import sqlite3
import time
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
        db.execute('CREATE TABLE IF NOT EXISTS knowledge_terms(digest TEXT NOT NULL,term TEXT NOT NULL,PRIMARY KEY(term,digest)) WITHOUT ROWID')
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
        from .memory_index import terms
        with db:
            changed=0
            for row in records:
                changed+=db.execute("""INSERT OR IGNORE INTO knowledge
                    (digest,project,chat_id,spec_sha,note_id,payload) VALUES(?,?,?,?,?,?)""",row).rowcount
                payload=json.loads(row[5]);source=payload['source']
                db.executemany('INSERT OR IGNORE INTO knowledge_terms VALUES(?,?)',
                    ((row[0],term) for term in sorted(terms(source['focus'])|terms(source['note']))))
            return changed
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


def preferred_entries(jobs_path,source_db,project,chat_id,spec_sha,words,*,read_only=False):
    """Prioritize retained observations whose original evidence is still exact.

    No source deletion is authorized here. Until verified maintenance receipts
    are implemented, a missing/changed original never becomes recall authority.
    Archive lookup is indexed by relevant terms; full source revalidation is
    still mandatory. Foreground reads have a short query budget.
    """
    if not words or not location(jobs_path).is_file():return []
    from .memory_index import terms
    db=_connect(jobs_path)
    try:
        if read_only:
            end=time.monotonic()+.1
            db.set_progress_handler(lambda:int(time.monotonic()>=end),1000)
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='knowledge_terms' AND type='table'").fetchone():
            return []
        slots=','.join('?' for _ in words)
        rows=db.execute("""SELECT k.*,count(*) AS matches FROM knowledge k JOIN knowledge_terms t
            ON t.digest=k.digest WHERE k.project=? AND k.chat_id=? AND k.spec_sha=?
            AND t.term IN ("""+slots+""") GROUP BY k.digest ORDER BY matches DESC,k.note_id,k.digest""",
            (str(project),chat_id,spec_sha,*sorted(words)))
        result=[];seen=set()
        for row in rows:
            payload=json.loads(row['payload'])
            if sha(canonical(payload))!=row['digest']:raise ValueError('Permanent memory integrity mismatch')
            old=payload['source'];entry=payload['observation']
            if (payload['schema']!='permanent-named-observation-v1'
                    or (old['project'],old['chat_id'],old['spec_sha'],old['id'])!=(str(project),chat_id,spec_sha,row['note_id'])
                    or old['role']!='verification' or not parse(old['note'])):
                raise ValueError('Permanent memory scope mismatch')
            current=source_db.execute("""SELECT n.*,j.project,j.chat_id FROM task_memory_notes n JOIN jobs j ON j.id=n.job_id
                WHERE n.id=? AND j.project=? AND j.chat_id=? AND n.spec_sha=?""",
                (old['id'],str(project),chat_id,spec_sha)).fetchone()
            if not current or dict(current)!=old:continue
            if entry['id'] in seen or recall_group(source_db,current,str(project),chat_id,spec_sha)!=entry:continue
            score=5*len(words&terms(old['focus']))+2*len(words&terms(old['note']))+2
            if score<=2:continue
            result.append((score,entry['id'],entry));seen.add(entry['id'])
            if len(result)>=64:break
        return result
    finally:db.close()
