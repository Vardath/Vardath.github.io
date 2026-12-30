"""Pinned public-domain historical lexicon page OCR, never certified glosses."""
from contextlib import closing
import json,re,xml.etree.ElementTree as ET
NAME="madan-swahili-1903"
HEAD=re.compile(r"^([A-Za-z][A-Za-z'’\-]+)[,.:]?\s+(?:n\.|v\.|a\.|adj\.|adv\.|conj\.|prep\.|interj\.|pron\.|num\.)",re.I)

def entries(path):
    from .translation_reference_db import key
    seen=set()
    for _,node in ET.iterparse(path,events=("end",)):
        if node.tag!="OBJECT":continue
        page=node.get("usemap","")
        if not re.fullmatch(r"swahilienglishdi00madauoft_\d+\.djvu",page) or page in seen:
            raise ValueError("Invalid historical scan page")
        seen.add(page)
        lines=[];aliases=set();count=0;heads=[]
        for line in node.findall(".//LINE"):
            words=line.findall("WORD");count+=len(words)
            text=" ".join((w.text or "").strip() for w in words).strip()
            if not text:continue
            lines.append(text)
            for w in words:
                word=key((w.text or "").strip().strip(".,:;?!()[]"))
                if word:aliases.add("ocr-word:"+word)
            match=HEAD.match(text)
            if match:
                head=key(match[1]);aliases.add("ocr-head:"+head);heads.append({"form":head,"line":len(lines)})
        payload={"scan_page":page,"lines":lines,"headword_candidates":heads,"word_count":count,"blank":not lines,"ocr_unverified":True}
        yield page,aliases,payload,ET.tostring(node,encoding="utf-8")
        node.clear()

def lookup(language,term,root,limit=3):
    from .translation_reference_classical import _open,sources
    from .translation_reference_db import key
    if not isinstance(language,str) or language.casefold() not in {"sw","swa","swh","swahili","kiswahili"} or NAME not in sources() or limit<=0:return []
    q=key(term)
    if not re.fullmatch(r"[a-z'’\-]{2,50}",q):return []
    db=_open(NAME,root)
    if db is None:return []
    spec=sources()[NAME]
    with closing(db):
        results=[]
        for data, in db.execute("SELECT e.gloss FROM forms f JOIN entries e ON f.id=e.id WHERE f.term=? ORDER BY e.id LIMIT ?",("ocr-head:"+q,min(10,limit))):
            row=json.loads(data);lines=row["lines"]
            for head in row["headword_candidates"]:
                if head["form"]!=q:continue
                i=head["line"]-1
                following=[h["line"]-1 for h in row["headword_candidates"] if h["line"]-1>i]
                excerpt=" ".join(lines[i:min(i+5,*following)] if following else lines[i:i+5])
                results.append({"term":q,"source":"A. C. Madan, Swahili-English dictionary (1903)","scan_page":row["scan_page"],"ocr_line":i+1,
                    "excerpt":excerpt,"ocr_unverified":True,"license":spec["license"],"revision":spec["revision"]})
                if len(results)>=limit:return results
        return results

def hint(language,term,root,max_chars=1100):
    prefix=" Historical Swahili dictionary OCR candidates (1903; not verified, may be archaic or OCR errors; check scan; do not treat as authoritative): "
    selected=[]
    for row in lookup(language,term,root):
        if len(prefix+json.dumps(selected+[row],ensure_ascii=False,separators=(",",":")))<=max_chars:selected.append(row)
    return prefix+json.dumps(selected,ensure_ascii=False,separators=(",",":"))+" " if selected else ""
