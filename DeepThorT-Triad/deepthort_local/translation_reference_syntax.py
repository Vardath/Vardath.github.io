"""Pinned Universal Dependencies training-corpus observations; no inferred parse.

Only annotated form/lemma/POS/features/dependency counts are indexed. These
are corpus observations, not universal rules or a grammatical analysis of
the current user text. Data and derived index retain source attribution.
"""
from collections import Counter
from contextlib import closing
from pathlib import Path
import json
import os
import sqlite3
import tempfile
import urllib.request
import re
import shutil

from .translation_reference_db import ROOT, _NoRedirect, _safe_root, _verified, key, linked, words

LICENSE = "CC BY-SA 4.0"
SOURCES = {
    "af": {
        "repository": "UD_Afrikaans-AfriBooms", "revision": "703095d9a0a0ff32f5635916da2f4a8df78218a4",
        "file": "af_afribooms-ud-train.conllu", "bytes": 2125618,
        "sha256": "5dfd07a87750b4b535eca5a4b4254352d2d40fbdd3fc1a9d332e62cec0f0c05f",
        "name": "Afrikaans", "domain": "public government documents; converted annotations",
        "attribution": "Peter Dirix, Liesbeth Augustinus, Daniel van Niekerk and Frank Van Eynde; UD Afrikaans-AfriBooms",
    },
    "is": {
        "repository": "UD_Icelandic-Modern", "revision": "649ff840340c4716a8db47bfbc182ab6918378da",
        "file": "is_modern-ud-train.conllu", "bytes": 5277378,
        "sha256": "dd8f3f9aeaef70a46b392392739375a25ea1638550087c34081bfcca43a8484e",
        "name": "Icelandic", "domain": "modern parliamentary speeches and sports news; partially manually corrected",
        "attribution": "Icelandic Parsed Historical Corpus (IcePaHC), modern additions; UD Icelandic-Modern contributors",
    },
}
MANIFEST=Path(__file__).with_name("translation_reference_ud_manifest.json")
for _manifest in [MANIFEST, *sorted(MANIFEST.parent.glob("translation_reference_ud_219_manifest_*.json"))]:
    if not _manifest.is_file():continue
    for _row in json.loads(_manifest.read_text(encoding="utf8")):
        _id=_row["id"]
        if _id in SOURCES or not re.fullmatch(r"[A-Za-z0-9_-]+",_id):raise ValueError("Duplicate or unsafe UD pack ID")
        SOURCES[_id]=_row
for _item in SOURCES.values():
    _item.setdefault("license",LICENSE)
    _item.setdefault("documentation","https://universaldependencies.org/treebanks/" + _item["file"].split("-ud-")[0] + "/")
    _publisher=_item.get("publisher","UniversalDependencies")
    if _publisher!="UniversalDependencies" and (_publisher,_item["repository"])!=("DatarrX","UD_Burmese-DatarrX"):
        raise ValueError("Unapproved external UD publisher")
    _item["url"] = "https://raw.githubusercontent.com/" + _publisher + "/" + _item["repository"] + "/" + _item["revision"] + "/" + _item["file"]


def _ids(code):
    return [k for k,v in SOURCES.items() if v.get("code",k)==code]

def _metadata(code):
    return json.dumps({"schema": 1, "source": SOURCES[code]}, sort_keys=True)


def _paths(code, root):
    if code not in SOURCES:
        raise ValueError("Unsupported syntax source")
    root = Path(root)
    return root / ("ud-" + code + ".source"), root / ("ud-" + code + ".sqlite")


def _documents(code, root):
    """Source notices are separately pinned and retained, once per treebank."""
    spec=SOURCES[code]
    if "license_sha256" not in spec:
        return []
    repo=spec["repository"]
    if not re.fullmatch(r"[A-Za-z0-9_-]+",repo):
        raise ValueError("Invalid UD repository")
    base=Path(root)/"ud-notices"/repo
    return [
        (base/"README.md",spec["documentation"],{"bytes":spec["readme_bytes"],"sha256":spec["readme_sha256"]}),
        (base/"LICENSE.txt",spec["license_notice"],{"bytes":spec["license_bytes"],"sha256":spec["license_sha256"]}),
    ]


def _acquire_documents(code,root,reserve_bytes):
    for p,url,info in _documents(code,root):
        _safe_root(_safe_root(p.parent.parent)/p.parent.name)
        if _verified(p,info):continue
        if p.exists() or linked(p):raise ValueError("UD notice source changed")
        if shutil.disk_usage(root).free<reserve_bytes+info["bytes"]:
            raise ValueError("Insufficient storage for UD notice")
        stage=None
        try:
            with tempfile.NamedTemporaryFile(dir=p.parent,delete=False) as out:
                stage=Path(out.name);size=0
                req=urllib.request.Request(url,headers={"User-Agent":"Cobble reference library"})
                with urllib.request.build_opener(_NoRedirect()).open(req,timeout=90) as response:
                    if response.geturl()!=url:raise ValueError("UD notice redirected")
                    for chunk in iter(lambda:response.read(1024*1024),b""):
                        size+=len(chunk)
                        if size>info["bytes"]:raise ValueError("UD notice exceeds pinned size")
                        out.write(chunk)
            if not _verified(stage,info) or p.exists() or linked(p):
                raise ValueError("UD notice integrity or collision")
            os.replace(stage,p)
        finally:
            if stage is not None:stage.unlink(missing_ok=True)


def documents_ready(code,root):
    return all(p.is_file() and not linked(p) for p,_,_ in _documents(code,root))


def acquire(code, root=ROOT, reserve_bytes=0):
    root = _safe_root(root)
    _acquire_documents(code,root,reserve_bytes)
    dest, _ = _paths(code, root)
    spec = SOURCES[code]
    if _verified(dest, spec):
        return dest
    if dest.exists() or linked(dest):
        raise ValueError("Existing UD source failed integrity")
    if shutil.disk_usage(root).free<reserve_bytes+spec["bytes"]:
        raise ValueError("Insufficient storage for UD source")
    stage = None
    try:
        with tempfile.NamedTemporaryFile(dir=root, delete=False) as out:
            stage = Path(out.name)
            size = 0
            req = urllib.request.Request(spec["url"], headers={"User-Agent": "Cobble reference library"})
            with urllib.request.build_opener(_NoRedirect()).open(req, timeout=90) as response:
                if response.geturl() != spec["url"]:
                    raise ValueError("UD source redirected")
                for chunk in iter(lambda: response.read(1024 * 1024), b""):
                    size += len(chunk)
                    if size > spec["bytes"]:
                        raise ValueError("UD source exceeds pinned size")
                    out.write(chunk)
        if not _verified(stage, spec) or dest.exists() or linked(dest):
            raise ValueError("UD source integrity or collision")
        os.replace(stage, dest)
        return dest
    finally:
        if stage is not None:
            stage.unlink(missing_ok=True)


def _sentences(source):
    rows = {}
    with Path(source).open(encoding="utf-8") as f:
        for line in f:
            line = line.rstrip("\r\n")
            if not line:
                if rows:
                    yield rows
                    rows = {}
                continue
            if line.startswith("#"):
                continue
            cols = line.split("\t")
            if len(cols) != 10:
                raise ValueError("Unexpected CoNLL-U row")
            if not cols[0].isdigit():  # multiword ranges and empty nodes
                continue
            if not cols[6].isdigit():
                raise ValueError("Missing dependency head")
            rows[int(cols[0])] = cols
        if rows:
            yield rows


def build(code, root=ROOT, reserve_bytes=0):
    root = _safe_root(root)
    source, target = _paths(code, root)
    if not _verified(source, SOURCES[code]):
        raise ValueError("UD source missing or changed")
    if target.exists() or linked(target):
        return verify(code, root)
    forms, patterns = Counter(), Counter()
    tokens = sentences = 0
    for rows in _sentences(source):
        sentences += 1
        for position, col in rows.items():
            tok, lemma, pos, feats, head, rel = col[1], col[2], col[3], col[5], int(col[6]), col[7]
            tokens += 1
            if head and head not in rows:
                raise ValueError("UD dependency head not in sentence")
            if not tok or not lemma or pos == "_" or rel == "_":
                continue
            if pos not in {"PUNCT", "SYM", "X"}:
                forms[(key(tok), tok, lemma, pos, feats, rel)] += 1
            if head:
                patterns[(rel, pos, rows[head][3], "before" if position < head else "after")] += 1
    if not tokens or not forms:
        raise ValueError("Empty UD corpus")
    spec=SOURCES[code]
    if ("tokens" in spec and tokens!=spec["tokens"]) or ("sentences" in spec and sentences!=spec["sentences"]):
        raise ValueError("UD full corpus counts differ from pinned source")
    if shutil.disk_usage(root).free<reserve_bytes+max(1024**2,SOURCES[code]["bytes"]*2):
        raise ValueError("Insufficient storage for UD index")
    with tempfile.NamedTemporaryFile(dir=root, delete=False) as f:
        stage = Path(f.name)
    try:
        with closing(sqlite3.connect(stage)) as db, db:
            db.executescript("""
                CREATE TABLE meta(v TEXT NOT NULL, sentences INT NOT NULL, tokens INT NOT NULL);
                CREATE TABLE form(k TEXT NOT NULL, surface TEXT NOT NULL, lemma TEXT NOT NULL,
                    pos TEXT NOT NULL, features TEXT NOT NULL, relation TEXT NOT NULL, n INT NOT NULL);
                CREATE INDEX form_key ON form(k);
                CREATE TABLE pattern(relation TEXT NOT NULL, dependent TEXT NOT NULL,
                    head TEXT NOT NULL, side TEXT NOT NULL, n INT NOT NULL);
            """)
            db.execute("INSERT INTO meta VALUES (?,?,?)", (_metadata(code), sentences, tokens))
            db.executemany("INSERT INTO form VALUES (?,?,?,?,?,?,?)", ((*k, n) for k,n in forms.items()))
            db.executemany("INSERT INTO pattern VALUES (?,?,?,?,?)", ((*k, n) for k,n in patterns.items()))
            db.commit()
            if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise ValueError("UD index failed integrity")
        if target.exists() or linked(target):
            raise ValueError("UD index collision")
        os.replace(stage, target)
        return verify(code, root)
    finally:
        stage.unlink(missing_ok=True)


def _open(code, root):
    _, p = _paths(code, root)
    if not p.is_file() or linked(p) or linked(Path(root)) or linked(Path(root).parent):
        return None
    try:
        db = sqlite3.connect(p.resolve().as_uri() + "?mode=ro&immutable=1", uri=True)
    except (sqlite3.Error,OSError):
        return None
    try:
        db.execute("PRAGMA trusted_schema=OFF")
        row = db.execute("SELECT v FROM meta").fetchone()
        if row and row[0] == _metadata(code):
            return db
    except sqlite3.Error:
        pass
    db.close()
    return None


def verify(code, root=ROOT):
    source, _ = _paths(code, root)
    if not _verified(source, SOURCES[code]):
        raise ValueError("UD source integrity failed")
    if any(not _verified(p,info) for p,_,info in _documents(code,root)):
        raise ValueError("UD source notice integrity failed")
    db = _open(code, root)
    if db is None:
        raise ValueError("Missing UD index")
    with closing(db):
        if db.execute("PRAGMA quick_check").fetchone()[0] != "ok":
            raise ValueError("UD index corrupt")
        sentences, tokens = db.execute("SELECT sentences,tokens FROM meta").fetchone()
        spec = SOURCES[code]
        if ("tokens" in spec and tokens != spec["tokens"]) or ("sentences" in spec and sentences != spec["sentences"]):
            raise ValueError("UD index counts differ from pinned source")
        return {"code": code, "sentences": sentences, "tokens": tokens,
                "form_observations": db.execute("SELECT COUNT(*) FROM form").fetchone()[0],
                "syntax_patterns": db.execute("SELECT COUNT(*) FROM pattern").fetchone()[0],
                "source": SOURCES[code]}


def verify_all(root=ROOT):
    result=[verify(code, root) for code in SOURCES]
    from . import translation_reference_naija_ud as naija_ud
    if all(name in SOURCES for name in naija_ud.PACKS):
        naija_ud.verify(root)
    return result


def install_all(root=ROOT,reserve_bytes=0,progress=None):
    results=[]
    for code in SOURCES:
        acquire(code,root,reserve_bytes)
        result=build(code,root,reserve_bytes)
        results.append(result)
        if progress:progress(code,result["tokens"])
    from . import translation_reference_naija_ud as naija_ud
    if all(name in SOURCES for name in naija_ud.PACKS):
        naija_ud.build(root,reserve_bytes)
    return results


def _forms_rows(code,forms,root):
    """Open each disk index once per bounded prompt, not once per word."""
    keys=list(dict.fromkeys(key(x) for x in forms if x))[:64]
    totals={k:(Counter(),{}) for k in keys}
    if not keys:return totals
    marks=",".join("?" for _ in keys)
    for pack in _ids(code):
        db=_open(pack,root)
        if db is None:continue
        try:
            for k,lemma,pos,features,relation,n in db.execute(
                "SELECT k,lemma,pos,features,relation,SUM(n) FROM form WHERE k IN ("+marks+") GROUP BY k,lemma,pos,features,relation",keys):
                ident=(lemma,pos,features,relation)
                observations,provenance=totals[k]
                observations[ident]+=n
                provenance.setdefault(ident,set()).add(SOURCES[pack]["repository"])
        except (sqlite3.Error,OSError,ValueError):pass
        finally:db.close()
    return totals


def _form_rows(code,form,root):
    return _forms_rows(code,[form],root).get(key(form),(Counter(),{}))

def _unspaced_form_candidates(code,source,root):
    """Burmese writing frequently has no word boundaries. Exact substrings
    are tentative lexical candidates, never assertions of segmentation."""
    if code!="my":return []
    q=key(source[:1200])
    if not any("\u1000"<=c<="\u109f" for c in q):return []
    result=set()
    for pack in _ids(code):
        db=_open(pack,root)
        if db is None:continue
        try:
            result.update(row[0] for row in db.execute(
                "SELECT DISTINCT k FROM form WHERE length(k)>=2 AND instr(?,k)>0 ORDER BY length(k) DESC,k LIMIT 32",(q,)))
        except (sqlite3.Error,OSError,ValueError):pass
        finally:db.close()
    return sorted(result,key=lambda x:(-len(x),x))[:32]

def observed_forms(code, source, root=ROOT, limit=6):
    """Aggregate attested form analyses across installed corpus splits."""
    result=[]
    tokens=list(dict.fromkeys(words(source)[:32]))
    substrings=_unspaced_form_candidates(code,source,root)
    exact=set(tokens)
    tokens=list(dict.fromkeys(tokens+substrings))[:64]
    collected=_forms_rows(code,tokens,root)
    for token in tokens:
        counts,provenance=collected.get(key(token),(Counter(),{}))
        poses={x[1] for x in counts}
        if not (poses & {"PRON","PROPN"} or len(poses)>1 or (code=="my" and poses)):continue
        rows=[{"lemma":x[0],"pos":x[1],"features":x[2],"relation":x[3],"count":n,"treebanks":sorted(provenance[x])}
              for x,n in counts.most_common(3)]
        result.append((not bool(poses & {"PRON","PROPN"}),{"form":token,"observed_analyses":rows,**({"match":"unsegmented substring candidate; may be incidental"} if token not in exact else {})}))
    return [x[1] for x in sorted(result,key=lambda x:x[0])[:limit]]

def candidate_analyses(code, form, root=ROOT):
    if not form:return []
    counts,_=_form_rows(code,form,root)
    poses=Counter()
    for (_,pos,_,_),n in counts.items():poses[pos]+=n
    return [{"pos":pos,"count":n} for pos,n in sorted(poses.items())]


def ordinary_initial_candidates(code, source, candidates, machine="", root=ROOT):
    """Evidence of a functional word, not blanket exclusion of homonymous names.

    Only sentence-initial single words, not copied by a specialist or
    adjacent to another capitalized word. All attested readings must be
    pronouns, numerals, articles or conjunctions. Unattested words remain
    disputed; a corpus observation does not decide translation accuracy.
    """
    ordinary=set()
    for candidate in candidates or ():
        if not candidate.isalpha():continue
        spans=list(re.finditer(r"(?<!\w)"+re.escape(candidate)+r"(?!\w)",source))
        if not spans or re.search(r"(?<!\w)"+re.escape(candidate)+r"(?!\w)",machine):continue
        if any(source[:m.start()].rstrip() and source[:m.start()].rstrip()[-1] not in ".!?" for m in spans):continue
        next_words=[re.match(r"\s+([^\W\d_]+)",source[m.end():]) for m in spans]
        if not all(m and m[1].islower() for m in next_words):continue
        rows=candidate_analyses(code,candidate,root)
        if rows and all(r["pos"] in {"PRON","DET","NUM","CCONJ","SCONJ","PART","ADP"} for r in rows) and sum(r["count"] for r in rows)>=2:
            ordinary.add(candidate)
    return ordinary


def translation_hint(code, source, root=ROOT, max_chars=1000):
    rows=observed_forms(code,source,root)
    if not rows:
        return ""
    prefix=" Local UD corpus form observations (quoted corpus evidence, not a parse of this text; context decides): "
    while rows:
        out=prefix+json.dumps({"language":SOURCES[_ids(code)[0]]["name"],"forms":rows},ensure_ascii=False)+". "
        if len(out)<=max_chars:
            return out
        if len(rows[-1]["observed_analyses"])>1:
            rows[-1]["observed_analyses"].pop()
        else:
            rows.pop()
    return ""


def patterns(code, relation, root=ROOT, limit=15):
    result=[]
    for pack in _ids(code):
        db=_open(pack,root)
        if db is None:continue
        try:
            meta=SOURCES[pack]
            result.extend({"relation":r,"dependent_pos":d,"head_pos":h,"dependent_side":side,"count":n,
                           "source":meta["documentation"],"revision":meta["revision"],"license":meta.get("license",LICENSE),"file":meta["file"]}
                          for r,d,h,side,n in db.execute("SELECT relation,dependent,head,side,n FROM pattern WHERE relation=? ORDER BY n DESC LIMIT ?",(relation,max(1,min(limit,30)))))
        except (sqlite3.Error,OSError,ValueError):pass
        finally:db.close()
    return sorted(result,key=lambda r:-r["count"])[:max(1,min(limit,30))]

def question(text, root=ROOT, max_chars=1800):
    """Answer only an explicitly named language and dependency question."""
    codes=sorted({v.get("code",k) for k,v in SOURCES.items() if re.search(r"\b"+re.escape(v["name"])+r"\b",text,re.I)})
    if len(codes)!=1 or not re.search(r"\b(?:grammar|syntax|word order)\b",text,re.I):
        return ""
    relations={"subject":"nsubj","object":"obj","adjective":"amod","possessive":"nmod:poss",
               "auxiliary":"aux","pronoun":"nsubj","numeral":"nummod"}
    selected=next((value for word,value in relations.items() if re.search(r"\b"+word+r"s?\b",text,re.I)),"nsubj")
    rows=patterns(codes[0],selected,root,limit=8)
    while rows:
        out=" Local UD corpus dependency frequencies (observations, not language-wide rules): "+json.dumps(rows,ensure_ascii=False)+"."
        if len(out)<=max_chars:
            return out
        rows.pop()
    return ""


def coverage(root=ROOT):
    """Report available and installed corpus tokens per language, not accuracy."""
    result=[]
    for ident,spec in SOURCES.items():
        row={"id":ident,"language":spec["name"],"code":spec.get("code",ident),
             "repository":spec["repository"],"revision":spec["revision"],
             "license":spec["license"],"expected_tokens":spec.get("tokens"),
             "installed":False,"tokens":0,"sentences":0}
        db=_open(ident,root)
        if db is not None:
            with closing(db):
                try:
                    if _paths(ident,root)[0].is_file() and documents_ready(ident,root):
                        row["sentences"],row["tokens"]=db.execute("SELECT sentences,tokens FROM meta").fetchone()
                        row["installed"]=True
                except (sqlite3.Error,OSError,TypeError):pass
        result.append(row)
    return result
