"""Unicode 17 character metadata and documented Han readings; no invented meanings."""
from contextlib import closing
import json,os,sqlite3,tempfile,urllib.request,zipfile,unicodedata
from pathlib import Path
from .translation_reference_db import ROOT,_verified,_NoRedirect,_safe_root,linked
BASE="https://www.unicode.org/Public/17.0.0/ucd/"
FILES={
"Unihan.zip":(8518517,"f7a48b2b545acfaa77b2d607ae28747404ce02baefee16396c5d2d7a8ef34b5e"),
"Scripts.txt":(192460,"9f5e50d3abaee7d6ce09480f325c706f485ae3240912527e651954d2d6b035bf"),
"UnicodeData.txt":(2198209,"2e1efc1dcb59c575eedf5ccae60f95229f706ee6d031835247d843c11d96470c"),
"LICENSE.txt":(1995,"e7a93b009565cfce55919a381437ac4db883e9da2126fa28b91d12732bc53d96"),
}
LICENSE="Unicode License V3; Copyright © 1991–2026 Unicode, Inc.; https://www.unicode.org/license.txt"
META=json.dumps({"version":"17.0.0","sources":FILES,"license":LICENSE},sort_keys=True)
def _spec(n):
    size,digest=FILES[n];return {"bytes":size,"sha256":digest}
def acquire(root=ROOT):
    d=_safe_root(_safe_root(root)/"unicode17")
    for n in FILES:
        p=d/n;url="https://www.unicode.org/license.txt" if n=="LICENSE.txt" else BASE+n
        if _verified(p,_spec(n)):continue
        if p.exists() or p.is_symlink():raise ValueError("Unicode source mismatch")
        stage=None
        try:
            with tempfile.NamedTemporaryFile(dir=d,delete=False) as out:
                stage=Path(out.name);size=0
                with urllib.request.build_opener(_NoRedirect()).open(urllib.request.Request(url,headers={"User-Agent":"Cobble reference library"}),timeout=90) as f:
                    if f.geturl()!=url:raise ValueError("Unexpected Unicode URL")
                    for b in iter(lambda:f.read(1024*1024),b""):
                        size+=len(b)
                        if size>FILES[n][0]:raise ValueError("Unicode source exceeds pin")
                        out.write(b)
            if not _verified(stage,_spec(n)):raise ValueError("Unicode source digest mismatch")
            if p.exists() or p.is_symlink():raise ValueError("Unicode source collision")
            os.replace(stage,p)
        finally:
            if stage is not None:stage.unlink(missing_ok=True)
    return d
def build(directory,root=ROOT):
    d=Path(directory);root=_safe_root(root);p=root/"unicode17.sqlite"
    if any(not _verified(d/n,_spec(n)) for n in FILES):raise ValueError("Unicode source verification failed")
    if p.exists() or p.is_symlink():return verify(root,d)
    with tempfile.NamedTemporaryFile(dir=root,delete=False) as out:stage=Path(out.name)
    try:
        with closing(sqlite3.connect(stage)) as db, db:
            db.executescript("CREATE TABLE meta(v TEXT NOT NULL); CREATE TABLE script(lo INTEGER PRIMARY KEY,hi INTEGER,name TEXT); CREATE TABLE character(lo INTEGER PRIMARY KEY,hi INTEGER,name TEXT,category TEXT); CREATE TABLE han(cp INTEGER,property TEXT,value TEXT,PRIMARY KEY(cp,property)) WITHOUT ROWID;")
            for line in (d/"Scripts.txt").read_text("utf8").splitlines():
                row=line.split("#")[0].strip()
                if not row:continue
                span,name=map(str.strip,row.split(";"));a,_,b=span.partition("..")
                db.execute("INSERT INTO script VALUES(?,?,?)",(int(a,16),int(b or a,16),name))
            first=None
            for line in (d/"UnicodeData.txt").read_text("utf8").splitlines():
                f=line.split(";");cp=int(f[0],16);name=f[1];category=f[2]
                if name.endswith(", First>"):first=(cp,name.removesuffix(", First>"),category);continue
                if name.endswith(", Last>") and first:
                    db.execute("INSERT INTO character VALUES(?,?,?,?)",(first[0],cp,first[1]+">",first[2]));first=None;continue
                db.execute("INSERT INTO character VALUES(?,?,?,?)",(cp,cp,name,category))
            with zipfile.ZipFile(d/"Unihan.zip") as z:
                for n in ("Unihan_Readings.txt","Unihan_Variants.txt","Unihan_NumericValues.txt"):
                    info=z.getinfo(n)
                    if info.file_size>20*1024**2:raise ValueError("Unexpected Unihan member size")
                    with z.open(info) as f:
                        for line in f:
                            s=line.decode("utf8").strip()
                            if not s or s.startswith("#"):continue
                            c,k,v=s.split("\t",2)
                            db.execute("INSERT OR REPLACE INTO han VALUES(?,?,?)",(int(c[2:],16),k,v))
            db.execute("INSERT INTO meta VALUES(?)",(META,));db.commit()
            if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Unicode index integrity check failed")
        if p.exists() or p.is_symlink():raise ValueError("Unicode index collision")
        os.replace(stage,p);return verify(root,d)
    finally:stage.unlink(missing_ok=True)
def _open(root):
    p=Path(root)/"unicode17.sqlite"
    if not p.is_file() or linked(p) or linked(Path(root)) or linked(Path(root).parent):return None
    db=sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1",uri=True);db.execute("PRAGMA trusted_schema=OFF")
    if db.execute("SELECT v FROM meta").fetchone()[0]!=META:db.close();return None
    return db
def verify(root=ROOT,directory=None):
    d=Path(directory) if directory else Path(root)/"unicode17"
    if any(not _verified(d/n,_spec(n)) for n in FILES):raise ValueError("Unicode source verification failed")
    db=_open(root)
    if db is None:raise ValueError("Unicode index missing")
    try:
        if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Unicode index damaged")
        return {"scripts":db.execute("SELECT COUNT(DISTINCT name) FROM script").fetchone()[0],"han_characters":db.execute("SELECT COUNT(DISTINCT cp) FROM han").fetchone()[0],"han_properties":db.execute("SELECT COUNT(*) FROM han").fetchone()[0]}
    finally:db.close()
def lookup(text,root=ROOT):
    if not isinstance(text,str) or len(text)>8:return []
    db=None
    try:
        db=_open(root);result=[]
        for c in text:
            cp=ord(c);row={"character":c,"codepoint":"U+%04X"%cp,"name":unicodedata.name(c,"UNASSIGNED"),"category":unicodedata.category(c)}
            if db is not None:
                char=db.execute("SELECT name,category FROM character WHERE lo<=? AND hi>=? ORDER BY lo DESC LIMIT 1",(cp,cp)).fetchone()
                script=db.execute("SELECT name FROM script WHERE lo<=? AND hi>=? ORDER BY lo DESC LIMIT 1",(cp,cp)).fetchone()
                if char:row.update(name=char[0] if row["name"]=="UNASSIGNED" else row["name"],category=char[1])
                if script:row["script"]=script[0]
                han=dict(db.execute("SELECT property,value FROM han WHERE cp=?",(cp,)))
                if han:row["documented_han_readings_and_values"]=han
                row.update(source=BASE,version="17.0.0",license=LICENSE)
            result.append(row)
        return result
    except (sqlite3.Error,OSError,ValueError):return []
    finally:
        if db is not None:db.close()
