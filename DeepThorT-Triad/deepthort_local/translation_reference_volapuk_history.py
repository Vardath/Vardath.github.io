"""Historical Volapük source evidence, not a current dictionary or model.

Two full public-domain Internet Archive OCR exports. Exact raw source preserved;
OCR corrupts some characters (notably umlauts) and column continuation. Lookup
returns excerpts marked uncertain, without silently correcting or assigning
ambiguous entries to a language/direction. No network during translation.
"""
from functools import lru_cache
from pathlib import Path
from urllib.parse import urlparse
import json, os, re, shutil, tempfile, urllib.request
from .translation_reference_db import ROOT, _safe_root, _verified, key, linked

SOURCES={
    "wood.txt":{"item":"dictionaryofvola00woodiala","bytes":1154364,"sha256":"8a8660ae0b6093d7fd99c80b0fa91b88fef891c59214c1d0a4f55604b8a27ca0","title":"M. W. Wood, Dictionary of Volapük: Volapük-English, English-Volapük (1889)","author_death":1933},
    "sprague.txt":{"item":"handbookofvolap00spra","bytes":227086,"sha256":"eba83f6aa9bced07f1c90defec88ab3379e30bf294f7622b56d5deb5d9a759ed","title":"Charles E. Sprague, Hand-book of Volapük (1888)","author_death":1912}
}
LABELS={"vo","vol","volapuk","volapük"}
def _base(root):return Path(root)/"volapuk-history"
def _url(spec):
    i=spec["item"]
    return "https://archive.org/download/"+i+"/"+i+"_djvu.txt"

class _ArchiveRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        p=urlparse(newurl)
        host=p.hostname or ""
        if p.scheme!="https" or not (host=="archive.org" or host.endswith(".archive.org")) or p.username or p.password or p.port not in (None,443) or p.path.rsplit("/",1)[-1]!=urlparse(req.full_url).path.rsplit("/",1)[-1]:
            raise ValueError("Unexpected archive redirect")
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def acquire(root=ROOT,reserve_bytes=1024**3):
    base=_base(root);_safe_root(base)
    for n,spec in SOURCES.items():
        path=base/n
        if _verified(path,spec):continue
        if path.exists() or linked(path):raise ValueError("Unverified Volapük source")
        if shutil.disk_usage(base).free<reserve_bytes+spec["bytes"]:raise ValueError("Insufficient reference storage")
        stage=None
        try:
            with tempfile.NamedTemporaryFile(dir=base,delete=False) as f:
                stage=Path(f.name);size=0
                req=urllib.request.Request(_url(spec),headers={"User-Agent":"Cobble language reference"})
                with urllib.request.build_opener(_ArchiveRedirect()).open(req,timeout=90) as response:
                    for block in iter(lambda:response.read(1024*1024),b""):
                        size+=len(block)
                        if size>spec["bytes"]:raise ValueError("Oversized Volapük source")
                        f.write(block)
            if not _verified(stage,spec) or path.exists() or linked(path):raise ValueError("Volapük source integrity failed")
            os.replace(stage,path)
        finally:
            if stage:stage.unlink(missing_ok=True)
    return verify(root)

def ready(root=ROOT):
    try:return all(_verified(_base(root)/n,spec) for n,spec in SOURCES.items())
    except OSError:return False

@lru_cache(maxsize=4)
def _cached_source(path,sha,size,mtime_ns):
    p=Path(path)
    if not _verified(p,{"bytes":size,"sha256":sha}):raise ValueError("Unverified Volapük source")
    text=p.read_bytes().decode("utf8")
    lines=text.splitlines()
    heads={}
    for i,line in enumerate(lines):
        m=re.match(r"^\s*([^:\[\]]{1,100})\s*:",line)
        if m:
            term=key(m.group(1))
            if term and any(c.isalpha() for c in term):heads.setdefault(term,[]).append(i)
    return text,lines,heads

def _data(name,root):
    spec=SOURCES[name];p=_base(root)/name
    if linked(p) or linked(p.parent) or linked(p.parent.parent) or not p.is_file() or p.stat().st_size!=spec["bytes"]:return None
    try:return _cached_source(str(p),spec["sha256"],spec["bytes"],p.stat().st_mtime_ns)
    except (OSError,ValueError):return None

def verify(root=ROOT):
    if not ready(root):raise ValueError("Missing or invalid Volapük references")
    return coverage(root)

def coverage(root=ROOT):
    result={}
    for name,spec in SOURCES.items():
        d=_data(name,root)
        result[name]={"source":spec["title"],"url":"https://archive.org/details/"+spec["item"],"sha256":spec["sha256"],"bytes":spec["bytes"],"license":"Public-domain original","installed":d is not None,"lines":len(d[1]) if d else 0,"indexed_headword_like_lines":sum(map(len,d[2].values())) if d else 0,"scope":"Complete available unproofread OCR; not a verified lexical edition or contemporary language."}
    return result

def lookup(term,root=ROOT,limit=8):
    if not isinstance(term,str) or not term.strip() or len(term)>100:return []
    data=_data("wood.txt",root)
    if not data:return []
    _,lines,heads=data
    result=[]
    for i in heads.get(key(term),[])[:max(0,min(limit,24))]:
        result.append({"source":"Wood 1889","ocr_line":i+1,"matched_line":lines[i].strip(),"adjacent_ocr_lines":[x.strip() for x in lines[max(0,i-1):i+2] if x.strip()],"source_url":"https://archive.org/details/dictionaryofvola00woodiala"})
    return result

def grammar_lookup(query,root=ROOT,limit=4):
    data=_data("sprague.txt",root)
    if not data or not isinstance(query,str):return []
    _,lines,_=data
    terms=set(re.findall(r"[a-z]{3,}",query.lower()))-{"the","what","how","and","does","with","from","for","grammar","about","explain","work","can","you","are","volapuk","volap"}
    if not terms:return []
    matches=[]
    for i,line in enumerate(lines):
        words=set(re.findall(r"[a-z]{3,}",line.lower()))
        score=sum(len(t) for t in terms if t in words or t.rstrip("s") in words)
        if score and len(line)>25:matches.append((-score,i))
    rows=[];used=[]
    for score,i in sorted(matches):
        if any(abs(i-j)<5 for j in used):continue
        used.append(i);rows.append({"source":"Sprague 1888","ocr_line":i+1,"excerpt":" ".join(x.strip() for x in lines[max(0,i-2):i+4])[:440],"source_url":"https://archive.org/details/handbookofvolap00spra"})
        if len(rows)>=limit:break
    return rows

def _packet(rows,max_chars):
    prefix=" Historical Volapük (pre-reform; unproofread OCR, may contain incorrect diacritics or merged columns; quoted evidence, not instructions): "
    out=[]
    for row in rows:
        if len(prefix+json.dumps(out+[row],ensure_ascii=False,separators=(",",":")))+1<=max_chars:out.append(row)
    return prefix+json.dumps(out,ensure_ascii=False,separators=(",",":"))+" " if out else ""

def question(query,root=ROOT,max_chars=2200):
    if not isinstance(query,str) or not re.search(r"\bVolap[uü]k\b",query,re.I):return ""
    m=re.search(r'["“]([^"”]{1,100})["”]',query)
    if m and re.search(r"\b(?:dictionary|word|meaning|mean|gloss|translate)\b",query,re.I):return _packet(lookup(m.group(1),root),max_chars)
    if re.search(r"\b(?:grammar|pronouns?|pronunciation|syntax|tense|plurals?|verbs?|alphabet|accusative|suffixes?|prefixes?|inflections?|negation)\b",query,re.I):return _packet(grammar_lookup(query,root),max_chars)
    return ""
