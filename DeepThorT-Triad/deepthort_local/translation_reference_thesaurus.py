"""Language-scoped semantic reference from pinned Open Multilingual Wordnet."""
from contextlib import closing
import hashlib,json,os,sqlite3,tarfile,tempfile,urllib.request
from pathlib import Path
from xml.etree import ElementTree as ET
from urllib.parse import urlsplit
from .translation_reference_db import ROOT, _safe_root, _verified, linked, key

URL="https://github.com/omwn/omw-data/releases/download/v2.0/omw-2.0.tar.xz"
REVISION="OMW v2.0"
SOURCE={"bytes":55846636,"sha256":"c369a2ad773a31e182ac4cc753132fa7c31ad423586d6783bacce08090cb8d7d"}
# Explicitly reviewed component licence files; unreviewed components not indexed.
ACCEPTED={"omw-arb","omw-bg","omw-ca","omw-cmn","omw-da","omw-el","omw-en","omw-es","omw-eu","omw-fi","omw-fr","omw-gl","omw-he","omw-hr","omw-id","omw-is","omw-it","omw-iwn","omw-ja","omw-lt","omw-nb","omw-nl","omw-nn","omw-pl","omw-pt","omw-ro","omw-sk","omw-sl","omw-sq","omw-sv","omw-th","omw-zsm"}
INDEX="omw-2.0-complete.sqlite"
META=json.dumps({"source":SOURCE,"release":REVISION,"lexicons":sorted(ACCEPTED)},sort_keys=True)

class _Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        p=urlsplit(newurl)
        if p.scheme!="https" or p.hostname not in {"github.com","release-assets.githubusercontent.com","objects.githubusercontent.com"}:
            raise ValueError("Unexpected OMW download destination")
        return super().redirect_request(req,fp,code,msg,headers,newurl)

def acquire(root=ROOT):
    root=_safe_root(root); dest=root/"omw-2.0.source.tar.xz"
    if _verified(dest,SOURCE):return dest
    if dest.exists() or dest.is_symlink():raise ValueError("Existing OMW source failed verification")
    stage=None
    try:
        with tempfile.NamedTemporaryFile(dir=root,delete=False) as out:
            stage=Path(out.name);n=0
            with urllib.request.build_opener(_Redirect()).open(urllib.request.Request(URL,headers={"User-Agent":"Cobble local language reference"}),timeout=90) as f:
                for b in iter(lambda:f.read(1024*1024),b""):
                    n+=len(b)
                    if n>SOURCE["bytes"]:raise ValueError("OMW size exceeds pin")
                    out.write(b)
        if not _verified(stage,SOURCE):raise ValueError("OMW digest mismatch")
        if dest.exists() or dest.is_symlink():raise ValueError("OMW source cache collision")
        os.replace(stage,dest);return dest
    finally:
        if stage is not None:stage.unlink(missing_ok=True)

def build(source,root=ROOT):
    source=Path(source);root=_safe_root(root)
    if not _verified(source,SOURCE):raise ValueError("OMW source verification failed")
    target=root/INDEX
    if target.exists() or target.is_symlink():return verify(root,source)
    with tempfile.NamedTemporaryFile(dir=root,delete=False) as out:stage=Path(out.name)
    try:
        with closing(sqlite3.connect(stage)) as db, db:
            db.executescript("""CREATE TABLE meta(v TEXT NOT NULL); CREATE TABLE lexicon(id TEXT PRIMARY KEY,code TEXT,name TEXT,license TEXT,citation TEXT,notice TEXT); CREATE TABLE synset(lexicon TEXT,id TEXT,ili TEXT,pos TEXT,definition TEXT,relations TEXT,PRIMARY KEY(lexicon,id)); CREATE TABLE sense(lexicon TEXT,form TEXT,head TEXT,synset TEXT,PRIMARY KEY(lexicon,form,head,synset)) WITHOUT ROWID; CREATE INDEX sense_synset ON sense(lexicon,synset); CREATE INDEX lex_code ON lexicon(code); CREATE INDEX synset_ili ON synset(ili);""")
            notices={}; lexicons={}
            with tarfile.open(source,"r:xz") as archive:
                for member in archive:
                    parts=member.name.split("/")
                    if len(parts)!=3 or parts[0]!="omw-2.0" or parts[1] not in ACCEPTED or not member.isfile():continue
                    lex=parts[1]
                    if parts[2]=="LICENSE":
                        if member.size>65536:raise ValueError("OMW licence exceeds bound")
                        notices[lex]=archive.extractfile(member).read().decode("utf8",errors="replace")
                    elif parts[2]==lex+".xml":
                        if member.size>200*1024**2:raise ValueError("OMW member exceeds bound")
                        for event,e in ET.iterparse(archive.extractfile(member),events=("start","end")):
                            tag=e.tag.rsplit("}",1)[-1]
                            if event=="start" and tag=="Lexicon":
                                if e.get("id")!=lex:raise ValueError("Unexpected lexicon identity")
                                lexicons[lex]=(lex,e.get("language",""),e.get("label",""),e.get("license",""),e.get("citation",""))
                            elif event=="end" and tag=="LexicalEntry":
                                lemma=e.find("Lemma")
                                if lemma is not None:
                                    head=lemma.get("writtenForm","")
                                    forms={head}|{f.get("writtenForm","") for f in e.findall("Form")}
                                    synsets={s.get("synset","") for s in e.findall("Sense")}
                                    db.executemany("INSERT OR IGNORE INTO sense VALUES(?,?,?,?)",[(lex,key(f),head,s) for f in forms if f and head and len(f)<=240 for s in synsets if s])
                                e.clear()
                            elif event=="end" and tag=="Synset":
                                definition="; ".join(x.text or "" for x in e.findall("Definition"))
                                rel=[{"type":x.get("relType"),"target":x.get("target")} for x in e.findall("SynsetRelation")]
                                db.execute("INSERT INTO synset VALUES(?,?,?,?,?,?)",(lex,e.get("id"),e.get("ili",""),e.get("partOfSpeech",""),definition,json.dumps(rel,ensure_ascii=False)))
                                e.clear()
            if set(notices)!=ACCEPTED or set(lexicons)!=ACCEPTED:raise ValueError("OMW lexicon or licence missing")
            db.executemany("INSERT INTO lexicon VALUES(?,?,?,?,?,?)",[(*lexicons[k],notices[k]) for k in sorted(lexicons)])
            db.execute("INSERT INTO meta VALUES (?)",(META,));db.commit()
            if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("OMW index integrity failure")
        if target.exists() or target.is_symlink():raise ValueError("OMW index collision")
        os.replace(stage,target)
        return verify(root,source)
    finally:stage.unlink(missing_ok=True)

def _open(root):
    p=Path(root)/INDEX
    if not p.is_file() or linked(p) or linked(Path(root)) or linked(Path(root).parent):return None
    db=sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1",uri=True);db.execute("PRAGMA trusted_schema=OFF")
    if db.execute("SELECT v FROM meta").fetchone()[0]!=META:db.close();return None
    return db

def verify(root=ROOT,source=None):
    source=Path(source) if source else Path(root)/"omw-2.0.source.tar.xz"
    if not _verified(source,SOURCE):raise ValueError("OMW source mismatch")
    db=_open(root)
    if db is None:raise ValueError("OMW index missing")
    try:
        if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("OMW index damaged")
        return {"lexicons":db.execute("SELECT COUNT(*) FROM lexicon").fetchone()[0],"synsets":db.execute("SELECT COUNT(*) FROM synset").fetchone()[0],"form_senses":db.execute("SELECT COUNT(*) FROM sense").fetchone()[0]}
    finally:db.close()

def lookup(language,form,root=ROOT,limit=5):
    db=None
    language=_language(language)
    try:
        db=_open(root)
        if db is None:return []
        rows=[]
        for lex,sid,head,pos,definition,relations,license,citation in db.execute("SELECT DISTINCT l.id,s.id,f.head,s.pos,s.definition,s.relations,l.license,l.citation FROM sense f JOIN lexicon l ON f.lexicon=l.id JOIN synset s ON s.lexicon=f.lexicon AND s.id=f.synset WHERE l.code=? AND f.form=? LIMIT ?",(language,key(form),max(1,min(limit,12)))):
            synonyms=[{"word":x[0]} for x in db.execute("SELECT DISTINCT head FROM sense WHERE lexicon=? AND synset=? AND head<>? LIMIT 30",(lex,sid,head))]
            data={"pos":pos,"senses":[{"glosses":[definition] if definition else [],"synonyms":synonyms}],"semantic_relations":json.loads(relations)[:30]}
            rows.append({"head":head,"data":data,"source":URL,"revision":REVISION+" / "+lex,"license":license,"attribution":citation})
        return rows
    except (sqlite3.Error,OSError,ValueError,TypeError):return []
    finally:
        if db is not None:db.close()

def _language(code):
    # The Chinese source is explicitly simplified Mandarin, never infer
    # traditional script for zh-Hant. Written Norwegian variants stay separate.
    return {"ar":"arb","ms":"zsm","zh":"cmn-Hans","cmn":"cmn-Hans","zh-Hans":"cmn-Hans"}.get(code,code)

def ready(root=ROOT):
    try:
        db=_open(root)
        if db is None:return False
        db.close()
        return (Path(root)/"omw-2.0.source.tar.xz").is_file()
    except (sqlite3.Error,OSError,ValueError):return False

def translation_hint(source,target,text,root=ROOT,max_chars=600):
    """Explicit interlingual synset links, not a sentence translator."""
    from .translation_reference_db import words
    a,b=_language(source),_language(target)
    if not a or not b or a==b or max_chars<140:return ""
    db=None
    try:
        db=_open(root)
        if db is None:return ""
        result={}
        for form in sorted(set(words(text)[:40]),key=lambda term:(-len(term),term)):
            rows=db.execute("""SELECT DISTINCT f.head,t.head,st.ili,st.pos,lt.id
                FROM sense f JOIN lexicon ls ON f.lexicon=ls.id
                JOIN synset st ON st.lexicon=f.lexicon AND st.id=f.synset
                JOIN synset su ON su.ili=st.ili AND st.ili GLOB 'i[0-9]*' AND su.pos=st.pos
                JOIN lexicon lt ON lt.id=su.lexicon
                JOIN sense t ON t.lexicon=su.lexicon AND t.synset=su.id
                WHERE ls.code=? AND f.form=? AND lt.code=? LIMIT 8""",(a,key(form),b)).fetchall()
            if rows:result[form]=[{"candidate":r[1],"concept":r[2],"pos":r[3],"lexicon":r[4]} for r in rows]
        prefix=" Local OMW shared-concept candidate words (check context and inflection): "
        while result:
            hint=prefix+json.dumps(result,ensure_ascii=False,separators=(",",":"))+". "
            if len(hint)<=max_chars:return hint
            last=next(reversed(result))
            if len(result[last])>1:result[last].pop()
            else:result.pop(last)
        return ""
    except (sqlite3.Error,OSError,ValueError,TypeError):return ""
    finally:
        if db is not None:db.close()
