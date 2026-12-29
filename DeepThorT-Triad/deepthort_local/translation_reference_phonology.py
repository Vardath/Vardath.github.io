"""Pinned PHOIBLE 2.0 phoneme inventories and articulatory features.

Inventories remain separate by language variety and source. Unicode phonemes
are not spelling-to-sound rules, name meanings, or proof of historical relation.
"""
from collections import defaultdict
from contextlib import closing
from pathlib import Path
import csv
import json
import os
import re
import sqlite3
import tempfile
import urllib.request

from .translation_reference_db import ROOT, _NoRedirect, _safe_root, _verified, key, linked

REVISION = "862bec9af5db42e3c9ceedeaa378bf4c6fa0ec8b"
URL = "https://raw.githubusercontent.com/phoible/dev/" + REVISION + "/data/"
LICENSE = "CC BY-SA 3.0 (PHOIBLE 2.0 published release); retained source data LICENSE (MIT)"
ATTRIBUTION = "Moran, Steven & McCloy, Daniel (eds.) 2019. PHOIBLE 2.0. Jena: Max Planck Institute for the Science of Human History. https://phoible.org/"
FILES = {
    "phoible.csv": (24310357, "cc19b7a15b7614f6c10d359cb62fbbf8692da46aef53feb1de09a561e336b618"),
    "phoible-references.bib": (1411450, "7fef783adbd833809d4dede97b7f8c4f3d3225489e8b2f8fec629c8acb7ef695"),
    "LICENSE": (1075, "1fd7aa5b633e044a8d9ca473a281d5e495a7186703b8c3b576344b20b910860e"),
}
META = {"schema": 1, "revision": REVISION, "files": FILES, "license": LICENSE, "attribution": ATTRIBUTION}

def _spec(name):
    n, h = FILES[name]
    return {"bytes": n, "sha256": h}

def acquire(root=ROOT):
    root = _safe_root(root)
    directory = _safe_root(root/"phonology-phoible")
    for name in FILES:
        destination = directory/name
        spec = _spec(name)
        if _verified(destination,spec): continue
        if destination.exists() or linked(destination):
            raise ValueError("PHOIBLE source cache changed")
        stage = None
        try:
            with tempfile.NamedTemporaryFile(dir=directory,delete=False) as out:
                stage = Path(out.name)
                request = urllib.request.Request(URL+name,headers={"User-Agent":"Cobble linguistic reference"})
                size = 0
                with urllib.request.build_opener(_NoRedirect()).open(request, timeout=90) as data:
                    if data.geturl()!=URL+name: raise ValueError("PHOIBLE source redirected")
                    for chunk in iter(lambda:data.read(1024*1024),b""):
                        size+=len(chunk)
                        if size>spec["bytes"]: raise ValueError("PHOIBLE source exceeds pin")
                        out.write(chunk)
            if not _verified(stage,spec) or destination.exists() or linked(destination):
                raise ValueError("PHOIBLE integrity or collision")
            os.replace(stage,destination)
        finally:
            if stage is not None: stage.unlink(missing_ok=True)
    return directory

def _metadata():
    return json.dumps(META,sort_keys=True)

def _open(root):
    root=Path(root);p=root/"phonology-phoible.sqlite"
    if not p.is_file() or linked(p) or linked(root) or linked(root.parent): return None
    db=None
    try:
        db=sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)
        db.execute("PRAGMA trusted_schema=OFF")
        if db.execute("SELECT value FROM meta").fetchone()[0]==_metadata():return db
    except (sqlite3.Error,TypeError,IndexError,OSError,ValueError): pass
    if db is not None:db.close()
    return None

def verify(root=ROOT,directory=None):
    root=Path(root);directory=Path(directory) if directory else root/"phonology-phoible"
    if any(not _verified(directory/n,_spec(n)) for n in FILES):raise ValueError("PHOIBLE source verification failed")
    db=_open(root)
    if db is None:raise ValueError("PHOIBLE index missing")
    with closing(db):
        if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("PHOIBLE index corrupt")
        return {"inventories":db.execute("SELECT COUNT(*) FROM inventory").fetchone()[0],
                "language_varieties":db.execute("SELECT COUNT(DISTINCT glottocode) FROM inventory WHERE glottocode NOT IN ('','NA')").fetchone()[0],
                "segment_observations":db.execute("SELECT COUNT(*) FROM segment").fetchone()[0]}

def build(directory,root=ROOT):
    root=_safe_root(root);directory=Path(directory)
    if any(not _verified(directory/n,_spec(n)) for n in FILES):raise ValueError("PHOIBLE source verification failed")
    target=root/"phonology-phoible.sqlite"
    if target.exists() or linked(target):return verify(root,directory)
    with tempfile.NamedTemporaryFile(dir=root,delete=False) as f:stage=Path(f.name)
    try:
        with closing(sqlite3.connect(stage)) as db, db:
            db.executescript("CREATE TABLE meta(value TEXT NOT NULL); CREATE TABLE inventory(id INTEGER PRIMARY KEY,language TEXT NOT NULL,namekey TEXT NOT NULL,iso TEXT NOT NULL,glottocode TEXT NOT NULL,dialect TEXT NOT NULL,source TEXT NOT NULL); CREATE INDEX by_name ON inventory(namekey); CREATE INDEX by_iso ON inventory(iso); CREATE INDEX by_glottocode ON inventory(glottocode); CREATE TABLE segment(inventory INTEGER NOT NULL,phoneme TEXT NOT NULL,class TEXT NOT NULL,allophones TEXT NOT NULL,marginal TEXT NOT NULL,features TEXT NOT NULL,source_dialect TEXT NOT NULL); CREATE INDEX by_inventory ON segment(inventory);")
            inventories={}; dialect_labels=defaultdict(set)
            with (directory/"phoible.csv").open(encoding="utf-8",newline="") as src:
                for row in csv.DictReader(src):
                    ident=int(row["InventoryID"])
                    info=(ident,row["LanguageName"],key(row["LanguageName"]),row["ISO6393"],row["Glottocode"],row["SpecificDialect"],row["Source"])
                    if ident in inventories and inventories[ident][:5]+inventories[ident][6:]!=info[:5]+info[6:]:raise ValueError("PHOIBLE inconsistent inventory identity")
                    inventories[ident]=info;dialect_labels[ident].add(info[5])
                    features={k:v for k,v in row.items() if k not in {"InventoryID","LanguageName","ISO6393","Glottocode","SpecificDialect","Source","GlyphID","Phoneme","Allophones","Marginal","SegmentClass"}}
                    db.execute("INSERT INTO segment VALUES (?,?,?,?,?,?,?)",(ident,row["Phoneme"],row["SegmentClass"],row["Allophones"],row["Marginal"],json.dumps(features,ensure_ascii=False,separators=(",",":")),row["SpecificDialect"]))
            if not inventories:raise ValueError("Empty PHOIBLE inventory")
            db.executemany("INSERT INTO inventory VALUES (?,?,?,?,?,?,?)", (v[:5]+(json.dumps(sorted(dialect_labels[k]),ensure_ascii=False),)+v[6:] for k,v in inventories.items()))
            db.execute("INSERT INTO meta VALUES (?)",(_metadata(),))
            db.commit()
            if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("PHOIBLE index corrupt")
        if target.exists() or linked(target):raise ValueError("PHOIBLE index collision")
        os.replace(stage,target)
        return verify(root,directory)
    finally:stage.unlink(missing_ok=True)

def lookup(language,root=ROOT,*,segment_class="",phoneme="",limit=6):
    db=_open(root)
    if db is None:return []
    with closing(db):
        matches=db.execute("SELECT id,language,iso,glottocode,dialect,source FROM inventory WHERE namekey=? OR iso=? OR glottocode=? ORDER BY id",(key(language),language,language)).fetchall()
        if not matches or len({r[3] if r[3] not in ("","NA") else (r[2],key(r[1])) for r in matches})!=1:return []
        results=[]
        for ident,name,iso,glottocode,dialect,source in matches[:max(1,min(limit,12))]:
            found=db.execute("SELECT phoneme,class,allophones,marginal,features,source_dialect FROM segment WHERE inventory=? AND (?='' OR class=?) AND (?='' OR phoneme=?) ORDER BY class,phoneme",(ident,segment_class,segment_class,phoneme,phoneme)).fetchall()
            if not found:continue
            evidence={"language":name,"iso":iso,"glottocode":glottocode,"dialect_labels":json.loads(dialect),"inventory":ident,"reference_code":source,"source":"https://phoible.org/inventories/view/"+str(ident),"revision":REVISION,"license":LICENSE,"segment_count":len(found)}
            if phoneme:evidence["segments"]=[{"phoneme":p,"class":c,"allophones":a,"marginal":m,"features":json.loads(f),"source_dialect":d} for p,c,a,m,f,d in found]
            else:
                groups=defaultdict(list)
                for p,c,a,m,f,d in found:groups[c].append({"ipa":p,"marginal":m,"source_dialect":d} if len(evidence["dialect_labels"])>1 else {"ipa":p,"marginal":m})
                evidence["segments"]=dict(groups)
            results.append(evidence)
        return results

def question(text,root=ROOT,max_chars=2400):
    if not re.search(r"\b(?:phonology|phonemes?|phonemic|consonants?|vowels?|phonetic inventory|sound inventory)\b",text,re.I):return ""
    db=_open(root)
    if db is None:return ""
    with closing(db):
        names=[(name,k) for name,k in db.execute("SELECT DISTINCT language,namekey FROM inventory") if re.search(r"(?<!\w)"+re.escape(k)+r"(?!\w)",key(text))]
    if not names:return ""
    length=max(len(k) for _,k in names);selected={n for n,k in names if len(k)==length}
    if len(selected)!=1:return ""
    phoneme=re.search(r"""["“']([^"”']{1,12})["”']""",text)
    code="consonant" if re.search(r"\bconsonants?\b",text,re.I) else "vowel" if re.search(r"\bvowels?\b",text,re.I) else ""
    rows=lookup(next(iter(selected)),root,segment_class=code,phoneme=phoneme.group(1).strip("/") if phoneme else "")
    prefix=" Local PHOIBLE source-reported phoneme inventories (not orthography, etymology or letter meanings; inventories can disagree): "
    while rows:
        out=prefix+json.dumps(rows,ensure_ascii=False,separators=(",",":"))+". "+ATTRIBUTION
        if len(out)<=max_chars:return out
        rows.pop()
    return ""
