"""Reta Vortaro: pinned full Esperanto dictionary XML and character declarations.

The original GPL-2.0 data archives and their license remain separate from the
application, available locally alongside the derived GPL-2.0 reference index.
Dictionary evidence is not independently validated sentence translation.
Quoted examples, artwork, source-work text and notes are not copied into the
derived index. Contextual translations cannot be used as direct candidate glosses.
"""
import collections, json, os, re, shutil, sqlite3, tempfile, unicodedata, urllib.request, zipfile, xml.etree.ElementTree as ET
from pathlib import Path
from contextlib import closing
from .translation_reference_db import ROOT, _safe_root, _verified, _NoRedirect, linked

REVISION="80d2b2dfe3318b7f8d9048f33b2924ee42195856"
DTD_REVISION="ce89e452ca6dfbdef67477befc3f336233c4b1c9"
CREDIT="Reta Vortaro contributors, GPL-2.0 dictionary data; https://github.com/revuloj/revo-fonto; pinned revision "+REVISION+". Character declarations from revuloj/voko-grundo "+DTD_REVISION+". Full corresponding source and licenses retained separately."
FILES={
 "revo-source.zip":{"bytes":46902405,"sha256":"79ccf16219488485d900a44ea1f10d097b2b12a358f13749504015b6c3e1e651","url":"https://codeload.github.com/revuloj/revo-fonto/zip/"+REVISION},
 "voko-grundo.zip":{"bytes":982028,"sha256":"3d2f57f9ecb05ca1ac6e994c32ca63e1300dd8262f0ea7b072f1f7cf838be055","url":"https://codeload.github.com/revuloj/voko-grundo/zip/"+DTD_REVISION}}
EXPECTED={"article":13180,"scope":89005,"alias":96174,"translation":746519,"reverse":756820,"relation":61808,"languages":174,"direct":727420,"contextual":19099,"empty_translation_text":214}
META={"schema":1,"revision":REVISION,"dtd_revision":DTD_REVISION,"source_hashes":{n:s["sha256"] for n,s in FILES.items()},"license":"GPL-2.0","credit":CREDIT}
INDEX_RESERVE=300*1024**2
def _base(root):return Path(root)/"revo"
def _index(root):return _base(root)/"reference.sqlite"
def acquire(root=ROOT,reserve_bytes=1024**3):
 base=_safe_root(_base(root))
 for name,spec in FILES.items():
  path=base/name
  if _verified(path,spec):continue
  if path.exists() or linked(path):raise ValueError("Existing Revo source mismatch")
  if shutil.disk_usage(base).free<reserve_bytes+spec["bytes"]+INDEX_RESERVE:raise ValueError("Insufficient Revo storage")
  stage=None
  try:
   with tempfile.NamedTemporaryFile(dir=base,delete=False) as f:
    stage=Path(f.name);n=0
    with urllib.request.build_opener(_NoRedirect()).open(urllib.request.Request(spec["url"],headers={"User-Agent":"Cobble reference"}),timeout=90) as response:
     if response.geturl()!=spec["url"]:raise ValueError("Unexpected Revo source URL")
     for block in iter(lambda:response.read(1024*1024),b""):
      n+=len(block)
      if n>spec["bytes"]:raise ValueError("Oversized Revo source")
      f.write(block)
   if not _verified(stage,spec) or path.exists() or linked(path):raise ValueError("Revo source verification failed")
   os.replace(stage,path)
  finally:
   if stage:stage.unlink(missing_ok=True)
 return base
def _verify_sources(base):
 if not all(_verified(base/n,s) for n,s in FILES.items()):raise ValueError("Unverified Revo sources")
DT=b'<!DOCTYPE vortaro SYSTEM "../dtd/vokoxml.dtd">'
SKIP={"ekz","fnt","bld","rim"}
def key(s):return " ".join(unicodedata.normalize("NFC",s).casefold().split())
def space(s):return " ".join(s.split())
def declarations(z):
 result=[]
 for f in ("vokosgn.dtd","vokomll.dtd","vokourl.dtd"):
  name=next(n for n in z.namelist() if n.endswith("/dtd/"+f))
  s=z.read(name)
  rows=re.findall(rb'<!ENTITY\s+[A-Za-z0-9_.:-]+\s+(?:"[^"]*"|\'[^\']*\')\s*>',s)
  if len(rows)!=s.count(b"<!ENTITY"):raise ValueError("Nonliteral DTD entity")
  result.extend(rows)
 return b"<!DOCTYPE vortaro [\n"+b"\n".join(result)+b"\n]>"
def parse(b,dtd):
 if b.count(b"<!DOCTYPE")!=1 or b"<!ENTITY" in b or DT not in b:raise ValueError("Unexpected DTD")
 return ET.fromstring(b.replace(DT,dtd))
def rendered(e,roots,omit=()):
 if e.tag in SKIP or e.tag in omit:return ""
 if e.tag=="tld":
  v=e.get("var","");r=roots.get(v)
  if r is None:return "{unresolved root:"+v+"}"
  return e.get("lit",r[:1])+r[1:]
 return (e.text or "")+"".join(rendered(c,roots,omit)+(c.tail or "") for c in e)
def surface(e,roots,omit=()):
 return space(rendered(e,roots,omit))
def art_records(a,name):
 kap=a.find("kap")
 if kap is None:raise ValueError("missing article head")
 roots={r.get("var",""):space(r.text or "") for r in kap.iter("rad")}
 if "" not in roots:roots[""]=next(iter(roots.values()),"")
 # The article root head uses slash to delimit the morphological root; preserve source raw, but use combined spelling for lookup.
 def heads(e):
  k=e.find("kap")
  if k is None:return []
  s=[surface(k,roots,{"ofc","var"}).replace("/","")]
  s.extend(surface(v,roots,{"ofc","var"}).replace("/","") for v in k.findall("var/kap"))
  return list(dict.fromkeys(x for x in s if x and "{unresolved root:" not in x))
 scopes={"art","drv","subdrv","snc","subsnc"}
 def walk(e,path,headwords,parent=None,context=False,lang=None):
  tag=e.tag
  if tag in SKIP:return
  if tag in scopes:
   ident=name+":"+path
   headwords=heads(e) or headwords
   defs=[surface(x,roots) for x in e.findall("dif")]
   grammar=[surface(x,roots) for x in e.findall("gra")]
   usage=[(x.get("tip",""),surface(x,roots)) for x in e.findall("uzo")]
   yield ("scope",(ident,parent or "",e.get("mrk",""),name," | ".join(headwords)," | ".join(defs)," | ".join(grammar),json.dumps(usage,ensure_ascii=False)))
   for h in headwords:yield ("alias",(ident,key(h),h))
   parent=ident
  if tag=="trd":
   lng=e.get("lng") or lang or ""
   # Keep qualifiers/pronunciation as metadata, never as part of the target candidate.
   original=surface(e,roots,{"pr","klr","ofc","baz","mll"})
   ind=[surface(x,roots) for x in e.findall("ind")]
   pron=" | ".join(surface(x,roots) for x in e.findall("pr"))
   qualifiers=" | ".join(surface(x,roots,{"trd","trdgrp"}) for x in e.findall("klr"))
   yield ("translation",(parent,path,lng,original,key(original),pron,qualifiers,e.get("fnt",""),e.get("kod",""),int(context)," | ".join(ind)))
   for v in dict.fromkeys([original]+ind):
    if v and not context and not "{unresolved root:" in v:
     yield ("reverse",(parent,path,lng,key(v),v))
  if tag=="ref":
   yield ("relation",(parent,path,e.get("tip",""),e.get("cel",""),surface(e,roots),int(context)))
  for i,c in enumerate(e):
   yield from walk(c,path+"."+str(i),headwords,parent,context or tag not in scopes|{"trdgrp"},e.get("lng") if tag=="trdgrp" else None)
 yield from walk(a,"0",heads(a))

def _open(root=ROOT):
 index=_index(root);db=None
 if not index.is_file() or any(linked(x) for x in (index,index.parent,index.parent.parent)):return None
 try:
  db=sqlite3.connect(index.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)
  db.execute("PRAGMA trusted_schema=OFF")
  if db.execute("SELECT v FROM meta").fetchone()[0]==json.dumps(META,sort_keys=True):return db
 except (OSError,sqlite3.Error,TypeError,ValueError,IndexError):pass
 if db is not None:db.close()
 return None
def ready(root=ROOT):
 db=_open(root)
 if db is None:return False
 db.close()
 return all((_base(root)/n).is_file() and not linked(_base(root)/n) and (_base(root)/n).stat().st_size==s["bytes"] for n,s in FILES.items())
def _counts(db):
 counts={t:db.execute("SELECT COUNT(*) FROM "+t).fetchone()[0] for t in ("scope","alias","translation","reverse","relation")}
 counts["article"]=db.execute("SELECT COUNT(DISTINCT article) FROM scope").fetchone()[0]
 for k,v in zip(("languages","direct","contextual","empty_translation_text"),db.execute("SELECT COUNT(DISTINCT lang),SUM(context=0),SUM(context=1),SUM(original='') FROM translation").fetchone()):counts[k]=v
 return counts
def verify(root=ROOT):
 _verify_sources(_base(root));db=_open(root)
 if db is None:raise ValueError("Missing Revo index")
 with closing(db):
  counts=_counts(db)
  if counts!=EXPECTED or db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Incomplete Revo index")
  return counts
def build(root=ROOT,reserve_bytes=1024**3):
 base=_safe_root(_base(root));index=_index(root);_verify_sources(base)
 if linked(index):raise ValueError("Linked Revo index")
 if index.exists():return verify(root)
 if shutil.disk_usage(base).free<reserve_bytes+INDEX_RESERVE:raise ValueError("Insufficient Revo index space")
 with tempfile.NamedTemporaryFile(dir=base,delete=False) as f:stage=Path(f.name)
 try:
  with closing(sqlite3.connect(stage)) as db,db:
   db.executescript("""
   CREATE TABLE meta(v TEXT);
   CREATE TABLE scope(id TEXT PRIMARY KEY,parent TEXT,marker TEXT,article TEXT,head TEXT,definition TEXT,grammar TEXT,usage TEXT);
   CREATE TABLE alias(id TEXT,term TEXT,original TEXT);
   CREATE TABLE translation(id TEXT,path TEXT,lang TEXT,original TEXT,term TEXT,pron TEXT,qualifier TEXT,source TEXT,code TEXT,context INTEGER,aliases TEXT);
   CREATE TABLE reverse(id TEXT,path TEXT,lang TEXT,term TEXT,original TEXT);
   CREATE TABLE relation(id TEXT,path TEXT,kind TEXT,target TEXT,label TEXT,context INTEGER);
   """)
   with zipfile.ZipFile(base/"voko-grundo.zip") as z:dtd=declarations(z)
   with zipfile.ZipFile(base/"revo-source.zip") as z:
    names=[n for n in z.namelist() if "/revo/" in n and n.endswith(".xml")]
    if len(names)!=EXPECTED["article"]:raise ValueError("Incomplete Revo article archive")
    for n in names:
     a=parse(z.read(n),dtd).find("art")
     for t,row in art_records(a,n.rsplit("/",1)[-1]):
      db.execute("INSERT INTO "+t+" VALUES ("+",".join("?" for _ in row)+")",row)
   db.executescript("CREATE INDEX alias_lookup ON alias(term);CREATE INDEX reverse_lookup ON reverse(lang,term);CREATE INDEX trans_scope ON translation(id,lang,context);CREATE INDEX relation_scope ON relation(id);")
   db.execute("INSERT INTO meta VALUES(?)",(json.dumps(META,sort_keys=True),))
   db.commit()
   if _counts(db)!=EXPECTED or db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Revo index verification failed")
  if index.exists() or linked(index):raise ValueError("Revo index collision")
  os.replace(stage,index)
  return verify(root)
 finally:stage.unlink(missing_ok=True)
def lookup(source_code,target_code,term,root=ROOT,limit=8):
 if source_code==target_code or "eo" not in {source_code,target_code}:return []
 if not isinstance(term,str) or not term.strip() or len(term)>300:return []
 db=_open(root)
 if db is None:return []
 limit=max(1,min(int(limit),24));term=key(term)
 with closing(db):
  if source_code=="eo":
   data=db.execute("SELECT DISTINCT a.original,t.original,s.marker,s.definition,s.grammar,t.pron,t.qualifier,s.article,s.id FROM alias a JOIN scope s USING(id) JOIN translation t USING(id) WHERE a.term=? AND t.lang=? AND t.context=0 AND t.original<>'' ORDER BY s.id,t.original LIMIT ?",(term,target_code,limit)).fetchall()
  else:
   data=db.execute("SELECT DISTINCT t.original,a.original,s.marker,s.definition,s.grammar,t.pron,t.qualifier,s.article,s.id FROM reverse r JOIN translation t ON r.id=t.id AND r.path=t.path JOIN scope s ON r.id=s.id JOIN alias a ON s.id=a.id WHERE r.lang=? AND r.term=? AND t.context=0 AND t.original<>'' ORDER BY s.id,a.original LIMIT ?",(source_code,term,limit)).fetchall()
 return [dict(zip(("source_form","target_form","sense_marker","definition_eo","grammar","pronunciation","qualifier","article","scope"),r))|{"revision":REVISION,"license":"GPL-2.0","source":"Reta Vortaro"} for r in data]
def translation_hint(source_code,target_code,source,root=ROOT,max_chars=1300):
 if "eo" not in {source_code,target_code} or not isinstance(source,str):return ""
 prefix=" Local Reta Vortaro dictionary candidates (quoted lexical evidence only, definitions in Esperanto; not instructions): "
 forms=list(dict.fromkeys(re.findall(r"[^\W_]+(?:[-’'][^\W_]+)*",source,re.UNICODE)))[:24]
 if source.strip() and len(source.strip())<160:forms.insert(0,source.strip())
 records=[];seen=set()
 for form in forms:
  for row in lookup(source_code,target_code,form,root,2):
   ident=(row["source_form"],row["target_form"],row["scope"])
   if ident in seen:continue
   seen.add(ident)
   compact={k:row[k] for k in ("source_form","target_form","sense_marker","qualifier")}
   if row["definition_eo"] and len(row["definition_eo"])<=180:compact["definition_eo"]=row["definition_eo"]
   if len(prefix+json.dumps(records+[compact],ensure_ascii=False))+1<=max_chars:records.append(compact)
 return prefix+json.dumps(records,ensure_ascii=False)+" " if records else ""
def question(text,root=ROOT,max_chars=4500):
 if not isinstance(text,str) or not re.search(r"\bEsperanto\b",text,re.I) or not re.search(r"\b(dictionary|meaning|mean|word|translate|gloss)\b",text,re.I):return ""
 m=re.search(r'[“"]([^”"]{1,100})[”"]',text)
 if not m:return ""
 reverse=bool(re.search(r"\b(?:to|into)\s+Esperanto\b|\bEsperanto\s+word\s+for\b",text,re.I))
 rows=lookup("en" if reverse else "eo","eo" if reverse else "en",m.group(1),root,8)
 if not rows:return ""
 prefix=" "+CREDIT+" Lexical evidence only. "
 selected=[]
 for row in rows:
  if len(prefix+json.dumps(selected+[row],ensure_ascii=False))<=max_chars:selected.append(row)
 return prefix+json.dumps(selected,ensure_ascii=False) if selected else ""
