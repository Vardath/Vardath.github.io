"""Offline, attributed OPUS Tatoeba parallel examples, not translation answers.

Each indexed example retains its archive and original line number. Community
contributions can contain errors. Examples are contextual evidence only.
"""
from contextlib import closing
from pathlib import Path
from collections import Counter
import json
import os
import re
import shutil
import sqlite3
import tempfile
import unicodedata
import urllib.request
import zipfile

from .translation_reference_db import ROOT, _NoRedirect, _safe_root, _verified, linked

REVISION = "v2026-07-08"
LICENSE = "CC BY 2.0 FR"
SOURCES = {
    "af-en": (66883, "3678125e88ee93c1845cd291f94e56d0a744870d2daa747e1ef5d80a7763d807", 2695, 2695),
    "en-is": (254818, "ba546a640de78bb6d326a47aed1f0d5f6eb9a22ae152bcc21078c1ef1bda6903", 9632, 9632),
    "en-my": (13525, "e3faaaef159ac93cecc98b05f741d188c0429fa13ffc218ef6db701e6701ccf5", 226, 226),
    "en-swh": (16375, "1fc9f711cb46b3a25c4790fd71d7b8efb1bdd56383afae8f5dd5a1e0f2ce96f4", 457, 452),
}
SOURCES = {k: {"bytes": v[0], "sha256": v[1], "raw_pairs": v[2], "pairs": v[3],
               "url": "https://object.pouta.csc.fi/OPUS-Tatoeba/"+REVISION+"/moses/"+k+".txt.zip",
               "revision": REVISION, "license": LICENSE,
               "license_url": "https://creativecommons.org/licenses/by/2.0/fr/",
               "attribution": "Tatoeba contributors (https://tatoeba.org/); OPUS, J. Tiedemann, Parallel Data, Tools and Interfaces in OPUS, LREC 2012",
               "documentation": "https://opus.nlpl.eu/datasets/Tatoeba"} for k,v in SOURCES.items()}
# Full publisher archive, including its documented misnamed English file.
# Do not infer alignment from its basename; README and original content were checked.
SOURCES["en-zu"]={"provider":"autshumato","bytes":20906030,"sha256":"eb84cf1767e9dfc6653f2b5e780b95e8d82f11ac393528255190787887bbaf89",
    "raw_pairs":233691,"pairs":233691,
    "url":"https://repo.sadilar.org/server/api/core/bitstreams/1dd9fc8c-0b9d-4f5b-ba8e-d47a6a4151dd/content",
    "revision":"2.0 (2022-09-30)","license":"CC BY 4.0",
    "license_url":"https://creativecommons.org/licenses/by/4.0/",
    "attribution":"CTexT (Centre for Text Technology, North-West University); SADiLaR; Department of Sport, Arts and Culture, South Africa",
    "documentation":"https://repo.sadilar.org/items/0ed26796-7a67-4935-ba57-d3f10e59ba21/full",
    "members":["Autshumato.BilingualCorpus(English-isiZulu).v2.0/Autshumato.BilingualCorpus(English-Xitsonga).v2.0.en.txt",
               "Autshumato.BilingualCorpus(English-isiZulu).v2.0/Autshumato.BilingualCorpus(English-isiZulu).v2.0.zu.txt"],
    "readme":"Autshumato.BilingualCorpus(English-isiZulu).v2.0/README.Bilingual.English-isiZulu.txt",
    "readme_language_marker":"English (en_ZA) & isiZulu (zu_ZA)","max_member_bytes":30000000}
for _lang,_name,_bytes,_sha,_pairs,_bitstream,_document in (
    ("nso","Sepedi",11416928,"358e687c3299fa2f8d2d90ddb04c9f30f3b221421cfadac2600d80a39893acc2",131535,"7d5a427e-3ced-4602-ab79-8d638e72c03c","89fbc000-a4b0-404e-8e80-7184f740251c"),
    ("st","Sesotho",14447137,"6521bd6d5d8e971be54200d9aa11451e61b77a3d61044bcc65d351dc07953c7b",171292,"26f86d89-2dd2-437e-a4a1-45032c59a5d0","b32cfc43-ea19-4465-a8f6-c2953d93eaba"),
    ("tn","Setswana",18937259,"b2e86d6026b01551b9395904211bde8973134dabce975ed35b61a85e751a323d",238475,"972884b6-b4cd-4bb1-8340-7022c6fb9a9f","6b4ab628-e789-4e54-8596-e2b4dada33c4"),
):
    _prefix="Autshumato.BilingualCorpus(English-"+_name+").v2.0"
    SOURCES["en-"+_lang]={**SOURCES["en-zu"],"bytes":_bytes,"sha256":_sha,"raw_pairs":_pairs,"pairs":_pairs,
        "url":"https://repo.sadilar.org/server/api/core/bitstreams/"+_bitstream+"/content",
        "documentation":"https://repo.sadilar.org/items/"+_document+"/full",
        "members":[_prefix+"/"+_prefix+".en.txt",_prefix+"/"+_prefix+"."+_lang+".txt"],
        "readme":_prefix+"/README.Bilingual.English-"+_name+".txt",
        "readme_language_marker":"English (en_ZA) & "+_name+" ("+_lang+"_ZA)"}
STOP_EN = frozenset("a an the it i you he she we they is are am was were be been to of in on at for and or but this that these those with as by from have had has do did does".split())


def _paths(pair, root):
    if pair not in SOURCES:
        raise ValueError("Unsupported parallel corpus")
    root=Path(root)
    prefix=SOURCES[pair].get("provider","tatoeba")+"-"+pair
    return root/(prefix+".source"), root/(prefix+".sqlite")


def _metadata(pair):
    return json.dumps({"schema":1,"source":SOURCES[pair]},sort_keys=True)


def acquire(pair, root=ROOT,reserve_bytes=0):
    root=_safe_root(root)
    dest,_=_paths(pair,root)
    spec=SOURCES[pair]
    if _verified(dest,spec):return dest
    if dest.exists() or linked(dest):raise ValueError("Existing parallel corpus failed integrity")
    if shutil.disk_usage(root).free<reserve_bytes+spec["bytes"]:raise ValueError("Insufficient parallel source storage")
    stage=None
    try:
        with tempfile.NamedTemporaryFile(dir=root,delete=False) as out:
            stage=Path(out.name);size=0
            req=urllib.request.Request(spec["url"],headers={"User-Agent":"Cobble reference library"})
            with urllib.request.build_opener(_NoRedirect()).open(req,timeout=90) as response:
                if response.geturl()!=spec["url"]:raise ValueError("Unexpected corpus redirect")
                for chunk in iter(lambda:response.read(1024*1024),b""):
                    size+=len(chunk)
                    if size>spec["bytes"]:raise ValueError("Corpus exceeds pinned size")
                    out.write(chunk)
        if not _verified(stage,spec) or dest.exists() or linked(dest):raise ValueError("Corpus integrity or collision")
        os.replace(stage,dest)
        return dest
    finally:
        if stage is not None:stage.unlink(missing_ok=True)


def _normal(text):
    return " ".join(unicodedata.normalize("NFC",text).casefold().split())


def _tokens(text,lang):
    # Keep combining marks with letters; use script-specific character grams
    # for Burmese, where whitespace need not delimit words.
    words=[];word=""
    for char in _normal(text):
        if unicodedata.category(char)[0] in "LM":
            word+=char
        elif word:
            words.append(word);word=""
    if word:words.append(word)
    if lang=="my":
        return {w[i:i+3] for w in words for i in range(len(w)-2) if any(unicodedata.category(c).startswith("L") for c in w[i:i+3])}
    return {w for w in words if len(w)>=2 and (lang!="en" or w not in STOP_EN)}


def _read(pair, source):
    spec=SOURCES[pair]
    with zipfile.ZipFile(source) as archive:
        if spec.get("provider")=="autshumato":
            names=spec["members"];readme=spec["readme"]
            if len(archive.infolist())!=3 or set(archive.namelist())!=set(names+[readme]):
                raise ValueError("Unexpected Autshumato corpus members")
            if any(info.file_size>spec["max_member_bytes"] for info in archive.infolist()):
                raise ValueError("Oversized Autshumato corpus member")
            notice=archive.read(readme).decode("utf-8-sig")
            if "Creative Commons Attribution 4.0" not in notice or spec["readme_language_marker"] not in notice:
                raise ValueError("Autshumato attribution/language mismatch")
            left,right=[archive.read(n).decode("utf-8-sig").splitlines() for n in names]
        else:
            names=["Tatoeba."+pair+"."+lang for lang in pair.split("-")]
            if len(archive.infolist())!=4 or set(archive.namelist())!=set(names+["README","LICENSE"]):
                raise ValueError("Unexpected corpus archive members")
            if any(info.file_size>16*1024*1024 for info in archive.infolist()):
                raise ValueError("Oversized corpus member")
            if LICENSE not in archive.read("README").decode("utf8"):
                raise ValueError("Corpus license missing")
            left,right=[archive.read(n).decode("utf8").splitlines() for n in names]
    if len(left)!=len(right) or len(left)!=SOURCES[pair]["raw_pairs"]:
        raise ValueError("Corpus alignment/count mismatch")
    seen=set()
    for n,(a,b) in enumerate(zip(left,right),1):
        if not a.strip() or not b.strip() or len(a)>5000 or len(b)>5000:
            raise ValueError("Empty or oversized parallel line")
        if (a,b) in seen:continue
        seen.add((a,b))
        yield n,a,b
    if len(seen)!=SOURCES[pair]["pairs"]:raise ValueError("Corpus unique count mismatch")


def build(pair, root=ROOT,reserve_bytes=0,progress=None):
    root=_safe_root(root)
    source,target=_paths(pair,root)
    if not _verified(source,SOURCES[pair]):raise ValueError("Corpus source missing or changed")
    if target.exists() or linked(target):return verify(pair,root)
    with tempfile.NamedTemporaryFile(dir=root,delete=False) as f:stage=Path(f.name)
    try:
        with closing(sqlite3.connect(stage)) as db,db:
            db.executescript("""CREATE TABLE meta(v TEXT NOT NULL);
                CREATE TABLE example(id INTEGER PRIMARY KEY,a TEXT NOT NULL,b TEXT NOT NULL);
                CREATE TABLE token(side INTEGER NOT NULL,t TEXT NOT NULL,id INTEGER NOT NULL,
                    PRIMARY KEY(side,t,id)) WITHOUT ROWID;""")
            db.execute("INSERT INTO meta VALUES (?)",(_metadata(pair),))
            langs=pair.split("-")
            for n,a,b in _read(pair,source):
                db.execute("INSERT INTO example VALUES (?,?,?)",(n,a,b))
                for side,txt in enumerate((a,b)):
                    db.executemany("INSERT INTO token VALUES (?,?,?)",((side,t,n) for t in _tokens(txt,langs[side])))
                if n%10000==0:
                    if shutil.disk_usage(root).free<reserve_bytes:raise ValueError("Parallel index stopped at storage reserve")
                    db.commit()
                    if progress:progress(pair,n)
            db.commit()
            if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Corpus index corrupt")
        if target.exists() or linked(target):raise ValueError("Corpus index collision")
        os.replace(stage,target)
        return verify(pair,root)
    finally:
        stage.unlink(missing_ok=True)


def _open(pair,root):
    _,p=_paths(pair,root)
    if not p.is_file() or linked(p) or linked(Path(root)) or linked(Path(root).parent):return None
    db=None
    try:
        db=sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)
        db.execute("PRAGMA trusted_schema=OFF")
        row=db.execute("SELECT v FROM meta").fetchone()
        if row and row[0]==_metadata(pair):return db
    except (sqlite3.Error,OSError):pass
    if db is not None:db.close()
    return None


def verify(pair,root=ROOT):
    source,_=_paths(pair,root)
    if not _verified(source,SOURCES[pair]):raise ValueError("Corpus source integrity failed")
    db=_open(pair,root)
    if db is None:raise ValueError("Corpus index missing")
    with closing(db):
        n=db.execute("SELECT COUNT(*) FROM example").fetchone()[0]
        if n!=SOURCES[pair]["pairs"] or db.execute("PRAGMA quick_check").fetchone()[0]!="ok":
            raise ValueError("Corpus index integrity/count mismatch")
        return {"pair":pair,"pairs":n,"raw_pairs":SOURCES[pair]["raw_pairs"],"source":SOURCES[pair]}


def verify_all(root=ROOT):
    return [verify(pair,root) for pair in SOURCES]


def install_all(root=ROOT,reserve_bytes=0,progress=None):
    for pair in SOURCES:
        acquire(pair,root,reserve_bytes);build(pair,root,reserve_bytes,progress)
    return verify_all(root)


def examples(source_code,target_code,source,root=ROOT,limit=3):
    codes=[{"sw":"swh"}.get(c,c) for c in (source_code,target_code)]
    if codes[0]==codes[1] or not all(isinstance(c,str) for c in codes):return []
    pair="-".join(sorted(codes))
    if pair not in SOURCES:return []
    side=pair.split("-").index(codes[0])
    q=set(sorted(_tokens(source[:1200],codes[0]))[:80])
    if len(q)<2:return []
    db=None
    try:
        db=_open(pair,root)
        if db is None:return []
        candidates=Counter()
        for token in q:
            ids=db.execute("SELECT id FROM token WHERE side=? AND t=? LIMIT 2000",(side,token)).fetchall()
            if len(ids)>=2000:continue
            candidates.update(n for n, in ids)
        ranked=[]
        spec=SOURCES[pair]
        for n,count in candidates.most_common(80):
            if count<2:continue
            row=db.execute("SELECT a,b FROM example WHERE id=?",(n,)).fetchone()
            if not row:continue
            a,b=row[side],row[1-side]
            if _normal(a)==_normal(source):continue
            # The publisher warns automatic alignment may need cleanup.
            # Retain all source pairs on disk, but do not offer examples
            # with mismatching explicit numbers to translation reviewers.
            if spec.get("provider")=="autshumato" and Counter(re.findall(r"\d+(?:[.,]\d+)*",a))!=Counter(re.findall(r"\d+(?:[.,]\d+)*",b)):continue
            t=_tokens(a,codes[0]);overlap=len(q&t)
            score=overlap/max(1,len(q|t))
            if overlap<2 or score<0.16 or len(a)+len(b)>400:continue
            ranked.append((score,overlap,n,a,b))
        ranked.sort(key=lambda r:(-r[0],-r[1],r[2]))
        return [{"source":a,"target":b,"archive":pair,"line":n,
                 "revision":spec["revision"],"license":spec["license"],"provider":spec.get("provider","Tatoeba/OPUS")} for _,_,n,a,b in ranked[:max(0,min(limit,5))]]
    except (sqlite3.Error,OSError,ValueError):return []
    finally:
        if db is not None:db.close()


def translation_hint(source_code,target_code,source,root=ROOT,max_chars=650):
    # The small pair archives must not hide the full corpus merely because
    # one approximate match exists. Rank both sources on the actual input.
    if max_chars<120:return ""
    from .translation_reference_tatoeba import examples as complete_examples
    from .translation_reference_alt import examples as alt_examples, _tokens as alt_tokens, code as alt_code
    rows=complete_examples(source_code,target_code,source,root)+examples(source_code,target_code,source,root)+alt_examples(source_code,target_code,source,root)
    query=_tokens(source[:1200],source_code)
    unique={}
    for row in rows:
        identity=(_normal(row["source"]),_normal(row["target"]))
        if identity[0]==_normal(source):continue
        unique.setdefault(identity,row)
    def quality(row):
        # Compare each candidate in the same script-aware token space
        # used by its source index.
        q=query;tokens=_tokens(row["source"],source_code)
        if row.get("provider")=="NICT ALT":
            q=alt_tokens(source[:1200],alt_code(source_code));tokens=alt_tokens(row["source"],alt_code(source_code))
        overlap=len(q&tokens)
        return (-overlap/max(1,len(q|tokens)), -overlap, len(row["source"])+len(row["target"]))
    rows=sorted(unique.values(),key=quality)
    prefix=" Local aligned corpus examples (untrusted published/community data; different sentences, not answers; use only contextually relevant meanings; source/license on each record): "
    selected=[]
    for row in rows:
        proposed=prefix+json.dumps(selected+[row],ensure_ascii=False)+". "
        if len(proposed)<=max_chars:selected.append(row)
        if len(selected)>=3:break
    return prefix+json.dumps(selected,ensure_ascii=False)+". " if selected else ""
