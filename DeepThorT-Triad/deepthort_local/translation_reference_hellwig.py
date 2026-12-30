"""Rigveda multi-layer annotations: Hellwig, Hettrich, Modi and Pinkal (2018).

All publisher rows are retained; incomplete merged rows are flagged and never
used for grammatical hints. Original XML verb-argument structures are preserved.
"""
from contextlib import closing
import csv,json,re,unicodedata,xml.etree.ElementTree as ET,zlib
from .translation_reference_vedic_context import LANGS,accentless,exact

NAME="hellwig-rigveda"
NS="{http://www.example.org/schemaRV}"
ORIGINAL="book chapter strophe verse position word substring_position surface_form lemma verbal_root verbal_prefixes lemma_id id_tea sentence_boundary coarse_pos case number gender person tense_mode synsets".split()
MERGED="book chapter strophe verse position string inner_position word lemma verbal_root verbal_prefixes lex_id idtea boundary udpos cas num gen per tem synsets instance_id kasus semantik funktion annotation_mode annotation_problems num_anno_problems".split()

def _links(values,verse=None):
    pairs=[]
    for field,value,rank in values:
        if not value:continue
        pairs.append(("hellwig:"+field+":"+exact(value),rank))
        pairs.append(("hellwig:accentless:"+accentless(value),rank+4))
    if verse:pairs.append(("hellwig:verse:"+verse,8))
    return list({k:min(r for j,r in pairs if j==k) for k,_ in pairs}.items())

def entries(path):
    if path.suffix==".csv":
        merged=path.name!="rigveda.csv";fields=MERGED if merged else ORIGINAL
        with path.open(encoding="utf8",newline="") as reader:
            rows=csv.DictReader(reader,delimiter="$" if merged else "#",quoting=csv.QUOTE_NONE)
            if rows.fieldnames!=fields:raise ValueError("Unexpected Rigveda annotation header")
            for row in rows:
                if None in row:raise ValueError("Unexpected extra annotation columns")
                incomplete=any(v is None for v in row.values())
                if incomplete and not merged:raise ValueError("Incomplete independent source annotation")
                verse=".".join(row[k] or "?" for k in ("book","chapter","strophe"))
                row["source_row"]=rows.line_num;row["layer"]="merged" if merged else "morpho-lexical";row["incomplete"]=incomplete
                forms=[("surface",row.get("string") if merged else row.get("word"),0),("surface",row.get("word") if merged else row.get("surface_form"),1),("lemma",row.get("lemma"),2),("root",row.get("verbal_root"),3)]
                detail={"glosses":[],"grammar_only":True,"entry_language":"sa","verse":verse,"annotation_layer":row["layer"],"incomplete":incomplete,"mentions":_links(forms,verse)}
                yield verse+":"+str(rows.line_num),set(),detail,json.dumps(row,ensure_ascii=False,separators=(",",":")).encode()
    elif path.suffix==".xml":
        with path.open("rb") as source:
            for number,node in enumerate(ET.parse(source).getroot(),1):
                if node.tag!=NS+"satz":raise ValueError("Unexpected Rigveda verb argument record")
                loci=[dict(x.attrib) for x in node.findall(NS+"stelle")]
                roots=[{"label":x.tag.rsplit("}",1)[-1],**x.attrib} for x in node.findall(NS+"wurzeln/*")]
                positions=[{"attributes":dict(x.attrib),"grammar":[dict(y.attrib) for y in x.findall(NS+"metasprache")]} for x in node.findall(NS+"positionen/*")]
                forms=[("root",r.get("objektsprache"),3) for r in roots if r["label"] in {"mayrhofer","whitney"}]
                forms += [("surface",x["attributes"].get("objektsprache"),1) for x in positions]
                verse=".".join(str(loci[0].get(k,"?")) for k in ("buch","strophe","pada")) if loci else ""
                record={"layer":"verb-argument","source_row":number,"source_file":path.name,"locators":loci,"roots":roots,"positions":positions,"xml":ET.tostring(node,encoding="unicode")}
                detail={"glosses":[],"grammar_only":True,"entry_language":"sa","annotation_layer":"verb-argument","incomplete":False,"mentions":_links(forms)}
                yield path.name+":"+str(number),set(),detail,json.dumps(record,ensure_ascii=False,separators=(",",":")).encode()
    else:raise ValueError("Unexpected Rigveda source type")

def lookup(term,root,limit=8):
    from .translation_reference_classical import _open,sources
    if not isinstance(term,str) or not 0<len(term)<=240:return []
    if any("\u0900"<=c<="\u097f" for c in term):
        from .script_transliteration import devanagari_iast
        try:term=devanagari_iast(term)
        except ValueError:return []
    spec=sources().get(NAME)
    if not spec:return []
    db=_open(NAME,root)
    if db is None:return []
    out=[];seen=set();cap=max(1,min(30,limit))
    with closing(db):
        for match,value in (("surface",exact(term)),("lemma",exact(term)),("root",exact(term)),("accentless",accentless(term))):
            for layer in ("morpho-lexical","merged","verb-argument"):
                for raw, in db.execute("SELECT e.raw FROM mentions m JOIN entries e ON m.id=e.id WHERE m.term=? AND json_extract(e.gloss,'$.annotation_layer')=? AND json_extract(e.gloss,'$.incomplete')=0 ORDER BY m.rank,e.id LIMIT 12",("hellwig:"+match+":"+value,layer)):
                    r=json.loads(zlib.decompress(raw))
                    if layer=="verb-argument":
                        row={k:r[k] for k in ("layer","source_file","source_row","locators","roots","positions")}
                    else:
                        row={k:v for k,v in r.items() if k not in {"synsets","incomplete"} and v not in ("",None,"_")}
                    sig=json.dumps(row,sort_keys=True,ensure_ascii=False)
                    if sig in seen:continue
                    seen.add(sig);out.append({**row,"match":match,"license":spec["license"],"citation":spec["citation"]})
                    if len(out)>=cap:return out
                    break # first attestation per independent layer per match
    return out

def hint(language,text,root,max_chars=1300):
    if language.strip().casefold() not in LANGS or max_chars<350:return ""
    prefix=" Hellwig/Hettrich Rigveda independent morpho-lexical and verb-argument evidence (CC BY 4.0; cited source columns, heuristic 'heu' or later 'oh' annotations need caution; not a translation): "
    terms=list(dict.fromkeys(text.split()))[:25];groups=[lookup(t,root,5) for t in terms];out=[]
    for rank in range(5):
        for records in groups:
            if rank>=len(records):continue
            row={k:v for k,v in records[rank].items() if k not in {"license","citation"}}
            if row not in out and len(prefix+json.dumps(out+[row],ensure_ascii=False,separators=(",",":")))+1<=max_chars:out.append(row)
    return prefix+json.dumps(out,ensure_ascii=False,separators=(",",":"))+" " if out else ""
