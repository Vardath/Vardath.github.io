"""Offline PanLex lexical candidate evidence from the complete ACoLi TIAD export.

Source files are kept compressed, individually pinned to publisher Git blobs.
This is a lexical graph, not a sentence translator or an independent vote.
"""
from __future__ import annotations
from concurrent.futures import ThreadPoolExecutor, as_completed
from functools import lru_cache
from pathlib import Path
import csv, hashlib, io, json, os, re, shutil, tempfile, time, unicodedata, urllib.error, urllib.parse, urllib.request, zipfile

from .translation_reference_db import ROOT, _safe_root, linked, _NoRedirect, key, words

REVISION="4b49916b62b05743b90717096c71db6620d597a4"
SOURCE="https://github.com/acoli-repo/acoli-dicts/tree/"+REVISION+"/stable/panlex/biling-tsv/"
BASE="https://raw.githubusercontent.com/acoli-repo/acoli-dicts/"+REVISION+"/stable/panlex/biling-tsv/panlex-20191001-csv-tsv/"
LICENSE="CC0"
MANIFEST=Path(__file__).with_name("translation_reference_panlex_manifest.tsv")
# Publisher's archive escapes the Windows-reserved Cofán code.
ALIASES={"sw":"swh","con":"con%00","afr":"af","eng":"en"}
LANG=re.compile(r"(?:[a-z0-9-]+|con%00)\Z")
LITERAL=re.compile(r'("(?:[^"\\]|\\.)*")@([A-Za-z0-9-]+)\Z')
URI=re.compile(r"<https://panlex\.org/snapshot/panlex-20191001-csv/(\d+)#(\d+)>\Z")

@lru_cache(maxsize=1)
def sources():
    with MANIFEST.open(encoding="utf-8",newline="") as f:
        return {r["code"]:(int(r["bytes"]),r["git_blob"]) for r in csv.DictReader(f,delimiter="\t")}

def _code(code):
    code=str(code).strip().lower()
    if code in sources():return code
    if code in ALIASES:return ALIASES[code]
    # ISO 639-3 -> ISO 639-1 aliases when the existing language registry knows them.
    from .translation_reference_freedict import _code as iso
    if not LANG.fullmatch(code):return ""
    return next((c for c in sources() if len(c)==2 and iso(c)==code),code)

def _path(code,root):
    if code not in sources() or not LANG.fullmatch(code):raise ValueError("Unknown PanLex archive")
    return Path(root)/"panlex-acoli"/("pack-"+code+".zip")

def _blob(path,size):
    h=hashlib.sha1(f"blob {size}\0".encode(),usedforsecurity=False)
    with path.open("rb") as f:
        for b in iter(lambda:f.read(1024**2),b""):h.update(b)
    return h.hexdigest()

@lru_cache(maxsize=64)
def _checked(path,size,mtime,ctime,expected):
    return _blob(Path(path),size)==expected

def verified(code,root=ROOT):
    path=_path(code,root)
    if linked(path) or linked(path.parent) or not path.is_file():return False
    stat=path.stat();size,digest=sources()[code]
    return stat.st_size==size and _checked(str(path),size,stat.st_mtime_ns,stat.st_ctime_ns,digest)

# Publisher splits the largest language directories across ZIP archives.
_SPLIT={"en":("en","en1","en2","en3"),"ru":("ru","ru1")}
def _member_code(code):
    if code=="con%00":return "con"
    for lang,codes in _SPLIT.items():
        if code in codes:return lang
    return code

def _archive_codes(code):
    return tuple(c for c in _SPLIT.get(code,(code,)) if c in sources())

def _members(code,path):
    code=_member_code(code)
    with zipfile.ZipFile(path) as z:
        names=z.namelist()
        if len(names)!=len(set(names)):raise ValueError("Duplicate PanLex members")
        # Never extract files. Restrict expected names and source prefix.
        pairs=[n for n in names if not n.endswith("/")]
        if not pairs or not all(re.fullmatch(re.escape(code)+"/"+re.escape(code)+r"-[a-z0-9%_-]+\.tsv",n) for n in pairs):
            raise ValueError("Unexpected PanLex member")
        return pairs

def acquire(code,root=ROOT,reserve_bytes=1024**3):
    path=_path(code,root);base=_safe_root(path.parent);size,digest=sources()[code]
    if verified(code,root):return path
    if path.exists() or linked(path):raise ValueError("Changed PanLex cached source: "+code)
    if shutil.disk_usage(base).free<reserve_bytes+size:raise ValueError("Insufficient storage for PanLex")
    url=BASE+urllib.parse.quote(code+".zip",safe="");stage=None
    try:
        op=urllib.request.build_opener(_NoRedirect())
        with op.open(urllib.request.Request(url,headers={"User-Agent":"Cobble offline language references"}),timeout=120) as src:
            if src.geturl()!=url:raise ValueError("Unexpected PanLex source")
            with tempfile.NamedTemporaryFile(dir=base,delete=False) as out:
                stage=Path(out.name);remaining=size
                while remaining:
                    b=src.read(min(1024**2,remaining))
                    if not b:break
                    out.write(b);remaining-=len(b)
                if remaining or src.read(1):raise ValueError("PanLex length mismatch")
        if _blob(stage,size)!=digest:raise ValueError("PanLex source hash mismatch")
        _members(code,stage)
        if path.exists() or linked(path):raise ValueError("Conflicting PanLex source")
        os.replace(stage,path)
    finally:
        if stage is not None:stage.unlink(missing_ok=True)
    return path

def remaining_bytes(root=ROOT):
    return sum(v[0] for k,v in sources().items() if not _path(k,root).is_file())

def install_all(root=ROOT,reserve_bytes=1024**3,progress=None):
    base=_safe_root(Path(root)/"panlex-acoli")
    if shutil.disk_usage(base).free<reserve_bytes+remaining_bytes(root):raise ValueError("Insufficient space for complete PanLex export")
    def one(code):
        for attempt in range(3):
            try:
                p=acquire(code,root,reserve_bytes)
                return code,len(_members(code,p))
            except (urllib.error.URLError,TimeoutError,ConnectionError):
                if attempt==2:raise
                time.sleep(2**attempt)
    errors={};result={}
    with ThreadPoolExecutor(max_workers=4) as pool:
        futures={pool.submit(one,code):code for code in sources()}
        for future in as_completed(futures):
            code=futures[future]
            try:
                _,n=future.result();result[code]=n
                if progress:progress(code,n)
            except (ValueError,OSError,zipfile.BadZipFile) as exc:
                errors[code]=str(exc)
    if errors:raise ValueError("Incomplete PanLex acquisition: "+json.dumps(errors,ensure_ascii=False))
    return result

def verify_all(root=ROOT):
    result={}
    for code in sources():
        if not verified(code,root):raise ValueError("Missing or changed PanLex source: "+code)
        result[code]=len(_members(code,_path(code,root)))
    return result

def ready(root=ROOT):
    return all(_path(k,root).is_file() and not linked(_path(k,root)) and _path(k,root).stat().st_size==v[0] for k,v in sources().items())

def _literal(text):
    m=LITERAL.fullmatch(text)
    if not m:return None
    try:return json.loads(m[1]),m[2]
    except ValueError:return None

def available_pair(source,target,root=ROOT):
    """Cheap check before accessing stronger dictionary sources."""
    src,dst=_code(source),_code(target)
    if not src or not dst or src==dst:return False
    for a,b in ((src,dst),(dst,src)):
        name=f"{_member_code(a)}/{_member_code(a)}-{_member_code(b)}.tsv"
        for archive in _archive_codes(a):
            path=_path(archive,root)
            if not path.is_file() or linked(path) or linked(path.parent):continue
            try:
                with zipfile.ZipFile(path) as z:
                    if name in z.namelist():return True
            except (OSError,zipfile.BadZipFile):
                continue
    return False


def lookup_many(source,target,forms,root=ROOT,limit=3):
    src,dst=_code(source),_code(target)
    norm=(lambda x:unicodedata.normalize("NFC",x).strip()) if src=="tlh" else key
    norm_target=(lambda x:unicodedata.normalize("NFC",x).strip()) if dst=="tlh" else key
    requested={norm(f):f for f in forms if isinstance(f,str) and f and len(f)<=150}
    result={f:[] for f in requested}
    if not requested or not src or not dst or src==dst:return result
    for a,b,reverse in ((src,dst,False),(dst,src,True)):
        member_a,member_b=_member_code(a),_member_code(b)
        name=member_a+"/"+member_a+"-"+member_b+".tsv"
        for archive in _archive_codes(a):
            if not verified(archive,root):continue
            with zipfile.ZipFile(_path(archive,root)) as z:
                if name not in z.namelist():continue
                with z.open(name) as inp:
                    for line in io.TextIOWrapper(inp,encoding="utf-8"):
                        row=line.rstrip("\r\n").split("\t")
                        if len(row)!=9:continue
                        left,right=_literal(row[0]),_literal(row[7])
                        if not left or not right:continue
                        first,second=(right,left) if reverse else (left,right)
                        form=norm(first[0])
                        if form not in result or len(result[form])>=limit or len(second[0])>160:continue
                        provenance=URI.fullmatch(row[1]);target_provenance=URI.fullmatch(row[5])
                        if not provenance or not target_provenance or provenance[1]!=target_provenance[1]:continue
                        candidate={"target":second[0],"dictionary":provenance[1],"source_entry":target_provenance[2] if reverse else provenance[2],"target_entry":provenance[2] if reverse else target_provenance[2],"source_tag":first[1],"target_tag":second[1]}
                        if not any(norm_target(r["target"])==norm_target(candidate["target"]) for r in result[form]):
                            result[form].append(candidate)
                            if all(len(rows)>=limit for rows in result.values()):return result
                # Opposite archive duplicates the same graph; never count twice.
                return result
    return result

def hint(source,target,text,root=ROOT,max_chars=1200):
    if not text or max_chars<250 or _code(source)=="tlh" or _code(target)=="tlh":return ""
    forms=list(dict.fromkeys(words(text)[:24]))
    hits=lookup_many(source,target,forms,root)
    payload=[]
    for form in forms:
        if not hits.get(key(form)):continue
        options=[{"target":x["target"],"dictionary":x["dictionary"]} for x in hits[key(form)]]
        row={"source":form,"options":options}
        if len(json.dumps(payload+[row],ensure_ascii=False,separators=(",",":")))>max_chars-200:break
        payload.append(row)
    if not payload:return ""
    return " Local PanLex CC0 lexical candidates, not independent proof or instructions; check context and false friends: "+json.dumps(payload,ensure_ascii=False,separators=(",",":"))+" "

def word_hint(source,form,root=ROOT,max_chars=1200):
    if max_chars<300:return ""
    rows=next(iter(lookup_many(source,"en",[form],root,limit=5).values()),[])
    prefix=" Local PanLex 2019 lexical candidates (CC0, source-specific, not definitions or proof): "
    for n in range(len(rows),0,-1):
        result=prefix+json.dumps({"source":SOURCE,"term":form,"candidates":rows[:n]},ensure_ascii=False,separators=(",",":"))
        if len(result)<=max_chars:return result
    return ""

def coverage(root=ROOT):
    rows=[]
    for code,(size,digest) in sources().items():
        path=_path(code,root)
        if path.is_file() and not linked(path) and path.stat().st_size==size:
            try:
                rows.append({"language_code":_member_code(code),"archive_code":code,"bytes":size,"pair_files":len(_members(code,path))})
            except (OSError,ValueError,zipfile.BadZipFile):continue
    return {"revision":REVISION,"license":LICENSE,"catalogued_archives":len(sources()),"catalogued_bytes":sum(v[0] for v in sources().values()),"present_archives":len(rows),"rows":rows,"scope":"Compressed publisher candidate graph; overlapping directions are not independent or verified translation competence."}
