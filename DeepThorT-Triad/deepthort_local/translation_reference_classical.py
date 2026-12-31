"""Full independently licensed classical lexica; offline source-backed entries.

Preserves original published source files and complete entry XML/text. Normalized
headwords are retrieval aids, not linguistic equivalence or automatic translation.
"""
from contextlib import closing
from functools import lru_cache
from pathlib import Path
import csv, html, io, json, os, re, shutil, sqlite3, time, unicodedata, urllib.error, urllib.request, xml.etree.ElementTree as ET, zipfile, zlib
from .translation_reference_db import ROOT, _safe_root, _verified, _NoRedirect, linked, key

MANIFEST=Path(__file__).with_name("translation_reference_classical_manifest.json")
SCHEMA=4
@lru_cache(maxsize=4)
def _source_catalogue(signature):
    result={}
    for path,_mtime,_size in signature:
        extra=json.loads(Path(path).read_text(encoding="utf8"))
        if set(extra)&set(result):raise ValueError("Duplicated DBnary source")
        result.update(extra)
    return result
def sources():
    paths=[MANIFEST,*sorted(MANIFEST.parent.glob("translation_reference_dbnary_manifest_*.json"))]
    # Manifests are immutable in an installed build. In a source checkout,
    # changed files invalidate the cache without parsing 28 large manifests
    # every time a sentence needs a lexical hint.
    signature=tuple((str(path),st.st_mtime_ns,st.st_size) for path in paths for st in [path.stat()])
    return dict(_source_catalogue(signature))
def _dir(name,root,spec=None):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_.-]*",name) or (spec is None and name not in sources()):raise ValueError("Unknown classical dictionary")
    return Path(root)/"classical-lexica"/name
def _meta(name,spec=None):return json.dumps({"schema":SCHEMA,"source":sources()[name] if spec is None else spec},sort_keys=True)
def _local(base,rel):
    p=base/rel
    if linked(p) or any(linked(x) for x in p.parents if x==base or base in x.parents):raise ValueError("Linked classical source")
    return p

def acquire(name,root=ROOT,reserve_bytes=1024**3):
    spec=sources()[name];base=_safe_root(_dir(name,root,spec));op=urllib.request.build_opener(_NoRedirect())
    for rel,info in spec["files"].items():
        path=_local(base,rel);_safe_root(path.parent)
        if _verified(path,info):continue
        if path.exists():raise ValueError("Changed classical source")
        stage=path.with_name(path.name+".download")
        if linked(stage):raise ValueError("Linked classical download")
        if shutil.disk_usage(base).free<reserve_bytes+info["bytes"]:raise ValueError("Insufficient classical reference storage")
        url=(info["url"] if spec["format"]=="dbnary-ontolex" else info["url"] if spec["format"]=="historical-ocr" and re.fullmatch(r"https://dn720705\.ca\.archive\.org/0/items/swahilienglishdi00madauoft/swahilienglishdi00madauoft_djvu\.(?:xml|txt)",info.get("url","")) else info["url"] if spec["format"]=="sadilar-morph" and re.fullmatch(r"https://repo\.sadilar\.org/server/api/core/bitstreams/[0-9a-f-]{36}/content",info.get("url","")) else info["url"] if spec["format"]=="alt-parallel" and info.get("url")=="https://www2.nict.go.jp/astrec-att/member/mutiyama/ALT/ALT-Parallel-Corpus-20191206.zip" else info["url"] if spec["format"]=="african-wordnet" and info.get("url")=="https://repo.sadilar.org/server/api/core/bitstreams/e2c5e475-b76a-4263-839e-cbb7691cc8f0/content" else info["url"] if spec["format"]=="historical-muller" and info.get("url")=="https://www.gutenberg.org/cache/epub/2017/pg2017.txt" else "https://codeload.github.com/"+spec["repo"]+"/tar.gz/"+spec["revision"]
             if spec["format"]=="mtaac-archive" and rel=="source.tar.gz"
             else "https://codeload.github.com/"+spec["repo"]+"/zip/"+spec["revision"]
             if (spec["format"]=="oshb-context" and rel=="morphhb.zip") or (spec["format"]=="talpco" and rel=="TALPCo-eb47462.zip")
             else "https://raw.githubusercontent.com/"+spec["repo"]+"/"+spec["revision"]+"/"+rel)
        if spec["format"]=="dbnary-ontolex":
            from .translation_reference_dbnary import source_url
            if url!=source_url(spec["language"],rel):raise ValueError("Unknown DBnary source URL")
        if spec["format"]=="th-volubilis":
            from .translation_reference_volubilis import URL
            if rel!="mundo.xlsx":raise ValueError("Unknown Volubilis source")
            url=URL
        if spec["format"]=="is-wordweb":
            from .translation_reference_wordweb import URL
            if rel!="wordweb.zip":raise ValueError("Unknown Wordweb source")
            url=URL
        if spec["format"] in {"is-idioms","is-pronunciation"}:
            from .translation_reference_icelandic import URLS
            if rel not in URLS:raise ValueError("Unknown Icelandic source")
            url=URLS[rel]
        if spec["format"]=="avestan-peterson":
            from .translation_reference_avestan import source_url
            url=source_url(rel)
            if url!=info.get("url"):raise ValueError("Unknown Avestan source URL")
        if spec["format"]=="wolff-cebuano":
            from .translation_reference_wolff import URL
            if rel!="wolff.html" or info.get("url")!=URL:raise ValueError("Unknown Wolff source")
            url=URL
        if spec["format"]=="bosworth-toller":
            from .translation_reference_bosworth import source_url
            url=source_url(rel)
            if url!=info.get("url"):raise ValueError("Unknown Bosworth–Toller source URL")
        if spec["format"]=="wikidir-variants":
            from .translation_reference_wikidir import source_url
            url=source_url(rel)
            if url!=info.get("url"):raise ValueError("Unknown WikiDIR source URL")
        if spec["format"]=="historical-edd":
            from .translation_reference_edd import source_url
            url=source_url(rel)
            if url!=info.get("url"):raise ValueError("Unknown Wright dialect source URL")
        if spec["format"]=="historical-steere":
            from .translation_reference_steere import URLS
            if rel not in URLS:raise ValueError("Unknown Steere source")
            url=URLS[rel]
        if spec["format"]=="my-wiktionary-native":
            from .translation_reference_my_wiktionary import URLS
            if rel not in URLS:raise ValueError("Unknown Myanmar Wiktionary source")
            url=URLS[rel]
        if spec["format"]=="mwspc-register":
            from .translation_reference_mwspc import URLS
            if rel not in URLS:raise ValueError("Unknown Myanmar register source")
            url=URLS[rel]
        for attempt in range(3):
            try:
                with op.open(urllib.request.Request(url,headers={"User-Agent":"Cobble offline language references"}),timeout=120) as r,stage.open("wb") as w:
                    if r.geturl()!=url:raise ValueError("Unexpected classical source location")
                    n=0
                    for block in iter(lambda:r.read(1024*1024),b""):
                        n+=len(block)
                        if n>info["bytes"]:raise ValueError("Oversized classical source")
                        w.write(block)
                break
            except urllib.error.HTTPError as exc:
                # Retry only transient publisher server failures, not permission,
                # rate-limit, redirect or integrity failures. Never use another URL.
                if attempt==2 or exc.code not in (500,502,503,504):raise
                if linked(stage):raise ValueError("Linked classical download")
                time.sleep((2,8)[attempt])
        if not _verified(stage,info):raise ValueError("Classical source hash mismatch")
        os.replace(stage,path)
    if spec["license"]=="GPL-3.0":
        notice=base/"COPYING.GPL-3.txt";source=Path(__file__).with_name("translation_reference_classical_GPL-3.txt")
        if linked(notice):raise ValueError("Linked GPL notice")
        license_text=source.read_bytes()
        if notice.exists():
            if notice.read_bytes()!=license_text:raise ValueError("Changed GPL notice")
        else:
            with notice.open("xb") as f:f.write(license_text)
    return base

_BETA=str.maketrans("abgdezhqiklmncoprstufxyw","αβγδεζηθικλμνξοπρστυφχψω")
_SLP=dict(zip("aAiIuUfFxXeEoOkKgGNcCjJYwWqQRtTdDnpPbBmyrlvSzshMH",
    ("a","ā","i","ī","u","ū","ṛ","ṝ","ḷ","ḹ","e","ai","o","au","k","kh","g","gh","ṅ","c","ch","j","jh","ñ","ṭ","ṭh","ḍ","ḍh","ṇ","t","th","d","dh","n","p","ph","b","bh","m","y","r","l","v","ś","ṣ","s","h","ṃ","ḥ"),strict=True))
def _bare(text):
    return "".join(c for c in unicodedata.normalize("NFD",key(text)) if not unicodedata.combining(c)).replace("ς","σ")
def _beta(text):
    # Beta-code diacritics are retained in raw source; this is only a broad index.
    return re.sub(r"[^a-z -]","",text.lower()).translate(_BETA)
def _slp(text):return "".join(_SLP.get(c,c) for c in text)
def _tag(e):return e.tag.split("}")[-1]
def _text(e):return " ".join("".join(e.itertext()).split())

def _pali_grammar_entries(path):
    """Read published PaliNLP paradigms as evidence, never execute sandhi rules."""
    name=path.name
    if name=="fullGrammar5.xml":
        def visit(element,features):
            tag=_tag(element)
            if tag=="ending":
                form=_text(element)
                yield form,{form},{"glosses":[],"grammar_only":True,"kind":"suffix","features":features,"ending_attributes":dict(element.attrib)},ET.tostring(element,encoding="utf8")
                return
            next_features=features+[{"category":tag,**dict(element.attrib)}] if tag!="paradigms" else features
            for child in element:yield from visit(child,next_features)
        yield from visit(ET.parse(path).getroot(),[])
    elif name=="indeclinables.xml":
        for element in ET.parse(path).getroot().iter("entry"):
            form=_text(element)
            yield form,{form},{"glosses":[],"grammar_only":True,"kind":"indeclinable","features":[]},ET.tostring(element,encoding="utf8")
    elif name in {"irregularNoun.txt","irregularNumerals.txt"}:
        for raw in path.read_text(encoding="utf8").splitlines():
            raw=raw.strip()
            if raw=="=" or not raw:continue
            m=re.fullmatch(r"(.+?)\{([^{}]+)\}",raw)
            if not m:raise ValueError("Unexpected Pali irregular-form entry")
            form=m.group(1);features=[x.strip() for x in m.group(2).split(",")]
            yield form,{form},{"glosses":[],"grammar_only":True,"kind":"irregular form","features":features},raw.encode()
    elif name=="irregularVerbBases.txt":
        rows=path.read_text(encoding="utf-8-sig").splitlines()
        if rows[0]!="root\tbase":raise ValueError("Unexpected Pali verb header")
        for raw in rows[1:]:
            if not raw.strip():continue
            root,*bases=raw.strip().split("\t")
            if not bases:raise ValueError("Pali verb base missing")
            yield root,set([root,*bases]),{"glosses":[],"grammar_only":True,"kind":"irregular verb base","root":root,"bases":bases},raw.encode()
    else:raise ValueError("Unknown Pali grammar table")

def _entries(path,fmt,lang):
    if fmt=="pali-grammar":
        yield from _pali_grammar_entries(path)
    elif fmt=="sadilar-morph":
        from .translation_reference_sadilar_morph import entries
        yield from entries(path)
    elif fmt in {"is-idioms","is-pronunciation"}:
        from .translation_reference_icelandic import entries
        yield from entries(path,fmt)
    elif fmt=="abaza-context":
        from .translation_reference_abaza import entries
        yield from entries(path)
    elif fmt=="avestan-peterson":
        from .translation_reference_avestan import entries
        yield from entries(path)
    elif fmt=="wolff-cebuano":
        from .translation_reference_wolff import all_entries
        yield from all_entries(path)
    elif fmt=="bosworth-toller":
        from .translation_reference_bosworth import entries
        yield from entries(path)
    elif fmt=="wikidir-variants":
        from .translation_reference_wikidir import entries
        yield from entries(path)
    elif fmt=="historical-edd":
        from .translation_reference_edd import entries
        yield from entries(path)
    elif fmt=="historical-steere":
        from .translation_reference_steere import entries
        yield from entries(path)
    elif fmt=="historical-ocr":
        from .translation_reference_historical_ocr import entries
        yield from entries(path)
    elif fmt=="my-wiktionary-native":
        from .translation_reference_my_wiktionary import entries
        yield from entries(path)
    elif fmt=="mwspc-register":
        from .translation_reference_mwspc import entries
        yield from entries(path)
    elif fmt=="mow-semantic":
        from .translation_reference_mow import entries
        yield from entries(path)
    elif fmt=="salt-parallel":
        from .translation_reference_salt import entries
        yield from entries(path)
    elif fmt=="talpco":
        from .translation_reference_talpco import entries
        yield from entries(path)
    elif fmt=="alt-parallel":
        from .translation_reference_alt import entries
        yield from entries(path)
    elif fmt=="african-wordnet":
        from .translation_reference_african_wordnet import entries
        yield from entries(path)
    elif fmt in {"cedict","canto","canto-readings"}:
        from .translation_reference_sinitic import entries
        yield from entries(path,fmt)
    elif fmt in {"historical-asv","historical-griffith","historical-muller","pali-dhammapada-root"}:
        from .translation_reference_historical import entries
        yield from entries(path,fmt)
    elif fmt=="hellwig-rigveda":
        from .translation_reference_hellwig import entries
        yield from entries(path)
    elif fmt=="oshb-lexicon":
        from .translation_reference_oshb import lexicon_entries
        yield from lexicon_entries(path)
    elif fmt=="oshb-context":
        from .translation_reference_oshb import entries
        yield from entries(path)
    elif fmt=="vedaweb-context":
        from .translation_reference_vedic_context import entries
        yield from entries(path)
    elif fmt=="mtaac-archive":
        from .translation_reference_sumerian import entries
        yield from entries(path)
    elif fmt=="aes-context":
        from .translation_reference_egyptian_context import entries
        yield from entries(path)
    elif fmt=="aed-lexicon":
        for _,e in ET.iterparse(path,events=["end"]):
            if _tag(e)!="entry":continue
            forms=[_text(x) for f in e if _tag(f)=="form" for x in f if _tag(x)=="orth"]
            if not forms or not forms[0]:raise ValueError("Missing Egyptian lexical transcription")
            ident=e.get("{http://www.w3.org/XML/1998/namespace}id","")
            if not ident:raise ValueError("Missing Egyptian lemma identifier")
            definitions={}
            for c in e.iter():
                if _tag(c)!="cit" or c.get("type")!="translation":continue
                lang_code=c.get("{http://www.w3.org/XML/1998/namespace}lang","")
                for quote in c:
                    if _tag(quote)=="quote" and _text(quote):
                        definitions.setdefault(lang_code,[]).append(_text(quote))
            word_lang="en" if definitions.get("en") else "de" if definitions.get("de") else next(iter(definitions),"")
            grammar=[_text(x) for g in e if _tag(g)=="gramGrp" for x in g if _tag(x)=="term"]
            refs=[{"relation":x.get("type",""),"target":r.get("target","")} for x in e if _tag(x)=="xr" for r in x if _tag(r)=="ref"]
            detail={"entry_language":"egy","lemma_id":ident,"glosses":definitions.get(word_lang,[]),"definition_language":word_lang,
                    "translations_by_language":definitions,"grammar":grammar,"source_relationships":refs,
                    "bibliography":[_text(x) for x in e.iter() if _tag(x)=="bibl"]}
            # Only documented gloss alternatives, not arbitrary words inside
            # a definition, are admissible for a reverse lookup.
            detail["mentions"]=[("aed:"+lang+":"+key(part.strip()),0)
                for lang,glosses in definitions.items() for gloss in glosses for part in [gloss,*gloss.split(";")]
                if part.strip() and len(part.strip())<=240]
            detail["mentions"]=list(dict.fromkeys(detail["mentions"]))
            yield forms[0],set(forms),detail,ET.tostring(e,encoding="utf8")
            e.clear()
    elif fmt=="tei":
        for _,e in ET.iterparse(path,events=["end"]):
            if _tag(e) not in {"entry","entryFree"}:continue
            head=e.get("key","") or e.get("n","").split("|")[0]
            orth=[_text(x) for x in e if _tag(x)=="orth"]
            if lang=="cop":
                orth=[_text(x) for form in e if _tag(form)=="form" for x in form if _tag(x)=="orth"]
            head=head or next(iter(orth),"")
            aliases=set(orth+[head])
            if lang=="grc":
                aliases={(_beta(x) if not any("\u0370"<=c<="\u03ff" or "\u1f00"<=c<="\u1fff" for c in x) else x) for x in aliases}
            if lang=="la":aliases|={re.sub(r"[0-9]+$","",x) for x in aliases}
            aliases|={_bare(x) for x in aliases}
            glosses=[]
            if lang=="la":
                for sense in e.iter():
                    if _tag(sense)!="sense":continue
                    for child in sense:
                        if _tag(child)=="hi" and child.get("rend")=="ital" and _text(child):
                            val=_text(child)
                            if len(val)>4 and val not in glosses:glosses.append(val)
                            break
            for x in e.iter():
                if (lang=="cop" and _tag(x)=="quote") or (lang!="cop" and _tag(x) in {"tr","trans","def","gloss"}):
                    val=_text(x)
                    if lang=="cop" and x.get("{http://www.w3.org/XML/1998/namespace}lang"):
                        val="["+x.get("{http://www.w3.org/XML/1998/namespace}lang")+"] "+val
                    if val and val not in glosses:glosses.append(val)
            if not glosses:glosses=[_text(e)]
            detail={"glosses":glosses,"etymologies":[_text(x) for x in e.iter() if _tag(x)=="etym"],"grammar":[_text(x) for x in e.iter() if _tag(x) in {"gramGrp","itype","gen","pos"}]}
            yield head,aliases,detail,ET.tostring(e,encoding="utf8")
            e.clear()
    elif fmt=="bdb":
        csv.field_size_limit(max(csv.field_size_limit(),16*1024*1024))
        with zipfile.ZipFile(path) as archive,io.TextIOWrapper(archive.open("unabridged-BDB-Hebrew-lexicon.csv"),encoding="utf8",newline="") as f:
            reader=csv.reader(f,delimiter="\t")
            if next(reader)!=["BDBid","StrongNumber","content"]:raise ValueError("Unexpected BDB header")
            for ident,strong,raw in reader:
                nav=re.search(r"BIBLICAL (HEBREW|ARAMAIC)",raw)
                code="arc" if nav and nav.group(1)=="ARAMAIC" else "he" if nav else ""
                tag="bdbarc" if code=="arc" else "bdbheb"
                match=re.search(r"<"+tag+r">([^<]+)</"+tag+r">",raw)
                head=html.unescape(match.group(1)) if match else ""
                aliases={head,_bare(head),ident}|set(re.findall(r"H[0-9]+",strong)) if code else set()
                body=raw.split("</div>",1)[-1]
                excerpt=html.unescape(re.sub(r"<[^>]+>"," ",body))
                mentions={}
                for hit in re.finditer(r"<"+tag+r">([^<]+)</"+tag+r">",body):
                    if code and len(hit.group(1))<120:mentions.setdefault(_bare(html.unescape(hit.group(1))),hit.start())
                yield head or ident,aliases,{"glosses":[" ".join(excerpt.split())],"entry_language":code,"strong":strong,"mentions":sorted(mentions.items())},raw.encode()
    elif fmt in {"slp1","slp1-thesaurus"}:
        # Vaidya's publisher uses explicit Lbody redirects for alternative
        # headwords. Preserve the source link and resolve only within this book.
        bodies={}
        if path.stem=="lrv":
            for m in re.finditer(r"^<L>([^<\r\n]+)[^\n]*\n(.*?)^<LEND>",path.read_text(encoding="utf8"),re.M|re.S):
                bodies[m.group(1)]=m.group(2).strip()
        block=[];head=None
        with path.open(encoding="utf8") as f:
            for line in f:
                if line.startswith("<L>"):
                    if block:raise ValueError("Unterminated Sanskrit lexical entry")
                    hit=re.search(r"<k1>([^<]+)",line)
                    if not hit and fmt!="slp1-thesaurus":raise ValueError("Sanskrit entry missing headword")
                    head=hit.group(1) if hit else "verse:"+line.split("<pc>",1)[0][3:].strip();block=[line]
                elif block:
                    block.append(line)
                    if line.startswith("<LEND>"):
                        raw="".join(block);body=" ".join(block[1:-1])
                        # Preserve Sanskrit source transcription and German/English definitions.
                        gloss=re.sub(r"<[^>]+>","",body)
                        if fmt=="slp1-thesaurus":
                            groups=[]
                            for group in re.findall(r"<eid>(?:<s>)?([^<]+)(?:</s>)?<syns>(?:<s>)?([^<\r\n]+)",raw):
                                members=[]
                                for item in group[1].split(","):
                                    word,separator,gender=item.strip().rpartition("-")
                                    if separator and re.fullmatch(r"[a-zA-Z_']+",word) and gender:
                                        members.append({"word":_slp(word),"source_form":word,"source_gender":gender})
                                if members:groups.append({"source_group":group[0],"members":members})
                            aliases={m["word"] for g in groups for m in g["members"]}
                            yield head,aliases,{"glosses":[gloss.strip()],"definition_language":"sa","synonym_groups":groups,"verse_record":True},raw.encode()
                        else:
                            aliases={_slp(head)}
                            lang="en" if path.stem in {"lan","lrv"} else "de" if path.stem=="pwkvn" else "sa"
                            detail={"glosses":[gloss.strip()],"definition_language":lang}
                            ref=re.fullmatch(r"\{\{Lbody=([^}]+)\}\}",body.strip())
                            if ref:
                                first=ref.group(1);target=first;seen=set();resolved=""
                                while target in bodies and target not in seen:
                                    seen.add(target);resolved=bodies[target]
                                    follow=re.fullmatch(r"\{\{Lbody=([^}]+)\}\}",resolved)
                                    if not follow:break
                                    target=follow.group(1);resolved=""
                                detail.update(source_redirect=first,resolved_source_entry=target if resolved else "",glosses=[" ".join(re.sub(r"<[^>]+>","",resolved).split())] if resolved else [])
                            yield head,aliases,detail,raw.encode()
                        head=None;block=[]
        if block:raise ValueError("Unterminated Sanskrit lexical entry")
    else:raise ValueError("Unknown classical format")

def _open(name,root,spec=None):
    base=_dir(name,root,spec);p=base/"reference.sqlite";db=None
    if not p.is_file() or linked(base) or linked(p):return None
    try:
        db=sqlite3.connect(p.resolve().as_uri()+"?mode=ro&immutable=1",uri=True)
        db.execute("PRAGMA trusted_schema=OFF")
        meta=dict(db.execute("SELECT k,v FROM meta"))
        if meta.get("source")==_meta(name,spec) and meta.get("complete")=="1":return db
    except (ValueError,OSError,sqlite3.Error):pass
    if db is not None:db.close()
    return None

def _license_ready(base,spec):
    if spec["license"]!="GPL-3.0":return True
    notice=base/"COPYING.GPL-3.txt"
    try:return notice.is_file() and not linked(notice) and notice.read_bytes()==Path(__file__).with_name("translation_reference_classical_GPL-3.txt").read_bytes()
    except OSError:return False

def ready(root=ROOT):
    for name,spec in sources().items():
        base=_dir(name,root,spec)
        if not all((base/rel).is_file() and not linked(base/rel) and (base/rel).stat().st_size==info["bytes"] for rel,info in spec["files"].items()):return False
        if not _license_ready(base,spec):return False
        db=_open(name,root,spec)
        if db is None:return False
        db.close()
    return True

def verify(name,root=ROOT):
    spec=sources()[name];base=_dir(name,root,spec)
    if not _license_ready(base,spec) or not all(_verified(_local(base,rel),info) for rel,info in spec["files"].items()):raise ValueError("Classical source mismatch")
    db=_open(name,root,spec)
    if db is None:raise ValueError("Classical index incomplete")
    with closing(db):
        if spec["format"]=="dbnary-ontolex":
            from .translation_reference_dbnary import check
            return check(db,spec)
        if spec["format"]=="th-volubilis":
            from .translation_reference_volubilis import check
            return check(db,spec)
        if spec["format"]=="is-wordweb":
            from .translation_reference_wordweb import check
            return check(db,spec)
        counts=dict(db.execute("SELECT file,COUNT(*) FROM entries GROUP BY file"))
        if counts!=spec["counts"] or db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Classical index count or integrity mismatch")
        result={"entries":sum(counts.values()),"forms":db.execute("SELECT COUNT(*) FROM forms").fetchone()[0]}
        if spec["format"]=="sadilar-morph":
            result["unusable_rows"],result["missing_document_line"]=db.execute("SELECT SUM(json_extract(gloss,'$.usable')=0),SUM(json_extract(gloss,'$.document_line') IS NULL) FROM entries").fetchone()
            for field in ("unusable_rows","missing_document_line"):
                if spec["expected_"+field]!=result[field]:raise ValueError("NCHLT annotation audit count mismatch")
        if spec["format"] in {"alt-parallel","talpco"}:
            result["usable_rows"]=dict(db.execute("SELECT json_extract(gloss,'$.language'),SUM(json_extract(gloss,'$.usable')) FROM entries GROUP BY 1"))
            if spec.get("expected_usable_rows",result["usable_rows"])!=result["usable_rows"]:raise ValueError("Parallel usable source row count mismatch")
        if spec["format"]=="is-pronunciation":
            result["tables"]=dict(db.execute("SELECT json_extract(gloss,'$.table'),COUNT(*) FROM entries GROUP BY 1"))
            result["null_ipa"]=db.execute("SELECT COUNT(*) FROM entries WHERE json_type(gloss,'$.ipa')='null'").fetchone()[0]
            if result["tables"]!=spec["expected_tables"] or result["null_ipa"]!=spec["expected_null_ipa"]:raise ValueError("Icelandic pronunciation audit mismatch")
        if spec["format"]=="my-wiktionary-native":
            result.update(dict(zip(("headwords","definitions","romanizations","ipa","classifiers"), db.execute("SELECT COUNT(DISTINCT head),SUM(COALESCE(json_array_length(gloss,'$.definitions'),0)),SUM(CASE WHEN json_type(gloss,'$.mlcts')='text' THEN 1 ELSE 0 END),SUM(CASE WHEN json_type(gloss,'$.ipa')='text' THEN 1 ELSE 0 END),SUM(CASE WHEN json_type(gloss,'$.classifier')='text' THEN 1 ELSE 0 END) FROM entries").fetchone())))
            for field in ("headwords","definitions","romanizations","ipa","classifiers"):
                if result[field]!=spec["expected_"+field]:raise ValueError("Myanmar native dictionary audit count mismatch: "+field)
        if spec["format"] in {"historical-ocr","historical-steere"}:
            result["word_count"]=db.execute("SELECT SUM(json_extract(gloss,'$.word_count')) FROM entries").fetchone()[0]
            if result["word_count"]!=spec["expected_word_count"]:raise ValueError("Historical OCR word count mismatch")
        if spec["format"]=="abaza-context":
            result["usable"],result["sentences"]=db.execute("SELECT SUM(json_extract(gloss,'$.usable')),COUNT(DISTINCT json_extract(gloss,'$.sentence_id')) FROM entries").fetchone()
            for field in ("usable","sentences"):
                if result[field]!=spec["expected_"+field]:raise ValueError("Abaza corpus audit mismatch")
        if spec["format"]=="avestan-peterson":
            result["variants"],result["continuations"],result["missing_annotations"],result["reference_only"]=db.execute("SELECT SUM(json_extract(gloss,'$.variant')),SUM(json_extract(gloss,'$.continuations')),SUM(json_array_length(gloss,'$.source_annotations')=0),SUM(json_extract(gloss,'$.reference_only')) FROM entries").fetchone()
            for field in ("variants","continuations","missing_annotations","reference_only"):
                if result[field]!=spec["expected_"+field]:raise ValueError("Avestan source audit mismatch")
        if spec["format"]=="wolff-cebuano":
            result["grammar_records"]=db.execute("SELECT COUNT(*) FROM entries WHERE json_extract(gloss,'$.grammar_only')=1").fetchone()[0]
            result["lexical_entries"]=result["entries"]-result["grammar_records"]
            for field in ("grammar_records","lexical_entries"):
                if result[field]!=spec["expected_"+field]:raise ValueError("Wolff source count mismatch")
        if spec["format"]=="bosworth-toller":
            result["deleted"],result["checked"],result["definitions"]=db.execute("SELECT SUM(json_extract(gloss,'$.publisher_deleted')),SUM(json_extract(gloss,'$.editor_checked')),SUM(json_extract(gloss,'$.definitions_present')) FROM entries").fetchone()
            for field in ("deleted","checked","definitions"):
                if result[field]!=spec["expected_"+field]:raise ValueError("Bosworth–Toller source audit mismatch")
            if db.execute("SELECT COUNT(*) FROM forms f JOIN entries e ON e.id=f.id WHERE json_extract(e.gloss,'$.publisher_deleted')=1").fetchone()[0]:raise ValueError("Deleted Bosworth–Toller entry indexed")
        if spec["format"]=="wikidir-variants":
            result["variants"]=db.execute("SELECT SUM(json_array_length(gloss,'$.variants')) FROM entries").fetchone()[0]
            if result["variants"]!=spec["expected_variants"]:raise ValueError("WikiDIR variant count mismatch")
        if spec["format"]=="historical-edd":
            result["ocr_lines"],result["headword_candidates"]=db.execute("SELECT SUM(json_extract(gloss,'$.line_count')),SUM(json_array_length(gloss,'$.headword_candidates')) FROM entries").fetchone()
            if result["ocr_lines"]!=spec["expected_ocr_lines"] or result["headword_candidates"]!=spec["expected_headword_candidates"]:raise ValueError("Wright dialect OCR audit mismatch")
        if spec["format"]=="historical-steere":
            result["headword_candidates"]=dict(db.execute("SELECT json_extract(gloss,'$.direction'),SUM(json_array_length(gloss,'$.headword_candidates')) FROM entries GROUP BY 1"))
            if result["headword_candidates"]!=spec["expected_headword_candidates"]:raise ValueError("Steere candidate count mismatch")
        if spec["format"]=="mow-semantic":
            result["source_rows"]=db.execute("SELECT SUM(json_extract(gloss,'$.source_rows')) FROM entries").fetchone()[0]
            if result["source_rows"]!=spec["expected_source_rows"]:raise ValueError("MOW source row count mismatch")
        if spec["format"]=="salt-parallel":
            result["empty_cells"]=db.execute("SELECT SUM(j.value=0) FROM entries,json_each(entries.gloss,'$.usable') j").fetchone()[0]
            if result["empty_cells"]!=spec["expected_empty_cells"]:raise ValueError("SALT empty cell audit mismatch")
        if spec["format"]=="talpco":
            result["annotation_gaps"]={k:db.execute("SELECT SUM(COALESCE(json_extract(gloss,?),0)) FROM entries",("$.annotations."+k,)).fetchone()[0] for k in ("pronoun_malformed_json","pronoun_text_mismatch")}
            if spec.get("expected_annotation_gaps",result["annotation_gaps"])!=result["annotation_gaps"]:raise ValueError("TALPCo annotation gap count mismatch")
        if spec["format"]=="african-wordnet":
            result["lexica"]=dict(db.execute("SELECT json_extract(gloss,'$.entry_language')||':'||json_extract(gloss,'$.record'),COUNT(*) FROM entries GROUP BY 1"))
            if spec.get("expected_lexica",result["lexica"])!=result["lexica"]:raise ValueError("African Wordnet lexicon count mismatch")
        if spec["format"]=="mtaac-archive":
            result["lookup_links"]=db.execute("SELECT COUNT(*) FROM mentions").fetchone()[0]
            result["annotated_tokens"]=db.execute("SELECT SUM(json_extract(gloss,'$.has_morphology')) FROM entries").fetchone()[0]
            for field in ("lookup_links","annotated_tokens"):
                expected=spec.get("expected_"+field)
                if expected is not None and result[field]!=expected:raise ValueError("Sumerian index "+field+" count mismatch")
        if spec["format"]=="pali-dhammapada-root":
            result["source_numbering_gaps"]=db.execute("SELECT SUM(json_extract(gloss,'$.source_numbering_gap')) FROM entries").fetchone()[0]
            if spec.get("expected_source_numbering_gaps",result["source_numbering_gaps"])!=result["source_numbering_gaps"]:raise ValueError("Pali source numbering gap count mismatch")
        if spec["format"]=="historical-griffith":
            result["ambiguous_source_numbering"]=db.execute("SELECT SUM(COALESCE(json_extract(gloss,'$.ambiguous_publisher_numbering'),0)) FROM entries").fetchone()[0]
            if spec.get("expected_ambiguous_source_numbering",result["ambiguous_source_numbering"])!=result["ambiguous_source_numbering"]:raise ValueError("Griffith duplicate source numbering count mismatch")
        if spec["format"]=="historical-asv":
            result["empty_source_placeholders"]=db.execute("SELECT SUM(json_extract(gloss,'$.empty_source_placeholder')) FROM entries").fetchone()[0]
            if spec.get("expected_empty_source_placeholders",result["empty_source_placeholders"])!=result["empty_source_placeholders"]:raise ValueError("ASV empty source placeholder count mismatch")
        if spec["format"]=="hellwig-rigveda":
            result["incomplete_rows"]=db.execute("SELECT SUM(json_extract(gloss,'$.incomplete')) FROM entries").fetchone()[0]
            result["annotation_layers"]=dict(db.execute("SELECT json_extract(gloss,'$.annotation_layer'),COUNT(*) FROM entries GROUP BY 1"))
            expected=spec.get("expected_incomplete_rows")
            if expected is not None and result["incomplete_rows"]!=expected:raise ValueError("Rigveda incomplete merged row count mismatch")
        if spec["format"]=="oshb-context":
            result["verses"],result["hebrew_tokens"],result["aramaic_tokens"],result["read_alternatives"],result["written_alternatives"]=db.execute("SELECT COUNT(DISTINCT json_extract(gloss,'$.verse')),SUM(json_extract(gloss,'$.entry_language')='he'),SUM(json_extract(gloss,'$.entry_language')='arc'),SUM(json_extract(gloss,'$.reading')='read-alternative'),SUM(json_extract(gloss,'$.reading')='written') FROM entries").fetchone()
            for field in ("verses","hebrew_tokens","aramaic_tokens","read_alternatives","written_alternatives"):
                expected=spec.get("expected_"+field)
                if expected is not None and result[field]!=expected:raise ValueError("OSHB index "+field+" count mismatch")
        if spec["format"]=="vedaweb-context":
            result["verses"],result["german_glossed_tokens"]=db.execute("SELECT COUNT(DISTINCT json_extract(gloss,'$.verse')),SUM(json_extract(gloss,'$.has_german_gloss')) FROM entries").fetchone()
            result["lookup_links"]=db.execute("SELECT COUNT(*) FROM mentions").fetchone()[0]
            for field in ("verses","german_glossed_tokens","lookup_links"):
                expected=spec.get("expected_"+field)
                if expected is not None and result[field]!=expected:raise ValueError("VedaWeb index "+field+" count mismatch")
        return result
def verify_all(root=ROOT):return {name:verify(name,root) for name in sources()}

def build(name,root=ROOT,reserve_bytes=1024**3,progress=None):
    spec=sources()[name];base=_dir(name,root,spec);final=base/"reference.sqlite";stage=base/"reference.sqlite.part"
    if any(linked(x) for x in (base,final,stage)):raise ValueError("Linked classical index")
    if not _license_ready(base,spec) or not all(_verified(_local(base,rel),info) for rel,info in spec["files"].items()):raise ValueError("Classical source mismatch")
    if final.exists():return verify(name,root)
    if spec["format"]=="dbnary-ontolex":
        from .translation_reference_dbnary import build_archive,check
        build_archive([base/rel for rel in spec["files"]],stage,_meta(name,spec),reserve_bytes,progress,spec.get("invalid_iri_files",[]),spec.get("repair_compound_tag_files",[]))
        with closing(sqlite3.connect(stage)) as built:check(built,spec)
        os.replace(stage,final)
        return verify(name,root)
    if stage.exists():stage.unlink() # raw assets remain verified; rebuild only the incomplete index
    if spec["format"]=="th-volubilis":
        from .translation_reference_volubilis import build_archive,check
        audit=build_archive(base/"mundo.xlsx",stage,_meta(name),reserve_bytes,progress)
        if audit!=spec["expected_audit"]:raise ValueError("Volubilis source audit mismatch")
        with closing(sqlite3.connect(stage)) as built:check(built,spec)
        os.replace(stage,final)
        return verify(name,root)
    if spec["format"]=="is-wordweb":
        from .translation_reference_wordweb import build_archive,check
        audit=build_archive(base/"wordweb.zip",stage,_meta(name),reserve_bytes,progress)
        if audit!=spec["expected_audit"]:raise ValueError("Wordweb source audit mismatch")
        with closing(sqlite3.connect(stage)) as built:check(built,spec)
        os.replace(stage,final)
        return verify(name,root)
    with closing(sqlite3.connect(stage)) as db,db:
        db.executescript("""CREATE TABLE meta(k TEXT PRIMARY KEY,v TEXT);
          CREATE TABLE entries(id INTEGER PRIMARY KEY,file TEXT,head TEXT,gloss TEXT,raw BLOB);
          CREATE TABLE forms(term TEXT,id INTEGER,PRIMARY KEY(term,id)) WITHOUT ROWID;
          CREATE TABLE mentions(term TEXT,id INTEGER,rank INTEGER,PRIMARY KEY(term,id)) WITHOUT ROWID;""")
        db.executemany("INSERT INTO meta VALUES(?,?)",[("source",_meta(name)),("complete","0")])
        total=0
        for rel,expected in spec["counts"].items():
            n=0
            for n,(head,aliases,glosses,raw) in enumerate(_entries(base/rel,spec["format"],spec["language"]),1):
                total+=1
                mentions=glosses.pop("mentions",[])
                db.execute("INSERT INTO entries VALUES(?,?,?,?,?)",(total,rel,head,json.dumps(glosses,ensure_ascii=False),zlib.compress(raw,3)))
                db.executemany("INSERT INTO mentions VALUES(?,?,?)",((a,total,rank) for a,rank in mentions if a))
                keys={key(a) for a in aliases if a.strip()}
                db.executemany("INSERT INTO forms VALUES(?,?)",((a,total) for a in keys))
                if total%10000==0:
                    if shutil.disk_usage(base).free<reserve_bytes:raise ValueError("Classical import stopped at storage reserve")
                    db.commit()
                    if progress:progress(name,total)
            if n!=expected:raise ValueError("Classical source entry count mismatch")
        db.execute("UPDATE meta SET v='1' WHERE k='complete'")
        if db.execute("PRAGMA quick_check").fetchone()[0]!="ok":raise ValueError("Classical index integrity failure")
        db.commit()
    os.replace(stage,final)
    return verify(name,root)

def install_all(root=ROOT,reserve_bytes=1024**3,progress=None):
    return {name:(acquire(name,root,reserve_bytes),build(name,root,reserve_bytes,progress))[1] for name in sources()}

_CODES={"cebuano":"ceb","cebuano visayan":"ceb","avestan":"ae","ave":"ae","old english":"ang","anglo-saxon":"ang","anglo saxon":"ang","egyptian":"egy","ancient egyptian":"egy","middle egyptian":"egy","late egyptian":"egy","ancient greek":"grc","classical greek":"grc","latin":"la","lat":"la","coptic":"cop","sanskrit":"sa","san":"sa","vedic sanskrit":"sa","pali":"pi","pāli":"pi","pli":"pi","koine greek":"grc","biblical hebrew":"he","hebrew":"he","heb":"he","biblical aramaic":"arc","aramaic":"arc"}
def lookup(language,term,root=ROOT,limit=6):
    code=_CODES.get(key(language),key(language));query=key(term);out=[]
    if code=="sa" and any("\u0900"<=c<="\u097f" for c in term):
        from .script_transliteration import devanagari_iast
        try:query=key(devanagari_iast(term))
        except ValueError:return []
    cap=max(1,min(20,limit));by_source=[]
    for name,spec in sources().items():
        if spec["format"] in {"abaza-context","pali-grammar","aes-context","mtaac-archive","vedaweb-context","oshb-context","oshb-lexicon","hellwig-rigveda","historical-asv","historical-griffith","historical-muller","pali-dhammapada-root","cedict","canto","canto-readings","african-wordnet","alt-parallel","talpco","sadilar-morph","salt-parallel","mow-semantic","historical-ocr","historical-steere","historical-edd","wikidir-variants","mwspc-register","my-wiktionary-native","is-idioms","is-pronunciation","is-wordweb","th-volubilis","dbnary-ontolex"}:continue # separate contextual/grammatical evidence
        if code!=spec["language"] and not (spec["language"]=="he-arc" and code in {"he","arc"}):continue
        db=_open(name,root)
        if db is None:continue
        with closing(db):
            queries=[query]
            if code in {"grc","la","he","arc","ang","ceb"} and _bare(query)!=query:queries.append(_bare(query))
            rows=[];seen=set()
            for q in queries:
                for n,file,head,gloss in db.execute("SELECT e.id,e.file,e.head,e.gloss FROM forms f JOIN entries e ON f.id=e.id WHERE f.term=? LIMIT ?",(q,cap)):
                    if n in seen:continue
                    payload=json.loads(gloss)
                    if payload.get("entry_language",code)!=code:continue
                    if payload.get("verse_record"):
                        payload["synonym_groups"]=[g for g in payload.get("synonym_groups",[]) if any(key(m["word"])==q for m in g["members"])]
                        if not payload["synonym_groups"]:continue
                    seen.add(n);rows.append({"head":head,**payload,"source":spec["citation"],"license":spec["license"],"revision":spec["revision"],"file":file,"match":"explicit source synonym-group member, not a headword" if payload.get("verse_record") else "explicit bracketed source reference; not attested surface" if payload.get("reference_only") else "normalized headword; Greek Beta-code accents not preserved in index" if code=="grc" else ("explicit source headword or subentry; accent-insensitive candidates may be ambiguous" if code=="ceb" else ("normalized headword" if q==query else "accent-insensitive; potentially ambiguous"))})
                    if len(rows)>=cap:break
                if len(rows)>=cap:break
            if not rows and spec["language"]=="he-arc":
                for n,file,head,gloss,raw,rank in db.execute("SELECT e.id,e.file,e.head,e.gloss,e.raw,f.rank FROM mentions f JOIN entries e ON f.id=e.id WHERE f.term=? ORDER BY f.rank LIMIT 100",(_bare(query),)):
                    payload=json.loads(gloss)
                    if payload.get("entry_language")!=code:continue
                    body=zlib.decompress(raw).decode().split("</div>",1)[-1]
                    start=max(0,rank-220);end=min(len(body),rank+650)
                    if body.rfind("<",0,start)>body.rfind(">",0,start):start=body.rfind("<",0,start)
                    if body.rfind("<",0,end)>body.rfind(">",0,end):
                        close=body.find(">",end)
                        if close!=-1:end=close+1
                    excerpt=body[start:end]
                    payload["glosses"]=["Article excerpt around the cited form: "+" ".join(html.unescape(re.sub(r"<[^>]+>"," ",excerpt)).split())]
                    rows.append({"head":head,**payload,"source":spec["citation"],"license":spec["license"],"revision":spec["revision"],"file":file,"match":"article mentions this form; not a headword or verified meaning"})
                    if len(rows)>=cap:break
            if rows:by_source.append(rows)
    for rank in range(cap):
        for rows in by_source:
            if rank<len(rows):out.append(rows[rank])
    return out[:cap]

def egyptian_reverse(forms,gloss_language="en",root=ROOT,limit=6):
    """Exact publisher gloss (English or German etc.) to Egyptian lemma."""
    db=_open("aed-egyptian",root) if "aed-egyptian" in sources() else None
    if db is None:return {}
    result={}
    spec=sources()["aed-egyptian"]
    with closing(db):
        for form in list(dict.fromkeys(key(f) for f in forms if isinstance(f,str) and 0<len(f)<=240))[:150]:
            rows=[]
            for head,body in db.execute("SELECT e.head,e.gloss FROM mentions m JOIN entries e ON m.id=e.id WHERE m.term=? ORDER BY e.id LIMIT ?",
                    ("aed:"+gloss_language+":"+form,max(1,min(limit,20)))):
                data=json.loads(body)
                rows.append({"target_form":head,("english_gloss" if gloss_language=="en" else "source_gloss"):form,"definition_language":gloss_language,
                    "source":spec["citation"],"license":spec["license"],"revision":spec["revision"],"lemma_id":data["lemma_id"],
                    "part_of_speech":"; ".join(data.get("grammar",[]))})
            if rows:result[form]=rows
    return result

def hint(language,term,root=ROOT,max_chars=1200,category="senses"):
    if max_chars<220:return ""
    rows=lookup(language,term,root,20 if category=="synonyms" else 6)
    if category=="synonyms":rows=[r for r in rows if r.get("synonym_groups")]
    prefix=" Local classical dictionary lookup (headword candidates, not contextual translation): "
    for row in rows:
        row.pop("file",None);row.pop("revision",None)
        if row.get("entry_language")=="ae":
            row["source_annotations"]=[x[:260] for x in row["source_annotations"][:4]]
            row.pop("continuations",None)
        if row.get("entry_language")=="ceb":
            row.pop("source_forms",None)
        if row.get("entry_language")=="ang":
            for field in ("attested_examples","equivalents_by_source_language","source_forms","cross_reference_ids","publisher_deleted","definitions_present"):
                row.pop(field,None)
        if row.get("entry_language")=="egy":
            row.pop("bibliography",None)
            if category!="etymology_text":row.pop("source_relationships",None)
            else:row["source_relationships"]=row["source_relationships"][:8]
            if category!="senses":row.pop("translations_by_language",None)
            else:row["translations_by_language"]={k:[g[:200] for g in v[:2]] for k,v in row["translations_by_language"].items()}
        if category!="synonyms":row.pop("synonym_groups",None)
        else:
            row["glosses"]=[]
            row["synonym_groups"]=[{"source_group":g["source_group"],"members":[{"word":m["word"],"source_gender":m["source_gender"]} for m in g["members"][:12]],"total_members":len(g["members"])} for g in row["synonym_groups"][:2]]
        row["glosses"]=[x[:300] for x in row["glosses"][:5 if category=="senses" else 2]]
        if category=="etymology_text":row["etymologies"]=[x[:500] for x in row.get("etymologies",[])[:2]]
        else:row.pop("etymologies",None)
        if category=="forms":row["grammar"]=[x[:200] for x in row.get("grammar",[])[:3]]
        else:row.pop("grammar",None)
    while rows:
        value=prefix+json.dumps(rows,ensure_ascii=False)
        if len(value)<=max_chars:return value+" "
        if len(rows)==1 and len(rows[0]["glosses"])>1:rows[0]["glosses"].pop();continue
        rows.pop()
    return ""
def translation_hint(language,text,root=ROOT,max_chars=1000):
    if _CODES.get(key(language),key(language)) not in {"grc","la","sa","cop","he","arc","egy","ang","ae","ceb"}:return ""
    # Include combining signs, which are essential to classical scripts.
    from .classical_lexicon import words
    terms=words(text)
    if _CODES.get(key(language),key(language))=="egy":
        # Egyptological transcription writes internal dots, commas and
        # hyphens; splitting them would remove source morphology.
        terms=list(dict.fromkeys([x.strip("?!;:()[]") for x in text.split()]+terms))
    for term in sorted(set([text.strip()] if len(text.split())==1 else terms[:30]),key=lambda term:(-len(term),term)):
        result=hint(language,term,root,max_chars)
        if result:return result
    return ""


def pali_grammar_hint(language, text, root=ROOT, max_chars=1000, *, allow_unattached_endings=False):
    if _CODES.get(key(language),key(language))!="pi" or max_chars<250:return ""
    name="pali-nlp-grammar"
    if name not in sources():return ""
    db=_open(name,root)
    if db is None:return ""
    prefix=" PaliNLP grammatical evidence (David Alfter, GPL-2.0; exact irregular analyses and possible endings, not confirmed parses or translations): "
    output=[]
    from .classical_lexicon import words
    with closing(db):
        def matches(term):
            return [json.loads(r[0]) for r in db.execute("SELECT e.gloss FROM forms f JOIN entries e ON f.id=e.id WHERE f.term=?",(term,))]
        def group(found,match,record,**extra):
            unique=[]
            for data in found:
                item={k:v for k,v in data.items() if k not in {"glosses","grammar_only"}}
                if item["kind"]=="suffix":
                    item["features"]=[x["category"]+"="+x["type"] if set(x)=={"category","type"} else x for x in item["features"]]
                if item not in unique:unique.append(item)
            return {"match":match,"record":record,**extra,"candidates":unique[:6],"additional_candidates":max(0,len(unique)-6)}
        for form in dict.fromkeys(words(text)[:30]):
            surface=key(form);rows=[];exact=matches(surface)
            irregular=[x for x in exact if x["kind"]!="suffix"]
            if irregular:rows.append(group(irregular,surface,"exact"))
            else:
                # Never choose a longest apparent suffix on its own: e.g.
                # gacchati ends in hati but gaccha+ti is the attested base.
                for i in range(2,len(surface)):
                    stem,suffix=surface[:i],surface[i:]
                    bases=[x for x in matches(stem) if x["kind"]=="irregular verb base" and stem in {key(b) for b in x["bases"]}]
                    if not bases:continue
                    endings=[x for x in matches(suffix) if x["kind"]=="suffix" and {"category":"paradigm","type":"verb"} in x["features"]]
                    if endings:rows.append(group(endings,suffix,"published verb base + candidate suffix",base=stem,roots=list(dict.fromkeys(x["root"] for x in bases))))
                if allow_unattached_endings:
                    endings=[x for x in exact if x["kind"]=="suffix"]
                    if endings:rows.append(group(endings,surface,"standalone suffix; not a parsed word"))
            if not rows:continue
            entry={"form":form,"possible_analyses":rows}
            if len(prefix+json.dumps(output+[entry],ensure_ascii=False,separators=(",",":")))<=max_chars:output.append(entry)
            else:
                for row in rows:row["additional_candidates"]+=max(0,len(row["candidates"])-1);row["candidates"]=row["candidates"][:1]
                if len(prefix+json.dumps(output+[entry],ensure_ascii=False,separators=(",",":")))<=max_chars:output.append(entry)
            if len(output)>=6:break
    return prefix+json.dumps(output,ensure_ascii=False,separators=(",",":"))+" " if output else ""

def wolff_grammar_lookup(term,root=ROOT,limit=6):
    """Search original Cebuano grammar/abbreviation passages, separate from senses."""
    if not isinstance(term,str) or not 1<=len(term.strip())<=100:return []
    if "wolff-cebuano" not in sources():return []
    db=_open("wolff-cebuano",root)
    if db is None:return []
    with closing(db):
        rows=[]
        for (payload,) in db.execute("SELECT gloss FROM entries WHERE json_extract(gloss,'$.grammar_only')=1"):
            data=json.loads(payload)
            if term.casefold() in data["glosses"][0].casefold():
                rows.append({**data,"source":sources()["wolff-cebuano"]["citation"]})
                if len(rows)>=max(1,min(20,limit)):break
        return rows
