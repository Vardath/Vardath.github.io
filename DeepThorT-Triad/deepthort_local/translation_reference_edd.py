"""Joseph Wright's six-volume English Dialect Dictionary (1898–1905).

Keep the complete pinned OCR and index conservative headword candidates. OCR
line numbers are positions in the downloaded text, not printed page numbers.
Historical examples are context, not a certification of modern dialect usage.
"""
from contextlib import closing
import json
import re

NAME = "wright-english-dialect-1898-1905"
BLOCK = 32
CONTEXT = 8
# Require uppercase source heading separately: do not index ordinary quoted prose.
POS = re.compile(r"^([A-Z][A-Z'’ -]{1,45}),\s+(?:\d+\s+)?(?:s[bB]|[vV]|adj|adv|prep|pron|conj|interj|num|obs|int|s)\.")
DIALECT = re.compile(r"\b(?:Scots|Scottish English|English dialects?|Yorkshire|Lancashire|Northumbrian|Geordie|Cumbrian|Cornish English|West Country|Irish English|Hiberno-English|Welsh English|Ulster Scots|Doric|Cockney|East Anglian|Somerset|Devonshire)\b", re.I)

def source_url(rel):
    m = re.fullmatch(r"englishdialectdi0([1-6])wrig_djvu\.txt", rel)
    if not m:
        raise ValueError("Unknown Wright dialect source")
    hosts = {1:("ia601609",21),2:("ia601608",25),3:("ia601603",20),4:("ia601608",25),5:("ia601509",12),6:("ia601508",3)}
    host, folder = hosts[int(m[1])]
    item = rel.removesuffix("_djvu.txt")
    return f"https://{host}.us.archive.org/{folder}/items/{item}/{rel}"

def candidates(lines):
    from .translation_reference_db import key
    for i,line in enumerate(lines):
        match=POS.match(line.strip())
        if match:
            yield {"form":key(match[1]),"offset":i}

def entries(path):
    lines=path.read_text(encoding="utf-8").splitlines()
    for start in range(0,len(lines),BLOCK):
        primary=lines[start:start+BLOCK]
        heads=list(candidates(primary))
        excerpt=lines[start:start+BLOCK+CONTEXT]
        yield str(start+1),{h["form"] for h in heads},{"first_ocr_line":start+1,"line_count":len(primary),"headword_candidates":heads,"lines":excerpt,"ocr_unverified":True},"\n".join(primary).encode("utf-8")

def lookup(term,root,limit=3):
    from .translation_reference_classical import _open,sources
    from .translation_reference_db import key
    q=key(term)
    if not re.fullmatch(r"[a-z][a-z'’ -]{1,45}",q) or NAME not in sources() or limit<=0:return []
    db=_open(NAME,root)
    if db is None:return []
    results=[]
    with closing(db):
        rows=db.execute("SELECT e.file,e.gloss FROM forms f JOIN entries e ON f.id=e.id WHERE f.term=? ORDER BY e.id LIMIT ?",(q,min(20,limit*4)))
        for file,data in rows:
            row=json.loads(data)
            lines=row["lines"]
            for h in row["headword_candidates"]:
                if h["form"]!=q:continue
                i=h["offset"]
                following=[n["offset"] for n in candidates(lines) if n["offset"]>i]
                end=min([len(lines),i+9,*following])
                results.append({"form":q,"source":"Joseph Wright, English Dialect Dictionary (1898–1905)","volume":int(file[16:18]),"source_item":file.removesuffix("_djvu.txt"),"ocr_line":row["first_ocr_line"]+i,"excerpt":" ".join(" ".join(lines[i:end]).split())[:850],"ocr_unverified":True,"match":"headword candidate"})
                if len(results)>=limit:return results
        if not results:
            # Full-text fallback for variant spellings and damaged OCR headings.
            # Scan the installed index, never invent a definition from a hit.
            pat=re.compile(r"(?<![a-z])"+re.escape(q)+r"(?![a-z])",re.I)
            for file,data in db.execute("SELECT file,gloss FROM entries WHERE instr(lower(gloss),?)>0 ORDER BY id",(q,)):
                row=json.loads(data)
                lines=row["lines"]
                for i,line in enumerate(lines[:row["line_count"]]):
                    if not pat.search(line):continue
                    results.append({"form":q,"source":"Joseph Wright, English Dialect Dictionary (1898–1905)","volume":int(file[16:18]),"source_item":file.removesuffix("_djvu.txt"),"ocr_line":row["first_ocr_line"]+i,"excerpt":" ".join(" ".join(lines[max(0,i-1):i+4]).split())[:850],"ocr_unverified":True,"match":"text occurrence; not verified headword"})
                    if len(results)>=limit:return results
    return results

def question(question,root,max_chars=1300):
    if not DIALECT.search(question) or not re.search(r"\b(?:meaning|mean|dictionary|etymology|pronunciation|phonetic|grammar|word|definition)\b",question,re.I):return ""
    term=re.search(r"""["“']([^"”']{2,45})["”']""",question)
    if not term:return ""
    rows=lookup(term[1],root)
    prefix=" Historical dialect dictionary OCR candidates, not verified modern meanings; check region in the quoted entry and original scan: "
    while rows:
        result=prefix+json.dumps(rows,ensure_ascii=False,separators=(",",":"))
        if len(result)<=max_chars:return result
        rows.pop()
    return ""
