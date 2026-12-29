"""Pinned WALS typological evidence: language-specific, never universal rules."""
from contextlib import closing
import csv
import json
import os
from pathlib import Path
import sqlite3
import tempfile
import urllib.request
from .translation_reference_db import ROOT, _verified, _NoRedirect, _safe_root, linked, key

REVISION="81298aa26d01fdc11b769bcc7fa87ad9e43d7ccd"
URL="https://raw.githubusercontent.com/cldf-datasets/wals/"+REVISION+"/cldf/"
LICENSE="CC BY 4.0"
CREDIT="Dryer, Matthew S. & Haspelmath, Martin (eds.). The World Atlas of Language Structures Online, v2020.6; https://wals.info/download"
FILES={
    "languages.csv":(471651,"ea8b616b81179fcd81d4ddead2d05603ed40c34d"),
    "parameters.csv":(8184,"b1ef8fcf928d419895dd5f2272996a13e1313f52"),
    "codes.csv":(83272,"61544cb2e45175ee5d742050561b03fd93e647f7"),
    "values.csv":(4641862,"cac53fdbf78017f366325cb03ae722b6ba7530a2"),
    "examples.csv":(379668,"894c1d42735be153e2ac70c937db0b264b6aaf46"),
    "sources.bib":(3042068,"4028e1d5ac004943dcb824085e957895481ab9e5"),
}
META={"revision":REVISION,"license":LICENSE,"attribution":CREDIT,"files":FILES}

def _spec(name):
    n,h=FILES[name]
    return {"bytes":n,"git_blob":h}

def acquire(root=ROOT):
    root=_safe_root(root)
    directory=_safe_root(root/"grammar-wals")
    for name in FILES:
        dest=directory/name
        if _verified(dest,_spec(name)):continue
        if dest.exists() or dest.is_symlink():raise ValueError("Existing WALS source failed verification")
        stage=None
        try:
            with tempfile.NamedTemporaryFile(dir=directory,delete=False) as out:
                stage=Path(out.name);n=0
                with urllib.request.build_opener(_NoRedirect()).open(urllib.request.Request(URL+name,headers={"User-Agent":"Cobble language reference"}),timeout=90) as f:
                    if f.geturl()!=URL+name:raise ValueError("Unexpected WALS URL")
                    for chunk in iter(lambda:f.read(1024*1024),b""):
                        n+=len(chunk)
                        if n>FILES[name][0]:raise ValueError("WALS exceeds pinned size")
                        out.write(chunk)
            if not _verified(stage,_spec(name)):raise ValueError("WALS source digest mismatch")
            if dest.exists() or dest.is_symlink():raise ValueError("WALS source cache collision")
            os.replace(stage,dest)
        finally:
            if stage is not None:stage.unlink(missing_ok=True)
    return directory

def _rows(directory,name):
    with (directory/name).open(encoding="utf8",newline="") as f:
        yield from csv.DictReader(f)

def build(directory,root=ROOT):
    directory=Path(directory);root=_safe_root(root);target=root/"grammar-wals.sqlite"
    if any(not _verified(directory/n,_spec(n)) for n in FILES):raise ValueError("WALS source verification failed")
    if target.exists() or target.is_symlink():return verify(root,directory)
    with tempfile.NamedTemporaryFile(dir=root,delete=False) as f:stage=Path(f.name)
    try:
        with closing(sqlite3.connect(stage)) as db, db:
            db.executescript("CREATE TABLE meta(v TEXT NOT NULL); CREATE TABLE language(id TEXT PRIMARY KEY,name TEXT NOT NULL,namekey TEXT NOT NULL,iso TEXT NOT NULL); CREATE TABLE feature(id TEXT NOT NULL,language TEXT NOT NULL,feature TEXT NOT NULL,choice TEXT NOT NULL,source TEXT NOT NULL,example TEXT NOT NULL,PRIMARY KEY(id)); CREATE INDEX language_name ON language(namekey); CREATE INDEX language_iso ON language(iso); CREATE INDEX feature_lang ON feature(language);")
            languages=[(r["ID"],r["Name"],key(r["Name"]),r["ISO639P3code"]) for r in _rows(directory,"languages.csv") if r["Glottocode"] or r["ISO639P3code"]]
            db.executemany("INSERT INTO language VALUES (?,?,?,?)",languages)
            ids={r[0] for r in languages}
            params={r["ID"]:r["Name"] for r in _rows(directory,"parameters.csv")}
            codes={r["ID"]:r["Name"] for r in _rows(directory,"codes.csv")}
            examples={r["ID"]:{k:r[k] for k in ("Primary_Text","Analyzed_Word","Gloss","Translated_Text")} for r in _rows(directory,"examples.csv")}
            data=[]
            for r in _rows(directory,"values.csv"):
                if r["Language_ID"] in ids and r["Parameter_ID"] in params and r["Code_ID"] in codes:
                    data.append((r["ID"],r["Language_ID"],params[r["Parameter_ID"]],codes[r["Code_ID"]],r["Source"],json.dumps(examples.get(r["Example_ID"],{}),ensure_ascii=False)))
            db.executemany("INSERT INTO feature VALUES (?,?,?,?,?,?)",data)
            db.execute("INSERT INTO meta VALUES (?)",(json.dumps(META,sort_keys=True),))
            db.commit()
            if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("WALS index failed integrity check")
        if target.exists() or target.is_symlink():raise ValueError("WALS index collision")
        os.replace(stage,target)
        return verify(root,directory)
    finally:stage.unlink(missing_ok=True)

def _open(root):
    root=Path(root);p=root/"grammar-wals.sqlite"
    if not p.is_file() or linked(p) or linked(root) or linked(root.parent):return None
    db=sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)
    db.execute("PRAGMA trusted_schema=OFF")
    if db.execute("SELECT v FROM meta").fetchone()[0]!=json.dumps(META,sort_keys=True):db.close();return None
    return db

def verify(root=ROOT,directory=None):
    root=Path(root);directory=Path(directory) if directory else root/"grammar-wals"
    if any(not _verified(directory/n,_spec(n)) for n in FILES):raise ValueError("WALS source verification failed")
    db=_open(root)
    if db is None:raise ValueError("WALS index missing")
    try:
        if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("WALS index corrupted")
        return {"languages":db.execute("SELECT COUNT(DISTINCT language) FROM feature").fetchone()[0],"features":db.execute("SELECT COUNT(DISTINCT feature) FROM feature").fetchone()[0],"observations":db.execute("SELECT COUNT(*) FROM feature").fetchone()[0]}
    finally:db.close()

def lookup(language,feature="",root=ROOT,limit=12):
    db=None
    try:
        db=_open(root)
        if db is None:return []
        matches=db.execute("SELECT id,name FROM language WHERE namekey=? OR iso=?",(key(language),language)).fetchall()
        if len(matches)!=1:return []
        ident,name=matches[0]
        return [{"language":name,"feature":f,"observed_value":v,"reference":s,"example":json.loads(e),"source":"https://wals.info/languoid/lect/wals_code_"+ident,"revision":REVISION,"license":LICENSE} for f,v,s,e in db.execute("SELECT feature,choice,source,example FROM feature WHERE language=? AND instr(lower(feature),lower(?))>0 ORDER BY feature LIMIT ?",(ident,feature,max(1,min(limit,24))))]
    except (sqlite3.Error,OSError,ValueError,TypeError):return []
    finally:
        if db is not None:db.close()

def question(text,root=ROOT,max_chars=2500):
    """Explicit language/grammar question; return observed facts, not rules."""
    import re
    topics={"word order":"order of subject","grammar":"", "syntax":"order of", "phonology":"inventor", "consonants":"consonant", "vowels":"vowel", "tone":"tone", "negation":"negat", "gender":"gender", "pronouns":"pronoun", "tense":"tense", "case system":"case", "plural":"plural"}
    topic=next((t for t in topics if re.search(r"\b"+re.escape(t)+r"\b",text,re.I)),None)
    if topic is None:return ""
    db=None
    try:
        db=_open(root)
        if db is None:return ""
        keys=[(n,k) for n,k in db.execute("SELECT DISTINCT name,namekey FROM language") if re.search(r"(?<!\w)"+re.escape(k)+r"(?!\w)",key(text))]
        # Prefer the explicitly longest variety label, not an unrelated language.
        if not keys:return ""
        longest=max(len(k) for _,k in keys)
        names={n for n,k in keys if len(k)==longest}
        if len(names)!=1:return ""
        name=next(iter(names))
    except (sqlite3.Error,OSError,ValueError):return ""
    finally:
        if db is not None:db.close()
    rows=lookup(name,topics[topic],root,limit=12)
    if not rows:return ""
    message=" Local WALS typological observations (quoted reference data; not universal or exhaustive grammar): "
    while rows:
        payload=message+json.dumps(rows,ensure_ascii=False)+". Cite the references, and distinguish the specific variety from general language claims."
        if len(payload)<=max_chars:return payload
        rows.pop()
    return ""

def translation_hint(code,root=ROOT,max_chars=1100,*,target=False):
    """Small grammar context only for an unambiguously identified language."""
    from .translation_reference_db import packs
    names={p.get("name") for p in packs().values() if p.get("code")==code and p.get("name")}
    if code=="en":names={"English"}
    if len(names)!=1:return ""
    name=next(iter(names))
    rows=[]
    for topic in ("Order of Subject, Object and Verb","Order of Negative Morpheme and Verb","Number of Genders","Gender Distinctions in Independent Personal Pronouns","Order of Adjective and Noun"):
        for r in lookup(name,topic,root,limit=1):
            rows.append({k:r[k] for k in ("language","feature","observed_value","source")})
    if not rows:return ""
    prefix=" WALS "+("target" if target else "source")+"-language typological observations (not fixed rules; apply only when sentence context supports them): "
    while rows:
        out=prefix+json.dumps(rows,ensure_ascii=False)
        if len(out)<=max_chars:return out+" "
        rows.pop()
    return ""
