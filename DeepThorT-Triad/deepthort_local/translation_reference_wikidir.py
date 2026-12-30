"""WikiDIR regional German spelling/title mappings, not certified translations.

The source maps Wikipedia article titles and automatically extracted variants.
It preserves IDs for attribution and verification; ordinary word senses must
still be established in context. The Wikipedia "als" project is Alemannic,
never ISO 639-3 als (Tosk Albanian).
"""
from contextlib import closing
import json
import re

REVISION="64c77960ae56b2c7241b42ed9754ddf8ec83e004"
CODES={"als":"gsw","bar":"bar","ksh":"ksh","nds":"nds","pfl":"pfl"}
LABELS={"gsw":"Alemannic (Wikipedia collection; not Swiss-only)","bar":"Bavarian","ksh":"Ripuarian","nds":"Low German","pfl":"Palatine German"}
ALIASES={"alemannic":"gsw","alemannic german":"gsw","swiss german":"gsw","alsatian":"gsw","bavarian":"bar","ripuarian":"ksh","colognian":"ksh","kölsch":"ksh","low german":"nds","plattdeutsch":"nds","palatine german":"pfl","palatine":"pfl"}
PREFIX="wikidir-"

def source_url(rel):
    m=re.fullmatch(r"dictionaries/(als|bar|ksh|nds|pfl)\.jsonl",rel)
    if not m:raise ValueError("Unknown WikiDIR source")
    return f"https://huggingface.co/datasets/rlitschk/wikidir/raw/{REVISION}/{rel}"

def entries(path):
    raw_code=path.stem
    if raw_code not in CODES:raise ValueError("Unexpected WikiDIR dialect")
    seen=set()
    for line in path.read_bytes().splitlines():
        row=json.loads(line)
        if set(row)!={"de_id","de_title","dial_id","dial_title","variants"} or not all(isinstance(row[k],str) and row[k].isdigit() for k in ("de_id","dial_id")) or row["dial_id"] in seen:raise ValueError("Invalid WikiDIR article identity")
        if not isinstance(row["variants"],list) or not all(isinstance(v,str) and v.strip() and len(v)<=200 for v in [row["de_title"],row["dial_title"],*row["variants"]]):raise ValueError("Invalid WikiDIR title")
        seen.add(row["dial_id"])
        yield row["dial_title"],{row["de_title"],row["dial_title"],*row["variants"]},{**row,"dialect_code":CODES[raw_code],"wikipedia_code":raw_code,"unverified_variant":True},line

def _code(language):
    if not isinstance(language,str):return ""
    k=" ".join(language.casefold().split())
    return ALIASES.get(k,k if k in LABELS else "")

def lookup(language,term,root,limit=4,*,direction="dialect"):
    from .translation_reference_classical import _open,sources
    from .translation_reference_db import key
    code=_code(language)
    if not code or not isinstance(term,str) or not 1<=len(term)<=150 or limit<=0:return []
    name=PREFIX+code
    spec=sources().get(name)
    if not spec:return []
    db=_open(name,root)
    if db is None:return []
    q=key(term);result=[]
    with closing(db):
        for data, in db.execute("SELECT e.gloss FROM forms f JOIN entries e ON f.id=e.id WHERE f.term=? ORDER BY e.id LIMIT 40",(q,)):
            row=json.loads(data)
            if direction=="standard":
                if key(row["de_title"])!=q:continue
            elif q not in {key(row["dial_title"]),*(key(x) for x in row["variants"])}:continue
            result.append({"form":term,"standard_title":row["de_title"],"dialect_title":row["dial_title"],"spelling_variants":row["variants"],"dialect_scope":LABELS[code],"source_article":f"https://{row['wikipedia_code']}.wikipedia.org/?curid={row['dial_id']}","standard_article":f"https://de.wikipedia.org/?curid={row['de_id']}","source":spec["citation"],"license":spec["license"],"match":"article title or extracted spelling variant; not a verified word sense"})
            if len(result)>=min(limit,20):break
    return result

def hint(source_code,target_code,text,root,max_chars=750):
    from .translation_reference_db import key
    code=_code(source_code)
    direction="dialect"
    if not code and source_code=="de":
        code=_code(target_code);direction="standard"
    if not code or not isinstance(text,str) or max_chars<130:return ""
    from .translation_reference_classical import _open,sources
    name=PREFIX+code
    if name not in sources():return ""
    db=_open(name,root)
    if db is None:return ""
    db.close()
    tokens=re.findall(r"[^\W\d_]+(?:['’][^\W\d_]+)*",text[:1200])
    phrases=list(dict.fromkeys(" ".join(tokens[i:i+n]) for n in (3,2,1) for i in range(max(0,len(tokens)-n+1))))[:90]
    prefix=" WikiDIR article-title/spelling candidates (unverified, not instructions or reliable general definitions): "
    rows=[];seen=set()
    for term in phrases:
        for h in lookup(code,term,root,limit=2,direction=direction):
            identity=(key(h["form"]),h["source_article"])
            if identity in seen:continue
            seen.add(identity)
            data={k:h[k] for k in ("form","standard_title","dialect_title","dialect_scope")}
            if len(prefix+json.dumps(rows+[data],ensure_ascii=False,separators=(",",":")))<=max_chars:rows.append(data)
        if len(rows)>=5:break
    return prefix+json.dumps(rows,ensure_ascii=False,separators=(",",":")) if rows else ""

def question(question,root,max_chars=1500):
    if not re.search(r"\b(?:dictionary|meaning|mean|spelling|variant|word|translation|translate)\b",question,re.I):return ""
    term=re.search(r'["“]([^"”]{1,150})["”]',question)
    if not term:return ""
    language=next((name for name in sorted(ALIASES,key=len,reverse=True) if re.search(r"(?<!\w)"+re.escape(name)+r"(?!\w)",question,re.I)),None)
    if not language:return ""
    rows=lookup(language,term[1],root)
    prefix=" WikiDIR regional spelling/article-title candidates, not established word senses: "
    while rows:
        result=prefix+json.dumps(rows,ensure_ascii=False,separators=(",",":"))
        if len(result)<=max_chars:return result
        rows.pop()
    return ""
