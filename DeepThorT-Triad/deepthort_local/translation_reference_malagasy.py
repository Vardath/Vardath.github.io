"""Offline PARGRAM Malagasy lexicon retrieval, not an XLE/XFST interpreter.

The source files remain unaltered and separately licensed. The generated index
is an adapted linguistic resource under the publisher's Lesser General Public
License for Linguistic Resources (see the downloaded LICENSE).
"""
from contextlib import closing
import json
import re
from .translation_reference_db import ROOT, key

NAME = "malagasy-pargram"
# Only these templates explicitly attach lexical English labels; other
# predicate names, tags and syntax constraints are not translations.
_GLOSS = re.compile(r"@\((?:HUMAN-CN|INANIM-CN|ANIM-CN|TIME|ADJ|ADJADV|PASSROOT|NONPASSROOT)\s+([A-Za-z][A-Za-z_'-]{0,99})\)")
_ENTRY = re.compile(r"^([^\W\d_]+(?:[-'][^\W\d_]+)*)\s+([!+]?\w+)\s+(XLE|\*)(?=\s|$)", re.UNICODE)
_ROOT = re.compile(r"^([^\W\d_]+(?:[-'][^\W\d_]+)*)\s+", re.UNICODE)
_BRACED = re.compile(r"\{([^{}\s]+)\}")
_FILES = {"malagasy-nouns.txt","malagasy-verbs.txt","malagasy-obliques.txt"}
_LEXICA = {"malagasy-noun-lex.lfg","malagasy-verb-lex.lfg","malagasy-adj-lex.lfg",
           "malagasy-indeclinable-lex.lfg","malagasy-oblique-lex.lfg"}

def _lfg_records(lines):
    block=[]; start=None; head=None; tag=None
    for line_no,line in enumerate(lines,1):
        match=_ENTRY.match(line)
        if match or (line.strip() and not line[0].isspace() and not line.lstrip().startswith(('"','!'))):
            if head is not None:yield head,tag,start,block
            block=[]; start=None; head=None; tag=None
            if match:
                head,tag=match.group(1,2);start=line_no;block=[line]
        elif head is not None:
            if line.strip().startswith('"') and not line[0].isspace():
                yield head,tag,start,block
                block=[]; start=None; head=None; tag=None
            else:block.append(line)
    if head is not None:yield head,tag,start,block

def entries(path):
    name=path.name
    lines=path.read_text(encoding="utf8").splitlines()
    if name in _LEXICA:
        for root,tag,line,block in _lfg_records(lines):
            raw="\n".join(block).rstrip()
            labels=list(dict.fromkeys(m.replace("_"," ") for m in _GLOSS.findall(raw)))
            detail={"entry_language":"mg","source_line":line,"category":tag,
                    "source_labels":labels,"glosses":[], "grammar_only":True,
                    "annotation_note":"Publisher LFG lexical labels, not exhaustive word senses or inflected-form translations."}
            yield root,{root},dict(detail,mentions=[("en:"+key(label),0) for label in labels]),raw.encode()
    elif name in _FILES:
        section=""
        for line_no,raw in enumerate(lines,1):
            line=raw.strip()
            if line.startswith("LEXICON "):
                section=line.split(maxsplit=1)[1];continue
            if line.startswith("!") or ";" not in line:continue
            data,_,comment=line.partition("!")
            m=_BRACED.search(data) if data.startswith("<") else _ROOT.match(data)
            if not m:continue
            root=m.group(1)
            if not re.fullmatch(r"[^\W\d_]+(?:[-'][^\W\d_]+)*",root):continue
            yield root,{root},{"entry_language":"mg","source_line":line_no,"category":section,
                        "source_labels":[],"source_comment":comment.strip(),"morphology":data.strip(),
                        "glosses":[],"grammar_only":True,"annotation_note":"LEXC root spelling and continuation class; comment is not an independently validated translation."},raw.encode()
    else:raise ValueError("Unknown PARGRAM lexical file")

def lookup(term,root=ROOT,limit=6,*,reverse=False):
    from .translation_reference_classical import _open,sources
    spec=sources().get(NAME)
    if not spec or not (db:=_open(NAME,root,spec)):return []
    cap=max(1,min(limit,20))
    with closing(db):
        sql=("SELECT e.head,e.gloss,e.file FROM mentions m JOIN entries e ON m.id=e.id WHERE m.term=? ORDER BY e.id LIMIT ?" if reverse else
             "SELECT e.head,e.gloss,e.file FROM forms f JOIN entries e ON f.id=e.id WHERE f.term=? ORDER BY (e.file LIKE 'grammar/%') DESC,e.id LIMIT ?")
        return [{"form":head,**json.loads(data),"file":file,"source":spec["citation"],"revision":spec["revision"],"license":spec["license"]}
                for head,data,file in db.execute(sql,(("en:" if reverse else "")+key(term),cap))]

def candidates(text,root=ROOT,limit=4,*,reverse=False):
    """Exact simple lexical entries only; no conjectured Malagasy inflection."""
    terms=list(dict.fromkeys(re.findall(r"[^\W\d_]+(?:[-'][^\W\d_]+)*",text,re.UNICODE)))[:48]
    result=[]
    for term in terms:
        if len(term)<3 or (not term.islower() and term!=terms[0]):continue
        for row in lookup(term,root,limit=5,reverse=reverse):
            if not row["source_labels"]:continue
            result.append(("lexical",term,row["form"] if reverse else " / ".join(row["source_labels"]),row["source"],row["revision"],row["license"]))
            if len(result)>=limit:return tuple(result)
    return tuple(result)

def hint(language,text,root=ROOT,max_chars=1200):
    if key(language) not in {"mg","mlg","malagasy"} or max_chars<240:return ""
    prefix=" Local PARGRAM Malagasy published lexical labels and grammar evidence (not full translations): "
    rows=[]
    terms=list(dict.fromkeys(re.findall(r"[^\W\d_]+",text,re.UNICODE)))[:36]
    for term in terms:
        for item in lookup(term,root,limit=2):
            row={k:item[k] for k in ("form","source_line","category","source_labels","file","source","license")}
            if item.get("morphology"):row["morphology"]=item["morphology"][:120]
            if len(prefix+json.dumps(rows+[row],ensure_ascii=False))<=max_chars:rows.append(row)
    return prefix+json.dumps(rows,ensure_ascii=False) if rows else ""

# The pinned Malagasy-English TSV is separate from PARGRAM's mostly
# morphological labels. Query its verified index directly rather than
# allowing unrelated archive entries to masquerade as exact headwords.
_DICTIONARY_PACK = "lex-36b7a730eea191d8361daa902ae5248a770f092f"
def _indexed_glosses(term,root):
    from .translation_reference_db import lookup as dictionary_lookup
    for row in dictionary_lookup("mg",term,root,limit=4,only_pack=_DICTIONARY_PACK):
        body=row.get("data",{})
        if key(row.get("head",""))!=key(term) or body.get("source_format")!="dictionary-gloss":continue
        glosses=[g.strip() for g in body.get("glosses",[]) if isinstance(g,str) and g.strip()]
        if glosses:yield row,glosses

def indexed_lexical_context(text,root=ROOT,limit=4):
    """Bounded exact dictionary senses and attested actor-voice root hypotheses."""
    terms=list(dict.fromkeys(re.findall(r"[^\W\d_]+(?:[-'][^\W\d_]+)*",text,re.UNICODE)))[:36]
    result=[]
    for i,term in enumerate(terms):
        if len(term)<3 or (term!=terms[0] and not term.islower()):continue
        if term.casefold() in {"tsy","ary","izay","ireo","izy","aho","ianao","anareo","isika","izahay","azy","amin","tamin","ny"}:continue
        token=term.casefold()
        # Malagasy active mi-/ni-/hi- may reflect present/past/future.
        # Not every similarly spelled word is a verb: require an indexed
        # verb sense and report the possible root, never a definite analysis.
        for row,glosses in _indexed_glosses(token,root):
            if not any(re.search(r"\b(?:noun|verb|adjective|adverb)\b",g,re.I) for g in glosses):continue
            detail=" / ".join(glosses)[:230]
            result.append((1,("indexed-lexical",term,detail,row["source"],row["revision"],row["license"])))
        # Actor-voice lexical headwords can retain ma-/mi- in the
        # dictionary, with n-/h- in past/future. Preserve the published
        # sense label even when it looks inconsistent, and do not call
        # this a confirmed verb parse.
        if token[:2] in {"na","ha","ni","hi"} and len(token)>=5:
            head="m"+token[1:]
            for row,glosses in _indexed_glosses(head,root):
                detail=("Possible present-form headword "+head+"; published senses: "+" / ".join(glosses))[:260]
                result.append((0,("possible-tense-headword",term,detail,row["source"],row["revision"],row["license"])))
        if token[:2] in {"mi","ni","hi"} and len(token)>=5:
            stem=token[2:]
            for row,glosses in _indexed_glosses(stem,root):
                if not any(re.search(r"\bverb\s*;",g,re.I) for g in glosses):continue
                detail=("Possible actor-voice root "+stem+" ("+{"mi":"present","ni":"past","hi":"future"}[token[:2]]+" morphology); dictionary senses: "+" / ".join(glosses))[:260]
                result.append((0,("possible-actor-root",term,detail,row["source"],row["revision"],row["license"])))
    result.sort(key=lambda item:item[0])
    return tuple(dict.fromkeys(row for _,row in result))[:max(0,min(limit,8))]

_NUMERAL = {"iray":1,"roa":2,"telo":3,"efatra":4,"dimy":5,"enina":6,"fito":7,"valo":8,"sivy":9,"folo":10}
def counted_noun_evidence(text,root=ROOT):
    """Exact single-sense headwords adjacent to a source cardinal.

    This returns evidence for verification only. A dictionary snapshot is
    not exhaustive; compounds, alternatives and irregular pluralization
    must be interpreted rather than blindly replaced.
    """
    if re.search(r'[“”«»"`]|\b(?:teny|dikan|dikany|dika)\b',text,re.I):return ()
    result=[]
    for m in re.finditer(r"(?<![\w'-])([^\W\d_]+)\s+("+"|".join(_NUMERAL)+r")\b",text,re.I):
        form=m[1].casefold()
        if m[1]!=m[1].lower() and m.start()!=0:continue
        rows=list(_indexed_glosses(form,root))
        if len(rows)!=1:continue
        row,glosses=rows[0]
        if len(glosses)!=1:continue
        gloss=re.fullmatch(r"noun;\s*([a-z]{3,32})",glosses[0].strip(),re.I)
        if gloss:result.append((form,_NUMERAL[m[2].casefold()],gloss[1].casefold()))
    return tuple(result)
