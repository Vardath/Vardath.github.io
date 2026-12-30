"""Full 1894 Steere/Madan handbook; historical OCR evidence, not certified translation."""
from contextlib import closing
import json,re,xml.etree.ElementTree as ET
NAME="steere-swahili-handbook-1894"
BASE="https://ia903101.us.archive.org/9/items/handbookswahili00stee/handbookswahili00stee_djvu."
URLS={f"handbookswahili00stee_djvu.{ext}":BASE+ext for ext in ("xml","txt")}
# Scan-page ranges confirmed against the printed contents and headings.
ENGLISH_LISTS=((50,108),(122,129),(193,236),(240,248))
HEAD=re.compile(r"^([A-Za-z][A-Za-z'’\-]{1,49})(?:\s+ku-)?\s*,\s+\S")

def entries(path):
    from .translation_reference_db import key
    seen=set()
    for _,node in ET.iterparse(path,events=("end",)):
        if node.tag!="OBJECT":continue
        page=node.get("usemap","")
        match=re.fullmatch(r"handbookswahili00stee_(\d+)\.djvu",page)
        if not match or page in seen:raise ValueError("Invalid Steere scan page")
        seen.add(page);num=int(match[1]);lines=[];aliases=set();heads=[];count=0
        direction="sw-en" if 273<=num<=450 else "en-sw" if any(a<=num<=b for a,b in ENGLISH_LISTS) else "grammar-context"
        for line in node.findall(".//LINE"):
            words=line.findall("WORD");count+=len(words)
            text=" ".join(" ".join((w.text or "").split()) for w in words).strip()
            text=" ".join(text.split())
            if not text:continue
            lines.append(text)
            for w in words:
                for raw in (w.text or "").split():
                    term=key(raw.strip(".,:;?!()[]"))
                    if term:aliases.add("ocr-word:"+term)
            m=HEAD.match(text)
            if m and direction!="grammar-context":
                term=key(m[1]);aliases.add(direction+":"+term)
                heads.append({"form":term,"line":len(lines)})
        yield page,aliases,{"scan_page":page,"direction":direction,"lines":lines,"headword_candidates":heads,"word_count":count,"ocr_unverified":True},ET.tostring(node,encoding="utf-8")
        node.clear()

def lookup(language,term,root,limit=2,*,grammar=False):
    from .translation_reference_classical import _open,sources
    from .translation_reference_db import key
    code={"sw":"sw","swa":"sw","swh":"sw","swahili":"sw","kiswahili":"sw","en":"en","english":"en","eng":"en"}.get(str(language).casefold())
    q=key(term)
    if not code or not re.fullmatch(r"[a-z'’\-]{2,50}",q) or NAME not in sources() or limit<=0:return []
    db=_open(NAME,root)
    if db is None:return []
    prefix="ocr-word:" if grammar else ("sw-en:" if code=="sw" else "en-sw:")
    result=[]
    with closing(db):
        rows=db.execute("SELECT e.gloss FROM forms f JOIN entries e ON f.id=e.id WHERE f.term=? ORDER BY e.id LIMIT ?",(prefix+q, min(40,limit*10) if grammar else min(10,limit)))
        for data, in rows:
            r=json.loads(data);lines=r["lines"]
            if grammar:
                if r["direction"]!="grammar-context":continue
                positions=[i for i,line in enumerate(lines) if re.search(r"(?<![A-Za-z])"+re.escape(q)+r"(?![A-Za-z])",line,re.I)]
            else:positions=[h["line"]-1 for h in r["headword_candidates"] if h["form"]==q]
            for i in positions:
                start=max(0,i-1) if grammar else i
                end=min(len(lines),i+3)
                if not grammar:
                    end=min([end]+[h["line"]-1 for h in r["headword_candidates"] if h["line"]-1>i])
                result.append({"term":q,"direction":r["direction"],"scan_page":r["scan_page"],"ocr_line":i+1,"excerpt":" | ".join(lines[start:end]),"ocr_unverified":True,"source":"Steere/Madan Swahili handbook (1894)"})
                if len(result)>=limit:return result
    return result

def hint(language,term,root,max_chars=900,*,grammar=False):
    p=" Historical Swahili handbook OCR (1894; uncertain, may be archaic; check original scan): "
    rows=[]
    for r in lookup(language,term,root,grammar=grammar):
        if len(p+json.dumps(rows+[r],ensure_ascii=False,separators=(",",":")))+1<=max_chars:rows.append(r)
    return p+json.dumps(rows,ensure_ascii=False,separators=(",",":"))+" " if rows else ""

def translation_hint(source_code,target_code,source,root,max_chars=650):
    if (source_code,target_code) not in {("en","sw"),("sw","en")}:return ""
    # Exact word candidates only; skip very short/common function words.
    terms=list(dict.fromkeys(re.findall(r"[A-Za-z][A-Za-z'’\-]{4,49}",source.casefold())))
    out=""
    for term in terms[:12]:
        candidate=hint(source_code,term,root,max_chars=max_chars-len(out))
        if candidate:out+=candidate
        if len(out)>=max_chars-150:break
    return out
