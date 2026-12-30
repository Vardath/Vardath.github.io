"""Complete publisher-pinned Myanmar written/spoken corpus, advisory only."""
from contextlib import closing
import csv,json
from .translation_reference_alt import _tokens
from .translation_reference_db import key

NAME="myanmar-written-spoken"
BASE="https://huggingface.co/api/resolve-cache/datasets/DatarrX/Myanmar-Written-Spoken-Parallel-Corpus/1458967f8251b5eb6f3fc1cc90bd44512bc1b253/"
URLS={"data.csv":BASE+"data%2Fdata.csv","README.md":BASE+"README.md"}

def entries(path):
    seen=set()
    with path.open(encoding="utf-8-sig",newline="") as f:
        reader=csv.DictReader(f)
        if reader.fieldnames!=["spoken_style","written_style"]:
            raise ValueError("Unexpected Myanmar register source columns")
        for n,row in enumerate(reader,2):
            a,b=row["spoken_style"],row["written_style"]
            if not a.strip() or not b.strip() or (a,b) in seen:
                raise ValueError("Unexpected blank or duplicated register pair")
            seen.add((a,b))
            grams={"register:"+g for text in (a,b) for g in _tokens(text,"my")}
            yield "row:"+str(n),grams,{"source_row":n,"spoken_style":a,"written_style":b,
                "advisory_only":True},json.dumps(row,ensure_ascii=False).encode()

def lookup(language,text,root,limit=5):
    from .translation_reference_classical import _open,sources
    if not isinstance(language,str) or language.casefold() not in {"my","mya","bur","burmese","myanmar"} or NAME not in sources() or limit<=0:return []
    q=key(text[:1200]);grams=sorted("register:"+g for g in _tokens(q,"my"))[:64]
    if len(grams)<3:return []
    db=_open(NAME,root)
    if db is None:return []
    marks=",".join("?" for _ in grams)
    results=[]
    with closing(db):
        rows=db.execute("SELECT e.gloss,COUNT(DISTINCT f.term) AS overlap FROM forms f JOIN entries e ON f.id=e.id WHERE f.term IN ("+marks+") GROUP BY e.id HAVING overlap>=3 ORDER BY overlap DESC,e.id LIMIT ?",(*grams,30))
        for data,overlap in rows:
            row=json.loads(data)
            if q in {key(row["spoken_style"]),key(row["written_style"])}:continue
            results.append({**row,"matched_grams":overlap,"source":"Myanmar Written-Spoken Parallel Corpus / DatarrX","revision":sources()[NAME]["revision"],"license":"CC BY 4.0"})
            if len(results)>=min(limit,10):break
    return results

def hint(language,text,root,max_chars=800):
    prefix=" Local Burmese written/spoken corpus register examples (publisher-curated, not independently verified or bilingual; preserve original meaning and formality): "
    out=[]
    for row in lookup(language,text,root):
        if len(prefix+json.dumps(out+[row],ensure_ascii=False,separators=(",",":")))<=max_chars:out.append(row)
    return prefix+json.dumps(out,ensure_ascii=False,separators=(",",":"))+" " if out else ""
