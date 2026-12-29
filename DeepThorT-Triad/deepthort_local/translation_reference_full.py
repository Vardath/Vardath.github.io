"""Full multilingual Wiktextract reference index, built in batches.

A compressed source archive is retained intact; only relevant linguistic
fields enter the index. The index is never presented as complete coverage of
languages, and incomplete imports stay visibly incomplete. No network query
or model output is treated as independently verified linguistic evidence.
"""
from __future__ import annotations
from contextlib import closing
from collections import Counter
import gzip
import hashlib
import json
import os
from pathlib import Path
import shutil
import sqlite3
import unicodedata
import urllib.request
import zlib

from .translation_reference_db import linked, key, _safe_root, _reverse_keys, ROOT

SOURCE_META=Path(__file__).with_name("translation_reference_full_manifest.json")
SCHEMA=3
READABLE_SCHEMAS={2,SCHEMA}
BATCH=25000
FIELDS=("word","pos","senses","forms","sounds","etymology_text","etymology_links","synonyms","antonyms","related","derived","descendants","hyponyms","hypernyms","translations","hyphenation","hyphenations","tags","coordinate_terms","abbreviations","anagrams","head_templates","etymology_templates","etymology_number","meronyms","holonyms")
SENSE_FIELDS=("glosses","raw_glosses","tags","raw_tags","topics","examples","synonyms","antonyms","form_of","alt_of","related","translations","links","qualifier","english")
FORM_FIELDS=("form","tags","raw_tags","source","roman")
SOUND_FIELDS=("ipa","enpr","sampa","zh_pron","roman","tags","raw_tags","homophone","rhymes")


def spec():
    if not SOURCE_META.is_file():return None
    value=json.loads(SOURCE_META.read_text(encoding="utf8"))
    if set(value)!={"url","revision","license","attribution","sha256","bytes"}:raise ValueError("Invalid full reference source manifest")
    return value


def _source_valid(source, meta):
    if linked(source) or not source.is_file() or source.stat().st_size!=meta["bytes"]:return False
    h=hashlib.sha256()
    with source.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
    return h.hexdigest()==meta["sha256"]


PACK="reference-full"


def acquire(root=ROOT, *, metadata=None):
    """Download only configured public data; resumable source, checked hash."""
    meta=spec() if metadata is None else metadata
    if meta is None:raise ValueError("Full archive not configured")
    root=_safe_root(root);target=root/"full-reference.source.gz";part=root/"full-reference.source.gz.part"
    if _source_valid(target,meta):return target
    if target.exists() or target.is_symlink() or linked(part):raise ValueError("Unexpected full source cache")
    from .translation_reference_db import _NoRedirect
    n=part.stat().st_size if part.is_file() else 0
    if n>meta["bytes"]:raise ValueError("Partial full source exceeds pinned size")
    if n<meta["bytes"]:
        headers={"User-Agent":"Cobble local reference library"}
        if n:headers["Range"]="bytes=%d-"%n
        req=urllib.request.Request(meta["url"],headers=headers)
        with urllib.request.build_opener(_NoRedirect()).open(req,timeout=120) as response:
            if response.geturl()!=meta["url"] or not response.geturl().startswith("https://"):raise ValueError("Unexpected archive URL")
            if n and (response.status!=206 or response.headers.get("Content-Range")!=f"bytes {n}-{meta['bytes']-1}/{meta['bytes']}"):
                raise ValueError("Publisher did not provide exact requested byte range")
            with part.open("ab") as out:
                for block in iter(lambda:response.read(1024*1024),b""):
                    n+=len(block)
                    if n>meta["bytes"]:raise ValueError("Full source exceeds pinned size")
                    out.write(block)
    if not _source_valid(part,meta):raise ValueError("Full source failed verification; partial file retained")
    if target.exists() or target.is_symlink():raise ValueError("Source cache collision")
    os.replace(part,target)
    return target


def verify(root=ROOT, *, metadata=None):
    meta=spec() if metadata is None else metadata;db=None
    if meta is None or not _source_valid(Path(root)/"full-reference.source.gz",meta):raise ValueError("Full source unavailable")
    try:
        db=_open(root,metadata=meta)
        if db is None:raise ValueError("Full archive index incomplete")
        if db.execute("SELECT v FROM meta WHERE k='schema'").fetchone()[0]!=str(SCHEMA):raise ValueError("Full archive reverse index upgrade required")
        if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Full reference index is corrupt")
    finally:
        if db is not None:db.close()


def install_receipt(downloaded):
    meta=spec()
    if meta is None:raise ValueError("Full archive source not configured")
    from .translation_reference_editions import sources
    editions=sources()
    from .translation_reference_tatoeba import sources as tatoeba_sources
    tatoeba=tatoeba_sources()
    from . import translation_reference_geonames as names
    try: names_meta=names._metadata(ROOT)["sources"]
    except (OSError,ValueError,KeyError):names_meta={}
    names_bytes=sum(x["bytes"] for x in names_meta.values()) if names_meta else 628000000
    from . import translation_reference_lexemes as lexemes
    try: lexeme_meta=lexemes._metadata(ROOT)
    except (OSError,ValueError,KeyError):lexeme_meta={}
    lexeme_bytes=lexeme_meta.get("bytes",501519765)
    return {"pair":PACK,"sha256":meta["sha256"],"bytes":meta["bytes"]+sum(v["bytes"] for v in editions.values())+sum(v["bytes"] for v in tatoeba.values())+names_bytes+lexeme_bytes,"wikidata_lexemes":lexeme_meta,"geonames":names_meta,"tatoeba":{k:v["sha256"] for k,v in tatoeba.items()},"editions":{k:v["sha256"] for k,v in editions.items()},"downloaded":downloaded}


def _dictionary_fields(row):
    d={k:row[k] for k in FIELDS if k in row}
    for name, allowed in (("forms",FORM_FIELDS),("sounds",SOUND_FIELDS),("senses",SENSE_FIELDS)):
        if name in d and isinstance(d[name],list):
            d[name]=[{k:v for k,v in item.items() if k in allowed} for item in d[name] if isinstance(item,dict)]
    # The actual source archive retains fields not indexed here.
    return d


def _open_stage(path, meta):
    if linked(path):raise ValueError("Linked full reference staging refused")
    new=not path.exists()
    db=sqlite3.connect(path)
    db.execute("PRAGMA journal_mode=DELETE")
    db.execute("PRAGMA synchronous=NORMAL")
    if new:
        db.executescript("CREATE TABLE meta(k TEXT PRIMARY KEY,v TEXT NOT NULL); CREATE TABLE language(code TEXT NOT NULL,name TEXT NOT NULL,PRIMARY KEY(code,name)) WITHOUT ROWID; CREATE TABLE entry(id INTEGER PRIMARY KEY,code TEXT NOT NULL,head TEXT NOT NULL,data BLOB NOT NULL); CREATE TABLE form(code TEXT NOT NULL,form TEXT NOT NULL,entry_id INTEGER NOT NULL,PRIMARY KEY(code,form,entry_id)) WITHOUT ROWID; CREATE TABLE stats(code TEXT NOT NULL,category TEXT NOT NULL,n INTEGER NOT NULL,PRIMARY KEY(code,category)) WITHOUT ROWID; CREATE TABLE reverse_gloss(code TEXT NOT NULL,gloss TEXT NOT NULL,entry_id INTEGER NOT NULL,sense TEXT NOT NULL,PRIMARY KEY(code,gloss,entry_id,sense)) WITHOUT ROWID;")
        db.executemany("INSERT INTO meta VALUES (?,?)",[("schema",str(SCHEMA)),("source",json.dumps(meta,sort_keys=True)),("lines","0"),("complete","0")]);db.commit()
    seen=dict(db.execute("SELECT k,v FROM meta"))
    if seen.get("schema")!=str(SCHEMA) or json.loads(seen["source"])!=meta or seen["complete"]!="0":
        db.close();raise ValueError("Full reference staging differs from pinned source")
    return db,int(seen["lines"])


def build(source, root=ROOT, *, progress=None, reserve_bytes=1024**3, metadata=None):
    """Resume a verified archive import, committing bounded batches.

    A cancelled build resumes from the last committed line. Gzip replay to
    that checkpoint does not insert duplicate rows. A source change is refused.
    """
    meta=spec() if metadata is None else metadata
    if meta is None:raise ValueError("Full reference archive not configured")
    source=Path(source);root=_safe_root(root)
    if not _source_valid(source,meta):raise ValueError("Full archive failed pinned verification")
    final=root/"full-reference.sqlite";stage=root/"full-reference.sqlite.part"
    upgrading=False
    if final.exists() or final.is_symlink():
        existing=_open(root,metadata=meta)
        if existing is None:raise ValueError("Unexpected full reference index")
        with closing(existing):
            old_schema=existing.execute("SELECT v FROM meta WHERE k='schema'").fetchone()[0]
            if old_schema==str(SCHEMA):
                verify(root,metadata=meta)
                return int(existing.execute("SELECT v FROM meta WHERE k='lines'").fetchone()[0])
            upgrading=True
    # A process can stop after committing the final batch and before the
    # atomic rename. Recover only a matching, complete and intact stage.
    if stage.is_file() and not linked(stage):
        with closing(sqlite3.connect(stage)) as probe, probe:
            state=dict(probe.execute("SELECT k,v FROM meta"))
            if state.get("complete")=="1":
                if state.get("schema")!=str(SCHEMA) or json.loads(state["source"])!=meta or probe.execute("PRAGMA quick_check").fetchone()[0]!="ok":
                    raise ValueError("Completed staging failed verification")
                last=int(state["lines"])
            else:last=None
        if last is not None:
            if final.is_symlink() or (final.exists() and not upgrading):raise ValueError("Full reference index collision")
            os.replace(stage,final);return last
    db,last=_open_stage(stage,meta)
    stats=Counter()
    def flush(line):
        db.executemany("INSERT INTO stats(code,category,n) VALUES(?,?,?) ON CONFLICT(code,category) DO UPDATE SET n=n+excluded.n",[(a,b,n) for (a,b),n in stats.items()])
        stats.clear()
        db.execute("UPDATE meta SET v=? WHERE k='lines'",(str(line),));db.commit()
        if progress:progress(line)
        if shutil.disk_usage(root).free<reserve_bytes:raise OSError("Reference index storage reserve reached; progress preserved")
    n=last
    try:
        with gzip.open(source,"rt",encoding="utf8") as f:
            for n,line in enumerate(f,1):
                if n<=last:continue
                record=json.loads(line)
                code=record.get("lang_code");head=record.get("word")
                # Redirects are catalogued as such, not silently interpreted.
                if not isinstance(code,str) or not isinstance(head,str) or not head.strip():
                    stats[("und","non-lexical-record")]+=1
                else:
                    d=_dictionary_fields(record)
                    text=json.dumps(d,ensure_ascii=False,separators=(",",":"))
                    if len(text)>8*1024*1024:
                        stats[(code,"oversized-record")]+=1
                    else:
                        name=record.get("lang",code)
                        db.execute("INSERT OR IGNORE INTO language VALUES(?,?)",(code,name))
                        cur=db.execute("INSERT INTO entry(code,head,data) VALUES(?,?,?)",(code,head,zlib.compress(text.encode("utf8"),1)))
                        forms={key(head)}
                        for form in d.get("forms",[]):
                            w=form.get("form")
                            if isinstance(w,str) and 0<len(w)<=240:forms.add(key(w))
                        db.executemany("INSERT OR IGNORE INTO form VALUES(?,?,?)",[(code,w,cur.lastrowid) for w in forms if w])
                        if code!="en" and meta.get("gloss_language","en")=="en":
                            reverse=set(_reverse_keys(d))
                            db.executemany("INSERT OR IGNORE INTO reverse_gloss VALUES(?,?,?,?)",
                                [(code,g,cur.lastrowid,sense) for g,sense in reverse])
                            if reverse:stats[(code,"reverse_gloss_entries")]+=1
                        stats[(code,"entries")]+=1
                        for field in FIELDS:
                            if d.get(field):stats[(code,field)]+=1
                if n%BATCH==0:flush(n)
        flush(n)
        db.execute("UPDATE meta SET v='1' WHERE k='complete'")
        db.commit()
        db.close();db=None
        if final.is_symlink() or (final.exists() and not upgrading):raise ValueError("Full reference index collision")
        os.replace(stage,final)
        return n
    finally:
        if db is not None:db.close()


def _open(root, *, metadata=None):
    meta=spec() if metadata is None else metadata
    p=Path(root)/"full-reference.sqlite"
    if meta is None or not p.is_file() or linked(p) or linked(Path(root)):return None
    db=sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)
    db.execute("PRAGMA trusted_schema=OFF")
    state=dict(db.execute("SELECT k,v FROM meta"))
    if state.get("schema") not in {str(v) for v in READABLE_SCHEMAS} or state.get("complete")!="1" or json.loads(state["source"])!=meta:
        db.close();return None
    return db


def lookup(language,form,root=ROOT,limit=6,*,metadata=None):
    if not language or not form or len(form)>240:return []
    db=None
    try:
        meta=spec() if metadata is None else metadata
        db=_open(root,metadata=meta)
        if db is None:return []
        rows=db.execute("SELECT DISTINCT code FROM language WHERE code=? OR name=?",(language,language)).fetchall()
        if len(rows)!=1:return []
        code=rows[0][0]
        query="SELECT e.head,e.data FROM form f JOIN entry e ON f.entry_id=e.id WHERE f.code=? AND f.form=? ORDER BY (e.head=?) DESC,e.id LIMIT ?"
        count=min(20,max(1,limit))
        raw=db.execute(query,(code,key(form),form,count)).fetchall()
        alias_from=None
        if not raw:
            from .translation_reference_redirects import aliases
            for alternate in aliases(form,root,metadata=meta):
                raw=db.execute(query,(code,alternate,alternate,count)).fetchall()
                if raw:
                    alias_from=form;break
        return [{"head":h,"data":json.loads(zlib.decompress(d)),"source":meta["url"],"revision":meta["revision"],"license":meta["license"],"definition_language":meta.get("gloss_language","en"),**({"redirect_from":alias_from} if alias_from else {})} for h,d in raw]
    except (sqlite3.Error,OSError,ValueError,KeyError):return []
    finally:
        if db is not None:db.close()


def reverse_lookup_many(language, forms, root=ROOT, limit=6):
    """Use exact English sense labels in the full archive, not word fragments.

    Existing schema-2 indexes remain readable in the forward direction. Their
    absent reverse index is not treated as evidence for a missing translation.
    """
    if not language or language=="en":return {}
    forms=list(dict.fromkeys(key(form) for form in forms
                             if isinstance(form,str) and 0<len(form)<=240))[:150]
    db=None
    try:
        db=_open(root)
        if db is None:return {}
        if db.execute("SELECT v FROM meta WHERE k='schema'").fetchone()[0]!=str(SCHEMA):return {}
        codes=db.execute("SELECT DISTINCT code FROM language WHERE code=? OR name=?", (language,language)).fetchall()
        if len(codes)!=1:return {}
        code=codes[0][0];meta=spec()
        rows={}
        for form in forms:
            entries=[]
            for head,sense,body in db.execute(
                "SELECT e.head,r.sense,e.data FROM reverse_gloss r JOIN entry e ON e.id=r.entry_id "
                "WHERE r.code=? AND r.gloss=? ORDER BY length(r.sense),e.head LIMIT ?",
                (code,form,max(1,min(limit,20))*3)):
                entries.append({"head":head,"sense":sense,"data":json.loads(zlib.decompress(body)),
                                "source":meta["url"],"revision":meta["revision"],"license":meta["license"]})
            if entries:rows[form]=entries
        return rows
    except (sqlite3.Error,OSError,ValueError,KeyError):return {}
    finally:
        if db is not None:db.close()
