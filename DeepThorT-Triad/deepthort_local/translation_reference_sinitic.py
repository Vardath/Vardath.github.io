"""Source-scoped Mandarin/Cantonese dictionary and pronunciation evidence.

Cantonese readings do not establish Cantonese meanings. Traditional and
simplified spellings and the publisher's romanization are retained separately.
"""
from contextlib import closing
import json
import re

MANDARIN="cc-cedict"
CANTONESE="cc-canto"
READINGS="cc-cedict-canto-readings"
LINE=re.compile(r"(\S+)\s+(\S+)\s+\[([^\]]*)\](?:\s+\{([^}]*)\})?(?:\s+(/.*))?")
HAN=re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff\U00020000-\U000323af]+")

def code(language):
    from .translation_reference_db import key
    return {"chinese":"zh","mandarin":"zh","mandarin chinese":"zh","cmn":"zh",
            "chinese (simplified)":"zh","chinese (traditional)":"zh","zh-cn":"zh",
            "zh-tw":"zh","zh-hans":"zh","zh-hant":"zh","cantonese":"yue",
            "cantonese chinese":"yue"}.get(key(language),key(language))

def entries(path,kind):
    from .translation_reference_db import key
    with path.open(encoding="utf-8-sig") as stream:
        for line in stream:
            raw=line.rstrip("\r\n")
            if not raw.strip() or raw.startswith("#"):continue
            m=LINE.fullmatch(raw)
            if m is None:raise ValueError("Malformed CC-CEDICT/Canto line")
            traditional,simplified,pinyin,jyutping,definition=m.groups()
            reading_only=kind=="canto-readings"
            mandarin=kind=="cedict"
            if reading_only:
                if jyutping is None or definition:raise ValueError("Unexpected reading record")
                glosses=[];comment=""
            else:
                body=re.fullmatch(r"/(.*)/(?:\s+#(.*))?",definition or "")
                if body is None or (mandarin and jyutping is not None) or (not mandarin and jyutping is None):
                    raise ValueError("Unexpected dictionary definition record")
                glosses=[g for g in body[1].split("/") if g]
                comment=(body[2] or "").strip()
                if not glosses:raise ValueError("Empty dictionary article")
            detail={"glosses":glosses,"entry_language":"zh" if mandarin else "yue",
                    "definition_language":"" if reading_only else "en","traditional":traditional,"simplified":simplified,
                    "pinyin":pinyin,"jyutping":jyutping or "","source_comment":comment,
                    "reading_only":reading_only,"grammar_only":reading_only,
                    "mentions":[("en:"+key(g),0) for g in dict.fromkeys(glosses) if 0<len(g)<=100 and not re.match(r"(?i)^(?:CL:|variant of |see |used in |old variant of |abbr\. for )",g)]}
            # Normalized duplicate gloss keys must not break the complete import.
            detail["mentions"]=list(dict.fromkeys(detail["mentions"]))
            yield traditional,{traditional,simplified},detail,raw.encode("utf8")

def _candidate_groups(language,terms,root,limit=6,*,reading_evidence=True):
    from .translation_reference_classical import _open,sources
    from .translation_reference_db import key
    lang=code(language)
    queries=list(dict.fromkeys(key(t) for t in terms if t.strip() and len(t)<=100))[:180]
    groups={q:[] for q in queries}
    if lang not in {"zh","yue"} or not queries:return groups
    names=[MANDARIN] if lang=="zh" else [CANTONESE]+([READINGS] if reading_evidence else [])
    for name in names:
        spec=sources().get(name)
        if not spec:continue
        db=_open(name,root)
        if db is None:continue
        with closing(db):
            for q in queries:
                rows=db.execute("SELECT e.gloss FROM forms f JOIN entries e ON f.id=e.id WHERE f.term=? ORDER BY e.id LIMIT ?",(q,max(1,min(limit,20))))
                for body, in rows:
                    row=json.loads(body)
                    item={k:v for k,v in row.items() if k not in {"grammar_only"} and v not in ("",[],None)}
                    item.update(source=spec["citation"],license=spec["license"],revision=spec["revision"])
                    groups[q].append(item)
    return groups

def lookup(language,term,root,limit=6,*,reading_evidence=True):
    from .translation_reference_db import key
    return _candidate_groups(language,[term],root,limit,reading_evidence=reading_evidence).get(key(term),[])

def reverse(language,term,root,limit=8):
    """Only entire source glosses, no matching substrings or pronunciations."""
    from .translation_reference_classical import _open,sources
    from .translation_reference_db import key
    lang=code(language);name={"zh":MANDARIN,"yue":CANTONESE}.get(lang)
    if not name or not term.strip() or len(term)>100 or name not in sources():return []
    spec=sources()[name];db=_open(name,root)
    if db is None:return []
    with closing(db):
        return [{"target_form":row["traditional"],"simplified":row["simplified"],
                 "english_gloss":term,"pinyin":row["pinyin"],"jyutping":row["jyutping"],
                 "source":spec["citation"],"license":spec["license"],"revision":spec["revision"]}
                for body, in db.execute("SELECT e.gloss FROM mentions m JOIN entries e ON m.id=e.id WHERE m.term=? ORDER BY e.id LIMIT ?",("en:"+key(term),max(1,min(limit,20))))
                for row in [json.loads(body)]]

def hint(language,text,root,max_chars=1000,*,category="senses"):
    """Exact Han spans, up to 8 characters, not a solved segmentation."""
    lang=code(language)
    if lang not in {"zh","yue"} or max_chars<250:return ""
    spans=[]
    if len(text.strip())<=100:spans.append(text.strip())
    for run in HAN.findall(text[:512]):
        for n in range(min(len(run),8),1,-1):
            spans.extend(run[i:i+n] for i in range(len(run)-n+1))
        spans.extend(run)
    prefix=(" Local independently published Chinese dictionary candidates; exact script spans, not a solved segmentation. "
            "Pinyin and Jyutping are separate; readings-only records do not establish meanings: ")
    rows=[]
    for found in _candidate_groups(lang,spans,root,3,reading_evidence=category=="sounds").values():
        for row in found:
            row={k:v for k,v in row.items() if k!="revision"}
            if category=="sounds":row.pop("glosses",None)
            elif row.get("glosses"):row["glosses"]=[x[:160] for x in row["glosses"][:4]]
            if len(prefix+json.dumps(rows+[row],ensure_ascii=False,separators=(",",":")))>max_chars:continue
            rows.append(row)
        if len(rows)>=4:break
    return prefix+json.dumps(rows,ensure_ascii=False,separators=(",",":"))+" " if rows else ""
