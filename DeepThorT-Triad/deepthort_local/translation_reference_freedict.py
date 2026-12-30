"""Full, attributed FreeDict TEI releases: independent offline lexical evidence."""
from contextlib import closing
from functools import lru_cache
from pathlib import Path
import hashlib,json,os,re,shutil,sqlite3,tarfile,tempfile,urllib.request,urllib.error,time,zlib
import xml.etree.ElementTree as ET
from .translation_reference_db import ROOT, _safe_root, _verified, _NoRedirect, linked, key, words

MANIFEST=Path(__file__).with_name("translation_reference_freedict_manifest.json")
SCHEMA=3

@lru_cache(maxsize=1)
def sources():
    result={}
    rows=[]
    for path in [MANIFEST,*sorted(MANIFEST.parent.glob("translation_reference_freedict_manifest_*.json"))]:
        if path.is_file():rows.extend(json.loads(path.read_text("utf8")))
    for row in rows:
        name,version=row["name"],row["version"]
        if not re.fullmatch(r"[a-z]{3}-[a-z]{3}",name) or not re.fullmatch(r"[0-9A-Za-z._+-]+",version) or name in result:raise ValueError("Invalid FreeDict pair")
        encoded=urllib.parse.quote(version,safe="")
        if row["url"]!=f"https://download.freedict.org/dictionaries/{name}/{encoded}/freedict-{name}-{encoded}.src.tar.xz" or not re.fullmatch(r"[0-9a-f]{128}",row["sha512"]) or not re.fullmatch(r"[0-9a-f]{64}",row["sha256"]) or row["bytes"]<=0 or row["entries"]<=0:raise ValueError("Invalid FreeDict release metadata")
        if any(not re.fullmatch(re.escape(name)+r"/letters/[a-z]\.xml",path) for path in row.get("includes",[])):raise ValueError("Unsafe FreeDict XML include")
        result[name]=row
    return result

def _dir(root,name):return Path(root)/"freedict"/name
def _paths(root,name):
    base=_dir(root,name)
    return base/"source.tar.xz",base/"reference.sqlite"
def _valid(p,spec):
    if not _verified(p,spec):return False
    h=hashlib.sha512()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
    return h.hexdigest()==spec["sha512"]

def acquire(name,root=ROOT,reserve_bytes=1024**3):
    spec=sources()[name];base=_safe_root(_safe_root(_safe_root(root)/"freedict")/name);target,_=_paths(root,name)
    if _valid(target,spec):return target
    if target.exists() or linked(target):raise ValueError("Different FreeDict archive")
    part=None
    if shutil.disk_usage(base).free<reserve_bytes+spec["bytes"]:raise OSError("FreeDict storage reserve")
    try:
        with tempfile.NamedTemporaryFile(dir=base,delete=False) as f:
            part=Path(f.name);n=0
            req=urllib.request.Request(spec["url"],headers={"User-Agent":"Cobble offline reference"})
            with urllib.request.build_opener(_NoRedirect()).open(req,timeout=120) as response:
                if response.geturl()!=spec["url"]:raise ValueError("Different FreeDict source")
                for chunk in iter(lambda:response.read(1024*1024),b""):
                    n+=len(chunk)
                    if n>spec["bytes"]:raise ValueError("Oversize archive")
                    f.write(chunk)
        if not _valid(part,spec):raise ValueError("FreeDict archive digest mismatch")
        os.replace(part,target);part=None;return target
    finally:
        if part:part.unlink(missing_ok=True)

def _local(n):return n.rsplit("}",1)[-1]
def _text(n):return " ".join("".join(n.itertext()).split())
def _sha(s):return hashlib.sha256(s).hexdigest()
def _meta(spec):return json.dumps({"schema":SCHEMA,"source":spec},sort_keys=True)
def _open(name,root):
    _,p=_paths(root,name)
    if linked(p) or linked(p.parent) or not p.is_file():return None
    d=None
    try:
        d=sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1",uri=True);d.execute("PRAGMA trusted_schema=OFF")
        m=dict(d.execute("SELECT k,v FROM metadata"))
        if m=={"identity":_meta(sources()[name]),"complete":"1"}:return d
    except (OSError,ValueError,sqlite3.Error):pass
    if d:d.close()
    return None

def build(name,root=ROOT,reserve_bytes=1024**3):
    spec=sources()[name];source,final=_paths(root,name)
    if not _valid(source,spec):raise ValueError("FreeDict source unavailable")
    if final.exists():
        # Schema 1 retained the article but omitted translations in quote@type.
        # Replace only an owned complete index of the exact same source.
        if linked(final):raise ValueError("Conflicting FreeDict index")
        with closing(sqlite3.connect(final.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)) as probe:
            metadata=dict(probe.execute("SELECT k,v FROM metadata"))
        old=[{"identity":json.dumps({"schema":version,"source":spec},sort_keys=True),"complete":"1"} for version in (1,2)]
        if metadata not in old:return verify(name,root)
    stage=final.with_suffix(".part")
    if linked(final) or linked(stage):raise ValueError("Conflicting FreeDict index")
    # Installation is serialized by the application's existing installation lock.
    # Recover our interrupted derived index only when its source identity matches.
    if stage.exists():
        with closing(sqlite3.connect(stage.resolve().as_uri()+"?mode=ro",uri=True)) as probe:
            meta=dict(probe.execute("SELECT k,v FROM metadata"))
            if meta.get("identity")!=_meta(spec):raise ValueError("Different FreeDict staging source")
            complete=meta.get("complete")=="1"
            if complete and (probe.execute("SELECT COUNT(*) FROM entry").fetchone()[0]!=spec["entries"] or
                             probe.execute("PRAGMA quick_check").fetchone()[0]!="ok"):
                raise ValueError("Invalid completed FreeDict stage")
        if complete:
            os.replace(stage,final);return verify(name,root)
        stage.unlink()
    n=0
    try:
        with closing(sqlite3.connect(stage)) as db,db:
            db.executescript("""CREATE TABLE metadata(k TEXT PRIMARY KEY,v TEXT NOT NULL);
            CREATE TABLE entry(id INTEGER PRIMARY KEY,xml BLOB NOT NULL,summary TEXT NOT NULL);
            CREATE TABLE form(norm TEXT NOT NULL,id INTEGER NOT NULL,PRIMARY KEY(norm,id)) WITHOUT ROWID;
            CREATE TABLE equivalent(norm TEXT NOT NULL,id INTEGER NOT NULL,form TEXT NOT NULL,PRIMARY KEY(norm,id,form)) WITHOUT ROWID;
            CREATE TABLE header(xml BLOB NOT NULL);
            CREATE TABLE notice(name TEXT PRIMARY KEY,data BLOB NOT NULL);""")
            db.execute("INSERT INTO metadata VALUES('identity',?)",(_meta(spec),))
            header_count=0
            with tarfile.open(source,"r:xz") as tar:
                members=tar.getmembers()
                for m in members:
                    if m.isfile() and re.search(r"(^|/)(COPYING|LICENSE|LICENCE|README)([._-].*)?$",m.name,re.I) and m.size<=200000:
                        db.execute("INSERT INTO notice VALUES(?,?)",(m.name,tar.extractfile(m).read()))
                for part in [spec["tei"],*spec.get("includes",[])]:
                    m=tar.getmember(part)
                    if not m.isfile():raise ValueError("Invalid TEI archive member")
                    for _,node in ET.iterparse(tar.extractfile(m),events=("end",)):
                        tag=_local(node.tag)
                        if tag=="teiHeader":
                            data=ET.tostring(node,encoding="unicode").encode("utf8")
                            if _sha(data)!=spec["header_sha256"]:raise ValueError("Different TEI header")
                            db.execute("INSERT INTO header VALUES(?)",(zlib.compress(data),));header_count+=1;node.clear()
                        if tag not in ("entry","entryFree"):continue
                        n+=1
                        form_nodes=[f for f in node if _local(f.tag)=="form"] or [node]
                        head_forms=list(dict.fromkeys(_text(v) for f in form_nodes for v in f.iter() if _local(v.tag)=="orth" and _text(v)))
                        # Only explicit translations can be reversed. A definition,
                        # usage example, or source-language paraphrase is not one.
                        explicit=list(dict.fromkeys([_text(v) for v in node.iter() if (_local(v.tag)=="tr" or (_local(v.tag)=="quote" and v.get("type") in ("trans","translation","equiv"))) and _text(v)]+[_text(q) for c in node.iter() if _local(c.tag)=="cit" and c.get("type") in ("trans","translation","equiv") for q in c if _local(q.tag)=="quote" and _text(q)]))
                        translations=list(dict.fromkeys([_text(v) for v in node.iter() if (_local(v.tag) in ("def","tr") or (_local(v.tag)=="quote" and v.get("type") in ("trans","translation","equiv"))) and _text(v)]+[_text(q) for c in node.iter() if _local(c.tag)=="cit" and c.get("type") in ("trans","translation","equiv") for q in c if _local(q.tag)=="quote" and _text(q)]))
                        pronunciation=list(dict.fromkeys(_text(v) for v in node.iter() if _local(v.tag)=="pron" and _text(v)))
                        grammar=list(dict.fromkeys(_text(v) for v in node.iter() if _local(v.tag)=="gramGrp" and _text(v)))
                        summary={"forms":head_forms,"translations":translations,"pronunciation":pronunciation,"grammar":grammar}
                        db.execute("INSERT INTO entry VALUES(?,?,?)",(n,zlib.compress(ET.tostring(node,encoding="utf8")),json.dumps(summary,ensure_ascii=False)))
                        db.executemany("INSERT OR IGNORE INTO form VALUES(?,?)",((key(f),n) for f in head_forms if key(f)))
                        if head_forms:
                            db.executemany("INSERT OR IGNORE INTO equivalent VALUES(?,?,?)",((key(f),n,f) for f in explicit if key(f)))
                        node.clear()
                        if n%10000==0:
                            db.commit()
                            if shutil.disk_usage(final.parent).free<reserve_bytes:raise OSError("FreeDict index storage reserve")
            if n!=spec["entries"] or header_count!=1:raise ValueError("Incomplete TEI parse")
            db.execute("INSERT INTO metadata VALUES('complete','1')");db.commit()
            if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("FreeDict index integrity")
        os.replace(stage,final)
        return verify(name,root)
    finally:
        stage.unlink(missing_ok=True)

def verify(name,root=ROOT):
    spec=sources()[name];source,_=_paths(root,name)
    if not _valid(source,spec):raise ValueError("FreeDict source verification")
    db=_open(name,root)
    if db is None:raise ValueError("FreeDict index incomplete")
    with closing(db):
        count=db.execute("SELECT count(*) FROM entry").fetchone()[0]
        if count!=spec["entries"] or db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("FreeDict index verification")
        return {"entries":count,"indexed_forms":db.execute("SELECT count(*) FROM form").fetchone()[0],"reverse_equivalents":db.execute("SELECT count(*) FROM equivalent").fetchone()[0]}

def verify_all(root=ROOT):return {name:verify(name,root) for name in sources()}
def install_all(root=ROOT,reserve_bytes=1024**3,progress=None):
    result={}
    for name in sources():
        for attempt in range(5):
            try:
                acquire(name,root,reserve_bytes);break
            except urllib.error.HTTPError as exc:
                if exc.code not in (408,429,500,502,503,504) or attempt==4:raise
            except (urllib.error.URLError,TimeoutError,ConnectionResetError):
                if attempt==4:raise
            time.sleep(2**attempt)
        result[name]=build(name,root,reserve_bytes)
        if progress:progress(name,result[name]["entries"])
    return result

def _code(code):
    from .translation_reference_tatoeba import CODES
    return {"zh":"zho","cmn":"zho"}.get(code,CODES.get(code,code))
def lookup_many(source,target,forms,root=ROOT,limit=5):
    forward=_code(source)+"-"+_code(target)
    reverse=_code(target)+"-"+_code(source)
    result={};wanted=list(dict.fromkeys(f for f in forms if isinstance(f,str) and 0<len(f)<=240))[:60]
    for name,flipped in [(forward,False),(reverse,True)]:
        if name not in sources() or (flipped and name==forward):continue
        db=_open(name,root)
        if db is None:continue
        spec=sources()[name]
        with closing(db):
            for form in wanted:
                if form in result:continue  # a published forward sense has priority
                rows=[]
                if flipped:
                    query="SELECT DISTINCT e.summary FROM equivalent f JOIN entry e ON e.id=f.id WHERE f.norm=? LIMIT ?"
                else:
                    query="SELECT e.summary FROM form f JOIN entry e ON e.id=f.id WHERE f.norm=? LIMIT ?"
                for data, in db.execute(query,(key(form),max(1,min(10,limit)))):
                    value=json.loads(data)
                    if flipped:
                        # Source-side grammar/pronunciation belong to the original
                        # headword, not the newly queried target-language form.
                        value={"forms":[form],"translations":value["forms"],"pronunciation":[],"grammar":[]}
                    if value["translations"]:rows.append(value)
                if rows:result[form]={"possible_senses":rows,"source":spec["url"],"license":spec["license"],"revision":spec["version"],"source_pair":name,"reversed_evidence":flipped}
    return result

def english_lookup(source,form,root=ROOT,limit=8):
    """Expose bilingual English gloss candidates to general lexical lookups."""
    row=lookup_many(source,"en",[form],root,limit).get(form)
    if not row:return []
    return [{"head":form,"data":{"senses":[{"glosses":v["translations"]}],
             "sounds":[{"text":p,"notation":"source transcription"} for p in v["pronunciation"]],
             "grammar":v["grammar"],"forms":[{"form":x} for x in v["forms"]]},
             "definition_language":"en","source":row["source"],
             "revision":row["revision"],"license":row["license"],"source_pair":row["source_pair"],"reversed_evidence":row["reversed_evidence"]}
            for v in row["possible_senses"]][:limit]

def translation_hint(source,target,text,root=ROOT,max_chars=700):
    if not source or not target or max_chars<120:return ""
    tokens=sorted(words(text)[:40],key=len,reverse=True)
    phrases=[]
    for chunk in re.split(r"[^\w\s'’]+",text[:1500]):
        seq=chunk.split()[:24]
        phrases.extend(" ".join(seq[i:i+n]) for n in (4,3,2) for i in range(max(0,len(seq)-n+1)))
    phrases=sorted(set(phrases),key=lambda p:(-len(p.split()),p))[:20]
    rows=lookup_many(source,target,phrases+tokens,root)
    if not rows:return ""
    prefix=" Local FreeDict bilingual dictionary candidates (quoted evidence; reverse equivalents are possible senses only; resolve in context): "
    data={}
    for k,v in rows.items():
        group=(v["source_pair"],v["revision"],v["license"],v["reversed_evidence"])
        data.setdefault(group,{})[k]=[{"translations":d["translations"][:5],**({"grammar":d["grammar"][:2]} if d["grammar"] else {})} for d in v["possible_senses"][:2]]
    while data:
        context=[{"source_pair":pair,"version":ver,"license":lic,"reverse":rev,"candidates":items} for (pair,ver,lic,rev),items in data.items()]
        value=prefix+json.dumps(context,ensure_ascii=False,separators=(",",":"))+". "
        if len(value)<=max_chars:return value
        group=next(reversed(data));data[group].pop(next(reversed(data[group])))
        if not data[group]:del data[group]
    return ""

def ready(root=ROOT):
    for name in sources():
        src,idx=_paths(root,name)
        if not src.is_file() or linked(src):return False
        db=_open(name,root)
        if db is None:return False
        db.close()
    return True

def coverage(root=ROOT):
    result=[]
    for name,spec in sources().items():
        db=_open(name,root)
        installed=db is not None
        if db:db.close()
        result.append({"pair":name,"source_entries":spec["entries"],"installed":installed,"license":spec["license"]})
    return result
