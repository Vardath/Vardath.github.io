"""Sunbird SALT v1.2 publisher archive: aligned multilingual sentences.

The complete historical release is retained. Only the training partition is
used for translation hints; the publisher's dev and test sets are not hints.
"""
from collections import Counter
from contextlib import closing
import json
import re

NAME="sunbird-salt-v1.2"
LANGS={"eng","ach","teo","lgg","lug","nyn"}
ALIASES={"en":"eng","lg":"lug","acholi":"ach","ateso":"teo","lugbara":"lgg","luganda":"lug","runyankole":"nyn"}

def code(lang):
    return ALIASES.get(lang.casefold(),lang.casefold()) if isinstance(lang,str) else ""

def tokens(text,lang):
    from .translation_reference_parallel import _tokens
    return _tokens(text,lang)

def entries(path):
    split=re.fullmatch(r"salt-(train|dev|test)-v1\.2\.jsonl",path.name)
    if not split:raise ValueError("Unknown SALT partition")
    partition=split[1]
    with path.open(encoding="utf8") as f:
        for n,raw in enumerate(f,1):
            row=json.loads(raw);texts=row.get("text")
            if not isinstance(texts,dict) or set(texts)!=LANGS or any(not isinstance(t,str) for t in texts.values()):
                raise ValueError("Invalid SALT language alignment")
            usable={lang:bool(t.strip()) for lang,t in texts.items()}
            aliases={lang+":"+tok for lang,t in texts.items() if usable[lang] and partition=="train" for tok in tokens(t,lang)}
            record={"partition":partition,"line":n,"texts":texts,"usable":usable}
            yield partition+":"+str(n),aliases,record,raw.encode("utf8")

def examples(source_code,target_code,source,root,limit=3):
    from .translation_reference_classical import _open,sources
    from .translation_reference_parallel import _normal,_usable_publisher_example
    a,b=map(code,(source_code,target_code))
    if a==b or a not in LANGS or b not in LANGS or NAME not in sources() or limit<=0:return []
    q=set(sorted(tokens(source[:1200],a))[:80])
    if len(q)<2:return []
    db=_open(NAME,root)
    if db is None:return []
    spec=sources()[NAME];ranked=[]
    with closing(db):
        candidates=Counter()
        for tok in sorted(q):
            ids=db.execute("SELECT id FROM forms WHERE term=? ORDER BY id LIMIT 1200",(a+":"+tok,)).fetchall()
            if len(ids)<1200:candidates.update(i for i, in ids)
        for i,count in sorted(candidates.items(),key=lambda item:(-item[1],item[0]))[:100]:
            if count<2:continue
            row=json.loads(db.execute("SELECT gloss FROM entries WHERE id=?",(i,)).fetchone()[0])
            if row["partition"]!="train" or not row["usable"][a] or not row["usable"][b]:continue
            left,right=row["texts"][a],row["texts"][b]
            if _normal(left)==_normal(source) or len(left)+len(right)>400 or not _usable_publisher_example(left,right,source):continue
            t=tokens(left,a);overlap=len(q&t);score=overlap/max(1,len(q|t))
            if overlap<2 or score<0.16:continue
            ranked.append((score,overlap,i,{"source":left,"target":right,"line":row["line"],"source_group":"train",
                "provider":"Sunbird SALT","revision":spec["revision"],"license":spec["license"]}))
    ranked.sort(key=lambda r:(-r[0],-r[1],r[2]))
    return [r[3] for r in ranked[:min(limit,5)]]
