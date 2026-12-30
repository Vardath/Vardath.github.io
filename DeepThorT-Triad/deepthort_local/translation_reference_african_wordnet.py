"""Source-scoped African Wordnet v1.0, including its English 3.1 export.

The archive's UUIDs do not provide dependable cross-language alignments.
Never invent such a link from POS, similar spelling, or the generic ILI "in".
"""
from contextlib import closing
import json, re, xml.etree.ElementTree as ET, zipfile

NAME="african-wordnet"
CODES={"english":"en","eng":"en","isindebele":"nr","southern ndebele":"nr","ndebele":"nr","nbl":"nr",
       "isixhosa":"xh","xhosa":"xh","xho":"xh","isizulu":"zu","zulu":"zu","zul":"zu",
       "sepedi":"nso","northern sotho":"nso","sesotho sa leboa":"nso","sesotho":"st","sotho":"st","sot":"st",
       "setswana":"tn","tswana":"tn","tsn":"tn","siswati":"ss","swati":"ss","ssw":"ss",
       "tshivenda":"ve","venda":"ve","ven":"ve","xitsonga":"ts","tsonga":"ts","tso":"ts"}
LEXICONS={"eng":"en","nbl":"nr","xho":"xh","zul":"zu","nso":"nso","sot":"st",
          "tsn":"tn","ssw":"ss","ven":"ve","tso":"ts"}

def code(language):
    from .translation_reference_db import key
    return CODES.get(key(language),key(language))

def entries(path):
    from .translation_reference_db import key
    with zipfile.ZipFile(path) as archive:
        seen=set()
        for name in archive.namelist():
            if not name.endswith(".xml"):continue
            with archive.open(name) as stream:
                lang="";lexicon="";parent=None
                for event,e in ET.iterparse(stream,events=("start","end")):
                    if event=="start":
                        if e.tag=="Lexicon":
                            lexicon=e.get("id","");lang=LEXICONS.get(lexicon,"")
                            if not lang or lexicon in seen:raise ValueError("Unexpected African Wordnet lexicon")
                            seen.add(lexicon);parent=e
                        continue
                    if e.tag not in {"LexicalEntry","Synset"}:continue
                    ident=e.get("id","")
                    if not lang or not ident.startswith(lexicon+"-"):raise ValueError("Invalid African Wordnet source identifier")
                    if e.tag=="LexicalEntry":
                        lemma=e.find("Lemma")
                        if lemma is None:raise ValueError("Missing African Wordnet lemma")
                        word=lemma.get("writtenForm","")
                        senses=[s.get("synset","") for s in e.findall("Sense")]
                        if any(not s.startswith(lexicon+"-syn-") for s in senses):raise ValueError("Unexpected source synset identifier")
                        detail={"record":"lexical-entry","entry_language":lang,"source_id":ident,
                                "word":word,"part_of_speech":lemma.get("partOfSpeech",""),
                                "synset_ids":senses,"glosses":[],
                                "examples":[x.text for x in e.iter("Example") if x.text and x.text.strip()],
                                "mentions":[("syn:"+s,0) for s in dict.fromkeys(senses)]}
                        aliases={lang+":"+key(word)} if word.strip() else set()
                        yield word or ident,aliases,detail,ET.tostring(e,encoding="utf8")
                    else:
                        detail={"record":"synset","entry_language":lang,"source_id":ident,
                                "part_of_speech":e.get("partOfSpeech",""),
                                "glosses":[x.text for x in e.findall("Definition") if x.text and x.text.strip()],
                                "examples":[x.text for x in e.findall("Example") if x.text and x.text.strip()],
                                "relations":[dict(x.attrib) for x in e.findall("SynsetRelation")]}
                        yield ident,{"id:"+ident},detail,ET.tostring(e,encoding="utf8")
                    if parent is not None:parent.remove(e)
        if seen!=set(LEXICONS):raise ValueError("African Wordnet archive missing lexicons")

def lookup(language,term,root,limit=5):
    from .translation_reference_db import key
    from .translation_reference_classical import _open,sources
    lang=code(language)
    if lang not in LEXICONS.values() or not term.strip() or NAME not in sources():return []
    db=_open(NAME,root)
    if db is None:return []
    out=[];spec=sources()[NAME];cap=max(1,min(limit,15))
    with closing(db):
        for body, in db.execute("SELECT e.gloss FROM forms f JOIN entries e ON e.id=f.id WHERE f.term=? ORDER BY e.id LIMIT ?",(lang+":"+key(term),cap)):
            row=json.loads(body)
            for sid in dict.fromkeys(row["synset_ids"]):
                if len(out)>=cap:return out
                synonyms=[]
                for b, in db.execute("SELECT e.gloss FROM mentions m JOIN entries e ON e.id=m.id WHERE m.term=? ORDER BY e.id LIMIT 30",("syn:"+sid,)):
                    other=json.loads(b)
                    if other["entry_language"]==lang and other["word"].strip() and other["word"]!=row["word"] and other["word"] not in synonyms:synonyms.append(other["word"])
                found=db.execute("SELECT e.gloss FROM forms f JOIN entries e ON e.id=f.id WHERE f.term=? LIMIT 1",("id:"+sid,)).fetchone()
                concept=json.loads(found[0]) if found else {}
                out.append({"language":lang,"word":row["word"],"source_synset":sid,"part_of_speech":row["part_of_speech"],
                            "synonyms":synonyms,"source_examples":row["examples"]+concept.get("examples",[]),
                            "source_definitions":concept.get("glosses",[]),"source_relations":concept.get("relations",[])[:12],
                            "source":spec["citation"],"license":spec["license"],"alignment":"same-language only"})
    return out

def hint(language,text,root,max_chars=1000,category="synonyms"):
    if code(language) not in LEXICONS.values() or max_chars<250:return ""
    prefix=" Local African Wordnet same-language sense candidates, not a verified bilingual translation: "
    terms=[text.strip(),*re.findall(r"[^\W\d_]+",text[:400],re.UNICODE)]
    rows=[]
    for term in dict.fromkeys(terms):
        for row in lookup(language,term,root,4):
            if category=="synonyms" and not row["synonyms"]:continue
            if category=="senses" and not (row["synonyms"] or row["source_definitions"] or row["source_examples"]):continue
            row.pop("source_relations",None)
            if len(prefix+json.dumps(rows+[row],ensure_ascii=False,separators=(",",":")))>max_chars:continue
            rows.append(row)
        if len(rows)>=4:break
    return prefix+json.dumps(rows,ensure_ascii=False,separators=(",",":"))+" " if rows else ""
