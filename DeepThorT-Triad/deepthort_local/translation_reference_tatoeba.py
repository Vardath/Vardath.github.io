"""Complete pinned Tatoeba archives with offline linked, attributed examples."""
from contextlib import closing
from pathlib import Path
from functools import lru_cache
import json
import os
import re
import shutil
import sqlite3
import tarfile
import urllib.request

from .translation_reference_db import ROOT, _safe_root, _verified, _NoRedirect, linked
from .translation_reference_parallel import _normal, _tokens

MANIFEST=Path(__file__).with_name("translation_reference_tatoeba_manifest.json")
ORDER=("sentences_detailed","links","tags","sentences_CC0")
BATCH=25000
SCHEMA=1
# ISO 639-1 to Tatoeba's ISO 639-3 codes. Unlisted three-letter codes pass through.
# Additional language codes are resolved from the installed dictionary catalogue.
CODES=dict(item.split(":") for item in """aa:aar ab:abk af:afr ak:aka am:amh ar:ara as:asm av:ava ay:aym az:aze ba:bak be:bel bg:bul bh:bih bi:bis bm:bam bn:ben bo:bod br:bre bs:bos ca:cat ce:che ch:cha co:cos cr:cre cs:ces cu:chu cv:chv cy:cym da:dan de:deu dv:div dz:dzo ee:ewe el:ell en:eng eo:epo es:spa et:est eu:eus fa:pes ff:ful fi:fin fj:fij fo:fao fr:fra fy:fry ga:gle gd:gla gl:glg gn:grn gu:guj gv:glv ha:hau he:heb hi:hin ho:hmo hr:hrv ht:hat hu:hun hy:hye hz:her ia:ina id:ind ie:ile ig:ibo ii:iii ik:ipk io:ido is:isl it:ita iu:iku ja:jpn jv:jav ka:kat kg:kon ki:kik kj:kua kk:kaz kl:kal km:khm kn:kan ko:kor kr:kau ks:kas ku:kur kv:kom kw:cor ky:kir la:lat lb:ltz lg:lug li:lim ln:lin lo:lao lt:lit lu:lub lv:lav mg:mlg mh:mah mi:mri mk:mkd ml:mal mn:mon mr:mar ms:msa mt:mlt my:mya na:nau nb:nob nd:nde ne:nep ng:ndo nl:nld nn:nno no:nor nr:nbl nv:nav ny:nya oc:oci oj:oji om:orm or:ori os:oss pa:pan pi:pli pl:pol ps:pus pt:por qu:que rm:roh rn:run ro:ron ru:rus rw:kin sa:san sc:srd sd:snd se:sme sg:sag si:sin sk:slk sl:slv sm:smo sn:sna so:som sq:sqi sr:srp ss:ssw st:sot su:sun sv:swe sw:swh ta:tam te:tel tg:tgk th:tha ti:tir tk:tuk tl:tgl tn:tsn to:ton tr:tur ts:tso tt:tat tw:twi ty:tah ug:uig uk:ukr ur:urd uz:uzb ve:ven vi:vie vo:vol wa:wln wo:wol xh:xho yi:yid yo:yor za:zha zh:cmn zu:zul""".split())

@lru_cache(maxsize=1)
def sources():
    data=json.loads(MANIFEST.read_text(encoding="utf8"))
    if set(data)!=set(ORDER):raise ValueError("Invalid Tatoeba manifest")
    for n,meta in data.items():
        if meta["url"]!=f"https://downloads.tatoeba.org/exports/{n}.tar.bz2" or not re.fullmatch("[0-9a-f]{64}",meta["sha256"]) or meta["bytes"]<=0:
            raise ValueError("Invalid Tatoeba source")
        if len(meta["members"])!=1 or any(v<=0 for v in meta["members"].values()):raise ValueError("Invalid row counts")
    return data

def _root(root):return Path(root)/"tatoeba-complete"
def _source(root,name):return _root(root)/(name+".tar.bz2")
def _meta():return json.dumps({"schema":SCHEMA,"sources":sources()},sort_keys=True)

def acquire(name,root=ROOT,reserve_bytes=1024**3):
    target=_source(root,name);_safe_root(target.parent);spec=sources()[name]
    if _verified(target,spec):return target
    part=target.with_suffix(".part")
    if target.exists() or linked(target) or linked(part):raise ValueError("Tatoeba archive collision")
    n=part.stat().st_size if part.is_file() else 0
    if n>spec["bytes"] or shutil.disk_usage(target.parent).free<reserve_bytes+spec["bytes"]-n:raise ValueError("Insufficient storage or invalid partial archive")
    if n<spec["bytes"]:
        headers={"User-Agent":"Cobble offline linguistic references"}
        if n:headers["Range"]=f"bytes={n}-"
        req=urllib.request.Request(spec["url"],headers=headers)
        with urllib.request.build_opener(_NoRedirect()).open(req,timeout=120) as response:
            if response.geturl()!=spec["url"]:raise ValueError("Unexpected Tatoeba archive URL")
            if n and (response.status!=206 or response.headers.get("Content-Range")!=f"bytes {n}-{spec['bytes']-1}/{spec['bytes']}"):raise ValueError("Publisher did not support requested resume")
            with part.open("ab") as out:
                for b in iter(lambda:response.read(1024*1024),b""):
                    n+=len(b)
                    if n>spec["bytes"]:raise ValueError("Archive larger than expected")
                    out.write(b)
    if not _verified(part,spec):raise ValueError("Tatoeba archive digest mismatch")
    os.replace(part,target)
    return target

def _rows(name,root):
    spec=sources()[name]
    p=_source(root,name)
    if not _verified(p,spec):raise ValueError("Tatoeba source unavailable or altered")
    seen=set()
    with tarfile.open(p,mode="r|bz2") as tar:
        for item in tar:
            if not item.isfile():raise ValueError("Unexpected Tatoeba archive member")
            if item.name not in spec["members"] or item.name in seen:raise ValueError("Unexpected Tatoeba member")
            seen.add(item.name);n=0
            for line in tar.extractfile(item):
                cols=line.decode("utf8").rstrip("\r\n").split("\t")
                if len(cols)<2 or not cols[0].isdigit():raise ValueError("Invalid Tatoeba row")
                n+=1
                yield cols
            if n!=spec["members"][item.name]:raise ValueError("Tatoeba row count mismatch")
    if seen!=set(spec["members"]):raise ValueError("Missing Tatoeba member")

def _open(root=ROOT):
    p=_root(root)/"corpus.sqlite"
    if not p.is_file() or linked(p) or linked(p.parent):return None
    db=None
    try:
        db=sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)
        db.execute("PRAGMA trusted_schema=OFF")
        meta=dict(db.execute("SELECT k,v FROM meta"))
        if meta.get("source")==_meta() and meta.get("complete")=="1":return db
    except (OSError,sqlite3.Error,ValueError):pass
    if db is not None:db.close()
    return None

def build(root=ROOT,reserve_bytes=1024**3,progress=None):
    base=_safe_root(_root(root));final=base/"corpus.sqlite";stage=base/"corpus.sqlite.part"
    if linked(final) or linked(stage):raise ValueError("Linked Tatoeba index refused")
    if final.exists():return verify(root)
    fresh=not stage.exists()
    with closing(sqlite3.connect(stage)) as db,db:
        db.execute("PRAGMA synchronous=NORMAL")
        if fresh:
            db.executescript("""CREATE TABLE meta(k TEXT PRIMARY KEY,v TEXT NOT NULL);
                CREATE TABLE sentence(id INTEGER PRIMARY KEY,lang TEXT NOT NULL,text TEXT NOT NULL,author TEXT NOT NULL,added TEXT NOT NULL,modified TEXT NOT NULL);
                CREATE TABLE link(src INTEGER NOT NULL,dst INTEGER NOT NULL,PRIMARY KEY(src,dst)) WITHOUT ROWID;
                CREATE TABLE tag(id INTEGER NOT NULL,tag TEXT NOT NULL,PRIMARY KEY(id,tag)) WITHOUT ROWID;
                CREATE TABLE cc0(id INTEGER PRIMARY KEY,lang TEXT NOT NULL,text TEXT NOT NULL,added TEXT NOT NULL);
                CREATE VIRTUAL TABLE search USING fts5(text,content='sentence',content_rowid='id',tokenize='unicode61 remove_diacritics 0');""")
            db.execute("INSERT INTO meta VALUES('source',?)",(_meta(),));db.commit()
        state=dict(db.execute("SELECT k,v FROM meta"))
        if state.get("source")!=_meta():raise ValueError("Tatoeba staging version mismatch")
        for name in ORDER:
            count=int(state.get(name,"0"));total=sum(sources()[name]["members"].values())
            if count==total:continue
            batch=[]
            def flush(n):
                if name=="sentences_detailed":
                    db.executemany("INSERT INTO sentence VALUES(?,?,?,?,?,?)",batch)
                    db.executemany("INSERT INTO search(rowid,text) VALUES(?,?)",((r[0],r[2]) for r in batch))
                elif name=="links":db.executemany("INSERT OR IGNORE INTO link VALUES(?,?)",batch)
                elif name=="tags":db.executemany("INSERT OR IGNORE INTO tag VALUES(?,?)",batch)
                else:db.executemany("INSERT INTO cc0 VALUES(?,?,?,?)",batch)
                db.execute("INSERT OR REPLACE INTO meta VALUES(?,?)",(name,str(n)));db.commit();batch.clear()
                if progress:progress(name,n)
                if shutil.disk_usage(base).free<reserve_bytes:raise OSError("Tatoeba storage reserve reached; progress retained")
            for n,row in enumerate(_rows(name,root),1):
                if n<=count:continue
                if name=="sentences_detailed":
                    if len(row)!=6:raise ValueError("Unexpected detailed sentence fields")
                    batch.append((int(row[0]),*row[1:]))
                elif name=="links":
                    if len(row)!=2 or not row[1].isdigit():raise ValueError("Invalid sentence link")
                    batch.append((int(row[0]),int(row[1])))
                elif name=="tags":
                    if len(row)!=2:raise ValueError("Invalid tag")
                    batch.append((int(row[0]),row[1]))
                else:
                    if len(row)!=4:raise ValueError("Invalid CC0 record")
                    batch.append((int(row[0]),row[1],row[2],row[3]))
                if len(batch)>=BATCH and n<total:flush(n)
            if n!=total:raise ValueError("Tatoeba source record mismatch")
            flush(n)
        db.execute("INSERT OR REPLACE INTO meta VALUES('complete','1')");db.commit()
        if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Tatoeba index corrupt")
    os.replace(stage,final)
    return verify(root)

def verify(root=ROOT):
    for name,spec in sources().items():
        if not _verified(_source(root,name),spec):raise ValueError("Tatoeba source unavailable")
    db=_open(root)
    if db is None:raise ValueError("Incomplete Tatoeba index")
    with closing(db):
        state=dict(db.execute("SELECT k,v FROM meta"))
        for name,spec in sources().items():
            if int(state.get(name,"0"))!=sum(spec["members"].values()):raise ValueError("Tatoeba import incomplete")
        if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Tatoeba index corrupt")
        for name,table in (("sentences_detailed","sentence"),("sentences_CC0","cc0")):
            if db.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0]!=sum(sources()[name]["members"].values()):raise ValueError("Tatoeba data count mismatch")
        return {name:int(state[name]) for name in ORDER}

def install_all(root=ROOT,reserve_bytes=1024**3,progress=None):
    for name in ORDER:acquire(name,root,reserve_bytes)
    return build(root,reserve_bytes,progress)

def ready(root=ROOT):
    if not all(_source(root,n).is_file() and not linked(_source(root,n)) for n in ORDER):return False
    db=_open(root)
    if db is None:return False
    db.close();return True

def examples(source_code,target_code,source,root=ROOT,limit=3):
    a,b=CODES.get(source_code,source_code),CODES.get(target_code,target_code)
    if not a or not b or a==b:return []
    words=sorted(_tokens(source[:1200],source_code),key=lambda w:(-len(w),w))[:8]
    if len(words)<2:return []
    db=_open(root)
    if db is None:return []
    result=[]
    try:
        # FTS literal quoted tokens, never raw user-supplied FTS operators.
        quoted=['"'+w.replace('"','""')+'"' for w in words]
        query=" OR ".join(quoted)
        # Bounded relevance candidates; only direct contributor-linked pairs.
        for sid,txt,author in db.execute("SELECT s.id,s.text,s.author FROM search JOIN sentence s ON s.id=search.rowid WHERE search MATCH ? AND s.lang=? AND EXISTS (SELECT 1 FROM link l JOIN sentence tr ON tr.id=l.dst WHERE l.src=s.id AND tr.lang=?) ORDER BY rank LIMIT 300",(query,a,b)):
            t=_tokens(txt,source_code)
            if len(t&set(words))<2 or _normal(txt)==_normal(source) or len(txt)>300:continue
            for tid,tr,ta in db.execute("SELECT s.id,s.text,s.author FROM link l JOIN sentence s ON s.id=l.dst WHERE l.src=? AND s.lang=? LIMIT 3",(sid,b)):
                if len(tr)>300:continue
                result.append({"source":txt,"target":tr,"source_id":sid,"target_id":tid,"source_author":author,"target_author":ta,"license":"CC BY 2.0 FR","provenance":"https://tatoeba.org/en/sentences/show/"+str(sid)})
                if len(result)>=min(5,limit):return result
    except (sqlite3.Error,OSError,ValueError):return []
    finally:db.close()
    return result
