"""Full Myanmar Open Wordnet 0.1.3 lexical semantic groups, not bilingual glosses."""
from contextlib import closing
from collections import defaultdict
import json,re
NAME="myanmar-open-wordnet"

def entries(path):
    groups=defaultdict(list)
    with path.open(encoding="utf-8-sig") as f:
        header=f.readline().rstrip("\r\n")
        if header!="## MOW 0.1.3\tmya\tCC BY 4.0":raise ValueError("Unexpected MOW source notice")
        for n,raw in enumerate(f,2):
            fields=raw.rstrip("\r\n").split("\t")
            if len(fields)!=3 or not re.fullmatch(r"\d{8}-[nvars]",fields[0]) or fields[1]!="mya:lemma" or not fields[2].strip():
                raise ValueError("Invalid MOW lexical record")
            groups[fields[0]].append((n,fields[2],raw))
    for ident,rows in groups.items():
        terms=list(dict.fromkeys(r[1] for r in rows))
        yield ident,set(terms),{"head":ident,"source_id":ident,"part_of_speech":ident[-1],
            "members":terms,"source_lines":[r[0] for r in rows],"source_rows":len(rows)}, "".join(r[2] for r in rows).encode("utf8")

def lookup(language,term,root,limit=6,*,substring=False):
    from .translation_reference_classical import _open,sources
    from .translation_reference_db import key
    if not isinstance(language,str) or language.casefold() not in {"my","mya","bur","burmese","myanmar"} or NAME not in sources() or limit<=0:return []
    db=_open(NAME,root)
    if db is None:return []
    q=key(term[:1200])
    if not q:return []
    spec=sources()[NAME]
    with closing(db):
        if substring:
            sql="SELECT e.gloss,f.term FROM forms f JOIN entries e ON f.id=e.id WHERE length(f.term)>=2 AND instr(?,f.term)>0 ORDER BY length(f.term) DESC,e.id LIMIT ?"
        else:
            sql="SELECT e.gloss,f.term FROM forms f JOIN entries e ON f.id=e.id WHERE f.term=? ORDER BY e.id LIMIT ?"
        records=[];seen=set()
        for data,matched in db.execute(sql,(q,min(50,limit*4))):
            row=json.loads(data)
            if row["source_id"] in seen:continue
            seen.add(row["source_id"])
            records.append({**row,"matched_form":matched,"match":"substring candidate" if substring else "exact indexed lemma",
                "source":"Myanmar Open Wordnet","license":spec["license"],"revision":spec["revision"]})
            if len(records)>=limit:break
    return records

def hint(language,text,root,max_chars=900,category="synonyms",*,substring=False):
    if category not in {"synonyms","senses","forms"}:return ""
    prefix=" Local Myanmar Open Wordnet attested same-language sense groups (not translations; substring matches may be incidental): "
    rows=[]
    for row in lookup(language,text,root,6,substring=substring):
        row.pop("source_rows",None)
        if len(prefix+json.dumps(rows+[row],ensure_ascii=False,separators=(",",":")))<=max_chars:rows.append(row)
    return prefix+json.dumps(rows,ensure_ascii=False,separators=(",",":"))+" " if rows else ""
