"""Full native-language Wiktionary archives, independent of English-gloss lookup."""
from contextlib import closing
from pathlib import Path
import json
import re
import shutil
import sqlite3
from functools import lru_cache
from . import translation_reference_full as full
from . import translation_reference_redirects as redirects
from .translation_reference_db import ROOT, _safe_root

MANIFEST=Path(__file__).with_name("translation_reference_editions_manifest.json")

@lru_cache(maxsize=1)
def sources():
    if not MANIFEST.is_file():return {}
    rows=json.loads(MANIFEST.read_text(encoding="utf8"))
    result={}
    for row in rows:
        code=row["edition"]
        if not re.fullmatch(r"[a-z]{2,8}",code) or code=="en" or code in result:
            raise ValueError("Invalid native-edition metadata")
        if row["url"]!=f"https://kaikki.org/dictionary/downloads/{code}/{code}-extract.jsonl.gz":
            raise ValueError("Unexpected native-edition source")
        if not re.fullmatch(r"[0-9a-f]{64}",row["sha256"]) or row["bytes"]<=0:
            raise ValueError("Invalid native-edition source digest")
        result[code]=row
    return result

def _dir(root,code):
    if code not in sources():raise ValueError("Unknown native edition")
    return Path(root)/("wiktionary-edition-"+code)

def install_all(root=ROOT,*,reserve_bytes=1024**3,progress=None):
    root=_safe_root(root)
    result={}
    for code,meta in sources().items():
        target=_safe_root(_dir(root,code))
        source=target/"full-reference.source.gz"
        part=target/"full-reference.source.gz.part"
        already=source.stat().st_size if source.is_file() else part.stat().st_size if part.is_file() else 0
        if shutil.disk_usage(target).free<reserve_bytes+max(0,meta["bytes"]-already):
            raise ValueError("Insufficient storage for complete native-language reference archives")
        source=full.acquire(target,metadata=meta)
        count=full.build(source,target,metadata=meta,reserve_bytes=reserve_bytes,progress=(lambda n:progress(code,n)) if progress else None)
        full.verify(target,metadata=meta)
        redirects.build(target,metadata=meta,reserve_bytes=reserve_bytes)
        if count!=meta["records"]:raise ValueError("Native-edition record count differs from audited source")
        result[code]=count
    return result

def verify_all(root=ROOT):
    for code,meta in sources().items():
        target=_dir(root,code)
        full.verify(target,metadata=meta)
        redirects.verify(target,metadata=meta)
        with closing(full._open(target,metadata=meta)) as db:
            if int(db.execute("SELECT v FROM meta WHERE k='lines'").fetchone()[0])!=meta["records"]:
                raise ValueError("Native-edition scan count mismatch")

def lookup(language,form,root=ROOT,limit=6,*,all_editions=False):
    """Return labeled native-language definitions, never English reverse glosses."""
    result=[]
    available=sources()
    # Prefer the queried language's own edition, then other editions.
    order=sorted(available,key=lambda code: (code!=language,code)) if all_editions else [language] if language in available else []
    for code in order:
        if len(result)>=limit:break
        result.extend(full.lookup(language,form,_dir(root,code),limit-len(result),metadata=available[code]))
    return result

def coverage(root=ROOT,*,per_language=False):
    rows=[]
    for code,meta in sources().items():
        row={"edition":code,"definition_language":meta["gloss_language"],"audited_source_records":meta["records"],
             "source_bytes":meta["bytes"],"installed":False,"records":0,"language_codes":0,"fields":{}}
        try:
            db=full._open(_dir(root,code),metadata=meta)
            if db is not None:
                with closing(db):
                    row.update(installed=True,redirect_index=redirects.ready(_dir(root,code),metadata=meta),records=int(db.execute("SELECT v FROM meta WHERE k='lines'").fetchone()[0]),
                               language_codes=db.execute("SELECT COUNT(DISTINCT code) FROM language").fetchone()[0],
                               fields=dict(db.execute("SELECT category,SUM(n) FROM stats GROUP BY category")))
                    if per_language:
                        detail={}
                        for lang,category,n in db.execute("SELECT code,category,n FROM stats ORDER BY code,category"):
                            detail.setdefault(lang,{})[category]=n
                        row["language_fields"]=detail
        except (sqlite3.Error,OSError,ValueError,KeyError):
            row["error"]="Index unavailable or invalid"
        rows.append(row)
    return rows
