"""Offline Wiktionary redirect aliases; preserve target language filtering."""
from contextlib import closing
from pathlib import Path
import gzip
import json
import os
import shutil
import sqlite3
from .translation_reference_db import ROOT, key, linked, _safe_root
from . import translation_reference_full as full

BATCH=50000
def _read(root,meta):
    p=Path(root)/"reference-redirects.sqlite"
    if not p.is_file() or linked(p) or linked(p.parent):return None
    db=None
    try:
        db=sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)
        state=dict(db.execute("SELECT k,v FROM meta"))
        if state.get("source")==json.dumps(meta,sort_keys=True) and state.get("complete")=="1":return db
    except (sqlite3.Error,OSError,ValueError):pass
    if db is not None:db.close()
    return None

def ready(root=ROOT,metadata=None):
    meta=full.spec() if metadata is None else metadata
    db=_read(root,meta)
    if db is None:return False
    db.close();return True

def build(root=ROOT,*,metadata=None,reserve_bytes=1024**3,progress=None):
    meta=full.spec() if metadata is None else metadata
    root=_safe_root(root);source=root/"full-reference.source.gz";target=root/"reference-redirects.sqlite";stage=root/"reference-redirects.sqlite.part"
    if linked(stage) or linked(target):raise ValueError("Linked redirect index")
    if not full._source_valid(source,meta):raise ValueError("Redirect source integrity failed")
    if target.exists():return verify(root,metadata=meta)
    new=not stage.exists()
    with closing(sqlite3.connect(stage)) as db,db:
        if new:
            db.executescript("CREATE TABLE meta(k TEXT PRIMARY KEY,v TEXT NOT NULL);CREATE TABLE alias(form TEXT NOT NULL,target TEXT NOT NULL,PRIMARY KEY(form,target)) WITHOUT ROWID;")
            db.executemany("INSERT INTO meta VALUES(?,?)",[("source",json.dumps(meta,sort_keys=True)),("lines","0"),("complete","0")]);db.commit()
        state=dict(db.execute("SELECT k,v FROM meta"))
        if state.get("source")!=json.dumps(meta,sort_keys=True):raise ValueError("Redirect staging source mismatch")
        last=int(state["lines"]);n=last;batch=[]
        def flush(n):
            db.executemany("INSERT OR IGNORE INTO alias VALUES(?,?)",batch)
            db.execute("UPDATE meta SET v=? WHERE k='lines'",(str(n),));db.commit();batch.clear()
            if progress:progress(n)
            if shutil.disk_usage(root).free<reserve_bytes:raise OSError("Redirect storage reserve reached; progress retained")
        if state.get("complete")!="1":
            with gzip.open(source,"rt",encoding="utf8") as f:
                for n,line in enumerate(f,1):
                    if n<=last:continue
                    row=json.loads(line)
                    # Hard redirects from the publisher have no language code;
                    # the eventual dictionary record is filtered by the requested language.
                    a,b=row.get("title"),row.get("redirect")
                    if row.get("pos")=="hard-redirect" and isinstance(a,str) and isinstance(b,str):
                        a,b=key(a),key(b)
                        if a and b and a!=b and len(a)<=240 and len(b)<=240:batch.append((a,b))
                    if n%BATCH==0:flush(n)
                flush(n)
            db.execute("UPDATE meta SET v='1' WHERE k='complete'");db.commit()
        if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Redirect index integrity")
    os.replace(stage,target)
    return verify(root,metadata=meta)

def verify(root=ROOT,*,metadata=None):
    meta=full.spec() if metadata is None else metadata
    db=_read(root,meta)
    if db is None:raise ValueError("Incomplete redirect index")
    with closing(db):
        if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Redirect index corrupt")
        n=int(db.execute("SELECT v FROM meta WHERE k='lines'").fetchone()[0])
        main=full._open(root,metadata=meta)
        if main is None:raise ValueError("Missing matching dictionary index")
        with closing(main):
            if n!=int(main.execute("SELECT v FROM meta WHERE k='lines'").fetchone()[0]):raise ValueError("Redirect scan incomplete")
        return db.execute("SELECT COUNT(*) FROM alias").fetchone()[0]

def aliases(form,root=ROOT,metadata=None):
    """Resolve bounded alias chains, not cycles; return only publisher targets."""
    meta=full.spec() if metadata is None else metadata
    db=_read(root,meta)
    if db is None:return []
    result=[];seen={key(form)};pending=[key(form)]
    try:
        for _ in range(5):
            if not pending:break
            next_pending=[]
            for value in pending:
                for (target,) in db.execute("SELECT target FROM alias WHERE form=? LIMIT 8",(value,)):
                    if target not in seen:
                        seen.add(target);result.append(target);next_pending.append(target)
                        if len(result)>=12:return result
            pending=next_pending
        return result
    except (sqlite3.Error,OSError):return []
    finally:db.close()
