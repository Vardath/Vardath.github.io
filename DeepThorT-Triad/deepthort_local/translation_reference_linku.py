"""Pinned lipu Linku Toki Pona lexical data. Derived data CC BY-SA 4.0.

Keep community usage categories and glyph identities; exclude quoted book text,
commentary, and media. The underlying archive and publisher license are retained.
"""
from contextlib import closing
import json, os, re, shutil, sqlite3, tarfile, tempfile, unicodedata, urllib.request
from pathlib import Path
import csv, io, tomllib
from .translation_reference_db import ROOT, _safe_root, _verified, _NoRedirect, key, linked

REVISION="24eb08121cbc688cc7578ecbca5a4e38a4d5610d"
URL="https://codeload.github.com/lipu-linku/sona/tar.gz/"+REVISION
SOURCE={"bytes":2326401,"sha256":"02068e4374de79a463d87afbdbedaf4953bc0cae9c8ea51f8910f07d5fe3d17a"}
CREDIT="lipu Linku contributors, sona dictionary, CC BY-SA 4.0; https://github.com/lipu-linku/sona; derived index under the same license"
META={"schema":1,"revision":REVISION,"source":SOURCE,"credit":CREDIT}
CODE="conlang:tok"
LABELS={"toki pona","tok","sitelen pona"}

def _paths(root):
    base=Path(root)/"toki-pona-linku"
    return base/"source.tar.gz",base/"reference.sqlite"

def spelling(s):
    return unicodedata.normalize("NFC",s.strip())

def acquire(root=ROOT,reserve_bytes=1024**3):
    source,_=_paths(root);base=_safe_root(source.parent)
    if _verified(source,SOURCE):return source
    if source.exists() or linked(source):raise ValueError("Existing Linku archive mismatches source")
    if shutil.disk_usage(base).free<reserve_bytes+40*1024**2:raise ValueError("Insufficient space for Toki Pona reference")
    stage=None
    try:
        with tempfile.NamedTemporaryFile(dir=base,delete=False) as f:
            stage=Path(f.name);size=0
            with urllib.request.build_opener(_NoRedirect()).open(urllib.request.Request(URL,headers={"User-Agent":"Cobble reference"}),timeout=90) as response:
                if response.geturl()!=URL:raise ValueError("Unexpected Toki Pona source URL")
                for block in iter(lambda:response.read(1024*1024),b""):
                    size+=len(block)
                    if size>SOURCE["bytes"]:raise ValueError("Toki Pona archive too large")
                    f.write(block)
        if not _verified(stage,SOURCE):raise ValueError("Toki Pona archive hash mismatch")
        if source.exists() or linked(source):raise ValueError("Toki Pona source collision")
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

def verify(root=ROOT):
    source,_=_paths(root)
    if not _verified(source,SOURCE):raise ValueError("Unverified Toki Pona archive")
    db=_open(root)
    if db is None:raise ValueError("Unverified Toki Pona index")
    with closing(db):
        if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Corrupt Toki Pona index")
        return dict(db.execute("SELECT 'lexical_records',COUNT(*) FROM entry UNION ALL SELECT 'gloss_links',COUNT(*) FROM gloss UNION ALL SELECT 'glyph_links',COUNT(*) FROM glyph"))

def ready(root=ROOT):
    source,_=_paths(root);db=_open(root)
    if db is None:return False
    db.close()
    return source.is_file() and not linked(source) and source.stat().st_size==SOURCE["bytes"]

def build(root=ROOT,reserve_bytes=1024**3):
    source,index=_paths(root);base=_safe_root(source.parent)
    if not _verified(source,SOURCE):raise ValueError("Unverified Toki Pona source")
    if linked(index):raise ValueError("Linked Toki Pona index")
    if index.exists():return verify(root)
    if shutil.disk_usage(base).free<reserve_bytes+40*1024**2:raise ValueError("Insufficient Toki Pona index space")
    rows=[];glosses=[];glyphs=[]
    with tarfile.open(source,"r:gz") as archive:
        prefix="sona-"+REVISION+"/"
        def member(name):
            obj=archive.getmember(prefix+name)
            if not obj.isfile() or obj.size>4*1024**2:raise ValueError("Unexpected Linku source member")
            with archive.extractfile(obj) as f:return f.read()
        if b"Attribution-ShareAlike 4.0 International" not in member("LICENSE"):raise ValueError("Missing publisher license")
        translations={}
        for row in csv.DictReader(io.StringIO(member("data/translations/words.csv").decode("utf-8"))):
            if row["field"] in ("definition","etymology") and row["text"].strip():
                translations.setdefault(row["id"],{}).setdefault(row["field"],{})[row["language"]]=row["text"].strip()
        names=sorted(obj.name[len(prefix):] for obj in archive.getmembers()
                     if obj.isfile() and obj.name.startswith(prefix+"data/words/") and re.fullmatch(r"data/words/[^/]+\.toml",obj.name[len(prefix):]))
        for name in names:
            d=tomllib.loads(member(name).decode("utf-8"));word=spelling(d["word"]);section=d["usage_category"]
            t=translations.get(d["id"],{});definitions=dict(t.get("definition",{}));etymologies=dict(t.get("etymology",{}))
            for dest,field in ((definitions,"definition"),(etymologies,"etymology")):
                if d.get("translations",{}).get(field):dest["en"]=d["translations"][field]
            if not word or not definitions:continue
            glyph=d.get("representations",{}).get("ucsur","")
            row={"word":word,"section":section,"glosses":definitions,"etymologies":etymologies,"source_language":d.get("source_language",""),"deprecated":d.get("deprecated",False),"book":d.get("book",""),"coined_era":d.get("coined_era",""),"see_also":d.get("see_also",[]),"ucsur":glyph,"glyph_ids":d.get("glyph_ids",[])}
            ident=len(rows)+1
            rows.append((ident,word,section,json.dumps(row,ensure_ascii=False,separators=(",",":"))))
            if isinstance(glyph,str) and re.fullmatch(r"U\+[0-9A-Fa-f]{4,6}",glyph):
                codepoint=int(glyph[2:],16)
                if 0xF0000<=codepoint<=0xFFFFD:glyphs.append((ident,chr(codepoint)))
            for lang,gloss in definitions.items():
                terms={key(gloss)}|{key(x) for x in re.split(r"[,;]",gloss) if x.strip() and len(x.split())<=5 and not any(c in x for c in "{}()[]")}
                glosses.extend((ident,lang,t) for t in terms if t)
    if not rows:raise ValueError("No Toki Pona lexical entries")
    with tempfile.NamedTemporaryFile(dir=base,delete=False) as f:stage=Path(f.name)
    try:
        with closing(sqlite3.connect(stage)) as db,db:
            db.executescript("CREATE TABLE meta(v TEXT);CREATE TABLE entry(id INTEGER PRIMARY KEY,form TEXT COLLATE BINARY,section TEXT,data TEXT);CREATE INDEX entry_form ON entry(form);CREATE TABLE gloss(id INTEGER,language TEXT,term TEXT);CREATE INDEX gloss_lookup ON gloss(language,term);CREATE TABLE glyph(id INTEGER,form TEXT);CREATE INDEX glyph_lookup ON glyph(form);")
            db.executemany("INSERT INTO entry VALUES(?,?,?,?)",rows)
            db.executemany("INSERT INTO gloss VALUES(?,?,?)",glosses)
            db.executemany("INSERT INTO glyph VALUES(?,?)",glyphs)
            db.execute("INSERT INTO meta VALUES(?)",(json.dumps(META,sort_keys=True),))
            db.commit()
            if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Corrupt Toki Pona index")
        if index.exists() or linked(index):raise ValueError("Toki Pona index collision")
        os.replace(stage,index);return verify(root)
    finally:stage.unlink(missing_ok=True)

def named_language(name,root=ROOT):
    if not isinstance(name,str) or key(name) not in LABELS:return None
    db=_open(root)
    if db is None:return None
    db.close();return "Toki Pona",CODE

def lookup(language,term,root=ROOT,reverse=False,limit=8,gloss_language="en"):
    if not isinstance(term,str) or not term.strip() or not (language==CODE or named_language(language,root)):return []
    db=_open(root)
    if db is None:return []
    limit=max(1,min(limit,24))
    with closing(db):
        if reverse:
            rows=db.execute("SELECT DISTINCT e.data FROM gloss g JOIN entry e ON e.id=g.id WHERE g.language=? AND g.term=? ORDER BY CASE e.section WHEN 'core' THEN 0 WHEN 'common' THEN 1 WHEN 'uncommon' THEN 2 WHEN 'obscure' THEN 3 ELSE 4 END LIMIT ?",(gloss_language,key(term),limit)).fetchall()
        else:
            rows=db.execute("SELECT DISTINCT data FROM entry WHERE form=? UNION SELECT e.data FROM glyph g JOIN entry e ON e.id=g.id WHERE g.form=? LIMIT ?",(spelling(term),spelling(term),limit)).fetchall()
        return [json.loads(r[0]) for r in rows]

def hint(language,text,root=ROOT,reverse=False,max_chars=1100):
    if not isinstance(text,str) or max_chars<180:return ""
    rows=[]
    tokens=re.findall(r"[A-Za-z]+|[\U000F0000-\U000FFFFD]",spelling(text))
    for token in list(dict.fromkeys(tokens))[:24]:
        for row in lookup(language,token,root,reverse,limit=3):
            rows.append({"word":row["word"],"gloss":row["glosses"].get("en",""),"section":row["section"]})
    prefix=" Linku lexical evidence, not a verified translation. Community usage categories distinguish established and experimental words; glyphs are UCSUR mappings, not universal Unicode assignments. "
    while rows:
        out=prefix+json.dumps(rows,ensure_ascii=False,separators=(",",":"))
        if len(out)<=max_chars:return out+" "
        rows.pop()
    return ""

def question(question,root=ROOT,max_chars=4500):
    if not re.search(r"\b(?:dictionary|meaning|mean|word|etymology|translate|gloss|grammar|phonetic|pronunciation|inflection)\b",question,re.I):return ""
    match=re.search(r'["“]([^"”]{1,100})["”]',question)
    if not match:return ""
    remainder=question[:match.start()]+question[match.end():]
    if not re.search(r"(?<!\w)(?:Toki Pona|sitelen pona)(?!\w)",remainder,re.I) or not named_language("Toki Pona",root):return ""
    reverse=bool(re.search(r"\b(?:in|into|to)\s+(?:Toki Pona|sitelen pona)\b",remainder,re.I) and re.search(r"\b(?:English|translate|word for)\b",remainder,re.I))
    rows=lookup(CODE,match.group(1),root,reverse)
    # Keep the requested gloss readable instead of losing a result to the
    # entire multilingual record exceeding the prompt budget.
    rows=[{**{k:v for k,v in row.items() if k not in ("glosses","etymologies")},
           "english_gloss":row["glosses"].get("en",""),
           "english_etymology":row["etymologies"].get("en",""),
           "available_gloss_languages":sorted(row["glosses"])} for row in rows]
    prefix=" "+CREDIT+". Community lexical evidence; no verified full translation. "
    while rows:
        out=prefix+json.dumps(rows,ensure_ascii=False)
        if len(out)<=max_chars:return out
        rows.pop()
    return prefix+"No matching lexical entry found." if len(prefix)+40<max_chars else ""
