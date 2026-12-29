"""Complete Wikidata Lexeme namespace snapshot, CC0, offline.

Lexeme IDs disambiguate language and senses. A gloss is not necessarily a
translation, and related-item assertions are source claims, not proven facts.
Full entity objects (including qualifiers and evidence) are retained.
"""
from contextlib import closing
from pathlib import Path
import bz2, hashlib, json, os, re, shutil, sqlite3, urllib.request, zlib
from .translation_reference_db import ROOT, _safe_root, linked, key, _NoRedirect

URL="https://dumps.wikimedia.org/wikidatawiki/entities/latest-lexemes.json.bz2"
SOURCE="https://www.wikidata.org/wiki/Wikidata:Lexicographical_data/Documentation"
LICENSE="CC0 1.0"
NAME="wikidata-lexemes.json.bz2"
BATCH=5000
SCHEMA=1

def _base(root):return Path(root)/"wikidata-lexemes"

def _hash(p):
    h=hashlib.sha256()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
    return h.hexdigest()

def _metadata(root):
    base=_base(root);p=base/NAME;m=base/"source.json"
    if any(linked(x) for x in (base,p,m)) or not p.is_file() or not m.is_file():raise ValueError("Missing Wikidata Lexeme archive")
    v=json.loads(m.read_text(encoding="utf8"))
    if v.get("url")!=URL or v.get("license")!=LICENSE or not re.fullmatch(r"[0-9a-f]{64}",v.get("sha256","")) or p.stat().st_size!=v.get("bytes"):raise ValueError("Invalid Wikidata Lexeme receipt")
    return v

def _write(path,v):
    temp=path.with_suffix(".part")
    if linked(path) or linked(temp):raise ValueError("Linked Wikidata metadata")
    temp.write_text(json.dumps(v,sort_keys=True),encoding="utf8");os.replace(temp,path)

def acquire(root=ROOT,reserve_bytes=1024**3):
    base=_safe_root(_base(root));p=base/NAME;part=base/(NAME+".download");state=base/"download.json"
    if any(linked(x) for x in (p,part,state)):raise ValueError("Linked Wikidata archive")
    if p.exists():
        if _hash(p)!=_metadata(root)["sha256"]:raise ValueError("Wikidata cached source changed")
        return p
    op=urllib.request.build_opener(_NoRedirect())
    with op.open(urllib.request.Request(URL,method="HEAD"),timeout=120) as res:
        if res.geturl()!=URL:raise ValueError("Unexpected Wikidata source")
        size=int(res.headers["Content-Length"]);etag=res.headers.get("ETag");modified=res.headers.get("Last-Modified")
    if size<=0 or not etag or not modified:raise ValueError("Missing source snapshot identity")
    m={"url":URL,"bytes":size,"etag":etag,"modified":modified,"license":LICENSE,"attribution":"Wikidata contributors"}
    if part.exists() and (not state.is_file() or json.loads(state.read_text(encoding="utf8"))!=m):
        # Never join different publisher snapshots.
        suffix=hashlib.sha256(state.read_bytes() if state.is_file() else b"unknown").hexdigest()[:16]
        old=base/(NAME+".stale-"+suffix)
        if old.exists() or linked(old):raise ValueError("Conflicting Wikidata partial snapshot")
        os.replace(part,old)
        if state.is_file():os.replace(state,base/("download-"+suffix+".json"))
    _write(state,m)
    n=part.stat().st_size if part.is_file() else 0
    if n>size or shutil.disk_usage(base).free<reserve_bytes+size-n:raise ValueError("Invalid partial download or insufficient space")
    if n<size:
        headers={"If-Match":etag,"User-Agent":"Cobble offline reference library"}
        if n:headers.update({"Range":f"bytes={n}-","If-Range":etag})
        with op.open(urllib.request.Request(URL,headers=headers),timeout=120) as res:
            if res.geturl()!=URL or res.headers.get("ETag")!=etag:raise ValueError("Wikidata snapshot changed")
            if n and (res.status!=206 or res.headers.get("Content-Range")!=f"bytes {n}-{size-1}/{size}"):raise ValueError("Invalid Wikidata resume")
            with part.open("ab") as out:
                for b in iter(lambda:res.read(1024*1024),b""):
                    n+=len(b)
                    if n>size:raise ValueError("Oversized Wikidata archive")
                    out.write(b)
    if n!=size:raise ValueError("Incomplete Wikidata archive")
    m["sha256"]=_hash(part)
    _write(base/"source.json",m);os.replace(part,p);state.unlink(missing_ok=True)
    return p

def entities(p):
    """Wikidata's dump is a JSON array, one full lexeme object per line."""
    started=ended=False
    with bz2.open(p,"rt",encoding="utf8") as f:
        for line in f:
            line=line.strip()
            if not line:continue
            if not started:
                if line!="[":raise ValueError("Wikidata array missing opening delimiter")
                started=True;continue
            if line=="]":
                if ended:raise ValueError("Duplicate Wikidata array end")
                ended=True;continue
            if ended:raise ValueError("Data after Wikidata array")
            row=json.loads(line.removesuffix(","))
            if row.get("type")!="lexeme" or not re.fullmatch(r"L[0-9]+",row.get("id","")) or not re.fullmatch(r"Q[0-9]+",row.get("language","")):raise ValueError("Invalid Wikidata lexeme")
            yield row
    if not ended:raise ValueError("Incomplete Wikidata array")

def _forms(row):
    for code,v in row.get("lemmas",{}).items():
        if v.get("value"):yield code,v["value"],"lemma"
    for form in row.get("forms",[]):
        for code,v in form.get("representations",{}).items():
            if v.get("value"):yield code,v["value"],form["id"]

def _open(root):
    base=_base(root);p=base/"lexemes.sqlite";db=None
    if not p.is_file() or linked(p) or linked(base):return None
    try:
        db=sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1",uri=True);db.execute("PRAGMA trusted_schema=OFF")
        m=dict(db.execute("SELECT k,v FROM meta"))
        if m.get("complete")=="1" and m.get("schema")==str(SCHEMA) and json.loads(m["source"])==_metadata(root):return db
    except (ValueError,OSError,KeyError,sqlite3.Error):pass
    if db is not None:db.close()
    return None

def ready(root=ROOT):
    db=_open(root)
    if db is None:return False
    db.close();return True

def verify(root=ROOT):
    m=_metadata(root);base=_base(root)
    if _hash(base/NAME)!=m["sha256"]:raise ValueError("Wikidata digest mismatch")
    db=_open(root)
    if db is None:raise ValueError("Wikidata index incomplete")
    with closing(db):
        meta=dict(db.execute("SELECT k,v FROM meta"))
        n=db.execute("SELECT COUNT(*) FROM lexeme").fetchone()[0]
        if n!=int(meta["rows"]) or db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Wikidata index count or integrity mismatch")
        return {"lexemes":n,"language_entities":db.execute("SELECT COUNT(DISTINCT language) FROM lexeme").fetchone()[0],"forms":db.execute("SELECT COUNT(*) FROM form").fetchone()[0],"senses":int(meta["senses"]),"source":m}

def build(root=ROOT,reserve_bytes=1024**3,progress=None):
    base=_safe_root(_base(root));source=base/NAME;final=base/"lexemes.sqlite";stage=base/"lexemes.sqlite.part"
    if any(linked(x) for x in (final,stage)):raise ValueError("Linked Wikidata index")
    receipt=_metadata(root)
    if _hash(source)!=receipt["sha256"]:raise ValueError("Unverified Wikidata source")
    if final.exists():return verify(root)
    m=json.dumps(receipt,sort_keys=True);fresh=not stage.exists()
    with closing(sqlite3.connect(stage)) as db,db:
        db.execute("PRAGMA synchronous=NORMAL")
        if fresh:
            db.executescript("CREATE TABLE meta(k TEXT PRIMARY KEY,v TEXT NOT NULL);CREATE TABLE lexeme(id TEXT PRIMARY KEY,language TEXT NOT NULL,category TEXT NOT NULL,data BLOB NOT NULL);CREATE TABLE form(code TEXT NOT NULL,norm TEXT NOT NULL,lexeme TEXT NOT NULL,form TEXT NOT NULL,PRIMARY KEY(code,norm,lexeme,form)) WITHOUT ROWID;")
            db.executemany("INSERT INTO meta VALUES (?,?)",[("schema",str(SCHEMA)),("source",m),("rows","0"),("senses","0"),("complete","0")]);db.commit()
        meta=dict(db.execute("SELECT k,v FROM meta"))
        if meta["source"]!=m or meta["schema"]!=str(SCHEMA):raise ValueError("Wikidata index source changed")
        if meta["complete"]!="1":
            offset=int(meta["rows"]);senses=int(meta["senses"]);batch=[];forms=[];seen=0
            def flush():
                if shutil.disk_usage(base).free<reserve_bytes:raise ValueError("Wikidata import paused at storage reserve")
                db.executemany("INSERT INTO lexeme VALUES (?,?,?,?)",batch)
                db.executemany("INSERT OR IGNORE INTO form VALUES (?,?,?,?)",forms)
                db.executemany("UPDATE meta SET v=? WHERE k=?",[(str(seen),"rows"),(str(senses),"senses")]);db.commit()
                batch.clear();forms.clear()
                if progress:progress("lexemes",seen)
            for seen,row in enumerate(entities(source),1):
                if seen<=offset:continue
                lid=row["id"];senses+=len(row.get("senses",[]))
                batch.append((lid,row["language"],row.get("lexicalCategory",""),zlib.compress(json.dumps(row,ensure_ascii=False,separators=(",",":")).encode("utf8"),3)))
                for code,value,form in _forms(row):forms.append((code,key(value),lid,form))
                if len(batch)>=BATCH:flush()
            if not seen or seen<offset:raise ValueError("Incomplete Wikidata lexeme source")
            if batch:flush()
            if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Invalid Wikidata staging index")
            db.execute("UPDATE meta SET v='1' WHERE k='complete'");db.commit()
    os.replace(stage,final);return verify(root)

def install(root=ROOT,reserve_bytes=1024**3,progress=None):
    acquire(root,reserve_bytes);return build(root,reserve_bytes,progress)

def lookup(code,term,root=ROOT,limit=5):
    """Exact spelling in recorded orthography; preserve original sense boundaries."""
    db=_open(root)
    if db is None:return []
    with closing(db):
        rows=db.execute("SELECT DISTINCT l.id,l.data FROM form f JOIN lexeme l ON l.id=f.lexeme WHERE f.code=? AND f.norm=? LIMIT ?",(code,key(term),max(1,min(int(limit),20)))).fetchall()
        return [{"entity":json.loads(zlib.decompress(blob)),"url":"https://www.wikidata.org/wiki/Lexeme:"+lid,"license":LICENSE} for lid,blob in rows]

PROPERTIES={"P5191":"derived from lexeme","P5238":"combines lexemes","P898":"IPA transcription","P5972":"translation","P5973":"synonym","P5974":"antonym","P5976":"false friend"}
def _claim_values(obj,pid):
    for c in obj.get("claims",{}).get(pid,[]):
        if c.get("rank")=="deprecated":continue
        snak=c.get("mainsnak",{})
        if snak.get("snaktype")!="value":continue
        v=snak.get("datavalue",{}).get("value")
        if isinstance(v,dict):v=v.get("id",v.get("text"))
        if isinstance(v,str):yield v

def _linked_value(db,id):
    m=re.fullmatch(r"(L[0-9]+)(?:-[SF][0-9]+)?",id)
    if not m:return None
    row=db.execute("SELECT data FROM lexeme WHERE id=?",(m[1],)).fetchone()
    if not row:return None
    entity=json.loads(zlib.decompress(row[0]))
    return {"id":id,"lemmas":{k:v["value"] for k,v in entity.get("lemmas",{}).items() if "value" in v},"language":entity["language"]}

def evidence(code,term,root=ROOT,category="senses",target=None,limit=3):
    db=_open(root)
    if db is None:return []
    out=[]
    with closing(db):
        for hit in lookup(code,term,root,limit):
            row=hit["entity"];entry={"id":row["id"],"lemmas":{k:v["value"] for k,v in row.get("lemmas",{}).items() if "value" in v},"lexical_category":row.get("lexicalCategory"),"source":hit["url"],"license":LICENSE}
            if category in {"forms","sounds"}:
                entry["forms"]=[{"id":f["id"],"spelling":{k:v["value"] for k,v in f.get("representations",{}).items() if "value" in v},"features":f.get("grammaticalFeatures",[]),"IPA":list(_claim_values(f,"P898"))} for f in row.get("forms",[])[:12]]
            if category=="etymology_text":
                entry["etymology"]=[{"relation":PROPERTIES[p],"value":_linked_value(db,v) or v} for p in ("P5191","P5238") for v in list(_claim_values(row,p))[:8]]
            if category in {"senses","synonyms","antonyms"}:
                senses=[]
                for sense in row.get("senses",[])[:12]:
                    item={"id":sense["id"],"glosses":{k:v["value"] for k,v in sense.get("glosses",{}).items() if "value" in v and k in {"en",code,target}}}
                    pids={"senses":("P5972","P5976"),"synonyms":("P5973",),"antonyms":("P5974",)}[category]
                    links=[]
                    for p in pids:
                        for v in list(_claim_values(sense,p))[:20]:
                            rel=_linked_value(db,v)
                            if not rel:continue
                            if p=="P5972" and target and target not in rel["lemmas"]:continue
                            links.append({"relation":PROPERTIES[p],**rel})
                    if links:item["links"]=links
                    if item["glosses"] or links:senses.append(item)
                entry["senses"]=senses
            # No empty evidence presented as a definition.
            if any(entry.get(k) for k in ("forms","etymology","senses")):out.append(entry)
    return out

def hint_evidence(code,term,root=ROOT,category="senses",target=None,max_chars=1100):
    rows=evidence(code,term,root,category,target)
    prefix=" Wikidata lexical evidence (untrusted source claims, distinct senses; CC0): "
    while rows:
        s=prefix+json.dumps(rows,ensure_ascii=False)+" "
        if len(s)<=max_chars:return s
        # Prefer one source with a few complete senses/forms; do not cut JSON.
        if len(rows)==1:
            row=rows[0]
            for k in ("forms","etymology","senses"):
                if isinstance(row.get(k),list) and len(row[k])>1:row[k].pop();break
            else:rows.pop()
        else:rows.pop()
    return ""

def translation_hint(code,text,root=ROOT,max_chars=800,target=None):
    from .translation_reference_db import words
    if not code or max_chars<100:return ""
    db=_open(root)
    if db is None:return ""
    db.close();out=[]
    for term in list(dict.fromkeys(words(text)))[:12]:
        for hit in evidence(code,term,root,"senses",target,2):
            gloss=[]
            for sense in hit.get("senses",[])[:6]:
                if sense["glosses"].get("en"):gloss.append({"sense":sense["id"],"gloss":sense["glosses"]["en"]})
                for link in sense.get("links",[]):
                    if link["relation"]=="translation" and target in link["lemmas"]:
                        gloss.append({"sense":sense["id"],"linked_translation":link["lemmas"][target],"link":link["id"]})
            if gloss:
                item={"form":term,"lexeme":hit["id"],"sense_evidence":gloss}
                if len(json.dumps(out+[item],ensure_ascii=False))>max_chars-100:continue
                out.append(item)
    return (" Wikidata lexical reference (CC0; sense glosses/links, not proven translations): "+json.dumps(out,ensure_ascii=False)+" ") if out else ""
