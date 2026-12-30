"""Pinned boQwI' lexical data. Klingon spelling is case-sensitive.

Index short lexical glosses, morphology codes and reference identifiers, not
extended quotations, examples or notes. Source and Apache license retained.
"""
from contextlib import closing
import json, os, re, shutil, sqlite3, tarfile, tempfile, unicodedata, urllib.request
from pathlib import Path
import xml.etree.ElementTree as ET
from .translation_reference_db import ROOT, _safe_root, _verified, _NoRedirect, key, linked

REVISION="62007fec5d29cb13d9189cb2a406287c131bcf56"
URL="https://codeload.github.com/De7vID/klingon-assistant-data/tar.gz/"+REVISION
SOURCE={"bytes":4939699,"sha256":"3bf9015c5a870713de8625872365399564f328576d4ecd25c71e1dcd16f3eb85"}
CREDIT="David Yonge-Mallo (De'vID jonpIn), boQwI' dictionary data, Apache-2.0; https://github.com/De7vID/klingon-assistant-data"
META={"schema":1,"revision":REVISION,"source":SOURCE,"credit":CREDIT}
CODE="conlang:tlh"
LABELS={"klingon","tlhingan hol","tlh"}
FILES=tuple("mem-%02d-%s.xml"%(i,s) for i,s in enumerate("header b ch D gh H j l m n ng p q Q r S t tlh v w y a e I o u suffixes extra".split()))
GLOSS_LANG={"definition":"en","definition_de":"de","definition_fa":"fa","definition_sv":"sv","definition_ru":"ru","definition_zh_HK":"zh-HK","definition_pt":"pt","definition_fi":"fi","definition_fr":"fr"}

def _paths(root):
    base=Path(root)/"klingon-boqwi"
    return base/"source.tar.gz",base/"reference.sqlite"

def spelling(s):
    return unicodedata.normalize("NFC",s.strip().replace("’","'").replace("‘","'"))

def acquire(root=ROOT,reserve_bytes=1024**3):
    source,_=_paths(root);base=_safe_root(source.parent)
    if _verified(source,SOURCE):return source
    if source.exists() or linked(source):raise ValueError("Existing boQwI' archive mismatches source")
    if shutil.disk_usage(base).free<reserve_bytes+80*1024**2:raise ValueError("Insufficient space for Klingon reference")
    stage=None
    try:
        with tempfile.NamedTemporaryFile(dir=base,delete=False) as f:
            stage=Path(f.name);size=0
            with urllib.request.build_opener(_NoRedirect()).open(urllib.request.Request(URL,headers={"User-Agent":"Cobble reference"}),timeout=90) as response:
                if response.geturl()!=URL:raise ValueError("Unexpected Klingon source URL")
                for block in iter(lambda:response.read(1024*1024),b""):
                    size+=len(block)
                    if size>SOURCE["bytes"]:raise ValueError("Klingon archive too large")
                    f.write(block)
        if not _verified(stage,SOURCE):raise ValueError("Klingon archive hash mismatch")
        if source.exists() or linked(source):raise ValueError("Klingon source collision")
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
    if not _verified(source,SOURCE):raise ValueError("Unverified Klingon archive")
    db=_open(root)
    if db is None:raise ValueError("Unverified Klingon index")
    with closing(db):
        if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Corrupt Klingon index")
        return dict(db.execute("SELECT 'lexical_records',COUNT(*) FROM entry UNION ALL SELECT 'gloss_links',COUNT(*) FROM gloss"))

def ready(root=ROOT):
    source,_=_paths(root);db=_open(root)
    if db is None:return False
    db.close()
    return source.is_file() and not linked(source) and source.stat().st_size==SOURCE["bytes"]

def build(root=ROOT,reserve_bytes=1024**3):
    source,index=_paths(root);base=_safe_root(source.parent)
    if not _verified(source,SOURCE):raise ValueError("Unverified Klingon source")
    if linked(index):raise ValueError("Linked Klingon index")
    if index.exists():return verify(root)
    if shutil.disk_usage(base).free<reserve_bytes+80*1024**2:raise ValueError("Insufficient Klingon index space")
    rows=[];glosses=[]
    with tarfile.open(source,"r:gz") as archive:
        prefix="klingon-assistant-data-"+REVISION+"/"
        def member(name):
            obj=archive.getmember(prefix+name)
            if not obj.isfile() or obj.size>2*1024**2:raise ValueError("Unexpected Klingon source member")
            with archive.extractfile(obj) as f:return f.read()
        if b"Apache License" not in member("LICENSE"):raise ValueError("Missing publisher license")
        # Only read exact lexical fragments, not scripts or example sentences.
        for name in FILES[1:]:
            section="extra/mixed provenance" if name.startswith("mem-27") else "main dictionary"
            for table in ET.fromstring(b"<root>"+member(name)+b"</root>"):
                if table.tag!="table" or table.get("name")!="mem":raise ValueError("Unexpected Klingon XML")
                d={c.get("name"):c.text or "" for c in table if c.tag=="column"}
                word=spelling(d.get("entry_name",""));pos=d.get("part_of_speech","")
                if not word or len(word)>80 or len(word.split())>4 or pos.split(":")[0] not in {"n","v","adv","excl","ques","conj"}:continue
                definitions={lang:d[col].strip() for col,lang in GLOSS_LANG.items() if d.get(col,"").strip() not in {"","-","TRANSLATE"} and len(d[col])<=220 and len(d[col].split())<=25}
                if not definitions:continue
                refs={field:d[field] for field in ("synonyms","antonyms","see_also","components","source") if d.get(field) and len(d[field])<=240}
                row={"word":word,"pos":pos,"glosses":definitions,"section":section,"references":refs}
                ident=len(rows)+1
                rows.append((ident,word,section,json.dumps(row,ensure_ascii=False,separators=(",",":"))))
                for lang,gloss in definitions.items():
                    # Exact full gloss or a short comma-separated lexical synonym, not substring matches.
                    terms={key(gloss)}|{key(x) for x in gloss.split(",") if x.strip() and len(x.split())<=4 and not any(c in x for c in "{}()")}
                    glosses.extend((ident,lang,t) for t in terms if t)
    if not rows:raise ValueError("No Klingon lexical entries")
    with tempfile.NamedTemporaryFile(dir=base,delete=False) as f:stage=Path(f.name)
    try:
        with closing(sqlite3.connect(stage)) as db,db:
            db.executescript("CREATE TABLE meta(v TEXT);CREATE TABLE entry(id INTEGER PRIMARY KEY,form TEXT COLLATE BINARY,section TEXT,data TEXT);CREATE INDEX entry_form ON entry(form);CREATE TABLE gloss(id INTEGER,language TEXT,term TEXT);CREATE INDEX gloss_lookup ON gloss(language,term);")
            db.executemany("INSERT INTO entry VALUES(?,?,?,?)",rows)
            db.executemany("INSERT INTO gloss VALUES(?,?,?)",glosses)
            db.execute("INSERT INTO meta VALUES(?)",(json.dumps(META,sort_keys=True),))
            db.commit()
            if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Corrupt Klingon index")
        if index.exists() or linked(index):raise ValueError("Klingon index collision")
        os.replace(stage,index);return verify(root)
    finally:stage.unlink(missing_ok=True)

def named_language(name,root=ROOT):
    if not isinstance(name,str) or key(name) not in LABELS:return None
    db=_open(root)
    if db is None:return None
    db.close();return "Klingon",CODE

def lookup(language,term,root=ROOT,reverse=False,limit=8,gloss_language="en"):
    if not isinstance(term,str) or not term.strip() or not (language==CODE or named_language(language,root)):return []
    db=_open(root)
    if db is None:return []
    limit=max(1,min(limit,24))
    with closing(db):
        if reverse:
            rows=db.execute("SELECT DISTINCT e.data FROM gloss g JOIN entry e ON e.id=g.id WHERE g.language=? AND g.term=? LIMIT ?",(gloss_language,key(term),limit)).fetchall()
        else:
            rows=db.execute("SELECT DISTINCT data FROM entry WHERE form=? LIMIT ?",(spelling(term),limit)).fetchall()
        return [json.loads(r[0]) for r in rows]

def hint(language,text,root=ROOT,reverse=False,max_chars=1100):
    if not isinstance(text,str) or max_chars<180:return ""
    rows=[]
    tokens=re.findall(r"[-']?[A-Za-z]+(?:'[A-Za-z]*)*[-']?",spelling(text))
    for token in list(dict.fromkeys(tokens))[:24]:
        for row in lookup(language,token,root,reverse,limit=3):
            rows.append({"word":row["word"],"pos":row["pos"],"gloss":row["glosses"].get("en",""),"section":row["section"]})
    prefix=" boQwI' lexical evidence, not a verified translation. Preserve Klingon letter case, suffixes and source provenance. "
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
    if not re.search(r"(?<!\w)(?:Klingon|tlhIngan Hol)(?!\w)",remainder,re.I) or not named_language("Klingon",root):return ""
    reverse=bool(re.search(r"\b(?:in|into|to)\s+(?:Klingon|tlhIngan Hol)\b",remainder,re.I) and re.search(r"\b(?:English|translate|word for)\b",remainder,re.I))
    rows=lookup(CODE,match.group(1),root,reverse)
    prefix=" "+CREDIT+". Case-sensitive lexical evidence; no verified full translation. "
    while rows:
        out=prefix+json.dumps(rows,ensure_ascii=False)
        if len(out)<=max_chars:return out
        rows.pop()
    return prefix+"No matching lexical entry found." if len(prefix)+40<max_chars else ""
