"""Complete Open Scriptures Hebrew Bible contextual morphology (CC BY 4.0).

WLC source spelling and order preserved, including written/read alternatives.
No automatic translation or identification of modern Hebrew forms is asserted.
"""
from contextlib import closing
import json
import re
import unicodedata
import xml.etree.ElementTree as ET
import zipfile
import zlib

NAME="oshb-context"
NS="{http://www.bibletechnologies.net/2003/OSIS/namespace}"
LANGS={"he":"he","heb":"he","hebrew":"he","biblical hebrew":"he","ancient hebrew":"he",
       "arc":"arc","aramaic":"arc","biblical aramaic":"arc"}

def pointed(value):
    # Retrieval only; preserve all original source Unicode order in record.
    return unicodedata.normalize("NFD","".join(c for c in value
        if "\u05b0"<=c<="\u05bc" or c in "\u05bf\u05c1\u05c2\u05c7" or "\u05d0"<=c<="\u05ea"))

def consonants(value):
    return "".join(c for c in value if "\u05d0"<=c<="\u05ea")

def entries(path):
    with zipfile.ZipFile(path) as archive:
        members=[n for n in archive.namelist() if re.fullmatch(r"morphhb-[0-9a-f]{40}/wlc/[A-Za-z0-9]+\.xml",n) and not n.endswith("/VerseMap.xml")]
        for name in sorted(members):
            if archive.getinfo(name).file_size>6_000_000:raise ValueError("Oversize OSHB book")
            book=ET.fromstring(archive.read(name))
            for verse in book.iter(NS+"verse"):
                locator=verse.get("osisID","")
                if not re.fullmatch(r"[A-Za-z0-9]+\.[0-9]+\.[0-9]+",locator):raise ValueError("Unexpected OSHB verse identifier")
                position=0
                for child in verse:
                    if child.tag==NS+"w":
                        position+=1
                        readings=[(child,"written" if child.get("type")=="x-ketiv" else "ordinary")]
                    elif child.tag==NS+"note" and child.get("type")=="variant":
                        readings=[(w,"read-alternative") for w in child.iter(NS+"w")]
                    else:continue
                    for w,kind in readings:
                        surface="".join(w.itertext());morph=w.get("morph","");lemma=w.get("lemma","");ident=w.get("id","")
                        language={"H":"he","A":"arc"}.get(morph[:1])
                        if not all((surface,morph,lemma,ident,language)) or not position:raise ValueError("Incomplete OSHB annotation")
                        record={"verse":locator,"position":position,"source_id":ident,"form":surface,"lemma":lemma,
                                "morphology":morph,"language":language,"reading":kind,"attributes":dict(w.attrib)}
                        pairs=[("oshb:"+language+":pointed:"+pointed(surface),0),
                               ("oshb:"+language+":consonants:"+consonants(surface),1),
                               ("oshb:verse:"+locator,3),("oshb:id:"+ident,4)]
                        pairs.extend(("oshb:"+language+":lemma:"+num,2) for num in re.findall(r"[0-9]+",lemma))
                        detail={"glosses":[],"grammar_only":True,"entry_language":language,"verse":locator,
                                "reading":kind,"mentions":list(dict.fromkeys(pairs))}
                        yield ident,set(),detail,json.dumps(record,ensure_ascii=False,separators=(",",":")).encode("utf8")

def lookup(language,term,root,limit=8):
    from .translation_reference_classical import _open,sources
    code=LANGS.get(language.strip().casefold())
    if not code or not isinstance(term,str) or not 0<len(term)<=240:return []
    spec=sources().get(NAME)
    if not spec:return []
    db=_open(NAME,root)
    if db is None:return []
    keys=[]
    if pointed(term) and pointed(term)!=consonants(term):keys.append(("pointed",pointed(term)))
    if consonants(term):keys.append(("consonants",consonants(term)))
    if re.fullmatch(r"[0-9]+",term):keys.append(("lemma",term))
    hits=[];seen=set();cap=max(1,min(30,limit))
    with closing(db):
        for match,query in keys:
            for raw, in db.execute("SELECT e.raw FROM mentions m JOIN entries e ON m.id=e.id WHERE m.term=? ORDER BY m.rank,e.id",("oshb:"+code+":"+match+":"+query,)):
                row=json.loads(zlib.decompress(raw))
                sig=(row["form"],row["lemma"],row["morphology"],row["reading"])
                if sig in seen:continue
                seen.add(sig)
                hits.append({**row,"match":match,"citation":spec["citation"],"license":spec["license"],"revision":spec["revision"]})
                if len(hits)>=cap:return hits
    return hits

def hint(language,text,root,max_chars=1300):
    if language.strip().casefold() not in LANGS or max_chars<300:return ""
    if not any("\u05d0"<=c<="\u05ea" for c in text):return ""
    prefix=" Open Scriptures Hebrew Bible attested morphology (CC BY 4.0; original OSIS word IDs; consonantal matches can differ; written/read alternatives are not consecutive words; H Hebrew, A Aramaic; no fixed translation): "
    terms=list(dict.fromkeys(text.split()))[:30];groups=[lookup(language,t,root,limit=3) for t in terms];out=[]
    for rank in range(3):
        for rows in groups:
            if rank>=len(rows):continue
            row={k:v for k,v in rows[rank].items() if k not in {"attributes","citation","license","revision"}}
            if row not in out and len(prefix+json.dumps(out+[row],ensure_ascii=False,separators=(",",":")))+1<=max_chars:out.append(row)
    return prefix+json.dumps(out,ensure_ascii=False,separators=(",",":"))+" " if out else ""

LEXICON="oshb-lexicon"
LEXNS="{http://openscriptures.github.com/morphhb/namespace}"
XMLLANG="{http://www.w3.org/XML/1998/namespace}lang"

def lexicon_entries(path):
    """Preserve source definitions, relationships, numbering and annotations."""
    root=ET.parse(path).getroot(); name=path.name
    if name=="HebrewStrong.xml":
        groups=[(None,root.iter(LEXNS+"entry"))]
    elif name in {"LexicalIndex.xml","BrownDriverBriggs.xml"}:
        groups=[(p.get(XMLLANG),p.iter(LEXNS+"entry")) for p in root.findall(LEXNS+"part")]
    elif name=="AugIndex.xml":
        for node in root:
            aug=node.get("aug","");ident=(node.text or "").strip()
            if not aug or not ident:raise ValueError("Incomplete augmented Strong link")
            detail={"glosses":[],"grammar_only":True,"entry_language":"he-arc","kind":"augmented Strong link",
                    "mentions":[("oshblex:aug:"+aug,0),("oshblex:id:"+ident,1)]}
            yield aug,set(),detail,ET.tostring(node,encoding="utf8")
        return
    elif name in {"BDBPartsOfSpeech.xml","PartsOfSpeech.xml"}:
        for pos,node in enumerate(root,1):
            yield str(pos),set(),{"glosses":[],"grammar_only":True,"entry_language":"he-arc","kind":"source grammar code"},ET.tostring(node,encoding="utf8")
        return
    else:raise ValueError("Unknown Open Scriptures lexicon source")
    for inherited,nodes in groups:
        for node in nodes:
            ident=node.get("id","");head=node.find(LEXNS+"w")
            if head is None or not ident:raise ValueError("Malformed Open Scriptures lexicon entry")
            original="".join(head.itertext()).strip()
            lang={"heb":"he","arc":"arc","x-pn":"name-unspecified"}.get(inherited or head.get(XMLLANG))
            if not lang:raise ValueError("Unknown Open Scriptures entry language")
            glosses=list(dict.fromkeys(" ".join("".join(x.itertext()).split()) for x in node.iter(LEXNS+"def") if "".join(x.itertext()).strip()))
            # Definitions are options, not universal translations. Retain complete raw source.
            refs=[dict(x.attrib) for x in node.findall(LEXNS+"xref")]
            etym=[{"text":" ".join("".join(x.itertext()).split()),**dict(x.attrib)} for x in node.findall(LEXNS+"etym")]
            grammar=[" ".join("".join(x.itertext()).split()) for x in node.findall(LEXNS+"pos")]
            status=node.find(LEXNS+"status")
            detail={"glosses":glosses,"entry_language":lang,"definition_language":"en","kind":name,
                    "source_id":ident,"headword":original,"pronunciation":head.get("pron",""),"transliteration":head.get("xlit",""),
                    "grammar":grammar or [head.get("pos","")],"source_etymology":etym,"source_relationships":refs,
                    "source_origin":" ".join("".join(node.find(LEXNS+"source").itertext()).split()) if node.find(LEXNS+"source") is not None else "",
                    "source_usage":" ".join("".join(node.find(LEXNS+"usage").itertext()).split()) if node.find(LEXNS+"usage") is not None else "",
                    "status":None if status is None else {"text":status.text,**dict(status.attrib)}}
            links=[("oshblex:id:"+ident,0)]
            if original and consonants(original):
                links.extend([("oshblex:"+lang+":pointed:"+pointed(original),0),("oshblex:"+lang+":consonants:"+consonants(original),1)])
            if name=="HebrewStrong.xml":links.append(("oshblex:strong:"+ident.removeprefix("H"),0))
            for ref in refs:
                for label in ("strong","bdb"):
                    if ref.get(label):links.append(("oshblex:"+label+":"+ref[label],1))
            detail["mentions"]=list({a:min(r for k,r in links if k==a) for a,_ in links}.items())
            yield ident,set(),detail,ET.tostring(node,encoding="utf8")

def lexical_lookup(language,term,root,limit=8):
    from .translation_reference_classical import _open,sources
    code=LANGS.get(language.strip().casefold())
    if not code or not isinstance(term,str) or not 0<len(term)<=240:return []
    spec=sources().get(LEXICON)
    if not spec:return []
    db=_open(LEXICON,root)
    if db is None:return []
    keys=[]
    if pointed(term)!=consonants(term):
        keys += [("pointed","oshblex:"+c+":pointed:"+pointed(term)) for c in (code,"name-unspecified")]
    if consonants(term):keys += [("consonants","oshblex:"+c+":consonants:"+consonants(term)) for c in (code,"name-unspecified")]
    if re.fullmatch(r"H?[0-9]+",term):keys.append(("strong","oshblex:strong:"+term.removeprefix("H")))
    out=[];seen=set();cap=max(1,min(30,limit))
    def accept(ident,summary,match):
        if ident in seen:return None
        d=json.loads(summary)
        if d.get("entry_language") not in {code,"name-unspecified"}:return None
        seen.add(ident)
        d["match"]=match;d["citation"]=spec["citation"];d["license"]=spec["license"];d["revision"]=spec["revision"]
        out.append(d)
        return d
    with closing(db):
        for match,query in keys:
            for ident,summary in db.execute("SELECT e.id,e.gloss FROM mentions m JOIN entries e ON m.id=e.id WHERE m.term=? ORDER BY m.rank,e.id LIMIT 100",(query,)):
                d=accept(ident,summary,match)
                if len(out)>=cap:return out
                if not d:continue
                # Follow publisher-supplied BDB and Strong cross-references,
                # including entries with a different spelling from the query.
                for ref in d.get("source_relationships",[]):
                    for kind,value in (("bdb",ref.get("bdb")),("strong",ref.get("strong"))):
                        if not value:continue
                        target=value if kind=="bdb" else "H"+value.removeprefix("H")
                        for linked,detail in db.execute("SELECT e.id,e.gloss FROM mentions m JOIN entries e ON m.id=e.id WHERE m.term=? ORDER BY m.rank,e.id LIMIT 20",("oshblex:id:"+target,)):
                            accept(linked,detail,kind+" explicit cross-reference")
                            if len(out)>=cap:return out

    return out

def lexical_hint(language,text,root,max_chars=1300,category="senses"):
    if language.strip().casefold() not in LANGS or max_chars<300:return ""
    prefix=" Open Scriptures Strong/BDB lexical evidence (CC BY 4.0; historical headwords, alternative meanings and references, not contextual translations; unspecified proper-name language is not inferred): "
    terms=list(dict.fromkeys(text.split()))[:30]
    groups=[]
    for term in terms:
        direct=lexical_lookup(language,term,root,limit=4)
        if not direct:
            # A matching corpus inflection supplies possible source lemma numbers.
            for occurrence in lookup(language,term,root,limit=2):
                for number in re.findall(r"[0-9]+",occurrence["lemma"]):
                    for hit in lexical_lookup(language,number,root,limit=2):
                        row={**hit,"matched_inflection":term,"attested_verse":occurrence["verse"],"match":"corpus lemma candidate"}
                        if not any((x.get("source_id"),x.get("kind"))==(row.get("source_id"),row.get("kind")) for x in direct):direct.append(row)
        groups.append(direct[:4])
    out=[]
    for rank in range(4):
        for records in groups:
            if rank>=len(records):continue
            r=records[rank];row={k:r[k] for k in ("headword","source_id","kind","entry_language","transliteration","pronunciation","grammar","match")};row["glosses"]=r.get("glosses",[])[:4]
            if r.get("matched_inflection"):row.update(matched_inflection=r["matched_inflection"],attested_verse=r["attested_verse"])
            if not row["glosses"] and r.get("source_usage"):row["usage"]=r["source_usage"][:150]
            if category=="etymology_text":
                row["source_origin"]=r.get("source_origin","")[:250];row["source_etymology"]=r.get("source_etymology",[])[:3]
                row["source_relationships"]=r.get("source_relationships",[])[:2]
            if row not in out and len(prefix+json.dumps(out+[row],ensure_ascii=False,separators=(",",":")))+1<=max_chars:out.append(row)
    return prefix+json.dumps(out,ensure_ascii=False,separators=(",",":"))+" " if out else ""
