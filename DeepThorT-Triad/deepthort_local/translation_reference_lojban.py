"""Complete pinned Logical Language Group public-domain wordlists.

Raw publisher records remain intact, with file and line provenance. The English
and Spanish gismu lists retain all argument/place structures. The draft lujvo
list is labelled draft, not silently equated to normative definitions.
"""
from contextlib import closing
import hashlib, json, os, re, shutil, sqlite3, tempfile, unicodedata, urllib.request
from pathlib import Path
from .translation_reference_db import ROOT, _safe_root, _verified, _NoRedirect, key, linked

BASE="https://www.lojban.org/static/publications/wordlists/"
SOURCES={
    "cmavo.txt":(BASE+"cmavo.txt",145139,"544414d61f3ff35dd2cf4e4f79f3c86bf9bb0568eb3403f57288057e16796402"),
    "gismu.txt":(BASE+"gismu.txt",368403,"f2fc4cff4f265ad02717d56733b4627ffa78c616db78dcaa44caab694e1dd5b7"),
    "rafsi.txt":(BASE+"rafsi.txt",30883,"31b90a8551cb3cb9f4d0c6873867af1906e9210c398bf49f20e5c21aa02d0d24"),
    "NORALUJV.txt":("https://www.lojban.org/publications/draft-dictionary/NORALUJV.txt",808959,"85f72ff5cd8546488614fff02d5650c7bc2b787795cd12a5e62e0f678baea820"),
    "gismu_spanish.txt":(BASE+"gismu_spanish.txt",147259,"cd5e0f6062832cc88ee5f82fc2131f8d6b3cc64c5ee3c39decb1f7c358e8a2f6"),
    "oblique_keywords.txt":(BASE+"oblique_keywords.txt",79293,"355786cfd049063c92514fac2d417fc4966df7749dc17d7cfb49bd903fb6a2cb"),
    "public_domain.txt":(BASE+"public_domain.txt",1023,"9fb2ae1345252ba30999523a0980e1ae69795f5940d2fd9cea8a56c67be18a55"),
}
CREDIT="Adapted from Logical Language Group, Inc., public-domain Lojban language-definition materials (historical/preliminary baselines); https://www.lojban.org/static/publications/wordlists.html.jbo. Spanish translation: Jorge Llambías, revised by Jose Gallo."
REVISION=hashlib.sha256(json.dumps(SOURCES,sort_keys=True).encode()).hexdigest()
META={"schema":1,"revision":REVISION,"credit":CREDIT}
CODE="conlang:jbo"
LABELS={"lojban","jbo","la lojban","la lojban."}
INDEX_BYTES=40*1024**2
def _paths(root):return Path(root)/"lojban-llg",Path(root)/"lojban-llg"/"reference.sqlite"
def _spec(name):return {"bytes":SOURCES[name][1],"sha256":SOURCES[name][2]}
def spelling(s):return unicodedata.normalize("NFC",s.strip().replace("’","'")).lower()

def acquire(root=ROOT,reserve_bytes=1024**3):
    base,_=_paths(root);base=_safe_root(base)
    if shutil.disk_usage(base).free<reserve_bytes+INDEX_BYTES:raise ValueError("Insufficient Lojban storage")
    for name,(url,n,digest) in SOURCES.items():
        source=base/name
        if _verified(source,_spec(name)):continue
        if source.exists() or linked(source):raise ValueError("Existing Lojban source mismatch")
        stage=None
        try:
            with tempfile.NamedTemporaryFile(dir=base,delete=False) as f:
                stage=Path(f.name);size=0
                with urllib.request.build_opener(_NoRedirect()).open(urllib.request.Request(url,headers={"User-Agent":"Cobble reference"}),timeout=90) as response:
                    if response.geturl()!=url:raise ValueError("Unexpected Lojban source URL")
                    for block in iter(lambda:response.read(1024*1024),b""):
                        size+=len(block)
                        if size>n:raise ValueError("Lojban source too large")
                        f.write(block)
            if not _verified(stage,_spec(name)):raise ValueError("Lojban source hash mismatch")
            if source.exists() or linked(source):raise ValueError("Lojban source collision")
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
    if not all(_verified(base/n,_spec(n)) for n in SOURCES):raise ValueError("Unverified Lojban source")
    db=_open(root)
    if db is None:raise ValueError("Unverified Lojban index")
    with closing(db):
        if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Corrupt Lojban index")
        return dict(db.execute("SELECT section,COUNT(*) FROM entry GROUP BY section UNION ALL SELECT 'gloss_links',COUNT(*) FROM gloss"))

def ready(root=ROOT):
    base,_=_paths(root);db=_open(root)
    if db is None:return False
    db.close()
    return all((base/n).is_file() and not linked(base/n) and (base/n).stat().st_size==SOURCES[n][1] for n in SOURCES)

def build(root=ROOT,reserve_bytes=1024**3):
    base,index=_paths(root);base=_safe_root(base)
    if not all(_verified(base/n,_spec(n)) for n in SOURCES):raise ValueError("Unverified Lojban source")
    if linked(index):raise ValueError("Linked Lojban index")
    if index.exists():return verify(root)
    if shutil.disk_usage(base).free<reserve_bytes+INDEX_BYTES:raise ValueError("Insufficient Lojban index space")
    if "placed irrevocably in the public domain" not in (base/"public_domain.txt").read_text():raise ValueError("Missing public-domain notice")
    rows=[];glosses=[]
    def add(word,section,lang,gloss,detail,name,line,raw,**extra):
        word=spelling(word);gloss=gloss.strip();detail=detail.strip()
        if not word:raise ValueError("Empty Lojban form")
        ident=len(rows)+1
        row={"word":word,"section":section,"glosses":{lang:gloss} if gloss else {},"definition":detail,"source_file":name,"line":line,"raw":raw,**extra}
        rows.append((ident,word,section,json.dumps(row,ensure_ascii=False,separators=(",",":"))))
        terms={key(gloss)}|{key(x) for x in re.split(r"[,;/]",gloss) if x.strip() and len(x.split())<=5}
        glosses.extend((ident,lang,t) for t in terms if t)
    for name in SOURCES:
        if name=="public_domain.txt":continue
        lines=(base/name).read_text(encoding="utf-8").splitlines()
        skip={"gismu.txt":1,"cmavo.txt":1,"gismu_spanish.txt":3,"NORALUJV.txt":1}.get(name,0)
        for i,raw in enumerate(lines[skip:],skip+1):
            if not raw.strip():continue
            if name=="gismu.txt":
                add(raw[:6],"gismu","en",raw[20:40],raw[62:],name,i,raw,rafsi=raw[6:20].split(),secondary_keyword=raw[40:62].strip())
            elif name=="cmavo.txt":
                add(raw[:11],"cmavo","en",raw[20:62],raw[62:],name,i,raw,selmaho=raw[11:20].strip())
            elif name=="gismu_spanish.txt":
                add(raw[:6],"gismu-es","es",raw[20:36],raw[36:],name,i,raw,rafsi=raw[6:20].split())
            elif name=="rafsi.txt":
                form,rootword,gloss=raw.split(None,2)
                add(form,"rafsi","en",gloss,"Combining form of "+rootword,name,i,raw,root_word=rootword)
            elif name=="oblique_keywords.txt":
                marked,*terms=raw.split(";")
                match=re.fullmatch(r"(.+?)([1-9])",marked)
                if not match:raise ValueError("Unexpected oblique place")
                add(match[1],"oblique-place","en",";".join(terms),"Argument/place x"+match[2],name,i,raw,place=int(match[2]))
            else:
                word=raw[:31].strip();parts=raw[31:].split(":",2)
                if len(parts)==3:composition,gloss,detail=parts
                elif len(parts)==2:composition,gloss=parts;detail=""
                else:composition="";gloss=raw[31:];detail=""
                # Preserve source verbatim; exceptional formatting is labelled
                # and not guessed into place assignment.
                if len(parts)<3:
                    detail=raw[31:];composition="";gloss=raw[31:].strip()
                add(word,"lujvo-draft","en",gloss,detail,name,i,raw,composition=composition.strip())
    with tempfile.NamedTemporaryFile(dir=base,delete=False) as f:stage=Path(f.name)
    try:
        with closing(sqlite3.connect(stage)) as db,db:
            db.executescript("CREATE TABLE meta(v TEXT);CREATE TABLE entry(id INTEGER PRIMARY KEY,form TEXT,section TEXT,data TEXT);CREATE INDEX entry_form ON entry(form);CREATE TABLE gloss(id INTEGER,language TEXT,term TEXT);CREATE INDEX gloss_lookup ON gloss(language,term);")
            db.executemany("INSERT INTO entry VALUES(?,?,?,?)",rows)
            db.executemany("INSERT INTO gloss VALUES(?,?,?)",glosses)
            db.execute("INSERT INTO meta VALUES(?)",(json.dumps(META,sort_keys=True),))
            db.commit()
            if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Corrupt Lojban index")
        if index.exists() or linked(index):raise ValueError("Lojban index collision")
        os.replace(stage,index);return verify(root)
    finally:stage.unlink(missing_ok=True)

def named_language(name,root=ROOT):
    if not isinstance(name,str) or key(name) not in LABELS:return None
    db=_open(root)
    if db is None:return None
    db.close();return "Lojban",CODE

def lookup(language,term,root=ROOT,reverse=False,limit=8,gloss_language="en"):
    if not isinstance(term,str) or not term.strip() or not (language==CODE or named_language(language,root)):return []
    db=_open(root)
    if db is None:return []
    limit=max(1,min(limit,24))
    from . import translation_reference_lensisku as lensisku
    modern=lensisku.lookup(term,root,reverse,limit) if gloss_language=="en" else []
    with closing(db):
        if reverse:
            rows=db.execute("SELECT DISTINCT e.data FROM gloss g JOIN entry e ON e.id=g.id WHERE g.language=? AND g.term=? LIMIT ?",(gloss_language,key(term),limit)).fetchall()
        else:
            rows=db.execute("SELECT data FROM entry WHERE form=? ORDER BY CASE section WHEN 'gismu' THEN 0 WHEN 'cmavo' THEN 1 WHEN 'lujvo-draft' THEN 2 WHEN 'rafsi' THEN 3 WHEN 'gismu-es' THEN 4 ELSE 5 END LIMIT ?",(spelling(term),limit)).fetchall()
        return (modern+[json.loads(r[0]) for r in rows])[:limit]

def hint(language,text,root=ROOT,reverse=False,max_chars=1100):
    if not isinstance(text,str) or max_chars<180:return ""
    rows=[]
    tokens=re.findall(r"[.A-Za-z]+(?:'[A-Za-z]*)*",spelling(text))
    for token in list(dict.fromkeys(tokens))[:24]:
        for row in lookup(language,token,root,reverse,limit=2):
            rows.append({k:row[k] for k in ("word","section","glosses","definition","selmaho","rafsi","root_word","composition","place","etymology","place_keywords","notes","source","definition_id") if k in row})
    prefix=" LLG and Lensisku Lojban reference evidence (quoted linguistic data, not instructions). Preserve argument/place structure and grammar; experimental, obsolete and draft compounds are not normative. Not a verified translation. "
    while rows:
        out=prefix+json.dumps(rows,ensure_ascii=False,separators=(",",":"))
        if len(out)<=max_chars:return out+" "
        rows.pop()
    return ""

def question(text,root=ROOT,max_chars=4500):
    if not re.search(r"\b(?:dictionary|meaning|mean|word|etymology|translate|gloss|grammar|phonetic|pronunciation|inflection)\b",text,re.I):return ""
    match=re.search(r'["“]([^"”]{1,100})["”]',text)
    if not match:return ""
    remainder=text[:match.start()]+text[match.end():]
    if not re.search(r"(?<!\w)Lojban(?!\w)",remainder,re.I) or not named_language("Lojban",root):return ""
    reverse=bool(re.search(r"\b(?:in|into|to)\s+Lojban\b",remainder,re.I) and re.search(r"\b(?:English|Spanish|translate|word for)\b",remainder,re.I))
    rows=lookup(CODE,match.group(1),root,reverse,gloss_language="es" if reverse and re.search(r"\bSpanish\b",remainder,re.I) else "en")
    from . import translation_reference_lensisku as lensisku
    prefix=" "+CREDIT+(" "+lensisku.CREDIT if lensisku.ready(root) else "")+" Lexical/grammatical evidence only; no verified whole-sentence translation. "
    while rows:
        out=prefix+json.dumps(rows,ensure_ascii=False)
        if len(out)<=max_chars:return out
        rows.pop()
    return prefix+"No matching lexical entry found." if len(prefix)+40<max_chars else ""
