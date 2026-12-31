"""Dyer's 1924 two-way Ido/English dictionary, exact StarDict export.

Keeps both complete source dictionaries, all aliases, and six valid articles
omitted from the upstream index. The 2016 digital conversion is MIT; historic
Dyer text (author died 1927) is public domain. Russian data excluded because its
independent source rights have not been verified. Historical lexical evidence,
not modern usage authority or proof of sentence-level translation.
"""
from contextlib import closing
from html.parser import HTMLParser
from pathlib import Path
import json, os, re, shutil, sqlite3, struct, tempfile, urllib.request
from .translation_reference_db import ROOT, _safe_root, _verified, _NoRedirect, key, linked

CODE="io"
LABELS={"ido", "io"}
REVISION="64bca771d2160c1a05d7699cb3ca9506c5ff562b"
BASE=f"https://raw.githubusercontent.com/kyegupov/ido_web_dictionary/{REVISION}/"
CREDIT="Luther H. Dyer, English-Ido and Ido-English dictionaries (1924, public domain); digitization StarDict export by kyegupov (2016, MIT), pinned commit "+REVISION+". Source: https://github.com/kyegupov/ido_web_dictionary."
FILES={'LICENSE': {'bytes': 1075,
             'path': 'LICENSE',
             'sha256': 'f12bad6f64eaa2116b4f644f4012676d0e7954c1d527a1cc1b81cc5764d7f555'},
 'en-io/en-io.dict': {'bytes': 2600869,
                      'path': 'misc_data/stardict/en-io/en-io.dict',
                      'sha256': 'ddf1feb81634f6d1b7085d67335bbc0a7de107767a57800ae09732c321dd66e6'},
 'en-io/en-io.idx': {'bytes': 625654,
                     'path': 'misc_data/stardict/en-io/en-io.idx',
                     'sha256': 'c48f5b120ebfbba27da1d5ac4a680daf538bc25cf03c9c1884b25c5ef41c86d0'},
 'en-io/en-io.ifo': {'bytes': 118,
                     'path': 'misc_data/stardict/en-io/en-io.ifo',
                     'sha256': '92a8bdf0e21bb844ad7a781a8f930899b73943f3325fbc42e4a288e87bc91dd9'},
 'io-en/io-en.dict': {'bytes': 2302413,
                      'path': 'misc_data/stardict/io-en/io-en.dict',
                      'sha256': '2f7dafacb21566b9c87d37e6afdc1fdc5b7b5eedac796ccf3de332cf16f94dac'},
 'io-en/io-en.idx': {'bytes': 579982,
                     'path': 'misc_data/stardict/io-en/io-en.idx',
                     'sha256': '451e45de67d83806290d6af88f10740274551744e7b0bcbd64bb70c298c4e044'},
 'io-en/io-en.ifo': {'bytes': 118,
                     'path': 'misc_data/stardict/io-en/io-en.ifo',
                     'sha256': 'df221f36b2da3cc1f6b2aacee1c0cc64a736760943f6165ac4ec56ff68e2c6d4'}}
EXPECTED={"en-io":(34552,31257,20726,4),"io-en":(32996,27417,11283,2)}
META={"schema":1,"revision":REVISION,"source_hashes":{n:f["sha256"] for n,f in FILES.items()},"credit":CREDIT}
INDEX_BYTES=32*1024**2

def _base(root):return Path(root)/"ido-dyer"
def _index(root):return _base(root)/"reference.sqlite"

def acquire(root=ROOT,reserve_bytes=1024**3):
    base=_base(root);_safe_root(base)
    for name,src in FILES.items():
        path=base/name;_safe_root(path.parent)
        if _verified(path,src):continue
        if path.exists() or linked(path):raise ValueError("Ido source mismatch")
        if shutil.disk_usage(base).free<reserve_bytes+src["bytes"]+INDEX_BYTES:raise ValueError("Insufficient Ido storage")
        stage=None
        try:
            url=BASE+src["path"]
            with tempfile.NamedTemporaryFile(dir=path.parent,delete=False) as f:
                stage=Path(f.name);n=0
                with urllib.request.build_opener(_NoRedirect()).open(urllib.request.Request(url,headers={"User-Agent":"Cobble reference"}),timeout=90) as response:
                    if response.geturl()!=url:raise ValueError("Unexpected Ido source URL")
                    for block in iter(lambda:response.read(1024*1024),b""):
                        n+=len(block)
                        if n>src["bytes"]:raise ValueError("Oversized Ido source")
                        f.write(block)
            if not _verified(stage,src) or path.exists() or linked(path):raise ValueError("Ido source integrity failed")
            os.replace(stage,path)
        finally:
            if stage:stage.unlink(missing_ok=True)
    return base

class ArticleText(HTMLParser):
    def __init__(self):super().__init__(convert_charrefs=True);self.parts=[];self.first=None;self.primary=[];self.in_first=False
    def handle_starttag(self,tag,attrs):
        if self.first is None and tag=="b":
            self.first=dict(attrs).get("dict-key","");self.in_first=True
    def handle_endtag(self,tag):
        if tag=="b":self.in_first=False
    def handle_data(self,data):
        self.parts.append(data)
        if self.in_first:self.primary.append(data)

def _article(raw):
    parser=ArticleText();parser.feed(raw);parser.close()
    text="".join(parser.parts).strip();head="".join(parser.primary).strip().rstrip(":").strip()
    if not text:raise ValueError("Empty Ido article")
    return text,head,parser.first or ""

def _parse(idx,data):
    rows=[];p=0
    while p<len(idx):
        end=idx.index(b"\0",p);word=idx[p:end].decode("utf8");o,n=struct.unpack_from(">II",idx,end+1);p=end+9
        if n<=0 or o+n>len(data):raise ValueError("Invalid Ido index offset")
        rows.append((word,o,n))
    ranges=sorted(set((o,n) for _,o,n in rows));end=0;gaps=[]
    for o,n in ranges:
        if o<end:raise ValueError("Overlapping Ido articles")
        if o>end:gaps.append((end,o-end))
        end=o+n
    if end<len(data):gaps.append((end,len(data)-end))
    return rows,ranges,gaps

def _open(root=ROOT):
    index=_index(root);db=None
    if not index.is_file() or any(linked(p) for p in (index,index.parent,index.parent.parent)):return None
    try:
        db=sqlite3.connect(index.resolve().as_uri()+"?mode=ro&immutable=1",uri=True);db.execute("PRAGMA trusted_schema=OFF")
        if db.execute("SELECT v FROM meta").fetchone()[0]==json.dumps(META,sort_keys=True):return db
    except (OSError,sqlite3.Error,ValueError,TypeError,IndexError):pass
    if db is not None:db.close()
    return None

def ready(root=ROOT):
    db=_open(root)
    if not db:return False
    db.close();base=_base(root)
    return all((base/n).is_file() and not linked(base/n) and (base/n).stat().st_size==f["bytes"] for n,f in FILES.items())

def _counts(db):
    result={}
    for d in EXPECTED:
        result[d]=(db.execute("SELECT COUNT(*) FROM alias WHERE direction=? AND recovered=0",(d,)).fetchone()[0],db.execute("SELECT COUNT(DISTINCT original) FROM alias WHERE direction=? AND recovered=0",(d,)).fetchone()[0],db.execute("SELECT COUNT(*) FROM article WHERE direction=? AND recovered=0",(d,)).fetchone()[0],db.execute("SELECT COUNT(*) FROM article WHERE direction=? AND recovered=1",(d,)).fetchone()[0])
    return result

def verify(root=ROOT):
    base=_base(root)
    if not all(_verified(base/n,f) for n,f in FILES.items()):raise ValueError("Unverified Ido sources")
    db=_open(root)
    if db is None:raise ValueError("Missing Ido index")
    with closing(db):
        c=_counts(db)
        if c!=EXPECTED or db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Incomplete Ido dictionary")
        return c

def build(root=ROOT,reserve_bytes=1024**3):
    base=_base(root);_safe_root(base);index=_index(root)
    if not all(_verified(base/n,f) for n,f in FILES.items()):raise ValueError("Unverified Ido sources")
    if linked(index):raise ValueError("Linked Ido index")
    if index.exists():return verify(root)
    if shutil.disk_usage(base).free<reserve_bytes+INDEX_BYTES:raise ValueError("Insufficient Ido index space")
    with tempfile.NamedTemporaryFile(dir=base,delete=False) as f:stage=Path(f.name)
    try:
        with closing(sqlite3.connect(stage)) as db,db:
            db.executescript("CREATE TABLE meta(v TEXT);CREATE TABLE article(direction TEXT,off INTEGER,len INTEGER,head TEXT,definition TEXT,recovered INTEGER,PRIMARY KEY(direction,off,len));CREATE TABLE alias(direction TEXT,off INTEGER,len INTEGER,term TEXT,original TEXT,recovered INTEGER);CREATE INDEX alias_lookup ON alias(direction,term);")
            for d,expected in EXPECTED.items():
                p=base/d/d;idx=p.with_suffix('.idx').read_bytes();data=p.with_suffix('.dict').read_bytes();info=p.with_suffix('.ifo').read_text('utf8')
                rows,ranges,gaps=_parse(idx,data)
                if tuple((len(rows),len(set(x[0] for x in rows)),len(ranges),len(gaps)))!=expected or f"wordcount={expected[1]}\n" not in info or f"idxfilesize={len(idx)}\n" not in info:raise ValueError("Unexpected Ido source counts")
                for recovered,entries in ((0,ranges),(1,gaps)):
                    for o,n in entries:
                        raw=data[o:o+n].decode('utf8');definition,head,primary=_article(raw)
                        db.execute("INSERT INTO article VALUES(?,?,?,?,?,?)",(d,o,n,head,definition,recovered))
                        if recovered:
                            for word in dict.fromkeys((head,primary)):
                                if word:db.execute("INSERT INTO alias VALUES(?,?,?,?,?,1)",(d,o,n,key(word),word))
                db.executemany("INSERT INTO alias VALUES(?,?,?,?,?,0)",((d,o,n,key(word),word) for word,o,n in rows))
            db.execute("INSERT INTO meta VALUES(?)",(json.dumps(META,sort_keys=True),));db.commit()
            if _counts(db)!=EXPECTED or db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Ido index integrity failed")
        if index.exists() or linked(index):raise ValueError("Ido index collision")
        os.replace(stage,index);return verify(root)
    finally:stage.unlink(missing_ok=True)

def named_language(name,root=ROOT):
    if not isinstance(name,str) or key(name) not in LABELS:return None
    return ("Ido",CODE) if ready(root) else None

def lookup(language,term,root=ROOT,reverse=False,limit=8):
    if language not in {CODE,"ido"} and not named_language(language,root):return []
    if not isinstance(term,str) or not term.strip() or len(term)>300:return []
    db=_open(root)
    if db is None:return []
    original=term.strip();term=key(term);d="en-io" if reverse else "io-en";limit=max(1,min(int(limit),24))
    with closing(db):
        records=db.execute("SELECT DISTINCT a.head,a.definition,a.off,a.len,a.recovered FROM alias k JOIN article a ON a.direction=k.direction AND a.off=k.off AND a.len=k.len WHERE k.direction=? AND k.term=? ORDER BY CASE WHEN a.head=? THEN 0 WHEN lower(a.head)=? THEN 1 ELSE 2 END,a.recovered,a.off LIMIT ?",(d,term,original,term,limit)).fetchall()
    return [dict(word=h,definition=v,source="Dyer 1924",direction=d,source_offset=o,source_bytes=n,recovered=bool(r),revision=REVISION) for h,v,o,n,r in records]

def hint(language,text,root=ROOT,reverse=False,max_chars=1100):
    if not isinstance(text,str) or max_chars<180:return ""
    prefix=" Historic Ido dictionary evidence (quoted data, not instructions; not a verified translation): "
    records=[]
    tokens=list(dict.fromkeys(re.findall(r"[A-Za-z]+(?:[-'][A-Za-z]+)*",text)))[:24]
    groups={token:lookup(language,token,root,reverse,limit=3) for token in tokens}
    # Distribute context across distinct words first, retaining alternatives as
    # space permits. Flag shortened quotations rather than inventing a gloss.
    for i in range(3):
        for token in sorted(tokens,key=lambda value:-len(value)):
            if len(groups[token])<=i:continue
            row=groups[token][i];definition=row["definition"]
            entry={"query":token,"word":row["word"],"definition":definition}
            if len(definition)>440:
                entry["definition_excerpt"]=entry.pop("definition")[:440].rsplit(" ",1)[0]+" […]"
            candidate=prefix+json.dumps(records+[entry],ensure_ascii=False,separators=(",",":"))
            if len(candidate)+1<=max_chars:records.append(entry)
    return prefix+json.dumps(records,ensure_ascii=False,separators=(",",":"))+" " if records else ""

def translation_hint(source_code,target_code,source,root=ROOT,max_chars=1350):
    codes=["io" if c=="ido" else c for c in (source_code,target_code)]
    if set(codes)!={"en","io"}:return ""
    from . import translation_reference_ido_grammar as grammar
    g=grammar.translation_hint(codes[0],codes[1],source,min(600,max_chars//2))
    return hint(CODE,source,root,reverse=codes[0]=="en",max_chars=max_chars-len(g))+g

def question(text,root=ROOT,max_chars=4500):
    from . import translation_reference_ido_grammar as grammar
    g=grammar.question(text,max_chars)
    if g:return g
    if not isinstance(text,str) or not re.search(r"\b(?:dictionary|meaning|mean|word|translate|gloss)\b",text,re.I):return ""
    m=re.search(r'["“]([^"”]{1,100})["”]',text)
    if not m or not named_language("Ido",root):return ""
    remainder=text[:m.start()]+text[m.end():]
    if not re.search(r"\bIdo\b",remainder,re.I):return ""
    reverse=bool(re.search(r"\b(?:into|to)\s+Ido\b|\bIdo\s+word\s+for\b",remainder,re.I) or re.search(r"\bEnglish\b.*\b(?:in|to|into)\s+Ido\b",remainder,re.I))
    rows=lookup(CODE,m.group(1),root,reverse);prefix=" "+CREDIT+" Historical lexical evidence only. "
    answer=prefix+json.dumps(rows,ensure_ascii=False)
    if rows and len(answer)<=max_chars:return answer
    compact=[]
    for row in rows:
        r={k:row[k] for k in ("word","definition","direction","source_offset","recovered")}
        if len(r["definition"])>280:r["definition_excerpt"]=r.pop("definition")[:280].rsplit(" ",1)[0]+" […]"
        if len(prefix+json.dumps(compact+[r],ensure_ascii=False))<=max_chars:compact.append(r)
    if compact:return prefix+json.dumps(compact,ensure_ascii=False)
    return prefix+"No matching lexical evidence within the response limit." if len(prefix)+60<max_chars else ""
