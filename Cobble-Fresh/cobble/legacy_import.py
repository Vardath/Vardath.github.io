"""Explicit one-conversation provenance-preserving copy from a legacy Cobble snapshot.

No queue, tool, credentials or legacy model roles are imported or activated.
"""
from hashlib import sha256
import json
from pathlib import Path
import sqlite3


def import_chat(store, snapshot, *, old_project, old_chat, new_project, new_chat):
    source=Path(snapshot)
    target=Path(store.filename)
    if source.is_symlink() or not source.is_file() or source.resolve()==target.resolve():
        raise ValueError('Choose a separate real legacy conversation database snapshot')
    if not all(isinstance(k,str) and k.strip() for k in (old_project,old_chat,new_project,new_chat)):
        raise ValueError('Source and destination project and conversation must be exact')
    old=sqlite3.connect(source.resolve().as_uri()+'?mode=ro',uri=True)
    try:
        old.execute('PRAGMA query_only=ON')
        old.execute('PRAGMA trusted_schema=OFF')
        table=old.execute("SELECT type FROM sqlite_master WHERE name='conversation_requests'").fetchone()
        if table!=('table',):
            raise ValueError('The snapshot does not contain the legacy conversation table')
        records=old.execute(
            "SELECT id,prompt,response,state,created_at FROM conversation_requests "
            "WHERE project=? AND chat_id=? AND mode='chat' ORDER BY id",
            (old_project,old_chat)).fetchall()
    finally:
        old.close()
    imported=duplicates=0
    with store.db() as db:
        db.execute('BEGIN IMMEDIATE')
        db.execute('CREATE TABLE IF NOT EXISTS legacy_chat_provenance ('
                   'project TEXT NOT NULL, chat TEXT NOT NULL, source_record_hash TEXT NOT NULL, '
                   'legacy_id INTEGER NOT NULL, legacy_state TEXT NOT NULL, legacy_stamp TEXT NOT NULL, '
                   'new_chat_id INTEGER NOT NULL REFERENCES chats(id), '
                   'PRIMARY KEY(project,chat,source_record_hash))')
        for legacy_id,prompt,response,state,stamp in records:
            identity=sha256(json.dumps([old_project,old_chat,legacy_id,prompt,response,state,stamp],
                                        ensure_ascii=False,separators=(',',':')).encode()).hexdigest()
            seen=db.execute('SELECT 1 FROM legacy_chat_provenance WHERE project=? AND chat=? AND source_record_hash=?',
                            (new_project,new_chat,identity)).fetchone()
            if seen:
                duplicates+=1
                continue
            # Import as historical text only. Queued, aborted and incomplete legacy tasks do not resume.
            status='answered' if response else 'imported_history'
            key=db.execute('INSERT INTO chats(project,chat,request,response,state) VALUES(?,?,?,?,?)',
                           (new_project,new_chat,prompt,response or None,status)).lastrowid
            db.execute('INSERT INTO legacy_chat_provenance VALUES(?,?,?,?,?,?,?)',
                       (new_project,new_chat,identity,legacy_id,state,stamp,key))
            imported+=1
    return {'selected_legacy_rows':len(records),'imported_chat_turns':imported,'duplicates_skipped':duplicates,
            'work_items_imported':0,'secrets_or_role_state_imported':False,'legacy_snapshot_opened_readonly':True}
