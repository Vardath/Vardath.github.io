"""Pinned, public-domain Lensisku English Lojban dictionary snapshot.

All 17,056 exported positive-score best definitions are retained, including
experimental and obsolete entries labelled by their source categories. It is
not a claim that all other submissions or language editions are present.
Keep the original publisher-export bytes, but expose only linguistic fields.
"""
from contextlib import closing
from pathlib import Path
import hashlib, json, os, re, shutil, sqlite3, tempfile, urllib.request
from .translation_reference_db import ROOT, _safe_root, _verified, _NoRedirect, key, linked

REVISION="de47055c68141c283841b1035cd7425bb32bf6ca"
URL=f"https://raw.githubusercontent.com/La-Lojban/lojban/{REVISION}/assets/dumps/en.json"
SOURCE={"bytes":7259156,"sha256":"861e71f66173b383298f6b1823e3ee1ed76db4b9c3fb97e7177de1fd7b667d35"}
EXPECTED={"entries":17056,"gloss_keywords":22596,"place_keywords":4463}
EXPECTED_FORMS=17054
CREDIT="Lensisku/Jbovlaste contributors, Logical Language Group; public-domain dictionary export mirrored by La-Lojban, snapshot "+REVISION+". Source: https://lensisku.lojban.org/en/valsi/kurji."
META={"schema":1,"revision":REVISION,"sha256":SOURCE["sha256"],"credit":CREDIT,"scope":"English positive-score best definitions, including experimental/obsolete categories"}
def _paths(root):return Path(root)/"lojban-lensisku"/"en.json",Path(root)/"lojban-lensisku"/"reference.sqlite"
def _spelling(s):return key(s.replace("’","'"))
def acquire(root=ROOT,reserve_bytes=1024**3):
    source,_=_paths(root);_safe_root(source.parent)
    if _verified(source,SOURCE):return source
    if source.exists() or linked(source):raise ValueError("Existing Lensisku source mismatch")
    if shutil.disk_usage(source.parent).free<reserve_bytes+SOURCE["bytes"]+40*1024**2:raise ValueError("Insufficient Lensisku storage")
    stage=None
    try:
        with tempfile.NamedTemporaryFile(dir=source.parent,delete=False) as f:
            stage=Path(f.name);n=0
            with urllib.request.build_opener(_NoRedirect()).open(urllib.request.Request(URL,headers={"User-Agent":"Cobble reference"}),timeout=90) as response:
                if response.geturl()!=URL:raise ValueError("Unexpected Lensisku source URL")
                for block in iter(lambda:response.read(1024*1024),b""):
                    n+=len(block)
                    if n>SOURCE["bytes"]:raise ValueError("Oversized Lensisku source")
                    f.write(block)
        if not _verified(stage,SOURCE):raise ValueError("Lensisku source integrity failed")
        if source.exists() or linked(source):raise ValueError("Lensisku source collision")
        os.replace(stage,source);return source
    finally:
        if stage:stage.unlink(missing_ok=True)
def _open(root=ROOT):
    _,index=_paths(root);db=None
    if not index.is_file() or any(linked(p) for p in (index,index.parent,index.parent.parent)):return None
    try:
        db=sqlite3.connect(index.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)
        db.execute("PRAGMA trusted_schema=OFF")
        if db.execute("SELECT v FROM meta").fetchone()[0]==json.dumps(META,sort_keys=True):return db
    except (OSError,sqlite3.Error,ValueError,TypeError,IndexError):pass
    if db is not None:db.close()
    return None
def ready(root=ROOT):
    source,_=_paths(root);db=_open(root)
    if db is None:return False
    db.close()
    return source.is_file() and not linked(source) and source.stat().st_size==SOURCE["bytes"]
def _counts(db):
    return {"entries":db.execute("SELECT COUNT(*) FROM entry").fetchone()[0],
            "gloss_keywords":db.execute("SELECT COUNT(*) FROM keyword WHERE kind='gloss'").fetchone()[0],
            "place_keywords":db.execute("SELECT COUNT(*) FROM keyword WHERE kind='place'").fetchone()[0]}
def verify(root=ROOT):
    source,_=_paths(root)
    if not _verified(source,SOURCE):raise ValueError("Unverified Lensisku source")
    db=_open(root)
    if db is None:raise ValueError("Missing Lensisku index")
    with closing(db):
        counts=_counts(db)
        if counts!=EXPECTED or db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Incomplete Lensisku index")
        if db.execute("SELECT COUNT(DISTINCT form) FROM entry").fetchone()[0]!=EXPECTED_FORMS:raise ValueError("Unexpected Lensisku normalized form count")
        return counts
def build(root=ROOT,reserve_bytes=1024**3):
    source,index=_paths(root);_safe_root(source.parent)
    if not _verified(source,SOURCE):raise ValueError("Unverified Lensisku source")
    if linked(index):raise ValueError("Linked Lensisku index")
    if index.exists():return verify(root)
    if shutil.disk_usage(source.parent).free<reserve_bytes+40*1024**2:raise ValueError("Insufficient Lensisku index space")
    raw=json.loads(source.read_text("utf8"))
    if not isinstance(raw,list) or len(raw)!=EXPECTED["entries"]:raise ValueError("Incomplete Lensisku source")
    with tempfile.NamedTemporaryFile(dir=index.parent,delete=False) as f:stage=Path(f.name)
    try:
        with closing(sqlite3.connect(stage)) as db,db:
            db.executescript("CREATE TABLE meta(v TEXT); CREATE TABLE entry(id INTEGER PRIMARY KEY, form TEXT, section TEXT, data TEXT); CREATE INDEX entry_form ON entry(form); CREATE TABLE keyword(id INTEGER,kind TEXT,term TEXT,original TEXT); CREATE INDEX keyword_lookup ON keyword(term,kind);")
            for row in raw:
                ident=row["definition_id"];word=row["word"];section=row["word_type"]
                if type(ident)!=int or not isinstance(word,str) or not word.strip() or not isinstance(section,str) or not section or not isinstance(row["definition"],str) or not row["definition"] or not row["score"]>0:raise ValueError("Invalid Lensisku definition")
                # No contributor profile or personal details are needed in a
                # linguistic lookup; original unmodified archive is retained.
                fields=("word","word_type","definition","definition_id","selmaho","notes","score","etymology","rafsi","jargon","gloss_keywords","place_keywords")
                data={k:row[k] for k in fields if k in row}
                data.update(section="lensisku-"+section,source="Lensisku",revision=REVISION,source_file="en.json",glosses={"en":"; ".join(r["word"] for r in row.get("gloss_keywords",[]))})
                db.execute("INSERT INTO entry VALUES(?,?,?,?)",(ident,_spelling(word),section,json.dumps(data,ensure_ascii=False,separators=(",",":"))))
                for kind in ("gloss","place"):
                    for kw in row.get(kind+"_keywords",[]):
                        term=key(kw["word"])
                        # A publisher blank keyword remains in the raw and indexed records; never match blank input.
                        db.execute("INSERT INTO keyword VALUES(?,?,?,?)",(ident,kind,term,json.dumps(kw,ensure_ascii=False)))
            db.execute("INSERT INTO meta VALUES(?)",(json.dumps(META,sort_keys=True),))
            db.commit()
            if _counts(db)!=EXPECTED or db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Lensisku index incomplete")
        if index.exists() or linked(index):raise ValueError("Lensisku index collision")
        os.replace(stage,index)
        return verify(root)
    finally:stage.unlink(missing_ok=True)
def lookup(term,root=ROOT,reverse=False,limit=8):
    if not isinstance(term,str) or not term.strip() or len(term)>300:return []
    db=_open(root)
    if db is None:return []
    limit=max(1,min(int(limit),24))
    with closing(db):
        if reverse:
            rows=db.execute("SELECT DISTINCT e.data FROM keyword k JOIN entry e ON e.id=k.id WHERE k.term=? ORDER BY CASE WHEN e.section LIKE 'obsolete %' THEN 2 WHEN e.section LIKE 'experimental %' THEN 1 ELSE 0 END,e.form LIMIT ?",(key(term),limit)).fetchall()
        else:rows=db.execute("SELECT data FROM entry WHERE form=? LIMIT ?",(_spelling(term),limit)).fetchall()
        return [json.loads(r[0]) for r in rows]
