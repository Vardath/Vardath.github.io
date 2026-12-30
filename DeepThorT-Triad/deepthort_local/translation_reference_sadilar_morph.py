"""Complete source-scoped NCHLT lemma, morphology and POS annotations.

Original train/test partitions and document-line markers are retained. The
annotations describe attested tokens, never automatic parses of new sentences.
"""
from contextlib import closing
import json
import re
import sqlite3
import unicodedata

from .translation_reference_db import ROOT, key

_CODES={"zul":"zu","xho":"xh","nbl":"nr","nde":"nr","ssw":"ss","sot":"st","tsn":"tn","ven":"ve","tso":"ts"}
_LOCALES={"isizulu":"zu","zulu":"zu","isixhosa":"xh","xhosa":"xh","isindebele":"nr","south ndebele":"nr","siswati":"ss","swati":"ss","sepedi":"nso","northern sotho":"nso","sesotho":"st","southern sotho":"st","setswana":"tn","tswana":"tn","tshivenda":"ve","tshivenḓa":"ve","venda":"ve","xitsonga":"ts","tsonga":"ts"}
_LANGS=set(_LOCALES.values())


def code(language):
    label=str(language).strip().casefold()
    return _LOCALES.get(label,_CODES.get(label,label))


def entries(path):
    partition="train" if "_TRAIN." in path.name else "test" if "_TEST." in path.name else None
    if partition is None:raise ValueError("Unknown NCHLT data partition")
    document=None;marker_seen=False
    for line,raw in enumerate(path.read_text(encoding="utf-8-sig").splitlines(),1):
        s=raw.strip()
        if not s:continue
        marker=re.fullmatch(r"<LINE\s+(\d+)>",s)
        if marker:
            document=marker[1];marker_seen=True;continue
        if s=="<LINE >":
            document=None;marker_seen=True;continue # publisher omitted the document-line identifier
        fields=raw.strip("\r\n").split("\t")
        if not marker_seen:raise ValueError("Missing NCHLT document marker")
        if len(fields)!=4:
            yield fields[0],set(),{"form":fields[0],"partition":partition,"document_line":document,"source_line":line,"grammar_only":True,"usable":False,"malformed_fields":len(fields)},raw.encode("utf8")
            continue
        form,lemma,morph,pos=fields
        data={"form":form,"lemma":lemma,"morphological_analysis":morph,"pos":pos,"partition":partition,"document_line":document,"source_line":line,"grammar_only":True,"usable":bool(form.strip() and lemma.strip() and morph.strip() and pos.strip())}
        yield form,{form} if data["usable"] else set(),data,raw.encode("utf8")


def lookup(language,term,root=ROOT,limit=5,include_test=True):
    from .translation_reference_classical import _open
    lang=code(language)
    if lang not in _LANGS or not isinstance(term,str) or not key(term):return []
    db=_open("sadilar-morph-"+lang,root)
    if db is None:return []
    try:
        with closing(db):
            query="""SELECT MIN(e.id),e.file,e.gloss FROM entries e JOIN forms f ON f.id=e.id WHERE f.term=?
                AND json_extract(e.gloss,'$.usable')=1 AND (? OR json_extract(e.gloss,'$.partition')='train')
                GROUP BY json_extract(e.gloss,'$.lemma'),json_extract(e.gloss,'$.morphological_analysis'),json_extract(e.gloss,'$.pos')
                ORDER BY COUNT(*) DESC,MIN(e.id) LIMIT ?"""
            rows=db.execute(query,(key(term),bool(include_test),max(0,min(limit,20)))).fetchall()
            return [{**json.loads(gloss),"file":file,"source":"CTexT/SADiLaR NCHLT 2026-03-31","license":"CC BY 4.0"} for _,file,gloss in rows]
    except (sqlite3.Error,ValueError):return []


def _tokens(text):
    word=""
    for char in unicodedata.normalize("NFC",text):
        if unicodedata.category(char)[0] in "LM" or char in {"'","’","-"}:word+=char
        elif word:
            yield word;word=""
    if word:yield word


def hint(language,text,root=ROOT,max_chars=750):
    lang=code(language)
    if lang not in _LANGS or max_chars<120:return ""
    prefix=" Local CTexT/SADiLaR NCHLT 2026-03-31 train "+lang+" (CC BY 4.0; attested morphology candidates, not sentence parses or meanings): "
    result=[]
    for word in list(dict.fromkeys(_tokens(text[:1200])))[:30]:
        if len(word)<2:continue
        rows=lookup(lang,word,root,limit=3,include_test=False)
        if not rows:continue
        candidates=[{"lemma":r["lemma"],"morph":r["morphological_analysis"],"pos":r["pos"],"line":r["source_line"]} for r in rows]
        row={"form":word,"candidates":candidates}
        if len(prefix+json.dumps(result+[row],ensure_ascii=False,separators=(",",":")))>max_chars:
            row["candidates"]=candidates[:1]
        if len(prefix+json.dumps(result+[row],ensure_ascii=False,separators=(",",":")))<=max_chars:result.append(row)
        if len(result)>=5:break
    return prefix+json.dumps(result,ensure_ascii=False,separators=(",",":"))+" " if result else ""
