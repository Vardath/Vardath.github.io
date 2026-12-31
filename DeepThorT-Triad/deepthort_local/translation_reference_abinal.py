"""1888 Abinal–Malzac dictionary: historical Malagasy–French OCR evidence.

The archive's full original page OCR is preserved. This is an advisory search
index, not a validated bilingual wordlist, English gloss or complete analysis.
"""
from contextlib import closing
import json
import re
import unicodedata
import xml.etree.ElementTree as ET

NAME="abinal-malzac-1888"
SOURCE="Abinal and Malzac, Dictionnaire malgache-français (1888); Boston College Libraries scan, Internet Archive"
URLS={
    "dictionnairemalg00abin_djvu.xml":"https://ia601508.us.archive.org/30/items/dictionnairemalg00abin/dictionnairemalg00abin_djvu.xml",
    "dictionnairemalg00abin_djvu.txt":"https://ia601508.us.archive.org/30/items/dictionnairemalg00abin/dictionnairemalg00abin_djvu.txt",
}
_WORD=re.compile(r"[^\W\d_]+(?:[-’'][^\W\d_]+)*",re.UNICODE)
_HEAD=re.compile(r"^([^\W\d_]+(?:[-’'][^\W\d_]+)*)\s*[,.:]\s+(?:[. ]?s\.|adj\.|adv\.|art\.|int\.|pron\.|pr[eé]p\.|rac\.|r\.|v\.\s*[an]\.?)",re.I)

def bare(text):
    return "".join(c for c in unicodedata.normalize("NFD",text.casefold().replace("’","'")) if not unicodedata.combining(c))

def entries(path):
    seen=set()
    for _,node in ET.iterparse(path,events=("end",)):
        if node.tag!="OBJECT":continue
        page=node.get("usemap","")
        if not re.fullmatch(r"dictionnairemalg00abin_\d+\.djvu",page) or page in seen:
            raise ValueError("Invalid Abinal–Malzac scan page")
        seen.add(page)
        lines=[];aliases=set();heads=[];count=0
        for line in node.findall(".//LINE"):
            words=line.findall("WORD");count+=len(words)
            raw=" ".join((w.text or "").strip() for w in words).strip()
            if not raw:continue
            lines.append(raw)
            for word in _WORD.findall(raw):
                folded=bare(word)
                if folded:aliases.add("ocr-word:"+folded)
            match=_HEAD.match(raw)
            if match:
                head=bare(match[1]);aliases.add("ocr-head:"+head)
                heads.append({"form":head,"printed_form":match[1],"line":len(lines)})
        payload={"scan_page":page,"lines":lines,"headword_candidates":heads,"word_count":count,
                 "blank":not lines,"ocr_unverified":True,"language_pair":"mg-fr","historical":True}
        yield page,aliases,payload,ET.tostring(node,encoding="utf-8")
        node.clear()

def lookup(language,term,root,limit=4):
    """Headword/occurrence candidates, never automatically asserted glosses."""
    from .translation_reference_classical import _open,sources
    code=str(language).casefold()
    if code not in {"mg","mlg","malagasy","fr","fra","french"} or NAME not in sources() or limit<=0:return []
    if not isinstance(term,str) or not _WORD.fullmatch(term) or not 2<=len(term)<=70:return []
    q=bare(term); db=_open(NAME,root)
    if db is None:return []
    spec=sources()[NAME];limit=min(limit,10);result=[]
    with closing(db):
        # Explicit Malagasy head candidates first. Full word-occurrence
        # lookup covers missed heads and French-side context but is less exact.
        routes=["ocr-word"] if code in {"fr","fra","french"} else ["ocr-head","ocr-word"]
        seen=set()
        for route in routes:
            for (data,) in db.execute("SELECT e.gloss FROM forms f JOIN entries e ON f.id=e.id WHERE f.term=? ORDER BY e.id LIMIT ?",(route+":"+q,limit*4)):
                row=json.loads(data);lines=row["lines"]
                if route=="ocr-head":
                    spots=[h["line"]-1 for h in row["headword_candidates"] if h["form"]==q]
                else:
                    spots=[i for i,line in enumerate(lines) if q in {bare(w) for w in _WORD.findall(line)}]
                for i in spots:
                    ident=(row["scan_page"],i)
                    if ident in seen:continue
                    seen.add(ident)
                    start=i if route=="ocr-head" else max(0,i-1)
                    end=min(len(lines),i+5 if route=="ocr-head" else i+3)
                    later=[h["line"]-1 for h in row["headword_candidates"] if i<h["line"]-1<end]
                    if route=="ocr-head" and later:end=min(later)
                    result.append({"term":term,"source":SOURCE,"scan_page":row["scan_page"],
                        "ocr_nonempty_line":i+1,"excerpt":" ".join(lines[start:end]),
                        "match_kind":"possible_headword" if route=="ocr-head" else "word_occurrence",
                        "language_pair":"mg-fr","ocr_unverified":True,"license":spec["license"],
                        "revision":spec["revision"]})
                    if len(result)>=limit:return result
    return result

def hint(language,term,root,max_chars=1100):
    prefix=" Historical Malagasy–French dictionary OCR (1888; verify scan; word occurrences may be examples, not glosses): "
    selected=[]
    for row in lookup(language,term,root):
        if len(prefix+json.dumps(selected+[row],ensure_ascii=False,separators=(",",":")))<=max_chars:selected.append(row)
    return prefix+json.dumps(selected,ensure_ascii=False,separators=(",",":"))+" " if selected else ""
