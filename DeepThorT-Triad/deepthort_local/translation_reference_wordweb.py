"""Icelandic Wordweb 21.06: stream the complete publisher RDF graph.

Each source description has a distinct ordinal, including repeated IDs.
Store actual written forms, explicit lexical/sense/relation links and node
properties. The complete original archive is kept alongside the index.
"""
import json,os,shutil,sqlite3,xml.etree.ElementTree as ET,zipfile,zlib
from collections import Counter
from contextlib import closing
from .translation_reference_db import key

NAME="is-wordweb-2106"
URL="https://repository.clarin.is/repository/xmlui/bitstream/handle/20.500.12537/117/ordanet.zip?isAllowed=y&sequence=1"
R="{http://www.w3.org/1999/02/22-rdf-syntax-ns#}"
O="{http://www.w3.org/ns/lemon/ontolex#}"
V="{http://www.w3.org/ns/lemon/vartrans#}"
XML="{http://www.w3.org/XML/1998/namespace}"
LEXICAL={"Word","MultiWordExpression","Affix","Component"}

def local(x):return x.rsplit("}",1)[-1].rsplit("#",1)[-1].rsplit("/",1)[-1]
def refs(el,tag):return [x.get(R+"resource") for x in el.findall(tag) if x.get(R+"resource") is not None]
def descriptions(archive):
    with zipfile.ZipFile(archive) as z,z.open("ordanet.rdf") as source:
        it=ET.iterparse(source,events=("start","end"));_,root=next(it);depth=1
        if root.tag!=R+"RDF":raise ValueError("Unexpected Wordweb root")
        for ev,el in it:
            if ev=="start":depth+=1;continue
            if depth==2:
                if el.tag!=R+"Description" or R+"about" not in el.attrib:raise ValueError("Unexpected Wordweb description")
                yield el
                root.remove(el);el.clear()
            depth-=1

def build_archive(archive,stage,meta,reserve_bytes,progress=None):
    counts=Counter();written_count=0;form_links=0
    with closing(sqlite3.connect(stage)) as db,db:
        db.executescript("""CREATE TABLE meta(k TEXT PRIMARY KEY,v TEXT);
        CREATE TABLE form(row INTEGER PRIMARY KEY,ident TEXT,word TEXT,normalized TEXT,grammar TEXT,details BLOB);
        CREATE TABLE node(row INTEGER PRIMARY KEY,ident TEXT,type TEXT,details BLOB);
        CREATE TABLE form_ref(row INTEGER,entry TEXT,form TEXT,kind TEXT);
        CREATE TABLE sense(row INTEGER,ident TEXT,entry TEXT,concept TEXT);
        CREATE TABLE relation(row INTEGER,ident TEXT,source TEXT,target TEXT,category TEXT);
        """)
        db.executemany("INSERT INTO meta VALUES(?,?)",[("source",meta),("complete","0")])
        for ordinal,el in enumerate(descriptions(archive),1):
            ts=refs(el,R+"type");kind=local(ts[0]) if ts else "untyped";ident=el.get(R+"about")
            counts[kind]+=1
            # Preserve every direct property, including repeated properties, and original
            # XML remains authoritative for any nested structure or namespace details.
            props=[(x.tag,dict(x.attrib),x.text) for x in el]
            if kind=="Form":
                ws=[x.text or "" for x in el.findall(O+"writtenRep")];written_count+=len(ws)
                grammar=refs(el,O+"canonicalForm")
                form_links+=len(grammar)
                if len(ws)>1 or len(grammar)>1:raise ValueError("Wordweb multiple written/grammar properties need explicit indexing")
                word=ws[0] if ws else None;g=grammar[0] if grammar else None
                extras=[p for p in props if p[0] not in {R+"type",O+"writtenRep",O+"canonicalForm"}]
                packed=zlib.compress(json.dumps(extras,ensure_ascii=False,separators=(",",":")).encode(),1) if extras else None
                db.execute("INSERT INTO form VALUES(?,?,?,?,?,?)",(ordinal,ident,word,key(word) if word else None,g,packed))
            else:
                packed=zlib.compress(json.dumps(props,ensure_ascii=False,separators=(",",":")).encode(),1)
                db.execute("INSERT INTO node VALUES(?,?,?,?)",(ordinal,ident,kind,packed))
                if kind in LEXICAL:
                    db.executemany("INSERT INTO form_ref VALUES(?,?,?,?)",((ordinal,ident,ref,k) for k in ("canonicalForm","otherForm") for ref in refs(el,O+k)))
                if kind=="LexicalSense":
                    es=refs(el,O+"isSenseOf");cs=refs(el,O+"reference")
                    db.executemany("INSERT INTO sense VALUES(?,?,?,?)",((ordinal,ident,e,c) for e in es or [None] for c in cs or [None]))
                if kind=="SenseRelation":
                    a=refs(el,V+"source");b=refs(el,V+"target");c=refs(el,V+"category")
                    db.executemany("INSERT INTO relation VALUES(?,?,?,?,?)",((ordinal,ident,x,y,t) for x in a or [None] for y in b or [None] for t in c or [None]))
            if ordinal%50000==0:
                if shutil.disk_usage(stage.parent).free<reserve_bytes+128*1024**2:raise ValueError("Wordweb storage reserve")
                db.commit()
                if progress:progress(NAME,ordinal)
        # Creating disk-backed indexes can need sortable temporary space. Retain
        # the verified ZIP and restart the incomplete index if space is insufficient.
        if shutil.disk_usage(stage.parent).free<reserve_bytes+stage.stat().st_size:raise ValueError("Insufficient Wordweb index workspace")
        for statement in ("CREATE INDEX form_value ON form(normalized)", "CREATE INDEX form_ident ON form(ident)", "CREATE INDEX node_ident ON node(ident)", "CREATE INDEX fr_form ON form_ref(form)", "CREATE INDEX fr_entry ON form_ref(entry)", "CREATE INDEX sense_id ON sense(ident)", "CREATE INDEX sense_entry ON sense(entry)", "CREATE INDEX rel_source ON relation(source)", "CREATE INDEX rel_target ON relation(target)"):
            db.execute(statement);db.commit()
            if shutil.disk_usage(stage.parent).free<reserve_bytes:raise ValueError("Wordweb storage reserve")
        audit={"types":dict(counts),"written_representations":written_count,"grammar_links":form_links}
        db.execute("INSERT INTO meta VALUES('audit',?)",(json.dumps(audit,sort_keys=True),))
        if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Wordweb index integrity")
        db.execute("UPDATE meta SET v='1' WHERE k='complete'")
        db.commit()
    return audit

def check(db,spec):
    counts=dict(db.execute("SELECT type,COUNT(*) FROM node GROUP BY type"))
    counts["Form"]=db.execute("SELECT COUNT(*) FROM form").fetchone()[0]
    actual={"types":counts,"written_representations":db.execute("SELECT COUNT(*) FROM form WHERE word IS NOT NULL").fetchone()[0],"grammar_links":db.execute("SELECT COUNT(*) FROM form WHERE grammar IS NOT NULL").fetchone()[0]}
    if actual!=spec["expected_audit"] or json.loads(db.execute("SELECT v FROM meta WHERE k='audit'").fetchone()[0])!=actual or db.execute("PRAGMA quick_check").fetchone()[0]!="ok":
        raise ValueError("Wordweb source count or integrity mismatch")
    return {"entries":sum(counts.values()),"forms":actual["written_representations"],**actual}

def lookup(language,term,root,category="senses",limit=6):
    from .translation_reference_classical import _open,sources
    if key(language) not in {"is","ice","isl","icelandic"} or NAME not in sources() or not term.strip():return []
    db=_open(NAME,root)
    if db is None:return []
    cap=max(1,min(20,limit));spec=sources()[NAME];result=[]
    with closing(db):
        for entry, in db.execute("SELECT DISTINCT r.entry FROM form f JOIN form_ref r ON r.form=f.ident WHERE f.normalized=? GROUP BY r.entry ORDER BY MAX(r.kind='canonicalForm') DESC,r.entry LIMIT ?",(key(term),cap)):
            names=[x[0] for x in db.execute("SELECT DISTINCT f.word FROM form_ref r JOIN form f ON r.form=f.ident WHERE r.entry=? AND r.kind='canonicalForm' AND f.word IS NOT NULL LIMIT ?",(entry,cap))]
            rec={"entry":entry,"lemmas":names,"source":spec["citation"],"license":spec["license"],"revision":spec["revision"],"matched_form":term}
            if category=="forms":
                rec["forms"]=[]
                for w,g in db.execute("SELECT DISTINCT f.word,f.grammar FROM form_ref r JOIN form f ON r.form=f.ident WHERE r.entry=? AND f.word IS NOT NULL ORDER BY (f.normalized=?) DESC,f.word,f.grammar LIMIT ?",(entry,key(term),cap)):
                    desc=[]
                    if g:
                        for packed, in db.execute("SELECT details FROM form WHERE ident=? AND word IS NULL AND details IS NOT NULL LIMIT 3",(g,)):
                            desc.extend([{"property":local(tag),"value":local(attrs.get(R+"resource","")) or value} for tag,attrs,value in json.loads(zlib.decompress(packed))])
                    rec["forms"].append({"form":w,"grammar_id":g,"grammar_features":desc})
            else:
                senses=[]
                for sid,concept in db.execute("SELECT DISTINCT ident,concept FROM sense WHERE entry=? LIMIT ?",(entry,cap)):
                    # Relations retain direction and source category; never infer equivalence.
                    rel=[]
                    wanted={"synonyms":"synonym","antonyms":"antonym"}.get(category)
                    query="SELECT DISTINCT source,target,category FROM relation WHERE (source=? OR target=?)"
                    args=[sid,sid]
                    if wanted:
                        query+=" AND category=?";args.append("http://www.lexinfo.net/ontology/2.0/lexinfo#"+wanted)
                    for source,target,typ in db.execute(query+" LIMIT ?",(*args,cap)):
                        if category in {"synonyms","antonyms"} and local(typ or "")!={"synonyms":"synonym","antonyms":"antonym"}[category]:continue
                        other=target if source==sid else source
                        labels=[x[0] for x in db.execute("SELECT DISTINCT f.word FROM sense s JOIN form_ref r ON r.entry=s.entry JOIN form f ON f.ident=r.form WHERE s.ident=? AND r.kind='canonicalForm' AND f.word IS NOT NULL LIMIT ?",(other,cap))]
                        rel.append({"relation":typ,"source":source,"target":target,"related_lemmas":labels})
                    labels=[]
                    for packed, in db.execute("SELECT details FROM node WHERE ident=? AND type='Concept' LIMIT 3",(concept,)):
                        labels.extend(x[2] for x in json.loads(zlib.decompress(packed)) if local(x[0])=="label" and x[2])
                    if category not in {"synonyms","antonyms"} or rel:senses.append({"id":sid,"concept":concept,"concept_labels":labels,"relations":rel})
                rec["senses"]=senses
            if category not in {"synonyms","antonyms"} or rec.get("senses"):result.append(rec)
    return result

def hint(language,text,root,max_chars=900,category="senses"):
    prefix=" Local Icelandic Wordweb (bounded ambiguous candidates, not translation equivalence): "
    rows=[]
    for row in lookup(language,text,root,category,limit=4):
        compact={"lemmas":row["lemmas"],"matched":row["matched_form"]}
        if category=="forms":
            compact["matches"]=[{"form":f["form"],"features":[g["value"] for g in f["grammar_features"]] or [f["grammar_id"]]} for f in row.get("forms",[]) if key(f["form"])==key(text)][:2]
        else:
            compact["senses"]=[{"concept":s["concept"],"labels":s["concept_labels"],"relations":[{"type":local(r["relation"] or ""),"lemmas":r["related_lemmas"]} for r in s["relations"][:2]]} for s in row.get("senses",[])[:2]]
        if len(prefix+json.dumps(rows+[compact],ensure_ascii=False,separators=(",",":")))>max_chars:continue
        rows.append(compact)
    return prefix+json.dumps(rows,ensure_ascii=False,separators=(",",":"))+" " if rows else ""
