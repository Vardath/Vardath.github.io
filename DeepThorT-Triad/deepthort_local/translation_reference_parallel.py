"""Offline, attributed OPUS Tatoeba parallel examples, not translation answers.

Each indexed example retains its archive and original line number. Community
contributions can contain errors. Examples are contextual evidence only.
"""
from contextlib import closing
from pathlib import Path
from collections import Counter
import json
import hashlib
import io
from itertools import zip_longest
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
    # Small complete pair archives provide a fast path on capped systems.
    # The full multilingual Tatoeba archive remains independently required.
    "ceb-en": (16114, "6a57dba2cb15cd4147d8e86f3a05ac077dea48aa7213e0c3a8139614bda6f580", 424, 424),
    "en-hil": (6753, "e64cee9813821882b2b670c66dff074eb57e24e2218a4a6eff0284bb35e4cf9c", 22, 22),
    "en-mg": (7276, "82d1e22930e052cfc9db3a9fc16993a14bed82d3b99784d4aedc243ad10beacd", 55, 55),
    "en-war": (46858, "785322094aba0f1e0c018df947c217b9939cf37104439983ff4b580191ac94e7", 1569, 1569),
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
# Additional publisher corpora with all source groups and provenance.
SOURCES["en-nr"]={**SOURCES["en-zu"],"bytes":10788159,"sha256":"c3beacff9bedf7c94cf7e0a8a9b0e169c2277db9b2ff11043b6855ad276653d3",
    "raw_pairs":128382,"pairs":127069,"url":"https://repo.sadilar.org/server/api/core/bitstreams/7b2760db-9140-4727-9a95-f9ac4b90efbd/content",
    "revision":"1.0 (2021-01-31)","documentation":"https://repo.sadilar.org/server/api/core/bitstreams/7b2760db-9140-4727-9a95-f9ac4b90efbd/content",
    "members":["Corpus.DACB5.FinalDrop-Bilingual(EN-NR).1.0.0.CAM.2021-01-31.en.txt","Corpus.DACB5.FinalDrop-Bilingual(EN-NR).1.0.0.CAM.2021-01-31.nr.txt"],
    "readme":"README.txt","readme_language_marker":"English (en_ZA) & IsiNdebele (nr_ZA)"}
SOURCES["en-ss"]={**SOURCES["en-zu"],"bytes":10007008,"sha256":"76454f373d6e7b1a4bf22e87e13850db9f13ca4e12c5d5b7e1915bc0461c0fd7",
    "raw_pairs":114839,"pairs":114508,"url":"https://repo.sadilar.org/server/api/core/bitstreams/4b3fd3b6-8291-474a-b3fe-bd4c7e94b61c/content",
    "revision":"1.0 (2022-03-31)","documentation":"https://repo.sadilar.org/server/api/core/bitstreams/4b3fd3b6-8291-474a-b3fe-bd4c7e94b61c/content",
    "members":["lcontent.SADILAR.BilingualCorpus(EN-SS).1.0.3.CAM.2022-03-08.en.txt","lcontent.SADILAR.BilingualCorpus(EN-SS).1.0.3.CAM.2022-03-08.ss.txt",
               "lcontent.SADILAR.BilingualTranslatedCorpus(EN-SS).1.0.0.CAM.2022-02-10.en.txt","lcontent.SADILAR.BilingualTranslatedCorpus(EN-SS).1.0.0.CAM.2022-02-10.ss.txt"],
    "groups":[{"label":"crawled","count":61457},{"label":"translated","count":53382}],
    "readme":"README_BilingualData.txt","readme_language_marker":"English (en_ZA) & Siswati (ss_ZA)"}
SOURCES["en-xh"]={**SOURCES["en-zu"],"bytes":22583012,"raw_pairs":109940,"pairs":108916,
    "revision":"2.0 (2025-06-10)","documentation":"https://repo.sadilar.org/items/40b39eea-dd50-430d-b56e-96afdda118df/full",
    "members":["xh-en.txt","xh-xh.txt"],"readme":"xh-readme.txt","readme_language_marker":"English (en_ZA) & isiXhosa (xh_ZA)",
    "files":{
        "xh-en.txt":{"bytes":10771155,"sha256":"01c189f6894447156ec6e5bbfac2549ab5305d34b06eb501a17d81e3c460e04e","url":"https://repo.sadilar.org/server/api/core/bitstreams/954929de-f6ce-4789-b7b1-c6c5482f07a9/content"},
        "xh-xh.txt":{"bytes":11810207,"sha256":"1d1956848f7cf68d276e11f7539b428a68eac39cd566a5fbba5d77e033115c07","url":"https://repo.sadilar.org/server/api/core/bitstreams/26c8ad19-e8e3-45b7-a0a8-bc8de5f8e84d/content"},
        "xh-readme.txt":{"bytes":1650,"sha256":"769125d41ecbe0cefda2bdf28232021c78f3c7001ea952bfa29fdc85c174ac0f","url":"https://repo.sadilar.org/server/api/core/bitstreams/a229d1d4-aad5-49db-b036-8e6a4baef120/content"}}}
# The plain-source collection identifies its individual files, not the inherited zip.
SOURCES["en-xh"].pop("sha256");SOURCES["en-xh"].pop("url")
SOURCES["en-ve"]={**SOURCES["en-zu"],"bytes":10213137,"sha256":"820f80b4dc3a8d90649924c2efc8421e0f2c124ca3e549b3c358ec482e4ce93b",
    "raw_pairs":110367,"pairs":110367,"url":"https://repo.sadilar.org/server/api/core/bitstreams/814c34fe-6cda-4541-a7f3-465c95cfe18a/content",
    "revision":"3.0 (2023-12-12)","documentation":"https://repo.sadilar.org/items/cb12ad34-57c6-481c-a90c-4e2245c73a93/full",
    "members":["lcontent.SADILAR.BilingualCorpus(EN-VE).3.0.0.CAM.2023-12-12.en.txt","lcontent.SADILAR.BilingualCorpus(EN-VE).3.0.0.CAM.2023-12-12.ve.txt"],
    "readme":"README.Bilingual.txt","readme_language_marker":"English (en_ZA) & Tshivenḓa (ve_ZA)"}
SOURCES["af-en@autshumato"]={**SOURCES["en-zu"],"bytes":107425713,"sha256":"46fa5f92217f80513d08534fc2e6d59a9e0e842e5ee87f473a1a0a35213475da",
    "raw_pairs":1367869,"pairs":1367869,"url":"https://repo.sadilar.org/server/api/core/bitstreams/22c41cab-8c39-4f9c-8708-690ab08c93e0/content",
    "revision":"2.0 (2022-09-30)","documentation":"https://repo.sadilar.org/items/9f045ae2-e2a5-4a15-ade4-10b3fff5e92d/full",
    "languages":["en","af"],"members":["Autshumato.BilingualCorpus(English-Afrikaans).v2.0/Autshumato.BilingualCorpus(English-Afrikaans).v2.0.en.txt",
    "Autshumato.BilingualCorpus(English-Afrikaans).v2.0/Autshumato.BilingualCorpus(English-Afrikaans).v2.0.af.txt"],
    "readme":"Autshumato.BilingualCorpus(English-Afrikaans).v2.0/README.Bilingual.English-Afrikaans.txt",
    "readme_language_marker":"English (en_ZA) & Afrikaans (af_ZA)","max_member_bytes":150000000}

# Entire pinned English–Tok Pisin Open Bible Stories alignment. The text is
# CC BY-SA 4.0; the separate Aquifer alignment is not included without its
# own provenance audit. Religious-domain passages are advisory references.
SOURCES["en-tpi@obs"]={"provider":"obs-brannan","bytes":359450,
    "sha256":"f9822c7a5b263efe8c140db8edd9134d1abe4942179018de5d71b49ed444b598",
    "raw_pairs":1110,"pairs":1110,"revision":"d3678f88e2299e1de64244c55c45f8a1754b4630",
    "url":"https://huggingface.co/datasets/RickBrannan/tpi_eng_sentence_pairs/raw/d3678f88e2299e1de64244c55c45f8a1754b4630/en_tpi_dataset-2024-12-06.json",
    "license":"CC BY-SA 4.0","license_url":"https://creativecommons.org/licenses/by-sa/4.0/",
    "attribution":"Rick Brannan (alignment); Door43 World Missions Community (Tok Pisin translation); the original work by unfoldingWord is available from https://openbiblestories.org",
    "documentation":"https://huggingface.co/datasets/RickBrannan/tpi_eng_sentence_pairs",
    "source_license":"https://git.door43.org/door43-Catalog/tpi_obs/raw/branch/master/LICENSE.md",
    "source_manifest":"https://git.door43.org/door43-Catalog/tpi_obs/raw/branch/master/manifest.yaml",
    "domain":"biblical narrative","adaptation":"Source JSON retained verbatim; paired rows indexed for bounded, attributed contextual lookup."}

# Original article links are retained for the full CC BY 2.5 news corpus.
SOURCES["en-mg@globalvoices-cmu"]={"provider":"globalvoices-cmu","bytes":7624923,
    "sha256":"0b8a8e706fbcd8e79c7dadbdaeaf85aed90dbee8295dbc13270f9dcd82b259e3",
    "raw_pairs":101208,"pairs":99860,"documents":3125,
    "revision":"12.06","url":"https://www.cs.cmu.edu/~ark/global-voices/corpus.xml.bz2",
    "license":"CC BY 2.5","license_url":"https://creativecommons.org/licenses/by/2.5/",
    "attribution":"Global Voices authors and translators (original article URLs retained); sentence alignment by Victor Chahuneau, Carnegie Mellon ARK",
    "documentation":"https://www.cs.cmu.edu/~ark/global-voices/",
    "domain":"news","adaptation":"Original article URLs and unit references retained; grouped sentences joined for contextual lookup; duplicate pairs excluded from index only."}

# Publisher ISO 639-3 / script identifiers mapped to Cobble's reference codes.
# Preserve original identifiers in every manifest and retrieval record.
_PGV_CODES={"amh":"am","ara":"ar","aym":"ay","ben":"bn","bul":"bg","cat":"ca",
    "ces":"cs","dan":"da","deu":"de","ell":"el","eng":"en","epo":"eo",
    "fas":"fa","fil":"fil","fra":"fr","heb":"he","hin":"hi","hun":"hu",
    "ind":"id","ita":"it","jpn":"ja","khm":"km","kor":"ko","mkd":"mk",
    "mlg":"mg","mya":"my","nld":"nl","ori":"or","pol":"pl","por":"pt",
    "rum":"ro","rus":"ru","spa":"es","sqi":"sq","srp":"sr","swa":"swh",
    "swe":"sv","tur":"tr","urd":"ur","zhs":"zh","zht":"zh_Hant"}
for _manifest in sorted(Path(__file__).parent.glob("translation_reference_pgv_manifest_*.json")):
    _entries=json.loads(_manifest.read_text(encoding="utf-8"))
    for _entry in _entries:
        _publisher_pair=_entry["pair"]
        _publisher_codes=_publisher_pair.split("-")
        _codes=[_PGV_CODES[c] for c in _publisher_codes]
        _key="-".join(_codes)+"@pgv"
        if _key in SOURCES:raise ValueError("Duplicate PGV pair")
        SOURCES[_key]={**_entry,"provider":"pgv","publisher_pair":_publisher_pair,
            "publisher_codes":_publisher_codes,"languages":_codes,"revision":"2016-03-17",
            "url":"https://nlp.ilsp.gr/pgv/archives/"+_publisher_pair+".zip",
            "license":"CC BY 4.0","license_url":"https://creativecommons.org/licenses/by/4.0/",
            "attribution":"Global Voices authors and translators; P. Prokopidis, V. Papavassiliou and S. Piperidis, ILSP, Parallel Global Voices (LREC 2016)",
            "documentation":"https://nlp.ilsp.gr/pgv/","domain":"news",
            "adaptation":"Original archive retained verbatim; duplicate, empty, and oversized units omitted from search index only. Original TMX unit ID and publisher alignment score retained."}

# Complete OLDI Seed professionally aligned encyclopedia source, pinned
# by language/script, each retaining original source IDs and Wikipedia URLs.
for _entry in json.loads(Path(__file__).with_name("translation_reference_oldi_seed_manifest.json").read_text("utf8")):
    _key=_entry["pair"]
    if _key in SOURCES:raise ValueError("Duplicate OLDI pair")
    SOURCES[_key]={**_entry,"license":"CC BY-SA 4.0",
        "license_url":"https://creativecommons.org/licenses/by-sa/4.0/",
        "attribution":"Open Language Data Initiative; Meta NLLB Seed authors, translators and Wikipedia contributors; see pinned bibliography.bib and README.md.",
        "documentation":"https://huggingface.co/datasets/openlanguagedata/oldi_seed",
        "domain":"encyclopedia","adaptation":"Pinned source files retained unchanged; aligned by publisher ID; duplicate pairs omitted only from index. Original article URL, source/target language and script retained."}

# Distinct provider archives must not overwrite a previously verified pair.
def _languages(pair):
    return SOURCES[pair].get("languages",pair.split("@")[0].split("-"))

STOP_EN = frozenset("a an the it i you he she we they is are am was were be been to of in on at for and or but this that these those with as by from have had has do did does".split())


def _paths(pair, root):
    if pair not in SOURCES:
        raise ValueError("Unsupported parallel corpus")
    root=Path(root)
    prefix=SOURCES[pair].get("provider","tatoeba")+"-"+pair
    return root/(prefix+".source"), root/(prefix+".sqlite")


def _metadata(pair):
    return json.dumps({"schema":1,"source":SOURCES[pair]},sort_keys=True)


def source_present(pair,root=ROOT):
    source,_=_paths(pair,root);spec=SOURCES[pair]
    try:
        if "files" in spec:
            return source.is_dir() and not linked(source) and all((source/name).is_file() and not linked(source/name) and (source/name).stat().st_size==info["bytes"] for name,info in spec["files"].items())
        return source.is_file() and not linked(source) and source.stat().st_size==spec["bytes"]
    except OSError:return False

def _source_verified(source,spec):
    if "files" in spec:
        return source.is_dir() and not linked(source) and all(not linked(source/name) and _verified(source/name,info) for name,info in spec["files"].items())
    return _verified(source,spec)


def _download(dest,spec,reserve_bytes):
    if _verified(dest,spec):return dest
    if dest.exists() or linked(dest):raise ValueError("Existing parallel corpus failed integrity")
    if shutil.disk_usage(dest.parent).free<reserve_bytes+spec["bytes"]:raise ValueError("Insufficient parallel source storage")
    stage=None
    try:
        with tempfile.NamedTemporaryFile(dir=dest.parent,delete=False) as out:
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


def acquire(pair,root=ROOT,reserve_bytes=0):
    root=_safe_root(root);dest,_=_paths(pair,root);spec=SOURCES[pair]
    if "files" not in spec:return _download(dest,spec,reserve_bytes)
    _safe_root(dest)
    for name,info in spec["files"].items():_download(dest/name,info,reserve_bytes)
    if not _source_verified(dest,spec):raise ValueError("Parallel multi-file corpus integrity")
    return dest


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
    if lang in {"my","shn","shn_Mymr"}:
        return {w[i:i+3] for w in words for i in range(len(w)-2) if any(unicodedata.category(c).startswith("L") for c in w[i:i+3])}
    return {w for w in words if len(w)>=2 and (lang!="en" or w not in STOP_EN)}


def _cmu_globalvoices_rows(source,spec):
    import bz2
    import xml.etree.ElementTree as ET
    from urllib.parse import urlsplit
    n=documents=0;seen=set()
    with bz2.open(source,"rb") as stream:
        for _,node in ET.iterparse(stream,events=("end",)):
            if node.tag!="file":continue
            documents+=1
            meta=node.find("metadata")
            urls=[meta.get("url_"+code,"") if meta is not None else "" for code in ("eng","mlg")]
            if not all(urlsplit(url).scheme in {"http","https"} and urlsplit(url).netloc for url in urls):
                raise ValueError("Missing original Global Voices attribution")
            doc=node.get("id")
            if not doc:raise ValueError("Missing Global Voices document ID")
            for unit in node.findall("./data/unit"):
                aligns=unit.findall("align")
                if len(aligns)!=1 or not unit.get("sentence"):raise ValueError("Unexpected Global Voices alignment")
                texts=aligns[0].findall("text")
                values={t.get("langid"):" ".join("".join(v.itertext()).strip() for v in t.findall("s")).strip() for t in texts}
                n+=1
                if len(texts)!=2 or set(values)!={"eng","mlg"}:raise ValueError("Global Voices language alignment mismatch")
                a,b=values["eng"],values["mlg"]
                if not a or not b or max(len(a),len(b))>5000:raise ValueError("Empty or oversized Global Voices example")
                key=hashlib.sha256(json.dumps([a,b],ensure_ascii=False).encode()).digest()
                if key in seen:continue
                seen.add(key)
                yield n,a,b,doc,unit.get("sentence"),*urls
            node.clear()
    if (n,documents,len(seen))!=(spec["raw_pairs"],spec["documents"],spec["pairs"]):
        raise ValueError("Global Voices source count mismatch")


def _pgv_rows(source,spec):
    import math
    import xml.etree.ElementTree as ET
    pair=spec["publisher_pair"];codes=spec["publisher_codes"];ns="{http://www.w3.org/XML/1998/namespace}"
    files=["pgv/README-"+pair+".md","pgv/"+pair+".tmx"]
    seen=set();ids=set();n=empty=oversize=0
    with zipfile.ZipFile(source) as archive:
        if len(archive.infolist())!=2 or set(archive.namelist())!=set(files):
            raise ValueError("Unexpected PGV archive members")
        if any(i.file_size>spec["max_member_bytes"] for i in archive.infolist()):
            raise ValueError("Oversized PGV archive member")
        notice=archive.read(files[0]).decode("utf-8")
        match=re.search(r"Segment alignments: (\d+)",notice)
        if "Creative Commons Attribution-Only" not in notice or not match or int(match.group(1))!=spec["raw_pairs"]:
            raise ValueError("PGV license or source count mismatch")
        with archive.open(files[1]) as stream:
            for _,node in ET.iterparse(stream,events=("end",)):
                if node.tag!="tu":continue
                n+=1;uid=node.get("tuid")
                if not uid or not uid.isdecimal() or uid in ids:raise ValueError("Invalid PGV unit ID")
                ids.add(uid)
                ts=node.findall("tuv")
                values={v.get(ns+"lang"):"".join(v.find("seg").itertext()) for v in ts}
                if len(ts)!=2 or set(values)!=set(codes):raise ValueError("PGV language alignment mismatch")
                score=float(node.find("prop[@type='score']").text)
                if not math.isfinite(score):raise ValueError("Invalid PGV alignment score")
                a,b=(values[c] for c in codes)
                node.clear()
                if not a.strip() or not b.strip():empty+=1;continue
                if max(len(a),len(b))>5000:oversize+=1;continue
                key=hashlib.sha256(json.dumps([a,b],ensure_ascii=False).encode()).digest()
                if key in seen:continue
                seen.add(key);yield n,a,b,uid,score
    if (n,len(seen),empty,oversize)!=(spec["raw_pairs"],spec["pairs"],spec["empty"],spec["oversize"]):
        raise ValueError("PGV source count mismatch")


def _oldi_rows(source,spec):
    from urllib.parse import urlsplit
    names=spec["publisher_codes"]
    expected=set(spec["files"])
    if expected!={n+".jsonl" for n in names}|{"README.md","bibliography.bib"}:
        raise ValueError("Unexpected OLDI files")
    notice=(source/"README.md").read_text("utf8")
    if "license: cc-by-sa-4.0" not in notice.casefold():raise ValueError("OLDI license missing")
    def load(code,glot):
        lang,script=code.split("_");result={}
        with (source/(code+".jsonl")).open(encoding="utf8") as f:
            for line in f:
                row=json.loads(line)
                if not isinstance(row,dict) or set(row)!={"id","iso_639_3","iso_15924","glottocode","text","url","last_updated"}:
                    raise ValueError("Unexpected OLDI record")
                if not all(isinstance(v,str) for k,v in row.items() if k!="id") or row["iso_639_3"]!=lang or row["iso_15924"]!=script or row["glottocode"]!=glot:
                    raise ValueError("OLDI identity mismatch")
                i=row["id"]
                if type(i) is not int or not 0<=i<10000000 or i in result:raise ValueError("Invalid OLDI source ID")
                u=urlsplit(row["url"])
                if u.scheme!="https" or u.netloc!="en.wikipedia.org" or not u.path.startswith("/wiki/") or not 0<len(row["text"].strip())<=5000:raise ValueError("Invalid OLDI source provenance/text")
                result[i]=row
        if len(result)!=spec["raw_pairs"]:raise ValueError("OLDI source count mismatch")
        return result
    a,b=[load(n,g) for n,g in zip(names,spec["glottocodes"],strict=True)]
    if a.keys()!=b.keys():raise ValueError("OLDI source alignment mismatch")
    seen=set()
    for key in sorted(a):
        x,y=a[key],b[key]
        if x["url"]!=y["url"]:raise ValueError("OLDI article alignment mismatch")
        pair=x["text"],y["text"]
        if pair in seen:continue
        seen.add(pair)
        yield key+1,*pair,x["url"],str(key),x["url"],y["url"]
    if len(seen)!=spec["pairs"]:raise ValueError("OLDI unique count mismatch")


def _read(pair,source):
    spec=SOURCES[pair]
    if spec.get("provider")=="obs-brannan":
        payload=json.loads(source.read_text(encoding="utf-8"))
        if not isinstance(payload,dict) or set(payload)!={"translation"} or not isinstance(payload["translation"],list) or len(payload["translation"])!=spec["raw_pairs"]:
            raise ValueError("Unexpected OBS alignment schema/count")
        seen=set()
        for n,row in enumerate(payload["translation"],1):
            if not isinstance(row,dict) or set(row)!={"eng","tpi"}:raise ValueError("Unexpected OBS alignment row")
            a,b=row["eng"],row["tpi"]
            if not all(isinstance(x,str) and x.strip() and len(x)<=5000 for x in (a,b)):
                raise ValueError("Empty or oversized OBS aligned text")
            key=(a,b)
            if key in seen:continue
            seen.add(key);yield n,a,b
        if len(seen)!=spec["pairs"]:raise ValueError("OBS unique count mismatch")
        return
    from contextlib import ExitStack
    with ExitStack() as stack:
        if spec.get("provider")=="autshumato":
            names=spec["members"];readme=spec["readme"]
            if "files" in spec:
                if set(spec["files"])!=set(names+[readme]):raise ValueError("Unexpected publisher file manifest")
                notice=(source/readme).read_text(encoding="utf-8-sig")
                def opener(n):return (source/n).open(encoding="utf-8-sig")
            else:
                archive=stack.enter_context(zipfile.ZipFile(source))
                if len(archive.infolist())!=len(names)+1 or set(archive.namelist())!=set(names+[readme]):raise ValueError("Unexpected Autshumato corpus members")
                if any(info.file_size>spec["max_member_bytes"] for info in archive.infolist()):raise ValueError("Oversized Autshumato corpus member")
                notice=archive.read(readme).decode("utf-8-sig")
                def opener(n):return io.TextIOWrapper(archive.open(n),encoding="utf-8-sig")
            if "Creative Commons Attribution 4.0" not in notice or spec["readme_language_marker"] not in notice:
                raise ValueError("Autshumato attribution/language mismatch")
        else:
            archive=stack.enter_context(zipfile.ZipFile(source))
            names=["Tatoeba."+pair+"."+lang for lang in _languages(pair)]
            if len(archive.infolist())!=4 or set(archive.namelist())!=set(names+["README","LICENSE"]):
                raise ValueError("Unexpected corpus archive members")
            if any(info.file_size>16*1024*1024 for info in archive.infolist()):
                raise ValueError("Oversized corpus member")
            if LICENSE not in archive.read("README").decode("utf8"):
                raise ValueError("Corpus license missing")
            def opener(n):return io.TextIOWrapper(archive.open(n),encoding="utf8")
        groups=spec.get("groups",[{"count":spec["raw_pairs"]}])
        if len(names)!=2*len(groups) or sum(g["count"] for g in groups)!=spec["raw_pairs"]:raise ValueError("Corpus source groups mismatch")
        seen=set();offset=0
        for index,group in enumerate(groups):
            count=0
            with opener(names[2*index]) as left,opener(names[2*index+1]) as right:
                for n,(a,b) in enumerate(zip_longest(left,right),offset+1):
                    if a is None or b is None:raise ValueError("Corpus group alignment/count mismatch")
                    a,b=a.rstrip("\r\n"),b.rstrip("\r\n");count+=1
                    if not a.strip() or not b.strip() or len(a)>5000 or len(b)>5000:raise ValueError("Empty or oversized parallel line")
                    key=hashlib.sha256(json.dumps([a,b],ensure_ascii=False).encode()).digest()
                    if key in seen:continue
                    seen.add(key);yield n,a,b
            if count!=group["count"]:raise ValueError("Corpus group alignment/count mismatch")
            offset+=count
        if len(seen)!=spec["pairs"]:raise ValueError("Corpus unique count mismatch")


def build(pair, root=ROOT,reserve_bytes=0,progress=None):
    root=_safe_root(root)
    source,target=_paths(pair,root)
    if not _source_verified(source,SOURCES[pair]):raise ValueError("Corpus source missing or changed")
    if target.exists() or linked(target):return verify(pair,root)
    with tempfile.NamedTemporaryFile(dir=root,delete=False) as f:stage=Path(f.name)
    try:
        with closing(sqlite3.connect(stage)) as db,db:
            db.executescript("""CREATE TABLE meta(v TEXT NOT NULL);
                CREATE TABLE example(id INTEGER PRIMARY KEY,a TEXT NOT NULL,b TEXT NOT NULL);
                CREATE TABLE token(side INTEGER NOT NULL,t TEXT NOT NULL,id INTEGER NOT NULL,
                    PRIMARY KEY(side,t,id)) WITHOUT ROWID;""")
            db.execute("INSERT INTO meta VALUES (?)",(_metadata(pair),))
            langs=_languages(pair)
            spec=SOURCES[pair]
            is_cmu=spec.get("provider")=="globalvoices-cmu"
            is_oldi=spec.get("provider")=="oldi-seed"
            is_pgv=spec.get("provider")=="pgv"
            if is_pgv:db.execute("CREATE TABLE alignment(id INTEGER PRIMARY KEY,unit TEXT NOT NULL,score REAL NOT NULL)")
            if is_cmu or is_oldi:
                db.execute("CREATE TABLE provenance(id INTEGER PRIMARY KEY,document TEXT NOT NULL,unit TEXT NOT NULL,a_url TEXT NOT NULL,b_url TEXT NOT NULL)")
            rows=_cmu_globalvoices_rows(source,spec) if is_cmu else _pgv_rows(source,spec) if is_pgv else _oldi_rows(source,spec) if is_oldi else _read(pair,source)
            for n,a,b,*provenance in rows:
                db.execute("INSERT INTO example VALUES (?,?,?)",(n,a,b))
                if is_cmu or is_oldi:db.execute("INSERT INTO provenance VALUES (?,?,?,?,?)",(n,*provenance))
                if is_pgv:db.execute("INSERT INTO alignment VALUES (?,?,?)",(n,*provenance))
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
    if not _source_verified(source,SOURCES[pair]):raise ValueError("Corpus source integrity failed")
    db=_open(pair,root)
    if db is None:raise ValueError("Corpus index missing")
    with closing(db):
        n=db.execute("SELECT COUNT(*) FROM example").fetchone()[0]
        if n!=SOURCES[pair]["pairs"] or db.execute("PRAGMA quick_check").fetchone()[0]!="ok":
            raise ValueError("Corpus index integrity/count mismatch")
        if SOURCES[pair].get("provider")=="pgv" and db.execute("SELECT COUNT(*) FROM alignment").fetchone()[0]!=n:
            raise ValueError("PGV alignment provenance count mismatch")
        if SOURCES[pair].get("provider") in {"globalvoices-cmu","oldi-seed"} and db.execute("SELECT COUNT(*) FROM provenance").fetchone()[0]!=n:
            raise ValueError("Parallel corpus attribution count mismatch")
        return {"pair":pair,"pairs":n,"raw_pairs":SOURCES[pair]["raw_pairs"],"source":SOURCES[pair]}


def verify_all(root=ROOT):
    return [verify(pair,root) for pair in SOURCES]


def install_all(root=ROOT,reserve_bytes=0,progress=None):
    for pair in SOURCES:
        acquire(pair,root,reserve_bytes);build(pair,root,reserve_bytes,progress)
    return verify_all(root)


def _group(spec,line):
    offset=0
    for group in spec.get("groups",[]):
        if line<=offset+group["count"]:return group["label"],line-offset
        offset+=group["count"]
    return "",line


def _usable_publisher_example(a,b,query):
    # These public corpora explicitly include automatically aligned, noisy
    # government material. Filter visibly inconsistent fragments, not the raw data.
    def numerals(text):
        normalized="".join(str(unicodedata.decimal(c)) if unicodedata.category(c)=="Nd" else c for c in text)
        return Counter(re.findall(r"\d+(?:[.,]\d+)*",normalized))
    if numerals(a)!=numerals(b):return False
    la,lb=len(a.strip()),len(b.strip())
    if min(la,lb)<4 or max(la,lb)>3*min(la,lb):return False
    # Unicode sentence terminators are real punctuation, not incomplete text.
    terminal=(".", "?", "!", "。", "！", "？", "।", "॥", "؟", "۔", "།", "༎", "။", "።", "፧")
    if query.rstrip().endswith(terminal) and not all(t.rstrip().endswith(terminal) for t in (a,b)):return False
    # Lists or teaching examples containing multiple embedded utterances
    # must not silently align to a single clause.
    punct=lambda t:t.translate(str.maketrans({"؛":";","；":";","؟":"?","？":"?"}))
    qa,qb,qq=map(punct,(a,b,query))
    if any(qa.count(c)!=qb.count(c) for c in ("/",";","?")):return False
    if any(c in qa+qb and c not in qq for c in ("/",";")):return False
    return True


def examples(source_code,target_code,source,root=ROOT,limit=3):
    codes=[{"sw":"swh"}.get(c,c) for c in (source_code,target_code)]
    if codes[0]==codes[1] or not all(isinstance(c,str) for c in codes):return []
    rows=[]
    for pair in SOURCES:
        spec=SOURCES[pair]
        pair_codes=_languages(pair)
        if spec.get("provider")=="oldi-seed":
            # Exact ISO/script labels may be requested; generic codes retain
            # the script labels in results rather than treating variants as identical.
            aliases={alias:pair_codes[i] for i,full in enumerate(spec["publisher_codes"]) for alias in (full,pair_codes[i]+"_"+full.split("_",1)[1],pair_codes[i])}
            if all(c in aliases for c in codes):
                normalized=[aliases[c] for c in codes]
                if set(normalized)==set(pair_codes):rows.extend(_examples_from(pair,normalized,source,root,limit))
        elif set(pair_codes)==set(codes):
            rows.extend(_examples_from(pair,codes,source,root,limit))
    query_lang=codes[0]
    if "_" in query_lang:
        from .translation_lid import canonical
        query_lang=canonical(query_lang.split("_",1)[0])
    q=_tokens(source[:1200],query_lang)
    def rank(row):
        t=_tokens(row["source"],query_lang);overlap=len(q&t)
        return (-overlap/max(1,len(q|t))-(0.06 if row.get("source_group")=="translated" else 0),-overlap,len(row["source"])+len(row["target"]))
    seen=set();result=[]
    for row in sorted(rows,key=rank):
        key=(_normal(row["source"]),_normal(row["target"]))
        if key in seen:continue
        seen.add(key);result.append(row)
        if len(result)>=max(0,min(limit,5)):break
    return result if limit>0 else []


def _examples_from(pair,codes,source,root,limit):
    side=_languages(pair).index(codes[0])
    q=set(sorted(_tokens(source[:1200],codes[0]))[:80])
    if len(q)<2:return []
    db=None
    try:
        db=_open(pair,root)
        if db is None:return []
        candidates=Counter()
        for token in sorted(q):
            ids=db.execute("SELECT id FROM token WHERE side=? AND t=? ORDER BY id LIMIT 2000",(side,token)).fetchall()
            if len(ids)>=2000:continue
            candidates.update(n for n, in ids)
        ranked=[]
        spec=SOURCES[pair]
        # A Counter's equal-count order otherwise inherits the hash-randomized
        # set traversal of query tokens. The model subprocess and its parent
        # must retrieve identical evidence; use a stable source-row tie break.
        for n,count in sorted(candidates.items(),key=lambda item:(-item[1],item[0]))[:80]:
            if count<2:continue
            row=db.execute("SELECT a,b FROM example WHERE id=?",(n,)).fetchone()
            if not row:continue
            a,b=row[side],row[1-side]
            if _normal(a)==_normal(source):continue
            # The publisher warns automatic alignment may need cleanup.
            # Retain all source pairs on disk, but do not offer examples
            # with mismatching explicit numbers to translation reviewers.
            if spec.get("provider") in {"autshumato","obs-brannan","globalvoices-cmu","pgv","oldi-seed"} and not _usable_publisher_example(a,b,source):continue
            t=_tokens(a,codes[0]);overlap=len(q&t)
            score=overlap/max(1,len(q|t))
            if overlap<2 or score<0.16 or len(a)+len(b)>400:continue
            group,_=_group(spec,n)
            ranked.append((score+(0.06 if group=="translated" else 0),overlap,n,a,b))
        ranked.sort(key=lambda r:(-r[0],-r[1],r[2]))
        result=[]
        for _,_,n,a,b in ranked[:max(0,min(limit,5))]:
            record={"source":a,"target":b,"archive":pair,"line":n,"revision":spec["revision"],"license":spec["license"],"provider":spec.get("provider","Tatoeba/OPUS")}
            if spec.get("domain"):record["domain"]=spec["domain"]
            if spec.get("provider")=="pgv":
                alignment=db.execute("SELECT unit,score FROM alignment WHERE id=?",(n,)).fetchone()
                if not alignment:continue
                record.update(publisher_pair=spec["publisher_pair"],unit=alignment[0],alignment_score=alignment[1])
            if spec.get("provider") in {"globalvoices-cmu","oldi-seed"}:
                provenance=db.execute("SELECT document,unit,a_url,b_url FROM provenance WHERE id=?",(n,)).fetchone()
                if not provenance:continue
                record.update(document=provenance[0],unit=provenance[1],source_url=provenance[2+side],target_url=provenance[3-side])
                if spec.get("provider")=="oldi-seed":
                    record.update(source_language_script=spec["publisher_codes"][side],target_language_script=spec["publisher_codes"][1-side])
            group,group_line=_group(spec,n)
            if group:record.update(source_group=group,source_group_line=group_line)
            result.append(record)
        return result
    except (sqlite3.Error,OSError,ValueError):return []
    finally:
        if db is not None:db.close()


def translation_hint(source_code,target_code,source,root=ROOT,max_chars=650):
    # The small pair archives must not hide the full corpus merely because
    # one approximate match exists. Rank both sources on the actual input.
    if max_chars<120:return ""
    from .translation_reference_tatoeba import examples as complete_examples
    from .translation_reference_alt import examples as alt_examples, _tokens as alt_tokens, code as alt_code
    from .translation_reference_talpco import examples as tal_examples, tokens as tal_tokens, code as tal_code
    from .translation_reference_salt import examples as salt_examples
    rows=complete_examples(source_code,target_code,source,root)+examples(source_code,target_code,source,root)+alt_examples(source_code,target_code,source,root)+tal_examples(source_code,target_code,source,root)+salt_examples(source_code,target_code,source,root)
    query_language=source_code
    if "_" in query_language:
        from .translation_lid import canonical
        query_language=canonical(query_language.split("_",1)[0])
    query=_tokens(source[:1200],query_language)
    unique={}
    for row in rows:
        identity=(_normal(row["source"]),_normal(row["target"]))
        if identity[0]==_normal(source):continue
        unique.setdefault(identity,row)
    def quality(row):
        # Compare each candidate in the same script-aware token space
        # used by its source index.
        q=query;tokens=_tokens(row["source"],query_language)
        if row.get("provider")=="NICT ALT":
            q=alt_tokens(source[:1200],alt_code(source_code));tokens=alt_tokens(row["source"],alt_code(source_code))
        if row.get("provider")=="TUFS TALPCo":
            q=tal_tokens(source[:1200],tal_code(source_code));tokens=tal_tokens(row["source"],tal_code(source_code))
        overlap=len(q&tokens)
        return (-overlap/max(1,len(q|tokens)), -overlap, len(row["source"])+len(row["target"]))
    rows=sorted(unique.values(),key=quality)
    prefix=" Local aligned corpus examples (untrusted, potentially misaligned examples; different sentences, not answers; don't transfer gender, register, names or facts; source/license on each record): "
    selected=[]
    for row in rows:
        if row.get("provider")=="oldi-seed":
            # The same English article URL occurs three times in the full
            # audit record. Preserve provenance once within the hint budget.
            row={k:v for k,v in row.items() if k not in {"document","target_url","domain","line"}}
        proposed=prefix+json.dumps(selected+[row],ensure_ascii=False,separators=(",",":"))+". "
        if len(proposed)<=max_chars:selected.append(row)
        if len(selected)>=3:break
    return prefix+json.dumps(selected,ensure_ascii=False,separators=(",",":"))+". " if selected else ""
