"""Complete GeoNames geographic names and alternate names, offline.
GeoNames (CC BY 4.0), https://www.geonames.org/export/ .
Daily publisher snapshots are recorded by ETag, size and computed SHA-256.
These are place-name records, not translations of ordinary words.
"""
from contextlib import closing
from pathlib import Path
import hashlib,json,os,re,shutil,sqlite3,urllib.request,zipfile
from .translation_reference_db import ROOT,_safe_root,linked,key,_NoRedirect

SCHEMA=1
BASE="https://download.geonames.org/export/dump/"
LICENSE="CC BY 4.0"
SOURCE="https://www.geonames.org/export/"
FILES={"allCountries.zip":("allCountries.txt",19),"alternateNamesV2.zip":("alternateNamesV2.txt",10)}
BATCH=50000
# Alternate-name codes that are not natural-language designations.
SPECIAL={"","link","wkdt","post","iata","icao","faac","abbr","unlc","uic","abbr","phon","pinyin"}

def _base(root):return Path(root)/"geonames-complete"

def _hash(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
    return h.hexdigest()

def _write_json(path,value):
    tmp=path.with_suffix(path.suffix+".part")
    if linked(path) or linked(tmp):raise ValueError("Linked GeoNames receipt")
    tmp.write_text(json.dumps(value,sort_keys=True),encoding="utf8");os.replace(tmp,path)

def _receipt(p):
    side=p.with_suffix(p.suffix+".json")
    if not p.is_file() or not side.is_file() or linked(p) or linked(side):raise ValueError("Missing GeoNames archive receipt")
    m=json.loads(side.read_text(encoding="utf8"))
    if m.get("url")!=BASE+p.name or m.get("license")!=LICENSE or p.stat().st_size!=m.get("bytes") or not re.fullmatch(r"[0-9a-f]{64}",m.get("sha256","")):
        raise ValueError("Invalid GeoNames source metadata")
    return m

def _members(p):
    expected={FILES[p.name][0]}
    if p.name=="alternateNamesV2.zip":expected.add("iso-languagecodes.txt")
    with zipfile.ZipFile(p) as z:
        if set(z.namelist())!=expected or any(i.is_dir() for i in z.infolist()):raise ValueError("Unexpected GeoNames archive layout")
        return sum(z.getinfo(k).file_size for k in expected)

def acquire(name,root=ROOT,reserve_bytes=1024**3):
    if name not in FILES:raise ValueError("Unknown GeoNames source")
    base=_safe_root(_base(root));p=base/name;part=base/(name+".download")
    if linked(p) or linked(part):raise ValueError("Linked GeoNames archive")
    if p.exists():
        m=_receipt(p)
        if _hash(p)!=m["sha256"]:raise ValueError("GeoNames cached source changed")
        _members(p);return p
    url=BASE+name;op=urllib.request.build_opener(_NoRedirect())
    with op.open(urllib.request.Request(url,method="HEAD"),timeout=120) as response:
        if response.geturl()!=url:raise ValueError("Unexpected GeoNames URL")
        size=int(response.headers["Content-Length"]);etag=response.headers.get("ETag");modified=response.headers.get("Last-Modified")
    if size<=0 or not etag:raise ValueError("GeoNames snapshot cannot be verified")
    meta={"url":url,"bytes":size,"etag":etag,"modified":modified,"license":LICENSE,"attribution":"GeoNames contributors"}
    pm=part.with_suffix(".json")
    if part.exists():
        if linked(pm) or not pm.is_file() or json.loads(pm.read_text(encoding="utf8"))!=meta:
            old=hashlib.sha256((pm.read_bytes() if pm.is_file() and not linked(pm) else b"unrecorded")).hexdigest()[:16]
            stale=base/(name+".stale-"+old)
            if stale.exists() or linked(stale) or linked(pm):raise ValueError("Conflicting previous GeoNames snapshot")
            os.replace(part,stale)
            if pm.is_file():os.replace(pm,stale.with_suffix(stale.suffix+".json"))
            _write_json(pm,meta)
    else:_write_json(pm,meta)
    n=part.stat().st_size if part.exists() else 0
    if n>size or shutil.disk_usage(base).free<reserve_bytes+size-n:raise ValueError("Insufficient space or invalid partial GeoNames archive")
    if n<size:
        headers={"If-Match":etag,"User-Agent":"Cobble offline linguistic references"}
        if n:headers["Range"]=f"bytes={n}-";headers["If-Range"]=etag
        with op.open(urllib.request.Request(url,headers=headers),timeout=120) as response:
            if response.geturl()!=url or response.headers.get("ETag")!=etag:raise ValueError("GeoNames snapshot changed")
            if n and (response.status!=206 or response.headers.get("Content-Range")!=f"bytes {n}-{size-1}/{size}"):raise ValueError("Invalid GeoNames resume response")
            with part.open("ab") as f:
                for b in iter(lambda:response.read(1024*1024),b""):
                    n+=len(b)
                    if n>size:raise ValueError("GeoNames archive exceeds declared size")
                    f.write(b)
    if n!=size:raise ValueError("Incomplete GeoNames archive")
    # Validate exact member names and CRC without extracting any path.
    expected={FILES[name][0]}|({"iso-languagecodes.txt"} if name=="alternateNamesV2.zip" else set())
    with zipfile.ZipFile(part) as z:
        if set(z.namelist())!=expected or z.testzip() is not None:raise ValueError("Corrupt or unexpected GeoNames archive")
    meta["sha256"]=_hash(part)
    _write_json(p.with_suffix(p.suffix+".json"),meta);os.replace(part,p);pm.unlink()
    return p

def _rows(p):
    member,ncols=FILES[p.name]
    _members(p)
    with zipfile.ZipFile(p) as z, z.open(member) as f:
        for line in f:
            row=line.decode("utf8").rstrip("\r\n").split("\t")
            if len(row)!=ncols or not row[0].isdigit():raise ValueError("Malformed GeoNames row")
            yield row

def _metadata(root):
    base=_base(root)
    return {"schema":SCHEMA,"sources":{n:_receipt(base/n) for n in FILES}}

def _open(root=ROOT):
    base=_base(root);p=base/"names.sqlite";db=None
    if not p.is_file() or linked(p) or linked(base):return None
    try:
        db=sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)
        db.execute("PRAGMA trusted_schema=OFF")
        meta=dict(db.execute("SELECT k,v FROM meta"))
        if meta.get("complete")=="1" and json.loads(meta["source"])==_metadata(root):
            return db
    except (OSError,ValueError,KeyError,sqlite3.Error):pass
    if db is not None:db.close()
    return None

def ready(root=ROOT):
    db=_open(root)
    if db is None:return False
    db.close();return True

def verify(root=ROOT):
    meta=_metadata(root);base=_base(root)
    for n,m in meta["sources"].items():
        if _hash(base/n)!=m["sha256"]:raise ValueError("GeoNames archive digest mismatch")
    db=_open(root)
    if db is None:raise ValueError("GeoNames index incomplete")
    with closing(db):
        counts=dict(db.execute("SELECT k,v FROM meta"))
        for table,source in (("place","allCountries.zip"),("alias","alternateNamesV2.zip")):
            if db.execute("SELECT COUNT(*) FROM "+table).fetchone()[0]!=int(counts[source]):raise ValueError("GeoNames count mismatch")
        if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("GeoNames index corrupt")
        return {"places":int(counts["allCountries.zip"]),"alternate_names":int(counts["alternateNamesV2.zip"]),"raw_codes":db.execute("SELECT COUNT(DISTINCT lang) FROM alias").fetchone()[0],"sources":meta["sources"]}

def build(root=ROOT,reserve_bytes=1024**3,progress=None):
    base=_safe_root(_base(root));final=base/"names.sqlite";stage=base/"names.sqlite.part"
    if linked(final) or linked(stage):raise ValueError("Linked GeoNames index")
    if final.exists():return verify(root)
    source=json.dumps(_metadata(root),sort_keys=True)
    for n in FILES:
        if _hash(base/n)!=_receipt(base/n)["sha256"]:raise ValueError("Unverified GeoNames source")
    fresh=not stage.exists()
    with closing(sqlite3.connect(stage)) as db, db:
        db.execute("PRAGMA synchronous=NORMAL")
        db.execute("PRAGMA temp_store=FILE")
        if fresh:
            db.executescript("""CREATE TABLE meta(k TEXT PRIMARY KEY,v TEXT NOT NULL);
             CREATE TABLE place(id INTEGER PRIMARY KEY,name TEXT,ascii TEXT,norm TEXT,ascii_norm TEXT,country TEXT,kind TEXT,pop INTEGER);
             CREATE TABLE alias(id INTEGER PRIMARY KEY,place INTEGER,lang TEXT,name TEXT,norm TEXT,preferred INTEGER,short INTEGER,colloquial INTEGER,historic INTEGER,start TEXT,end TEXT);""")
            db.executemany("INSERT INTO meta VALUES (?,?)",[("source",source),("complete","0"),*[(n,"0") for n in FILES]])
            db.commit()
        meta=dict(db.execute("SELECT k,v FROM meta"))
        if meta["source"]!=source:raise ValueError("GeoNames index source changed")
        if meta["complete"]!="1":
            for name in FILES:
                offset=int(meta[name]);batch=[];seen=0
                for seen,row in enumerate(_rows(base/name),1):
                    if seen<=offset:continue
                    if name=="allCountries.zip":
                        batch.append((int(row[0]),row[1],row[2],key(row[1]),key(row[2]),row[8],row[6]+":"+row[7],int(row[14] or 0)))
                        sql="INSERT INTO place VALUES (?,?,?,?,?,?,?,?)"
                    else:
                        batch.append((int(row[0]),int(row[1]),row[2],row[3],key(row[3]),*[int(x=="1") for x in row[4:8]],row[8],row[9]))
                        sql="INSERT INTO alias VALUES (?,?,?,?,?,?,?,?,?,?,?)"
                    if len(batch)>=BATCH:
                        if shutil.disk_usage(base).free<reserve_bytes:raise ValueError("GeoNames index paused at storage reserve")
                        db.executemany(sql,batch);db.execute("UPDATE meta SET v=? WHERE k=?",(str(seen),name));db.commit();batch=[]
                        if progress:progress(name,seen)
                if seen<offset or seen==0:raise ValueError("GeoNames count changed")
                if batch:db.executemany(sql,batch)
                db.execute("UPDATE meta SET v=? WHERE k=?",(str(seen),name));db.commit()
                if progress:progress(name,seen)
            # The source zip remains available; index only fields relevant to place-name lookup.
            for sql in ("CREATE INDEX IF NOT EXISTS place_norm ON place(norm)","CREATE INDEX IF NOT EXISTS place_ascii ON place(ascii_norm)","CREATE INDEX IF NOT EXISTS alias_norm ON alias(norm,lang,place)","CREATE INDEX IF NOT EXISTS alias_place ON alias(place,lang,preferred)"):
                if shutil.disk_usage(base).free<reserve_bytes+1024**3:raise ValueError("Insufficient space to finish GeoNames indexes")
                db.execute(sql);db.commit()
            if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("GeoNames staging index corrupt")
            db.execute("UPDATE meta SET v='1' WHERE k='complete'");db.commit()
    os.replace(stage,final);return verify(root)

def install(root=ROOT,reserve_bytes=1024**3,progress=None):
    for n in FILES:acquire(n,root,reserve_bytes)
    return build(root,reserve_bytes,progress)

def _valid_lang(lang):
    return bool(re.fullmatch(r"[a-z]{2,3}(?:[-_][a-zA-Z0-9]{2,8})?",lang or "")) and lang not in SPECIAL

def lookup(term,source_lang,target_lang,root=ROOT,limit=5):
    """Return exact matches and same-entity variants; no fuzzy relabeling."""
    if not term or not _valid_lang(target_lang):return []
    db=_open(root)
    if db is None:return []
    norm=key(term);limit=max(1,min(int(limit),10))
    with closing(db):
        # Rows without a natural language still establish a place identity
        # when the canonical form is identical.
        ids=set()
        for sql,args in (
            ("SELECT id FROM place WHERE norm=? OR ascii_norm=? LIMIT 51",(norm,norm)),
            ("SELECT place FROM alias WHERE norm=? AND lang=? LIMIT 51",(norm,source_lang)) if source_lang else ("SELECT place FROM alias WHERE norm=? LIMIT 51",(norm,)),
        ):
            ids.update(x[0] for x in db.execute(sql,args))
        if len(ids)>50:return []
        out=[]
        source=_metadata(root)["sources"]["alternateNamesV2.zip"]
        for pid in ids:
            p=db.execute("SELECT name,country,kind,pop FROM place WHERE id=?",(pid,)).fetchone()
            if not p:continue
            variants=[{"name":n,"preferred":bool(pr),"historic":bool(hi),"colloquial":bool(co),"from":f,"to":t}
                      for n,pr,hi,co,f,t in db.execute("SELECT name,preferred,historic,colloquial,start,end FROM alias WHERE place=? AND lang=? ORDER BY historic,preferred DESC,short,colloquial LIMIT 8",(pid,target_lang))]
            if variants:out.append({"id":pid,"place":p[0],"country":p[1],"kind":p[2],"population":p[3],"variants":variants,"source":SOURCE,"license":LICENSE,"revision":source.get("modified")})
        return sorted(out,key=lambda x:(-x["population"],x["id"]))[:limit]

def translation_hint(source_lang,target_lang,text,root=ROOT,max_chars=700):
    if max_chars<150 or not _valid_lang(source_lang) or not _valid_lang(target_lang) or source_lang==target_lang:return ""
    # Only capitalized candidate spans; contextual ordinary words must not
    # be automatically translated as place names. Uncased scripts use explicit lookup.
    terms=list(dict.fromkeys(re.findall(r"(?<!\w)[A-ZÀ-ÖØ-Þ][\w’'-]+(?:\s+[A-ZÀ-ÖØ-Þ][\w’'-]+){0,2}",text)))[:10]
    if not terms:return ""
    prefix=" GeoNames exact geographic name candidates (not proof of place identity; never replace ordinary words): "
    result=[]
    for term in terms:
        hits=lookup(term,source_lang,target_lang,root,limit=2)
        if hits:
            compact=[{"id":h["id"],"place":h["place"],"country":h["country"],"variants":h["variants"][:2]} for h in hits]
            row={"source_form":term,"candidates":compact}
            if len(prefix+json.dumps(result+[row],ensure_ascii=False))<=max_chars:result.append(row)
    return prefix+json.dumps(result,ensure_ascii=False)+". " if result else ""
