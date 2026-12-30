"""Full VedaWeb Zurich Rigveda token annotation layer, CC BY 4.0.

Preserve original spreadsheet coordinates, grammar, German glosses and
Grassmann identifiers. Attested forms are evidence, not new translations.
The pinned workbook is read as XML data; no macros or formulas execute.
"""
from contextlib import closing
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
import zlib

NAME = "vedaweb-zurich"
LANGS = {"sa", "san", "sanskrit", "vedic sanskrit"}
_NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
_COLUMNS = ("VERS_NR","PADA_NR","PADA_TEXT_LUBOTSKY","TOKEN_NR_VERS","TOKEN_NR_PADA","FORM",
            "KASUS","GENUS","NUMERUS","PERSON","TEMPUS","PRAESENSKLASSE","LEMMA_PRAESENSKLASSEN",
            "MODUS","DIATHESE","INFINIT","ABGELEITETE_KONJUGATION","GRADUS","LOKALPARTIKEL",
            "LEMMA_ZÜRICH","LEMMA_ZÜRICH_LEMMATYP","LEMMA_ZÜRICH_BEDEUTUNG","WEITERE_WERTE",
            "KOMMENTAR_ZÜRICH","LEMMA_GRASSMANN_ID")
_GRAMMAR = _COLUMNS[6:19]

def exact(value):
    return unicodedata.normalize("NFC", value).strip()

def accentless(value):
    # Preserve vowel length, retroflexion, anusvara and other phonemic marks.
    return unicodedata.normalize("NFC", "".join(c for c in unicodedata.normalize("NFD",value)
        if c not in ("\u0300","\u0301","\u0302","\u0951","\u0952"))).strip()

def _strings(archive):
    values=[]
    with archive.open("xl/sharedStrings.xml") as source:
        for _,n in ET.iterparse(source,events=("end",)):
            if n.tag==_NS+"si":
                values.append("".join(t.text or "" for t in n.iter(_NS+"t")))
                n.clear()
    return values

def _column(i):
    letters=""
    while i:
        i,rem=divmod(i-1,26);letters=chr(65+rem)+letters
    return letters

def _rows(path):
    with zipfile.ZipFile(path) as archive:
        strings=_strings(archive)
        headers=None
        with archive.open("xl/worksheets/sheet1.xml") as sheet:
            for _,row in ET.iterparse(sheet,events=("end",)):
                if row.tag!=_NS+"row":continue
                values={}
                r=int(row.attrib["r"])
                for cell in row.findall(_NS+"c"):
                    m=re.fullmatch(r"([A-Z]+)([0-9]+)",cell.attrib["r"])
                    if not m or int(m.group(2))!=r:raise ValueError("Unexpected Zurich worksheet cell")
                    if cell.find(_NS+"f") is not None:raise ValueError("Unexpected formula in reference")
                    v=cell.findtext(_NS+"v")
                    if v is None:continue
                    kind=cell.get("t","n")
                    if kind=="s":v=strings[int(v)]
                    elif kind not in {"n","str"}:raise ValueError("Unexpected Zurich source cell type")
                    values[m.group(1)]=v
                row.clear()
                if headers is None:
                    headers={_column(i):name for i,name in enumerate(_COLUMNS,1)}
                    if r!=1 or values!=headers:raise ValueError("Unexpected Zurich source header")
                    continue
                if not values:continue
                record={headers.get(col,"column_"+col):v for col,v in values.items()}
                record["worksheet_row"]=r
                if any(not record.get(k) for k in ("VERS_NR","PADA_NR","TOKEN_NR_VERS","FORM","LEMMA_ZÜRICH","LEMMA_ZÜRICH_BEDEUTUNG")):
                    raise ValueError("Incomplete Zurich source token")
                yield record

def entries(path):
    for record in _rows(path):
        surface=exact(record["FORM"]);lemma=exact(record["LEMMA_ZÜRICH"])
        # Root/nominal-stem markers are source evidence. The extra search key
        # without the marker is only a possible match, never a changed lemma.
        bare_lemma=lemma.lstrip("√").rstrip("-")
        forms=[("surface",surface,0),("lemma",lemma,1),("lemma",bare_lemma,2)]
        terms=[]
        for field,val,rank in forms:
            if val:
                terms.append(("zurich:"+field+":"+val,rank))
                terms.append(("zurich:accentless:"+accentless(val),rank+3))
        terms.append(("zurich:verse:"+record["VERS_NR"],6))
        detail={"glosses":[],"grammar_only":True,"entry_language":"sa",
                "verse":record["VERS_NR"],"has_german_gloss":True}
        # SQL mentions has one primary key per term/entry; keep best rank.
        detail["mentions"]=list({k: min(r for j,r in terms if j==k) for k,_ in terms}.items())
        yield record["VERS_NR"]+":"+str(record["worksheet_row"]),set(),detail,json.dumps(record,ensure_ascii=False,separators=(",",":")).encode("utf8")

def lookup(term,root,limit=8):
    from .translation_reference_classical import _open, sources
    if not isinstance(term,str) or not 0<len(term)<=256:return []
    spec=sources().get(NAME)
    if not spec:return []
    if any("\u0900"<=c<="\u097f" for c in term):
        from .script_transliteration import devanagari_iast
        try:term=devanagari_iast(term)
        except ValueError:return []
    term=exact(term);hits=[];seen=set()
    db=_open(NAME,root)
    if db is None:return []
    cap=max(1,min(30,limit))
    with closing(db):
        for match,value in (("surface",term),("lemma",term),("accentless",accentless(term))):
            for raw, in db.execute("SELECT e.raw FROM mentions m JOIN entries e ON m.id=e.id WHERE m.term=? ORDER BY m.rank,e.id",("zurich:"+match+":"+value,)):
                r=json.loads(zlib.decompress(raw))
                signature=(r["FORM"],r["LEMMA_ZÜRICH"],r["LEMMA_ZÜRICH_BEDEUTUNG"],tuple(r.get(k) for k in _GRAMMAR))
                if signature in seen:continue
                seen.add(signature)
                hits.append({"verse":r["VERS_NR"],"pada":r["PADA_NR"],"token":r["TOKEN_NR_VERS"],"worksheet_row":r["worksheet_row"],"surface":r["FORM"],"lemma":r["LEMMA_ZÜRICH"],"lemma_type":r.get("LEMMA_ZÜRICH_LEMMATYP",""),"gloss_de":r["LEMMA_ZÜRICH_BEDEUTUNG"],"definition_language":"de","grammar":{k:r[k] for k in _GRAMMAR if r.get(k)},"grassmann_id":r.get("LEMMA_GRASSMANN_ID",""),"match":match,"citation":spec["citation"],"license":spec["license"],"revision":spec["revision"]})
                if len(hits)>=cap:return hits
    return hits

def hint(language,text,root,max_chars=1300):
    if language.strip().casefold() not in LANGS or max_chars<300:return ""
    prefix=" VedaWeb Zurich Rigveda annotated token evidence (CC BY 4.0, German glosses; verse IDs; accent-insensitive candidates may differ; not a verified translation): "
    terms=list(dict.fromkeys([text.strip(),*text.split()][:31]))
    groups=[lookup(term,root,limit=4) for term in terms];out=[]
    for rank in range(4):
        for records in groups:
            if rank>=len(records):continue
            row={k:v for k,v in records[rank].items() if k not in {"citation","license","revision","worksheet_row"}}
            if row not in out and len(prefix+json.dumps(out+[row],ensure_ascii=False,separators=(",",":")))+1<=max_chars:out.append(row)
        if len(out)>=6:break
    return prefix+json.dumps(out,ensure_ascii=False,separators=(",",":"))+" " if out else ""
