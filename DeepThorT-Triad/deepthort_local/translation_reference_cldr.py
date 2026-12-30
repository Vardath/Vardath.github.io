"""Complete Unicode CLDR 49 production and below-basic locale data (Unicode-3.0).
Only same-semantic-path locale labels are cross-language candidates. Locale
data is not a general dictionary and inherited/placeholder values are not
invented. Publisher archives and their legal notices remain intact.
"""
from contextlib import closing,ExitStack
from pathlib import Path
import hashlib,json,os,re,shutil,sqlite3,tempfile,urllib.request,zipfile
import xml.etree.ElementTree as ET
from .translation_reference_db import ROOT,_safe_root,_verified,_NoRedirect,linked,key,words

RELEASE="49"
BASE="https://unicode.org/Public/cldr/49/"
LICENSE="Unicode-3.0"
MANIFEST={
 "cldr-common-49.zip":{"bytes":37372589,"sha256":"78403d8d6fb1fed6e208bf9001bf5be00bb5abfd9f8110dae062bf49309d6a89","sha512":"c704a2baf9ce4e28f40e242f8b2fbd0123579bb2c56daaaf8a92d72abd02485a1f60095c3cc4fe89eaf2d5c9f5fd07954c2eaee88839f97e18b1ff37cd62e2d8"},
 "cldr-exemplars-delta-49.zip":{"bytes":39086793,"sha256":"431005849467937da777c8ee70009a8d45042fcd5a25e9e5b432b50d081d8c67","sha512":"8c0331f4927833499d24a716e2d072a87ae169098d41886d3ae51028e4f5033f8c139339c2c8b073b59da8431663c91ed15d24a61aaa78305994e22326521836"}
}
EXPECTED_LOCALES=2689
EXPECTED_COUNTS={"archive_files":5224,"label_records":779977,"candidate_records":572422,"supplemental_rules":312,"rule_locale_links":1540}
SCHEMA=2
def _base(root):return Path(root)/"cldr-complete"
def _meta():return json.dumps({"release":RELEASE,"schema":SCHEMA,"sources":MANIFEST,"license":LICENSE},sort_keys=True)
def _valid(p,spec):
    if not _verified(p,spec):return False
    h=hashlib.sha512()
    with p.open("rb") as f:
        for b in iter(lambda:f.read(1024*1024),b""):h.update(b)
    return h.hexdigest()==spec["sha512"]
def acquire(name,root=ROOT,reserve_bytes=1024**3):
    spec=MANIFEST[name];base=_safe_root(_base(root));p=base/name
    if _valid(p,spec):return p
    if p.exists() or linked(p):raise ValueError("Unexpected CLDR archive")
    if shutil.disk_usage(base).free<reserve_bytes+spec["bytes"]:raise OSError("CLDR storage reserve")
    part=None
    try:
        with tempfile.NamedTemporaryFile(dir=base,delete=False) as f:
            part=Path(f.name);n=0;url=BASE+name
            with urllib.request.build_opener(_NoRedirect()).open(urllib.request.Request(url,headers={"User-Agent":"Cobble offline locale reference"}),timeout=120) as response:
                if response.geturl()!=url:raise ValueError("Unexpected CLDR source")
                for b in iter(lambda:response.read(1024*1024),b""):
                    n+=len(b)
                    if n>spec["bytes"]:raise ValueError("Oversized CLDR archive")
                    f.write(b)
        if not _valid(part,spec):raise ValueError("CLDR digest mismatch")
        os.replace(part,p);part=None;return p
    finally:
        if part:part.unlink(missing_ok=True)
def _open(root):
    base=_base(root);p=base/"reference.sqlite";db=None
    if not p.is_file() or linked(p) or linked(base):return None
    try:
        db=sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1",uri=True);db.execute("PRAGMA trusted_schema=OFF")
        if dict(db.execute("SELECT k,v FROM metadata"))=={"identity":_meta(),"complete":"1"}:return db
    except (sqlite3.Error,OSError,ValueError):pass
    if db:db.close()
    return None
def _leafs(node,path=(),draft="approved"):
    # Keep every semantic attribute except non-distinguishing revision metadata.
    draft=node.get("draft",draft)
    attrs=tuple(sorted((k,v) for k,v in node.attrib.items() if k not in ("draft","references")))
    path=path+((node.tag,attrs),)
    if len(node)==0:
        value=(node.text or "").strip()
        if value and value not in ("↑↑↑","∅∅∅"):
            yield path,value,draft
    for child in node:yield from _leafs(child,path,draft)
def _category(path):
    if len(path)<2:return ""
    section=path[1][0];leaf=path[-1][0]
    if section=="localeDisplayNames" and leaf in ("language","script","territory","variant","key","type","subdivision"):return "name"
    if section=="dates" and leaf in ("day","month","quarter","dayPeriod","era","relative","city","exemplarCity"):return "calendar"
    if section=="numbers" and leaf in ("displayName","symbol","decimal","group","minusSign","plusSign","percentSign"):return "number"
    if section=="units" and leaf in ("displayName","unitPattern","perUnitPattern"):return "unit"
    return ""
def build(root=ROOT,reserve_bytes=1024**3,progress=None):
    base=_safe_root(_base(root));final=base/"reference.sqlite";stage=base/"reference.part"
    for name,spec in MANIFEST.items():
        if not _valid(base/name,spec):raise ValueError("CLDR archive unavailable")
    if final.exists():return verify(root)
    if linked(final) or linked(stage):raise ValueError("Linked CLDR index")
    if stage.exists():
        with closing(sqlite3.connect(stage.resolve().as_uri()+"?mode=ro",uri=True)) as old:
            if dict(old.execute("SELECT k,v FROM metadata")).get("identity")!=_meta():raise ValueError("Unrecognized CLDR stage")
        stage.unlink()
    try:
        with closing(sqlite3.connect(stage)) as db,db,ExitStack() as stack:
            db.executescript("""CREATE TABLE metadata(k TEXT PRIMARY KEY,v TEXT NOT NULL);CREATE TABLE notice(name TEXT PRIMARY KEY,value BLOB NOT NULL);
            CREATE TABLE files(name TEXT PRIMARY KEY,origin TEXT NOT NULL,bytes INTEGER NOT NULL,nodes INTEGER NOT NULL);
            CREATE TABLE locale(code TEXT PRIMARY KEY,origin TEXT NOT NULL);
            CREATE TABLE path(id INTEGER PRIMARY KEY,semantic TEXT UNIQUE NOT NULL,category TEXT NOT NULL);
            CREATE TABLE rule(id INTEGER PRIMARY KEY,file TEXT NOT NULL,kind TEXT NOT NULL,xml TEXT NOT NULL);
            CREATE TABLE rule_locale(locale TEXT NOT NULL,rule INTEGER NOT NULL,PRIMARY KEY(locale,rule)) WITHOUT ROWID;
            CREATE TABLE label(locale TEXT NOT NULL,path INTEGER NOT NULL,normalized TEXT NOT NULL,value TEXT NOT NULL,draft TEXT NOT NULL,PRIMARY KEY(locale,path,value)) WITHOUT ROWID;""")
            db.execute("INSERT INTO metadata VALUES('identity',?)",(_meta(),))
            archives={}
            for name in MANIFEST:
                z=stack.enter_context(zipfile.ZipFile(base/name));archives[name]=z
                if z.testzip() is not None:raise ValueError("CLDR archive CRC")
                db.execute("INSERT INTO notice VALUES(?,?)",(name,z.read("LICENSE")))
            files={}
            # Common production data takes priority; delta contributes every additional file.
            for name,z in archives.items():
                for info in z.infolist():
                    if not info.is_dir():files.setdefault(info.filename,(name,z,info))
            paths={};n=0
            for filename,(origin,z,info) in sorted(files.items()):
                nodes=0
                if filename.endswith(".xml") and not filename.startswith(("common/testData/","keyboards/test/")):
                    with z.open(info) as src:doc=ET.parse(src).getroot()
                    nodes=sum(1 for _ in doc.iter())
                    if filename.startswith("common/supplemental/"):
                        for node in doc.iter():
                            codes=node.get("locales","").split()
                            if not codes:continue
                            ident=db.execute("INSERT INTO rule(file,kind,xml) VALUES(?,?,?)",(filename,node.tag,ET.tostring(node,encoding="unicode"))).lastrowid
                            db.executemany("INSERT OR IGNORE INTO rule_locale VALUES(?,?)",((code,ident) for code in codes if re.fullmatch(r"[A-Za-z0-9_-]+",code)))
                    if re.fullmatch(r"common/main/[A-Za-z0-9_]+\.xml",filename):
                        locale=Path(filename).stem;db.execute("INSERT INTO locale VALUES(?,?)",(locale,origin))
                        labels=[]
                        for path,value,draft in _leafs(doc):
                            if len(path)<2 or path[1][0]=="identity":continue
                            serial=json.dumps(path,ensure_ascii=False,separators=(",",":"))
                            ident=paths.get(serial)
                            if ident is None:
                                ident=db.execute("INSERT INTO path(semantic,category) VALUES(?,?)",(serial,_category(path))).lastrowid;paths[serial]=ident
                            labels.append((locale,ident,key(value),value,draft))
                        db.executemany("INSERT OR IGNORE INTO label VALUES(?,?,?,?,?)",labels)
                db.execute("INSERT INTO files VALUES(?,?,?,?)",(filename,origin,info.file_size,nodes));n+=1
                if n%100==0:
                    db.commit()
                    if progress:progress(n)
                    if shutil.disk_usage(base).free<reserve_bytes:raise OSError("CLDR index storage reserve")
            if db.execute("SELECT count(*) FROM locale").fetchone()[0]!=EXPECTED_LOCALES:raise ValueError("Missing CLDR locales")
            db.execute("CREATE INDEX label_norm ON label(locale,normalized,path)")
            counts=_counts(db)
            if any(counts[k]!=v for k,v in EXPECTED_COUNTS.items()):raise ValueError("Incomplete CLDR records")
            db.execute("INSERT INTO metadata VALUES('complete','1')");db.commit()
            if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("CLDR index integrity")
        os.replace(stage,final);return verify(root)
    finally:stage.unlink(missing_ok=True)
def _counts(db):
    return {"locales":db.execute("SELECT count(*) FROM locale").fetchone()[0],
            "archive_files":db.execute("SELECT count(*) FROM files").fetchone()[0],
            "xml_nodes":db.execute("SELECT sum(nodes) FROM files").fetchone()[0],
            "label_records":db.execute("SELECT count(*) FROM label").fetchone()[0],
            "supplemental_rules":db.execute("SELECT count(*) FROM rule").fetchone()[0],
            "rule_locale_links":db.execute("SELECT count(*) FROM rule_locale").fetchone()[0],
            "candidate_records":db.execute("SELECT count(*) FROM label JOIN path ON label.path=path.id WHERE path.category!=''").fetchone()[0]}
def coverage(root=ROOT):
    db=_open(root)
    if db is None:return {"installed":False,"expected_locales":EXPECTED_LOCALES,"expected_counts":EXPECTED_COUNTS}
    with closing(db):return {"installed":True,**_counts(db),"release":RELEASE,"license":LICENSE}
def verify(root=ROOT):
    for name,spec in MANIFEST.items():
        if not _valid(_base(root)/name,spec):raise ValueError("CLDR source altered")
    db=_open(root)
    if db is None:raise ValueError("Incomplete CLDR index")
    with closing(db):
        n=db.execute("SELECT count(*) FROM locale").fetchone()[0]
        if n!=EXPECTED_LOCALES or db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("CLDR coverage or integrity")
        result=_counts(db)
        if any(result[k]!=v for k,v in EXPECTED_COUNTS.items()):raise ValueError("Incomplete CLDR reference records")
        return result
def ready(root=ROOT):
    if not all((_base(root)/n).is_file() and not linked(_base(root)/n) for n in MANIFEST):return False
    db=_open(root)
    if db is None:return False
    db.close();return True
def install(root=ROOT,reserve_bytes=1024**3,progress=None):
    for name in MANIFEST:acquire(name,root,reserve_bytes)
    return build(root,reserve_bytes,progress)
def _locales(code):
    raw=code.replace("-","_")
    # Use data explicitly published for the named language. Do not infer
    # a regional spelling when the caller did not supply a locale.
    return list(dict.fromkeys([raw,raw.split("_")[0]]))
def candidates(source,target,forms,root=ROOT,limit=4):
    if not source or not target or source==target:return {}
    db=_open(root)
    if db is None:return {}
    result={}
    with closing(db):
        for form in list(dict.fromkeys(forms))[:40]:
            hits=[];seen=set()
            for a in _locales(source):
                for b in _locales(target):
                    args=(b,a,key(form),max(1,min(20,limit*4)))
                    rows=db.execute("""SELECT x.value,y.value,p.category,p.semantic,x.draft,y.draft
                      FROM label x JOIN path p ON x.path=p.id JOIN label y ON y.path=p.id AND y.locale=?
                      WHERE x.locale=? AND x.normalized=? AND p.category!=''
                      AND x.draft NOT IN ('unconfirmed','provisional') AND y.draft NOT IN ('unconfirmed','provisional')
                      ORDER BY p.category,x.path LIMIT ?""",args)
                    for x,y,category,semantic,xd,yd in rows:
                        ident=(key(y),category)
                        if ident in seen or not y or y in ("↑↑↑","∅∅∅"):continue
                        seen.add(ident);hits.append({"target":y,"category":category,"semantic_path":json.loads(semantic),"source_locale":a,"target_locale":b,"draft":[xd,yd]})
                        if len(hits)>=limit:break
                    if len(hits)>=limit:break
                if len(hits)>=limit:break
            if hits:result[form]=hits
    return result
def locale_rules(code,root=ROOT,kind=None,limit=50):
    if not isinstance(code,str) or not re.fullmatch(r"[A-Za-z0-9_-]+",code):return []
    db=_open(root)
    if db is None:return []
    result=[];seen=set()
    with closing(db):
        for loc in _locales(code):
            for ident,file,tag,xml in db.execute("SELECT r.id,r.file,r.kind,r.xml FROM rule_locale l JOIN rule r ON l.rule=r.id WHERE l.locale=? AND (? IS NULL OR r.kind=?) ORDER BY r.id LIMIT ?",(loc,kind,kind,max(1,min(100,limit)))):
                if ident in seen:continue
                seen.add(ident)
                result.append({"locale":loc,"kind":tag,"file":file,"xml":xml,"license":LICENSE,"release":RELEASE})
                if len(result)>=limit:return result
    return result
def grammatical_hint(code,root=ROOT,max_chars=450):
    if max_chars<120:return ""
    evidence=[]
    for kind in ("grammaticalFeatures","pluralRules"):
        for item in locale_rules(code,root,kind,limit=6):
            node=ET.fromstring(item["xml"])
            if kind=="grammaticalFeatures":
                values=[{"feature":child.tag,"values":child.get("values",""),"scope":child.get("scope","general")} for child in node if child.get("values")]
                if values:evidence.append({"locale":item["locale"],"nominal_features":values})
            else:
                vals={child.get("count"):((child.text or "").split("@",1)[0].strip() or "other/fallback") for child in node if child.tag=="pluralRule" and child.get("count")}
                if vals:evidence.append({"locale":item["locale"],"kind":"ordinal" if item["file"].endswith("ordinals.xml") else "cardinal","rules":vals})
    prefix=" Unicode CLDR 49 grammatical/quantity formatting reference (locale-specific, not complete grammar): "
    while evidence:
        text=prefix+json.dumps(evidence,ensure_ascii=False,separators=(",",":"))+". "
        if len(text)<=max_chars:return text
        evidence.pop()
    return ""
def translation_hint(source,target,text,root=ROOT,max_chars=850):
    if max_chars<150:return ""
    seq=words(text)[:30];phrases=[" ".join(seq[i:i+n]) for n in (3,2) for i in range(max(0,len(seq)-n+1))]
    rows=candidates(source,target,phrases[:18]+seq,root,limit=3)
    compact={k:[{"target":r["target"],"category":r["category"],"key":r["semantic_path"][-1],"locales":[r["source_locale"],r["target_locale"]]} for r in v] for k,v in rows.items()}
    prefix=" Unicode CLDR 49 locale labels (same field; context-dependent candidate, not general word translation): "
    while compact:
        value=prefix+json.dumps(compact,ensure_ascii=False,separators=(",",":"))+". "
        if len(value)<=max_chars:return value
        compact.pop(next(reversed(compact)))
    return ""
