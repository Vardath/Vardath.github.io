"""Complete published CLDF lexical resources with source/variety provenance.

ASJP transcriptions and cross-linguistic concepts are comparative evidence,
not automatic exact translations. Overlapping datasets are not independent
confirmation. Original source files (including auxiliary tables) are retained.
"""
from contextlib import closing, contextmanager
from pathlib import Path
import csv, hashlib, io, json, os, shutil, sqlite3, tarfile, tempfile, urllib.request, zipfile, zlib
from .translation_reference_db import ROOT, _safe_root, _verified, _NoRedirect, linked, key

MANIFEST=Path(__file__).with_name("translation_reference_cldf_manifest.json")
SCHEMA=1
AMERICAS={"hubercolumbian","crossandean","pachechibchan","lionnetyotonahua"}
REGIONAL_EXTRA={"huntergatherer","sagartst","bantubvd","aaleykusunda"}
REGIONAL={"transnewguineaorg","bowernpny"} | AMERICAS | REGIONAL_EXTRA
REGIONAL_LABELS={"transnewguineaorg":"TransNewGuinea.org","bowernpny":"Bowern & Atkinson 2012","hubercolumbian":"Huber & Reed 1992","crossandean":"Blum et al. 2023","pachechibchan":"Pache 2023","lionnetyotonahua":"Lionnet 1985","huntergatherer":"Hunter-Gatherer Language Database","sagartst":"Sino-Tibetan lexical cognates","bantubvd":"Bantu Basic Vocabulary Database","aaleykusunda":"Aaley & Bodt Kusunda documentation"}

def sources():
    return json.loads(MANIFEST.read_text(encoding="utf8"))

def _dir(name,root):
    if name not in sources():raise ValueError("Unknown CLDF reference")
    return Path(root)/"cldf-comparative"/name

def _meta(name):
    return json.dumps({"schema":SCHEMA,"source":sources()[name],**({"original_forms":1} if name in ({"abvd","acd","northeuralex"} | REGIONAL) else {})},sort_keys=True)

def _source_path(base,name):
    p=base/name
    if linked(p) or any(linked(x) for x in p.parents if x==base or base in x.parents):raise ValueError("Linked CLDF path")
    return p

def acquire(name,root=ROOT,reserve_bytes=1024**3):
    # The audited manifest pins the publisher's Git archive bytes, not the raw
    # Git blob. Git export applies CRLF attributes to some CSV files; raw
    # endpoints return LF only and cannot satisfy the archive-byte digest.
    spec=sources()[name];base=_safe_root(_dir(name,root))
    pending={}
    for rel,details in spec["files"].items():
        dest=_source_path(base,rel);_safe_root(dest.parent)
        if _verified(dest,details):continue
        if dest.exists():raise ValueError("Changed CLDF cached source: "+rel)
        pending[rel]=details
    if not pending:return base
    if shutil.disk_usage(base).free<reserve_bytes+sum(v["bytes"] for v in pending.values()):raise ValueError("Insufficient CLDF source storage")
    url="https://codeload.github.com/"+spec["repo"]+"/tar.gz/"+spec["revision"]
    prefix=spec["repo"].split("/")[-1]+"-"+spec["revision"]+"/"
    op=urllib.request.build_opener(_NoRedirect())
    seen=set()
    request=urllib.request.Request(url,headers={"User-Agent":"Cobble offline language references"})
    with op.open(request,timeout=120) as response:
        if response.geturl()!=url:raise ValueError("Unexpected CLDF archive location")
        with tarfile.open(fileobj=response,mode="r|gz") as archive:
            for m in archive:
                if not m.name.startswith(prefix):continue
                rel=m.name[len(prefix):]
                if rel not in pending:continue
                if rel in seen or not m.isfile() or m.size!=pending[rel]["bytes"]:raise ValueError("Unexpected CLDF archive member: "+rel)
                dest=_source_path(base,rel)
                stage=None
                try:
                    with tempfile.NamedTemporaryFile(dir=dest.parent,delete=False) as out:
                        stage=Path(out.name)
                        with archive.extractfile(m) as inp:
                            shutil.copyfileobj(inp,out,1024*1024)
                    if not _verified(stage,pending[rel]):raise ValueError("CLDF archive member digest mismatch: "+rel)
                    if dest.exists() or linked(dest):raise ValueError("Conflicting CLDF source: "+rel)
                    os.replace(stage,dest);seen.add(rel)
                finally:
                    if stage is not None:stage.unlink(missing_ok=True)
    if seen!=set(pending):raise ValueError("Incomplete CLDF archive: "+name)
    return base

@contextmanager
def _rows(base,table):
    csv.field_size_limit(max(csv.field_size_limit(),16*1024*1024))
    path=base/"cldf"/(table+".csv")
    if path.is_file():
        with path.open(encoding="utf8",newline="") as f:yield csv.DictReader(f)
    else:
        with zipfile.ZipFile(path.with_suffix(".csv.zip")) as z:
            members=z.namelist()
            if members!=[path.name]:raise ValueError("Unexpected CLDF ZIP member")
            with io.TextIOWrapper(z.open(members[0]),encoding="utf8",newline="") as f:yield csv.DictReader(f)

def _blob(row):
    return zlib.compress(json.dumps(row,ensure_ascii=False,separators=(",",":")).encode(),3)

def _unblob(blob):
    return json.loads(zlib.decompress(blob))

def _open(name,root):
    base=_dir(name,root);p=base/"reference.sqlite";db=None
    if not p.is_file() or linked(p) or linked(base):return None
    try:
        db=sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)
        db.execute("PRAGMA trusted_schema=OFF")
        meta=dict(db.execute("SELECT k,v FROM meta"))
        if meta.get("source")==_meta(name) and meta.get("complete")=="1":return db
    except (ValueError,OSError,KeyError,sqlite3.Error):pass
    if db is not None:db.close()
    return None

def ready(root=ROOT):
    for name,spec in sources().items():
        base=_dir(name,root)
        if not all((base/rel).is_file() and not linked(base/rel) and (base/rel).stat().st_size==v["bytes"] for rel,v in spec["files"].items()):return False
        db=_open(name,root)
        if db is None:return False
        db.close()
    return True

def verify(name,root=ROOT):
    spec=sources()[name];base=_dir(name,root)
    if not all(_verified(base/rel,v) for rel,v in spec["files"].items()):raise ValueError("CLDF source failed verification")
    db=_open(name,root)
    if db is None:raise ValueError("CLDF reference incomplete")
    with closing(db):
        expected=spec["counts"]
        counts={t:db.execute("SELECT COUNT(*) FROM "+t).fetchone()[0] for t in ("forms","languages","concepts","borrowings","colexifications")}
        concept_count=expected.get("parameters",expected.get("concepts"))
        if counts!={"forms":expected["forms"],"languages":expected["languages"],"concepts":concept_count,"borrowings":expected.get("borrowings",0),"colexifications":expected.get("colexifications",0)} or db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("CLDF count or index integrity failure")
        for auxiliary in ("cognates","contributions","cognatesets","etyma","cf","cfitems"):
            if auxiliary in expected:
                count=db.execute("SELECT COUNT(*) FROM "+auxiliary).fetchone()[0]
                if count!=expected[auxiliary]:raise ValueError("CLDF auxiliary count mismatch")
                counts[auxiliary]=count
        return counts

def verify_all(root=ROOT):return {name:verify(name,root) for name in sources()}

def build(name,root=ROOT,reserve_bytes=1024**3,progress=None):
    spec=sources()[name];base=_dir(name,root);final=base/"reference.sqlite";stage=base/"reference.sqlite.part"
    if any(linked(p) for p in (base,final,stage)):raise ValueError("Linked CLDF index")
    if not all(_verified(base/rel,v) for rel,v in spec["files"].items()):raise ValueError("CLDF source mismatch")
    if final.exists():return verify(name,root)
    fresh=not stage.exists()
    with closing(sqlite3.connect(stage)) as db,db:
        db.execute("PRAGMA synchronous=NORMAL")
        if fresh:
            db.executescript("""CREATE TABLE meta(k TEXT PRIMARY KEY,v TEXT NOT NULL);
            CREATE TABLE languages(id TEXT PRIMARY KEY,name TEXT,iso TEXT,glotto TEXT,norm TEXT,data BLOB);
            CREATE INDEX langs_iso ON languages(iso);CREATE INDEX langs_glotto ON languages(glotto);CREATE INDEX langs_name ON languages(norm);
            CREATE TABLE concepts(id TEXT PRIMARY KEY,cid TEXT,gloss TEXT,norm TEXT,data BLOB);
            CREATE INDEX concepts_norm ON concepts(norm);CREATE INDEX concepts_id ON concepts(cid);
            CREATE TABLE forms(id TEXT PRIMARY KEY,language TEXT NOT NULL,concept TEXT NOT NULL,form TEXT NOT NULL,norm TEXT NOT NULL,original TEXT NOT NULL,data BLOB);
            CREATE TABLE borrowings(id TEXT PRIMARY KEY,target TEXT NOT NULL,data BLOB);CREATE INDEX borrow_target ON borrowings(target);
            CREATE TABLE colexifications(id TEXT PRIMARY KEY,source TEXT,target TEXT,data BLOB);CREATE INDEX colex_source ON colexifications(source);CREATE INDEX colex_target ON colexifications(target);
            """)
            db.executemany("INSERT INTO meta VALUES(?,?)",[("source",_meta(name)),("rows","0"),("complete","0")])
            with _rows(base,"languages") as rows:
                db.executemany("INSERT INTO languages VALUES(?,?,?,?,?,?)",((r["ID"],r.get("Glottolog_Name") or r["Name"],r.get("ISO639P3code",""),r.get("Glottocode",""),key(r.get("Glottolog_Name") or r["Name"]),_blob(r)) for r in rows))
            concept_table="parameters" if "parameters" in spec["counts"] else "concepts"
            with _rows(base,concept_table) as rows:
                db.executemany("INSERT INTO concepts VALUES(?,?,?,?,?)",((r["ID"],r.get("Concepticon_ID",""),r.get("Concepticon_Gloss") or r["Name"],key(r.get("Concepticon_Gloss") or r["Name"]),_blob(r)) for r in rows))
            if "borrowings" in spec["counts"]:
                with _rows(base,"borrowings") as rows:
                    db.executemany("INSERT INTO borrowings VALUES(?,?,?)",((r["ID"],r["Target_Form_ID"],_blob(r)) for r in rows))
            if "colexifications" in spec["counts"]:
                with _rows(base,"colexifications") as rows:
                    db.executemany("INSERT INTO colexifications VALUES(?,?,?,?)",((r["ID"],r["Source_Concept"],r["Target_Concept"],_blob(r)) for r in rows))
            if "cognates" in spec["counts"]:
                db.executescript("CREATE TABLE cognates(id TEXT PRIMARY KEY,form TEXT NOT NULL,data BLOB);CREATE INDEX cognate_form ON cognates(form);")
                with _rows(base,"cognates") as rows:
                    db.executemany("INSERT INTO cognates VALUES(?,?,?)",((r["ID"],r["Form_ID"],_blob(r)) for r in rows))
            if "contributions" in spec["counts"]:
                db.execute("CREATE TABLE contributions(id TEXT PRIMARY KEY,data BLOB)")
                with _rows(base,"contributions") as rows:
                    db.executemany("INSERT INTO contributions VALUES(?,?)",((r["ID"],_blob(r)) for r in rows))
            for auxiliary in ("cognatesets","etyma","cf"):
                if auxiliary in spec["counts"]:
                    db.execute("CREATE TABLE "+auxiliary+"(id TEXT PRIMARY KEY,data BLOB)")
                    with _rows(base,auxiliary) as rows:
                        db.executemany("INSERT INTO "+auxiliary+" VALUES(?,?)",((r["ID"],_blob(r)) for r in rows))
            if "cfitems" in spec["counts"]:
                db.executescript("CREATE TABLE cfitems(id TEXT PRIMARY KEY,form TEXT NOT NULL,data BLOB);CREATE INDEX cfitems_form ON cfitems(form);")
                with _rows(base,"cfitems") as rows:
                    db.executemany("INSERT INTO cfitems VALUES(?,?,?)",((r["ID"],r["Form_ID"],_blob(r)) for r in rows))
            db.commit()
        meta=dict(db.execute("SELECT k,v FROM meta"))
        if meta["source"]!=_meta(name):raise ValueError("CLDF stage version changed")
        if meta["complete"]!="1":
            offset=int(meta["rows"]);batch=[];seen=0
            def flush():
                if shutil.disk_usage(base).free<reserve_bytes:raise ValueError("CLDF import paused at storage reserve")
                db.executemany("INSERT INTO forms VALUES(?,?,?,?,?,?,?)",batch)
                db.execute("UPDATE meta SET v=? WHERE k='rows'",(str(seen),));db.commit();batch.clear()
                if progress:progress(name,seen)
            with _rows(base,"forms") as rows:
                for seen,r in enumerate(rows,1):
                    if seen<=offset:continue
                    batch.append((r["ID"],r["Language_ID"],r["Parameter_ID"],r["Form"],key(r["Form"]),key(r.get("original_script") or (r.get("Value","") if name in ({"abvd","acd","northeuralex"} | REGIONAL) else "")),_blob(r)))
                    if len(batch)>=10000:flush()
                if batch:flush()
            if seen!=spec["counts"]["forms"]:raise ValueError("Incomplete CLDF forms")
            db.executescript("CREATE INDEX IF NOT EXISTS form_lookup ON forms(language,norm);CREATE INDEX IF NOT EXISTS form_original ON forms(language,original);CREATE INDEX IF NOT EXISTS form_concept ON forms(language,concept);")
            if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Invalid CLDF staging index")
            db.execute("UPDATE meta SET v='1' WHERE k='complete'");db.commit()
    os.replace(stage,final)
    return verify(name,root)

def install_all(root=ROOT,reserve_bytes=1024**3,progress=None):
    return {name:(acquire(name,root,reserve_bytes),build(name,root,reserve_bytes,progress))[1] for name in sources()}

def _languages(db,language):
    from .translation_reference_tatoeba import CODES
    iso=CODES.get(language,language)
    # Match actual code or explicit variety, never another language by spelling.
    return db.execute("SELECT id,name,iso,glotto FROM languages WHERE id=? OR glotto=? OR iso=? OR norm=? LIMIT 100",(language,language,iso,key(language))).fetchall()

def named_language(name,root=ROOT):
    """Resolve an exact, unambiguous language name in completed pinned indexes.

    Multiple varieties of one ISO language may share a name. Different ISO
    identities require a more specific request. No family/prefix matching.
    The returned identity is comparative reference coverage, not MT support.
    """
    import re
    if not isinstance(name,str) or not re.fullmatch(r"[^\W\d_][\w ()'’.-]{1,56}",name):return None
    if 'sign language' in name.casefold():return None
    name={'tocharian a':'Tokharian A','tocharian b':'Tokharian B'}.get(key(name),name)
    matches=set()
    for dataset in sources():
        db=_open(dataset,root)
        if db is None:continue
        with closing(db):
            for label,iso in db.execute("SELECT DISTINCT name,iso FROM languages WHERE norm=? AND EXISTS (SELECT 1 FROM forms WHERE language=languages.id AND forms.norm!='')",(key(name),)):
                if isinstance(iso,str) and re.fullmatch(r'[a-z]{3}',iso):
                    matches.add((label,iso))
    if len({iso for _,iso in matches})!=1:return None
    return sorted(matches)[0]


def lookup(language,term,root=ROOT,limit=8,category="form"):
    out=[];cap=max(1,min(limit,24))
    # A qualified historical source/variety lookup is available without
    # accidentally treating a historical variety ID as a modern ISO code.
    qualified=isinstance(language,str) and language.split(":",1)[0] in ({"polyglottaafricana","abvd","acd","northeuralex"} | REGIONAL) and ":" in language
    if qualified:
        dataset,language=language.split(":",1)
        ordered=(dataset,)
    else:
        ordered=("wold","ids","northeuralex","abvd","acd","transnewguineaorg","bowernpny","hubercolumbian","crossandean","pachechibchan","lionnetyotonahua","huntergatherer","sagartst","bantubvd","aaleykusunda","lsi","lexibank","clics","asjp","polyglottaafricana")
    for name in ordered:
        spec=sources().get(name)
        if not spec:continue
        start=len(out);source_cap=min(cap,start+max(1,(cap+5)//6))
        db=_open(name,root)
        if db is None:continue
        with closing(db):
            varieties=db.execute("SELECT id,name,iso,glotto FROM languages WHERE id=?",(language,)).fetchall() if qualified else _languages(db,language)
            for ident,variety,iso,glotto in varieties:
                if category=="concept":
                    sql="SELECT f.id,f.data,c.gloss,c.cid FROM concepts c JOIN forms f ON c.id=f.concept WHERE c.norm=? AND f.language=? LIMIT ?"
                    args=(key(term),ident,source_cap-len(out))
                else:
                    sql="SELECT f.id,f.data,c.gloss,c.cid FROM forms f LEFT JOIN concepts c ON f.concept=c.id WHERE f.language=? AND (f.norm=? OR f.original=?) LIMIT ?"
                    args=(ident,key(term),key(term),source_cap-len(out))
                for id,blob,gloss,cid in db.execute(sql,args):
                    r=_unblob(blob)
                    evidence={"dataset":name,"variety":variety,"iso":iso,"glottocode":glotto,"form":r["Form"],"original":r.get("original_script") or r.get("Value",""),"segments":r.get("Segments",""),"concept":gloss,"concepticon":cid,"id":id,"source_reference":r.get("Source",""),"source":spec["citation"],"license":spec["license"]}
                    if name=="lsi":evidence["historical_scope"]="1928 comparative vocabulary; historical forms, not current usage"
                    if name=="polyglottaafricana":
                        original_variety=_unblob(db.execute("SELECT data FROM languages WHERE id=?",(ident,)).fetchone()[0])
                        evidence.update(historical_scope="1854 comparative vocabulary; historical forms, not current usage", historical_variety=original_variety.get("Name"), historical_variety_id=ident, scan_reference=r.get("Scan"), reflex_id=r.get("RefLex_ID"), original_source="Koelle 1854 (RefLex digitisation)")
                    if name=="abvd":
                        source_variety=_unblob(db.execute("SELECT data FROM languages WHERE id=?",(ident,)).fetchone()[0])
                        evidence.update(variety_id=ident,source_variety=source_variety.get("Name"),comment=r.get("Comment",""),loan=r.get("Loan",""),cognacy=r.get("Cognacy",""),comparative_scope="210-concept Austronesian comparative vocabulary; cognate classification is not a verified translation.")
                        contribution=db.execute("SELECT data FROM contributions WHERE id=?",(r.get("Contribution_ID",""),)).fetchone()
                        if contribution:
                            source_info=_unblob(contribution[0])
                            evidence["contribution"]={k:source_info[k] for k in ("ID","Name","Citation","Source","Source_Comment","Contributor","Description") if source_info.get(k)}
                        evidence["cognate_records"]=[_unblob(b) for b, in db.execute("SELECT data FROM cognates WHERE form=? LIMIT 8",(id,))]
                    if name=="acd":
                        source_variety=_unblob(db.execute("SELECT data FROM languages WHERE id=?",(ident,)).fetchone()[0])
                        evidence.update(variety_id=ident,source_variety=source_variety.get("Name"),reconstructed=source_variety.get("Is_Proto")=="true",doubt=r.get("Doubt",""),sic=r.get("Sic",""),comparative_scope="historical comparative data; reconstructed forms and uncertain judgements are not attested modern translations")
                        cognates=[]
                        for b, in db.execute("SELECT data FROM cognates WHERE form=? LIMIT 8",(id,)):
                            record=_unblob(b)
                            cs=db.execute("SELECT data FROM cognatesets WHERE id=?",(record["Cognateset_ID"],)).fetchone()
                            if cs:
                                record["cognateset"]=_unblob(cs[0])
                                etymon=db.execute("SELECT data FROM etyma WHERE id=?",(record["cognateset"].get("Etymon_ID"),)).fetchone()
                                if etymon:record["etymon"]=_unblob(etymon[0])
                            cognates.append(record)
                        evidence["cognate_records"]=cognates
                        comparisons=[]
                        for b, in db.execute("SELECT data FROM cfitems WHERE form=? LIMIT 8",(id,)):
                            item=_unblob(b);cf=db.execute("SELECT data FROM cf WHERE id=?",(item["Cfset_ID"],)).fetchone()
                            if cf:item["comparison"]=_unblob(cf[0])
                            comparisons.append(item)
                        evidence["comparisons"]=comparisons
                        evidence["loanword_relations"]=[_unblob(b) for b, in db.execute("SELECT data FROM borrowings WHERE target=? LIMIT 8",(id,))]
                    if name in REGIONAL:
                        source_variety=_unblob(db.execute("SELECT data FROM languages WHERE id=?",(ident,)).fetchone()[0])
                        evidence.update(variety_id=ident,source_variety=source_variety.get("Name"),comment=r.get("Comment",""),loan=r.get("Loan",""),cognacy=r.get("Cognacy",""),comparative_scope=("New Guinea" if name=="transnewguineaorg" else "Pama-Nyungan" if name=="bowernpny" else REGIONAL_LABELS[name])+" comparative lexical evidence; not a full dictionary; historical and reconstructed forms are not attested modern usage or verified contextual translations", reconstructed=ident.casefold().startswith("proto") or str(r.get("Form","")).startswith("*") or str(r.get("Value","")).startswith("*"))
                        if name in REGIONAL_EXTRA:
                            evidence["phonemic"]=r.get("Phonemic","")
                            evidence["source_metadata"]={k:source_variety[k] for k in ("Name_in_Text","Name_in_Source","Location","Remark","author","notes","Macroarea") if source_variety.get(k)}
                        if "cognates" in spec["counts"]:evidence["cognate_records"]=[_unblob(b) for b, in db.execute("SELECT data FROM cognates WHERE form=? LIMIT 8",(id,))]
                    if name=="northeuralex":evidence["comparative_scope"]="NorthEuraLex 0.9 source orthography and normalized phonetics; conceptual correspondence, not verified context-specific translation."
                    if name=="asjp":evidence["transcription_system"]="ASJP; not ordinary spelling"
                    if name=="wold":
                        evidence["etymology"]={k:r[k] for k in ("Borrowed","etymological_note","loan_history","Age","reference") if r.get(k)}
                        evidence["loanword_relations"]=[_unblob(b) for b, in db.execute("SELECT data FROM borrowings WHERE target=? LIMIT 8",(id,))]
                    out.append(evidence)
                    if len(out)>=cap:return out
                    if len(out)>=source_cap:break
                if len(out)>=source_cap:break
    return out

def source_question(text,root=ROOT,max_chars=4500):
    """Explicit qualified or unique publisher-variety dictionaries, not MT routing."""
    import re
    if not isinstance(text,str) or not re.search(r"\b(?:dictionary|meaning|mean|etymology|word|gloss)\b",text,re.I):return ""
    term=re.search(r'["“]([^"”]{1,150})["”]',text)
    if not term:return ""
    label=re.search(r"\bin\s+([\w :()'’.-]{2,80})[?.!]*$",text[term.end():],re.I)
    if not label:return ""
    requested=label.group(1).rstrip("?.!").strip()
    candidates=[]
    if ":" in requested and requested.split(":",1)[0] in ({"acd","abvd"} | REGIONAL) and re.fullmatch(r"[A-Za-z0-9_-]+",requested.split(":",1)[1]):
        candidates=[requested]
    else:
        for dataset in ("acd","abvd",*sorted(REGIONAL)):
            if dataset not in sources():continue
            db=_open(dataset,root)
            if db is None:continue
            with closing(db):
                for ident,data in db.execute("SELECT id,data FROM languages"):
                    v=_unblob(data)
                    # Do not hijack ordinary modern-language dictionary
                    # questions; only exact source-specific variants or proto.
                    if key(v.get("Name",""))==key(requested) and (v.get("Is_Proto")=="true" or (v.get("Glottolog_Name") and key(v.get("Name",""))!=key(v["Glottolog_Name"]))):
                        candidates.append(dataset+":"+ident)
    if len(candidates)!=1:return ""
    result=hint(candidates[0],term.group(1),root,max_chars=max_chars)
    return result or " No matching form in this specific comparative reference; not a verified translation."

def hint(language,term,root=ROOT,category="form",max_chars=1000):
    if not language or not term or max_chars<200:return ""
    rows=lookup(language,term,root,8,category)
    for row in rows:
        # Keep source and variety identity while avoiding an entire long
        # bibliographical note crowding out all useful evidence.
        row.pop("id",None)
        if len(str(row.get("original","")))>160:row.pop("original",None)
        if row.get("dataset")=="abvd":
            row["source"]="ABVD 2026; "+row["source"].rsplit(" ",1)[-1]
            row["cognate_records"]=[{k:r[k] for k in ("Cognateset_ID","Doubt","Source") if r.get(k)} for r in row.get("cognate_records",[])[:2]]
            row["contribution"]={k:v for k,v in row.get("contribution",{}).items() if k in {"ID","Name","Source_Comment","Contributor"} and len(v)<=100}
            for k in ("segments","original","source_reference","comment","glottocode","concepticon","cognacy"):
                if not row.get(k) or k=="original" and row.get(k)==row.get("form"):row.pop(k,None)
            row["comparative_scope"]="basic vocabulary, not independently verified translation"
        if row.get("dataset") in REGIONAL:
            row["source"]=REGIONAL_LABELS[row["dataset"]]+"; "+row["source"].rsplit(" ",1)[-1]
            if row.get("cognate_records"):row["cognate_records"]=[{k:r[k] for k in ("Cognateset_ID","Doubt","Source") if r.get(k)} for r in row["cognate_records"][:2]]
            for k in ("segments","original","comment","loan","cognacy","glottocode","concepticon","phonemic"):
                if not row.get(k) or k=="original" and row.get(k)==row.get("form"):row.pop(k,None)
            if row.get("source_metadata"):
                row["source_metadata"]={k:str(v)[:80] for k,v in row["source_metadata"].items() if k in {"Name_in_Text","Name_in_Source","Macroarea","Location"}}
            if not row.get("source_metadata"):row.pop("source_metadata",None)
        if row.get("dataset")=="acd":
            row["source"]="ACD; "+row["source"].rsplit(" ",1)[-1]
            row["cognate_records"]=[{k:r[k] for k in ("Cognateset_ID","Doubt") if r.get(k)} | {"etymon":{k:v for k,v in r.get("etymon",{}).items() if k in {"Name","Description"} and len(v)<=100}} for r in row.get("cognate_records",[])[:1]]
            row["comparisons"]=[{k:v for k,v in r.get("comparison",{}).items() if k in {"Name","Category","Description"} and len(v)<=100} for r in row.get("comparisons",[])[:1]]
            row["comparative_scope"]="historical comparison, not modern translation"
            for k in ("segments","original","source_reference","comment","glottocode","concepticon","sic","doubt"):
                if not row.get(k) or k=="original" and row.get(k)==row.get("form"):row.pop(k,None)
        if "loanword_relations" in row:
            row["loanword_relations"]=[{k:v for k,v in r.items() if k in ({"Source_Form_ID","Cfset_ID","Source"} if row.get("dataset")=="acd" else {"Source_languoid","Source_word","Source_meaning","Source_certain","Source_relation"})} for r in row["loanword_relations"][:2]]
        if "etymology" in row:
            row["etymology"]={k:v for k,v in row["etymology"].items() if len(v)<=200}
    prefix=" Local comparative wordlist evidence (source-specific varieties and concepts; not exact translation; overlapping datasets are not independent): "
    while rows:
        result=prefix+json.dumps(rows,ensure_ascii=False,separators=(",",":"))
        if len(result)<=max_chars:return result+" "
        rows.pop()
    return ""

def translation_hint(language,text,root=ROOT,max_chars=850):
    from .translation_reference_db import words
    for term in sorted(set(words(text)[:20]),key=lambda term:(-len(term),term)):
        evidence=hint(language,term,root,max_chars=max_chars)
        if evidence:return evidence
    return ""

def target_concept_hint(language,source,root=ROOT,max_chars=850):
    from .translation_reference_db import words
    for term in dict.fromkeys(words(source)[:20]):
        evidence=hint(language,term,root,category="concept",max_chars=max_chars)
        if evidence:return (" Target comparative concepts only; ASJP transcription is not ordinary spelling. "+evidence)
    return ""


def colexification(term,root=ROOT,limit=12):
    """Global attested colexification, not evidence of common etymology."""
    db=_open("clics",root)
    if db is None:return []
    source=sources()["clics"]
    with closing(db):
        rows=db.execute("SELECT data FROM colexifications WHERE source=? OR target=? LIMIT ?",(term.upper(),term.upper(),max(1,min(limit,50)))).fetchall()
        return [{**{k:v for k,v in _unblob(b).items() if k in {"Name","Source_Concept","Target_Concept","Form_Count","Variety_Count","Language_Count","Family_Count","Family_Weight"}}, "source":source["citation"],"license":source["license"]} for b, in rows]
