"""Author's complete pinned CC0 Komusan dictionary snapshot.

Every published entry is retained verbatim with source line, word class,
semantic descriptions and source-language influences. The candidate file is
retained separately as research data, not asserted as established Komusan.
"""
from contextlib import closing
import hashlib, json, os, re, shutil, sqlite3, tempfile, unicodedata, urllib.request
from pathlib import Path
from .translation_reference_db import ROOT, _safe_root, _verified, _NoRedirect, key, linked

PIN="5128c1f186e5c7cf07358ad1227cf75b6106bb9a"
BASE="https://raw.githubusercontent.com/ChristianSi/komusan/"+PIN+"/"
SOURCES={
    "README.md":(BASE+"README.md",3163,"dea63e09e48712f0e64619a07b8034a079a89b9b5541dd097816d26a6dd3a3e5"),
    "data-README.md":(BASE+"data/README.md",250,"0303da70ed4c568d3a61b442cd6c1fecb2d1a5ff033113869736d319c829207c"),
    "dict.txt":(BASE+"data/dict.txt",422558,"1f475cb10d42a6aa0161ef8afea52be420e01f0af5610165488b07c85de228b3"),
    "extradict.txt":(BASE+"data/extradict.txt",16149,"9c54a6cc607e59dd56825189f128e8fb10a66c85ae07654161bca1ca56b4cc0c"),
}
CREDIT="Christian Si, Komusan author dictionary, CC0 1.0, revision "+PIN+"; https://github.com/ChristianSi/komusan"
REVISION=hashlib.sha256(json.dumps(SOURCES,sort_keys=True).encode()).hexdigest()
META={"schema":1,"revision":REVISION,"credit":CREDIT}
CODE="conlang:komusan"
LABELS={"komusan","komun lisan"}
INDEX_BYTES=12*1024**2
def _paths(root):return Path(root)/"komusan-author",Path(root)/"komusan-author"/"reference.sqlite"
def _spec(name):return {"bytes":SOURCES[name][1],"sha256":SOURCES[name][2]}
def spelling(s):return unicodedata.normalize("NFC",s.strip()).casefold()

def acquire(root=ROOT,reserve_bytes=1024**3):
    base,_=_paths(root);base=_safe_root(base)
    if shutil.disk_usage(base).free<reserve_bytes+INDEX_BYTES:raise ValueError("Insufficient Komusan storage")
    for name,(url,n,digest) in SOURCES.items():
        source=base/name
        if _verified(source,_spec(name)):continue
        if source.exists() or linked(source):raise ValueError("Existing Komusan source mismatch")
        stage=None
        try:
            with tempfile.NamedTemporaryFile(dir=base,delete=False) as f:
                stage=Path(f.name);size=0
                with urllib.request.build_opener(_NoRedirect()).open(urllib.request.Request(url,headers={"User-Agent":"Cobble reference"}),timeout=90) as response:
                    if response.geturl()!=url:raise ValueError("Unexpected Komusan source URL")
                    for block in iter(lambda:response.read(1024*1024),b""):
                        size+=len(block)
                        if size>n:raise ValueError("Komusan source too large")
                        f.write(block)
            if not _verified(stage,_spec(name)):raise ValueError("Komusan source hash mismatch")
            if source.exists() or linked(source):raise ValueError("Komusan source collision")
            os.replace(stage,source)
        finally:
            if stage:stage.unlink(missing_ok=True)
    return base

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
    base,_=_paths(root)
    if not all(_verified(base/n,_spec(n)) for n in SOURCES):raise ValueError("Unverified Komusan source")
    db=_open(root)
    if db is None:raise ValueError("Unverified Komusan index")
    with closing(db):
        if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Corrupt Komusan index")
        return dict(db.execute("SELECT 'published_entries',count(*) FROM entry UNION ALL SELECT 'gloss_links',count(*) FROM gloss UNION ALL SELECT 'gloss_languages',count(DISTINCT language) FROM gloss UNION ALL SELECT 'candidate_records',count(*) FROM candidate"))

def ready(root=ROOT):
    base,_=_paths(root);db=_open(root)
    if db is None:return False
    db.close()
    return all((base/n).is_file() and not linked(base/n) and (base/n).stat().st_size==SOURCES[n][1] for n in SOURCES)

def _records(path):
    lines=[];start=1
    for i,line in enumerate(path.read_text(encoding="utf-8").splitlines()+[""],1):
        if line.strip():
            if not lines:start=i
            lines.append(line)
        elif lines:
            fields={};last=None
            for raw in lines:
                if raw.lstrip().startswith("#"):last=None;continue
                if raw.startswith("  ") and last:fields[last]+="\n"+raw[2:];continue
                name,sep,value=raw.partition(":")
                if not sep or not name.strip():raise ValueError("Malformed Komusan field")
                last=name.strip()
                if last in fields:raise ValueError("Duplicate Komusan field")
                fields[last]=value.strip()
            if fields:yield start,fields,"\n".join(lines)
            lines=[]

def _terms(raw):
    # Keep complete source equivalents. Split semicolon separators outside
    # grammatical or usage explanations, never synthesize new glosses.
    depth=0;start=0
    for i,ch in enumerate(raw):
        if ch=="(":depth+=1
        elif ch==")":depth=max(0,depth-1)
        elif ch==";" and depth==0:
            yield raw[start:i].strip();start=i+1
    yield raw[start:].strip()

def build(root=ROOT,reserve_bytes=1024**3):
    base,index=_paths(root);base=_safe_root(base)
    if not all(_verified(base/n,_spec(n)) for n in SOURCES):raise ValueError("Unverified Komusan source")
    if linked(index):raise ValueError("Linked Komusan index")
    if index.exists():return verify(root)
    if shutil.disk_usage(base).free<reserve_bytes+INDEX_BYTES:raise ValueError("Insufficient Komusan index space")
    if "CC0 1.0 Universal" not in (base/"README.md").read_text(encoding="utf-8"):raise ValueError("Missing Komusan data license")
    rows=[];glosses=[];candidates=[]
    for line,fields,raw in _records(base/"dict.txt"):
        word=fields.get("word","")
        if not word or not fields.get("class") or not fields.get("sense"):raise ValueError("Incomplete published Komusan entry")
        gloss={k:v for k,v in fields.items() if k not in {"word","class","sense","infl"}}
        ident=len(rows)+1
        data={"word":word,"class":fields["class"],"sense":fields["sense"],"influences":fields.get("infl",""),"glosses":gloss,"source_file":"dict.txt","line":line,"raw":raw}
        rows.append((ident,spelling(word),fields["class"],json.dumps(data,ensure_ascii=False,separators=(",",":"))))
        for lang,rawgloss in gloss.items():
            for term in {key(t) for t in _terms(rawgloss)}:
                if term and term not in {"–","-","—"}:glosses.append((ident,lang,term))
    # Candidate entries are retained and separately counted; never searchable
    # as published forms or supplied as translation evidence.
    for line,fields,raw in _records(base/"extradict.txt"):
        candidates.append((line,json.dumps({"fields":fields,"raw":raw},ensure_ascii=False)))
    if not rows:raise ValueError("Empty Komusan dictionary")
    with tempfile.NamedTemporaryFile(dir=base,delete=False) as f:stage=Path(f.name)
    try:
        with closing(sqlite3.connect(stage)) as db,db:
            db.executescript("CREATE TABLE meta(v TEXT);CREATE TABLE entry(id INTEGER PRIMARY KEY,form TEXT,section TEXT,data TEXT);CREATE UNIQUE INDEX entry_form ON entry(form);CREATE TABLE gloss(id INTEGER,language TEXT,term TEXT);CREATE INDEX gloss_lookup ON gloss(language,term);CREATE TABLE candidate(source_line INTEGER PRIMARY KEY,data TEXT);")
            db.executemany("INSERT INTO entry VALUES(?,?,?,?)",rows)
            db.executemany("INSERT INTO gloss VALUES(?,?,?)",glosses)
            db.executemany("INSERT INTO candidate VALUES(?,?)",candidates)
            db.execute("INSERT INTO meta VALUES(?)",(json.dumps(META,sort_keys=True),))
            db.commit()
        if index.exists() or linked(index):raise ValueError("Komusan index collision")
        os.replace(stage,index);return verify(root)
    finally:stage.unlink(missing_ok=True)

def named_language(name,root=ROOT):
    if not isinstance(name,str) or key(name) not in LABELS:return None
    db=_open(root)
    if db is None:return None
    db.close();return "Komusan",CODE

def lookup(language,term,root=ROOT,reverse=False,limit=8,gloss_language="en"):
    if not isinstance(term,str) or not term.strip() or not (language==CODE or named_language(language,root)):return []
    db=_open(root)
    if db is None:return []
    limit=max(1,min(limit,24))
    with closing(db):
        if reverse:rows=db.execute("SELECT DISTINCT e.data FROM gloss g JOIN entry e ON e.id=g.id WHERE g.language=? AND g.term=? LIMIT ?",(gloss_language,key(term),limit)).fetchall()
        else:rows=db.execute("SELECT data FROM entry WHERE form=? LIMIT ?",(spelling(term),limit)).fetchall()
        return [json.loads(r[0]) for r in rows]

def hint(language,text,root=ROOT,reverse=False,max_chars=1100):
    if not isinstance(text,str) or max_chars<180:return ""
    rows=[]
    terms=[text]+re.findall(r"(?u)[\w]+(?:[-'][\w]+)*",text)
    for term in list(dict.fromkeys(terms))[:24]:
        for r in lookup(language,term,root,reverse,limit=2):
            rows.append({k:r[k] for k in ("word","class","sense","influences")}|{"english":r["glosses"].get("en","")})
    prefix=" Komusan author dictionary, limited published vocabulary; lexical evidence only, not verified sentence translation. "
    while rows:
        out=prefix+json.dumps(rows,ensure_ascii=False,separators=(",",":"))
        if len(out)<=max_chars:return out+" "
        rows.pop()
    return ""

def question(text,root=ROOT,max_chars=4500):
    if not re.search(r"\b(?:dictionary|meaning|mean|word|etymology|translate|gloss|grammar)\b",text,re.I):return ""
    match=re.search(r'["“]([^"”]{1,100})["”]',text)
    if not match:return ""
    remainder=text[:match.start()]+text[match.end():]
    if not re.search(r"(?<!\w)Komusan(?!\w)",remainder,re.I) or not named_language("Komusan",root):return ""
    reverse=bool(re.search(r"\b(?:in|into|to)\s+Komusan\b",remainder,re.I) and re.search(r"\b(?:English|translate|word for)\b",remainder,re.I))
    rows=lookup(CODE,match.group(1),root,reverse)
    prefix=" "+CREDIT+". Published lexical evidence only, no verified whole-sentence translation. "
    while rows:
        # Preserve all multilingual equivalents in database; bounded answer
        # uses English first so long multilingual records do not hide evidence.
        out=prefix+json.dumps([{k:r[k] for k in ("word","class","sense","influences","line")} | {"english":r["glosses"].get("en","")} for r in rows],ensure_ascii=False)
        if len(out)<=max_chars:return out
        rows.pop()
    return prefix+"No matching published lexical entry found." if len(prefix)+48<max_chars else ""
