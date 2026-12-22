"""Derived conversation term index maintained only on the background Memory lane.

This is ordinary-history lookup acceleration, not a new memory store. Useful
Memory remains the existing permanent archive. Every returned source is still
read from the authoritative conversation table, and dirty rows are candidates
until a completed incremental index pass has processed them.
"""
from contextlib import closing
from pathlib import Path
import sqlite3

BATCH=32
VERSION=1
COMPONENTS=(('table','conversation_recall_version'),('table','conversation_recall_terms'),('table','conversation_recall_dirty'),
            ('trigger','conversation_recall_insert'),('trigger','conversation_recall_change'),('trigger','conversation_recall_delete'))

def complete_schema(db):
    return all(db.execute("SELECT 1 FROM sqlite_master WHERE type=? AND name=?",(kind,name)).fetchone() for kind,name in COMPONENTS)

def ensure(db):
    complete=complete_schema(db)
    db.execute("CREATE TABLE IF NOT EXISTS conversation_recall_version(version INTEGER PRIMARY KEY)")
    db.execute("CREATE TABLE IF NOT EXISTS conversation_recall_terms(source_id INTEGER NOT NULL,term TEXT NOT NULL,PRIMARY KEY(term,source_id)) WITHOUT ROWID")
    db.execute("CREATE INDEX IF NOT EXISTS conversation_recall_source ON conversation_recall_terms(source_id)")
    db.execute("CREATE TABLE IF NOT EXISTS conversation_recall_dirty(source_id INTEGER PRIMARY KEY)")
    db.execute("""CREATE TRIGGER IF NOT EXISTS conversation_recall_insert AFTER INSERT ON conversation_requests
        WHEN NEW.state='responded' BEGIN
        INSERT OR IGNORE INTO conversation_recall_dirty VALUES(NEW.id); END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS conversation_recall_change AFTER UPDATE OF prompt,state ON conversation_requests
        WHEN NEW.prompt<>OLD.prompt OR NEW.state<>OLD.state BEGIN
        DELETE FROM conversation_recall_terms WHERE source_id=OLD.id;
        DELETE FROM conversation_recall_dirty WHERE source_id=OLD.id;
        INSERT OR IGNORE INTO conversation_recall_dirty SELECT NEW.id WHERE NEW.state='responded';
        END""")
    db.execute("""CREATE TRIGGER IF NOT EXISTS conversation_recall_delete AFTER DELETE ON conversation_requests BEGIN
        DELETE FROM conversation_recall_terms WHERE source_id=OLD.id;
        DELETE FROM conversation_recall_dirty WHERE source_id=OLD.id;
        END""")
    if not complete or db.execute('SELECT version FROM conversation_recall_version').fetchall()!=[(VERSION,)]:
        db.execute('DELETE FROM conversation_recall_terms')
        db.execute('DELETE FROM conversation_recall_dirty')
        db.execute("INSERT INTO conversation_recall_dirty SELECT id FROM conversation_requests WHERE state='responded'")
        db.execute('DELETE FROM conversation_recall_version')
        db.execute('INSERT INTO conversation_recall_version VALUES(?)',(VERSION,))

def refresh(path,stopped=lambda:False,*,batch=BATCH):
    """Incrementally update exact prompts, with brief per-source write locks."""
    from .conversation_memory import terms
    if stopped() or not Path(path).is_file():return 0
    try:
        # The usual idle case acquires no write lock. Only an actual migration
        # or dirty record needs a background write transaction.
        with closing(sqlite3.connect(Path(path).resolve().as_uri()+'?mode=ro',uri=True,timeout=.08)) as db:
            ready=complete_schema(db) and db.execute('SELECT version FROM conversation_recall_version').fetchall()==[(VERSION,)]
            ids=[r[0] for r in db.execute('SELECT source_id FROM conversation_recall_dirty ORDER BY source_id LIMIT ?',(batch,))] if ready else None
        if ids is None:
            with closing(sqlite3.connect(path,timeout=.08)) as db,db:
                db.execute('BEGIN IMMEDIATE');ensure(db)
                ids=[r[0] for r in db.execute('SELECT source_id FROM conversation_recall_dirty ORDER BY source_id LIMIT ?',(batch,))]
        changed=0
        for ident in ids:
            if stopped():break
            with closing(sqlite3.connect(path,timeout=.08)) as db:
                source=db.execute("SELECT prompt FROM conversation_requests WHERE id=? AND state='responded'",(ident,)).fetchone()
            if not source:continue
            words=terms(source[0])
            if stopped():break
            with closing(sqlite3.connect(path,timeout=.08)) as db,db:
                db.execute('BEGIN IMMEDIATE')
                # A newer edit or state transition invalidates this snapshot.
                current=db.execute("""SELECT 1 FROM conversation_requests
                    WHERE id=? AND state='responded' AND prompt=?""",(ident,source[0])).fetchone()
                if not current:continue
                db.execute('DELETE FROM conversation_recall_terms WHERE source_id=?',(ident,))
                db.executemany('INSERT INTO conversation_recall_terms VALUES(?,?)',((ident,w) for w in sorted(words)))
                db.execute('DELETE FROM conversation_recall_dirty WHERE source_id=?',(ident,))
                changed+=1
        return changed
    except (OSError,sqlite3.Error,ValueError):return 0

def filter_clause(db,words):
    """Use a verified derived index plus every dirty row, or full history."""
    if not words or not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='conversation_recall_version'").fetchone():return '',()
    if [r[0] for r in db.execute('SELECT version FROM conversation_recall_version')]!=[VERSION]:return '',()
    if not complete_schema(db):return '',()
    # Limit SQL variables safely. General fallback is still exact on large queries.
    if len(words)>512:return '',()
    slots=','.join('?' for _ in words)
    return (" AND id IN (SELECT source_id FROM conversation_recall_terms WHERE term IN ("+slots+
            ") UNION SELECT source_id FROM conversation_recall_dirty)",tuple(sorted(words)))
