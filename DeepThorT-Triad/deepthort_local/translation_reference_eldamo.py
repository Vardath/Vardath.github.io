"""Eldamo's published lexical dataset, with distinct Tolkien language stages.

The source lexicon is CC BY 4.0 (Paul Strack); underlying Tolkien writings
are not licensed by this module. Index short lexical glosses, not quotations,
notes, passages, fonts or entire compositions. Never label Neo forms canon.
"""
from contextlib import closing
import json, os, re, shutil, sqlite3, tempfile, urllib.request
from pathlib import Path
import xml.etree.ElementTree as ET
from .translation_reference_db import ROOT, _safe_root, _verified, _NoRedirect, key, linked

REVISION="35c48268993dcab6365c731d7b04883f3166a644"
URL="https://raw.githubusercontent.com/pfstrack/eldamo/"+REVISION+"/src/data/eldamo-data.xml"
SOURCE={"bytes":30724303,"sha256":"5f35fdd3a51a7a0f2f055cf7ae740413885e668c92f7370f320795dafec3fa85"}
CREDIT="Paul Strack, Eldamo 0.8.14, CC BY 4.0; https://eldamo.org/index.html"
META={"schema":1,"revision":REVISION,"source":SOURCE,"credit":CREDIT}
# Private namespace avoids clashes with real ISO codes, especially en, os, t.
PREFIX="eldamo:"
ALIASES={"dwarvish":"Khuzdul","dwarven":"Khuzdul","adunaic":"Adûnaic"}
NONLANG={"un","teng","cir","sar"}
def _paths(root):
    base=Path(root)/"eldamo"
    return base/"eldamo-data.xml",base/"reference.sqlite"

def acquire(root=ROOT,reserve_bytes=1024**3):
    source,_=_paths(root);base=_safe_root(source.parent)
    if _verified(source,SOURCE):return source
    if source.exists() or linked(source):raise ValueError("Existing Eldamo source differs from pinned data")
    if shutil.disk_usage(base).free<reserve_bytes+SOURCE["bytes"]*3:
        raise ValueError("Insufficient storage for Eldamo source and index")
    stage=None
    try:
        with tempfile.NamedTemporaryFile(dir=base,delete=False) as f:
            stage=Path(f.name);size=0
            with urllib.request.build_opener(_NoRedirect()).open(urllib.request.Request(URL,headers={"User-Agent":"Cobble offline reference"}),timeout=90) as response:
                if response.geturl()!=URL:raise ValueError("Unexpected Eldamo URL")
                for block in iter(lambda:response.read(1024*1024),b""):
                    size+=len(block)
                    if size>SOURCE["bytes"]:raise ValueError("Eldamo data too large")
                    f.write(block)
        if not _verified(stage,SOURCE):raise ValueError("Eldamo source hash mismatch")
        if source.exists() or linked(source):raise ValueError("Eldamo source cache collision")
        os.replace(stage,source)
        return source
    finally:
        if stage:stage.unlink(missing_ok=True)

def _open(root=ROOT):
    source,index=_paths(root);db=None
    if not index.is_file() or any(linked(p) for p in (index,index.parent,index.parent.parent)):return None
    try:
        db=sqlite3.connect(index.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)
        db.execute("PRAGMA trusted_schema=OFF")
        if db.execute("SELECT v FROM meta").fetchone()[0]==json.dumps(META,sort_keys=True):return db
    except (OSError,sqlite3.Error,ValueError,TypeError,IndexError):pass
    if db is not None:db.close()
    return None

def verify(root=ROOT):
    source,index=_paths(root)
    if not _verified(source,SOURCE):raise ValueError("Unverified Eldamo XML")
    db=_open(root)
    if db is None:raise ValueError("Unverified Eldamo index")
    with closing(db):
        if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Eldamo index corrupt")
        return dict(db.execute("SELECT 'language_stages',COUNT(*) FROM language UNION ALL SELECT 'lexical_records',COUNT(*) FROM entry"))

def ready(root=ROOT):
    source,index=_paths(root);db=_open(root)
    if db is None:return False
    db.close()
    return source.is_file() and not linked(source) and source.stat().st_size==SOURCE["bytes"]

def build(root=ROOT,reserve_bytes=1024**3):
    source,index=_paths(root);base=_safe_root(source.parent)
    if not _verified(source,SOURCE):raise ValueError("Unverified Eldamo XML")
    if linked(index):raise ValueError("Linked Eldamo index")
    if index.exists():return verify(root)
    if shutil.disk_usage(base).free<reserve_bytes+SOURCE["bytes"]*2:raise ValueError("Insufficient Eldamo index space")
    # The exact source digest is checked before parsing; no external entities.
    tree=ET.parse(source).getroot()
    if tree.tag!="word-data":raise ValueError("Unexpected Eldamo source schema")
    languages={x.get("id"):x.get("name") for x in tree.iter("language") if x.get("id") and x.get("name")}
    rows=[]
    for x in tree.iter("word"):
        a=x.attrib;lang=a.get("l","");form=a.get("v","");gloss=a.get("gloss","");speech=a.get("speech","")
        if lang not in languages or not form or not gloss or len(form)>80 or len(gloss)>240 or speech in {"phrase","text","sentence","verse"}:continue
        # Store lexical glosses only, not extended foreign quotations or notes.
        if len(form.split())>4 or len(gloss.split())>28:continue
        refs=sorted({y.get("source") for y in x.findall("ref") if y.get("source")})[:12]
        record={"word":form,"gloss":gloss,"pos":speech,"mark":a.get("mark",""),"neo_version":a.get("neo-version",""),"vetted":a.get("vetted",""),"page_id":a.get("page-id",""),"references":refs}
        # Preserve publisher-identified lexical relationship types, grammatical
        # stem/class and phonological metadata as structured links, not claims
        # of an inferred common etymology. No long source prose is imported.
        record["metadata"]={k:a[k] for k in ("stem","orthography","phone-row","phone-col","rule","from","cat","created") if a.get(k)}
        allowed={"element","deriv","related","cognate","deprecated","combine","before","see","see-notes","class","rule","inflect-table"}
        links=[]
        for child in x:
            if child.tag not in allowed:continue
            relation={k:v for k,v in child.attrib.items() if k in {"l","v","form","mark","variant","rule","from","key","speech"} and len(v)<=100}
            if relation:links.append({"relation":child.tag,**relation})
        record["relations"]=links[:40]
        rows.append((lang,key(form),key(gloss),json.dumps(record,ensure_ascii=False,separators=(",",":"))))
    if not rows:raise ValueError("No Eldamo lexical rows")
    with tempfile.NamedTemporaryFile(dir=base,delete=False) as f:stage=Path(f.name)
    try:
        with closing(sqlite3.connect(stage)) as db,db:
            db.executescript("""CREATE TABLE meta(v TEXT NOT NULL);
            CREATE TABLE language(code TEXT PRIMARY KEY,name TEXT NOT NULL,norm TEXT NOT NULL);
            CREATE TABLE entry(code TEXT NOT NULL,form TEXT NOT NULL,gloss TEXT NOT NULL,data TEXT NOT NULL);
            CREATE INDEX entry_form ON entry(code,form);CREATE INDEX entry_gloss ON entry(code,gloss);
            CREATE INDEX language_name ON language(norm);""")
            db.executemany("INSERT INTO language VALUES(?,?,?)",[(c,n,key(n)) for c,n in languages.items()])
            db.executemany("INSERT INTO entry VALUES(?,?,?,?)",rows)
            db.execute("INSERT INTO meta VALUES(?)",(json.dumps(META,sort_keys=True),))
            db.commit()
            if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Eldamo index corrupt")
        if index.exists() or linked(index):raise ValueError("Eldamo index collision")
        os.replace(stage,index)
        return verify(root)
    finally:stage.unlink(missing_ok=True)

def named_language(name,root=ROOT):
    if not isinstance(name,str):return None
    name=ALIASES.get(key(name),name)
    db=_open(root)
    if db is None:return None
    with closing(db):
        rows=db.execute("SELECT code,name FROM language WHERE norm=?",(key(name),)).fetchall()
    if len(rows)!=1 or rows[0][0] in NONLANG:return None
    return rows[0][1],PREFIX+rows[0][0]

def lookup(language,term,root=ROOT,reverse=False,limit=8):
    if not isinstance(language,str) or not isinstance(term,str) or not term.strip():return []
    if not language.startswith(PREFIX):
        match=named_language(language,root)
        if not match:return []
        language=match[1]
    code=language[len(PREFIX):]
    db=_open(root)
    if db is None:return []
    with closing(db):
        lang=db.execute("SELECT name FROM language WHERE code=?",(code,)).fetchone()
        if lang is None:return []
        col="gloss" if reverse else "form"
        rows=db.execute("SELECT DISTINCT data FROM entry WHERE code=? AND "+col+"=? LIMIT ?",(code,key(term),max(1,min(limit,24)))).fetchall()
        result=[]
        for row in rows:
            entry=json.loads(row[0]);entry.update(language=lang[0],stage_code=code)
            entry["status"]="Neo form or editor-created; not canon" if code in {"np","nq","ns"} or entry["neo_version"] else "Source-stage record; markers and cited references must be checked"
            result.append(entry)
        return result

def hint(language,text,root=ROOT,reverse=False,max_chars=1100):
    if max_chars<180 or not isinstance(text,str):return ""
    rows=[]
    terms=list(dict.fromkeys(re.findall(r"[^\W\d_]+(?:[-’'][^\W\d_]+)*",text)))[:24]
    for term in terms:
        for row in lookup(language,term,root,reverse,limit=3):
            row.pop("relations",None)
            row.pop("metadata",None)
            row["references"]=row.get("references",[])[:3]
            rows.append(row)
    prefix=" Quoted Eldamo lexical evidence only (not a full grammar or verified translation); "+CREDIT+". Keep historical and Neo stages separate: "
    while rows:
        rendered=prefix+json.dumps(rows,ensure_ascii=False,separators=(",",":"))
        if len(rendered)<=max_chars:return rendered+" "
        rows.pop()
    return ""

def question(question,root=ROOT,max_chars=4500):
    if not re.search(r"\b(?:dictionary|meaning|mean|word|etymology|translate|gloss|grammar|phonetic|pronunciation|inflection|cognate|stem)\b",question,re.I):return ""
    match=re.search(r'["“]([^"”]{1,100})["”]',question)
    if not match:return ""
    db=_open(root)
    if db is None:return ""
    with closing(db):names=[n for n, in db.execute("SELECT name FROM language ORDER BY LENGTH(name) DESC")]
    names+=list(ALIASES)
    # Exclude the quoted term and require an explicit unambiguous language label.
    remainder=question[:match.start()]+question[match.end():]
    candidates=[name for name in names if re.search(r"(?<!\w)"+re.escape(name)+r"(?!\w)",remainder,re.I)]
    if not candidates:return ""
    longest=max(candidates,key=len)
    # Prefer exact longest label ("Neo-Quenya", not overlapping "Quenya").
    other=[name for name in candidates if key(name) not in key(longest) and named_language(name,root)!=named_language(longest,root)]
    if other:return ""
    target=named_language(longest,root)
    if not target:return ""
    term=match.group(1);reverse=bool(re.search(r"\b(?:in|into|to)\s+"+re.escape(longest)+r"\b",remainder,re.I) and re.search(r"\b(?:English|translate|word for)\b",remainder,re.I))
    rows=lookup(target[1],term,root,reverse)
    prefix=" "+CREDIT+". Lexical reference; neither a complete language nor a verified translation. "
    while rows:
        out=prefix+json.dumps(rows,ensure_ascii=False)
        if len(out)<=max_chars:return out
        rows.pop()
    return prefix+"No matching short lexical entry found." if len(prefix)+40<max_chars else ""
