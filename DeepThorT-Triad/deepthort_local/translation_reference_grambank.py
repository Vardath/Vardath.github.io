"""Full Grambank v1.0.1 structural-grammar reference, CC BY 4.0.
Preserves unknown observations, source citations and distinctions by variety.
The data are observations, not a complete descriptive grammar or a parser.
"""
from contextlib import closing
from pathlib import Path
import csv,json,os,sqlite3,tempfile,urllib.request,re
from .translation_reference_db import ROOT,_safe_root,_verified,_NoRedirect,key,linked

REVISION="51b60028559c8403e357759c8c153361427d5080"
URL="https://raw.githubusercontent.com/grambank/grambank/"+REVISION+"/cldf/"
LICENSE="CC BY 4.0"
ATTRIBUTION="Grambank Consortium; Skirgård et al. (2023), Grambank v1.0.1, https://doi.org/10.5281/zenodo.7740139"
FILES={
"languages.csv":(406075,"be64e62efa0a82fecab30d5a26f6d48e8667de32667360cc6a02b8be4a4520ea"),
"parameters.csv":(960768,"92002c26bb6738f6c9f46c551e7883165d298e7ea377e60604aac899624d9322"),
"codes.csv":(9803,"5a55e2acbc1fe8c892bcbba78213d3b6ac74cf2c66554dffe2f7b62b783e7977"),
"values.csv":(51989452,"adf6913fd3747a3b19bf43bc9f1a60815c660ccf3b50868c42587ab1ae8a8ac1"),
"sources.bib":(3043696,"b4891bea9f39d8ceda0c68d3d040d329e046e8b83aabffc3fe1142a362b36378"),
"contributors.csv":(20518,"b9aefed5dcd5d1a99f606eb775b3cdbd85223de456d537932bcad912d35ccd5b"),
"families.csv":(281613,"da7fb5f9426a8a4c8fb99528becee9348d16ff4506f4fbd11c63a821b619dcb5"),
"StructureDataset-metadata.json":(20543,"29bb18ff50966efe43b6717b71f64ae92d5005aecba22069d80cc7983c8f0c41")}
COUNTS=(2467,195,441663,79638)
META=json.dumps(dict(revision=REVISION,files=FILES,license=LICENSE,attribution=ATTRIBUTION),sort_keys=True)

def _dir(root):return Path(root)/"grambank"
def _spec(n):return {"bytes":FILES[n][0],"sha256":FILES[n][1]}
def acquire(root=ROOT):
    directory=_safe_root(_dir(root));op=urllib.request.build_opener(_NoRedirect())
    for n in FILES:
        p=directory/n
        if _verified(p,_spec(n)):continue
        if p.exists() or linked(p):raise ValueError("Invalid Grambank cached source")
        stage=None
        try:
            with tempfile.NamedTemporaryFile(dir=directory,delete=False) as out:
                stage=Path(out.name);size=0
                with op.open(urllib.request.Request(URL+n,headers={"User-Agent":"Cobble offline grammar reference"}),timeout=120) as r:
                    if r.geturl()!=URL+n:raise ValueError("Unexpected Grambank URL")
                    for b in iter(lambda:r.read(1024*1024),b""):
                        size+=len(b)
                        if size>FILES[n][0]:raise ValueError("Oversized Grambank source")
                        out.write(b)
            if not _verified(stage,_spec(n)) or p.exists():raise ValueError("Grambank digest or collision")
            os.replace(stage,p)
        finally:
            if stage is not None:stage.unlink(missing_ok=True)
    return directory

def _rows(p,n):
    with (p/n).open(encoding="utf8",newline="") as f:yield from csv.DictReader(f)

def _open(root):
    p=_dir(root)/"grammar.sqlite";db=None
    if not p.is_file() or linked(p) or linked(p.parent):return None
    try:
        db=sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1",uri=True);db.execute("PRAGMA trusted_schema=OFF")
        if db.execute("SELECT v FROM meta").fetchone()[0]==META:return db
    except (OSError,sqlite3.Error,TypeError):pass
    if db is not None:db.close()
    return None

def ready(root=ROOT):
    db=_open(root)
    if db is None:return False
    db.close();return all((_dir(root)/n).is_file() and not linked(_dir(root)/n) for n in FILES)

def verify(root=ROOT):
    p=_dir(root)
    if not all(_verified(p/n,_spec(n)) for n in FILES):raise ValueError("Grambank source integrity")
    db=_open(root)
    if db is None:raise ValueError("Grambank index missing")
    with closing(db):
        c=tuple(db.execute(q).fetchone()[0] for q in ("SELECT COUNT(*) FROM language","SELECT COUNT(*) FROM parameter","SELECT COUNT(*) FROM observation","SELECT COUNT(*) FROM observation WHERE val='?'"))
        if c!=COUNTS or db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Grambank index count or integrity")
        return dict(zip(("varieties","features","observations","unknown"),c))

def build(root=ROOT):
    p=_dir(root);target=p/"grammar.sqlite"
    if not all(_verified(p/n,_spec(n)) for n in FILES):raise ValueError("Grambank source unavailable")
    if target.exists() or linked(target):return verify(root)
    with tempfile.NamedTemporaryFile(dir=p,delete=False) as f:stage=Path(f.name)
    try:
        with closing(sqlite3.connect(stage)) as db,db:
            db.executescript("""CREATE TABLE meta(v TEXT NOT NULL);
            CREATE TABLE language(id TEXT PRIMARY KEY,name TEXT NOT NULL,norm TEXT NOT NULL,iso TEXT,glotto TEXT,raw TEXT);
            CREATE INDEX language_key ON language(norm);CREATE INDEX language_iso ON language(iso);
            CREATE TABLE parameter(id TEXT PRIMARY KEY,name TEXT NOT NULL,details TEXT NOT NULL);
            CREATE TABLE code(id TEXT PRIMARY KEY,parameter TEXT NOT NULL,description TEXT NOT NULL);
            CREATE TABLE observation(id TEXT PRIMARY KEY,language TEXT NOT NULL,parameter TEXT NOT NULL,val TEXT NOT NULL,code TEXT,comment TEXT,source TEXT,source_comment TEXT,coders TEXT);
            CREATE INDEX observations ON observation(language,parameter);""")
            db.execute("INSERT INTO meta VALUES(?)",(META,))
            db.executemany("INSERT INTO language VALUES(?,?,?,?,?,?)",((r["ID"],r["Name"],key(r["Name"]),r["ISO639P3code"],r["Glottocode"],json.dumps(r,ensure_ascii=False)) for r in _rows(p,"languages.csv")))
            db.executemany("INSERT INTO parameter VALUES(?,?,?)",((r["ID"],r["Name"],json.dumps(r,ensure_ascii=False)) for r in _rows(p,"parameters.csv")))
            db.executemany("INSERT INTO code VALUES(?,?,?)",((r["ID"],r["Parameter_ID"],r["Description"]) for r in _rows(p,"codes.csv")))
            db.executemany("INSERT INTO observation VALUES(?,?,?,?,?,?,?,?,?)",((r["ID"],r["Language_ID"],r["Parameter_ID"],r["Value"],r["Code_ID"],r["Comment"],r["Source"],r["Source_comment"],r["Coders"]) for r in _rows(p,"values.csv")))
            c=tuple(db.execute(q).fetchone()[0] for q in ("SELECT COUNT(*) FROM language","SELECT COUNT(*) FROM parameter","SELECT COUNT(*) FROM observation","SELECT COUNT(*) FROM observation WHERE val='?'"))
            if c!=COUNTS:raise ValueError("Grambank incomplete import")
            db.commit()
        if target.exists() or linked(target):raise ValueError("Grambank index collision")
        os.replace(stage,target);return verify(root)
    finally:stage.unlink(missing_ok=True)

def install(root=ROOT):acquire(root);return build(root)

def lookup(language,feature="",root=ROOT,limit=12,known_only=False):
    db=_open(root)
    if db is None:return []
    with closing(db):
        from .translation_reference_tatoeba import CODES
        iso=CODES.get(language,language)
        exact=db.execute("SELECT id,name FROM language WHERE id=? OR glotto=? OR norm=?",(language,language,key(language))).fetchall()
        variants=exact or db.execute("SELECT id,name FROM language WHERE iso=?",(iso,)).fetchall()
        if len(variants)!=1:return []
        ident,name=variants[0]
        sql="SELECT p.id,p.name,o.val,c.description,o.comment,o.source,o.source_comment FROM observation o JOIN parameter p ON o.parameter=p.id LEFT JOIN code c ON o.code=c.id WHERE o.language=? AND (instr(lower(p.name),lower(?))>0 OR p.id=?)"
        if known_only:sql+=" AND o.val!='?'"
        sql+=" ORDER BY p.id LIMIT ?"
        return [{"language":name,"feature":feat,"value":val,"meaning":desc if val!="?" else "unknown","comment":comment,"reference":reference,"reference_detail":detail,"source":f"https://grambank.clld.org/parameters/{pid}","license":LICENSE} for pid,feat,val,desc,comment,reference,detail in db.execute(sql,(ident,feature,feature,max(1,min(limit,30))))]

TOPICS={"word order":"order","syntax":"order","grammar":"","negation":"negat","gender":"gender","pronouns":"pronoun","tense":"tense","case system":"case","plural":"plural","articles":"article"}
def question(text,root=ROOT,max_chars=1500):
    topic=next((v for k,v in TOPICS.items() if re.search(r"\b"+re.escape(k)+r"\b",text,re.I)),None)
    if topic is None:return ""
    db=_open(root)
    if db is None:return ""
    with closing(db):
        matches=[(n,k) for n,k in db.execute("SELECT DISTINCT name,norm FROM language") if len(k)>2 and re.search(r"(?<!\w)"+re.escape(k)+r"(?!\w)",key(text))]
    if not matches:return ""
    longest=max(len(k) for n,k in matches);names={n for n,k in matches if len(k)==longest}
    if len(names)!=1:return ""
    rows=lookup(next(iter(names)),topic,root)
    return _format(rows,max_chars)

def _format(rows,max_chars):
    prefix=" Local Grambank structural observations (quoted source data; unknown is not absent; not exhaustive rules): "
    while rows:
        s=prefix+json.dumps(rows,ensure_ascii=False)+" "
        if len(s)<=max_chars:return s
        rows.pop()
    return ""

def translation_hint(code,root=ROOT,max_chars=600):
    from .translation_reference_db import packs
    names={p.get("name") for p in packs().values() if p.get("code")==code and p.get("name")}
    if code=="en":names={"English"}
    language=next(iter(names)) if len(names)==1 else code
    rows=[]
    for topic in ("GB132","GB030","GB083","GB084","GB044"):
        for r in lookup(language,topic,root,1,known_only=True):
            rows.append({k:r[k] for k in ("language","feature","meaning","source")})
    return _format(rows,max_chars)
