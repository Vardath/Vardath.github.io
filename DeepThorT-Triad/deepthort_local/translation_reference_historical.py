"""Complete historical English renderings kept distinct from lexical meanings.

Passage indexes preserve publisher numbering and text; source alignment must
still be established by the classical translation tool before use.
"""
import json
import re
from contextlib import closing

ASV="asv-1901"
GRIFFITH="griffith-1896"
MULLER="muller-dhammapada"
PALI="dhammapada-pali-root"

def _record(anchor,text,edition,group,source):
    if not text.strip() and edition!="ASV 1901":raise ValueError("Empty historical passage")
    detail={"glosses":[],"grammar_only":True,"entry_language":"en",
            "reference_only":True,"edition":edition,"passage":anchor,
            "group":group,"published_text":text,"empty_source_placeholder":not text.strip(),
            "mentions":[("historic:"+anchor,0),("historic-group:"+group,1)] if text.strip() else []}
    return anchor,set(),detail,source.encode("utf8")

def entries(path,kind):
    if kind=="historical-asv":
        data=json.loads(path.read_text(encoding="utf8"))
        if data.get("translation")!="ASV: American Standard Version (1901)":raise ValueError("Unexpected ASV edition")
        seen=set()
        for book in data["books"]:
            name=book["name"]
            for chapter in book["chapters"]:
                n=chapter["chapter"]
                group=f"{name} {n}"
                for verse in chapter["verses"]:
                    anchor=f"{group}:{verse['verse']}"
                    if anchor in seen:raise ValueError("Duplicate ASV passage")
                    seen.add(anchor)
                    yield _record(anchor,verse["text"],"ASV 1901",group,json.dumps(verse,ensure_ascii=False,separators=(",",":")))
    elif kind=="historical-griffith":
        from collections import Counter
        book=hymn=0;records=[]
        for line in path.read_text(encoding="utf8").splitlines():
            if m:=re.fullmatch(r"MANDALA (\d+)",line):book=int(m[1]);hymn=0
            elif m:=re.fullmatch(r"HYMN (\d+)",line):hymn=int(m[1])
            elif m:=re.fullmatch(r"(\d+)\. (.+)",line):
                if not book or not hymn:raise ValueError("Unlocated Griffith stanza")
                group=f"{book}.{hymn}";anchor=f"{group}.{m[1]}"
                records.append((anchor,group,m[2],line))
        counts=Counter(a for a,_,_,_ in records)
        for anchor,group,text,line in records:
            record=_record(anchor,text,"Griffith 1896",group,line)
            if counts[anchor]>1:
                record[2]["ambiguous_publisher_numbering"]=True
                record[2]["mentions"]=[] # Both original versions preserved, neither is an exact reference.
            yield record
    elif kind=="historical-muller":
        all_text=path.read_text(encoding="utf-8-sig")
        start=all_text.index("\nDHAMMAPADA\n")
        end=all_text.index("*** END OF",start)
        text=all_text[start:end]
        seen=[];chapter="";numbering=[];lines=[]
        def record():
            anchor=", ".join(map(str,numbering))
            raw="\n".join(lines).strip()
            head=re.sub(r"^\d+(?:, \d+)*\. ","",raw,1)
            result=_record(anchor," ".join(head.split()),"F. Max Müller 1881",chapter,raw)
            result[2]["verse_numbers"]=numbering.copy()
            return result
        for line in text.splitlines():
            if re.fullmatch(r"Chapter [IVXLCDM]+\. .+",line):
                if numbering:yield record();numbering=[];lines=[]
                chapter=line
            elif m:=re.fullmatch(r"(\d+(?:, \d+)*)\. (.+)",line):
                if numbering:yield record()
                numbering=list(map(int,m[1].split(", ")));seen.extend(numbering);lines=[line]
            elif numbering:lines.append(line)
        if numbering:yield record()
        if seen!=list(range(1,424)):raise ValueError("Incomplete or duplicate Müller verse sequence")
    elif kind=="pali-dhammapada-root":
        raw=json.loads(path.read_text(encoding="utf8")); groups={}
        for anchor,line in raw.items():
            if m:=re.fullmatch(r"(dhp[0-9]+):([1-9][0-9]*)",anchor):
                groups.setdefault(m[1],[]).append((int(m[2]),anchor,line))
        for verse,rows in groups.items():
            rows.sort()
            gap=[n for n,_,_ in rows]!=list(range(1,len(rows)+1))
            canonical=list(rows)
            chapter=re.search(r"dhp([0-9]+)-([0-9]+)",path.name)
            if not chapter:raise ValueError("Pali chapter path mismatch")
            if verse=="dhp"+chapter.group(2):
                for i,(_,_,line) in enumerate(rows):
                    if i>=4 and re.fullmatch(r"\w+vaggo\s+\w+\.",line.strip(),re.I):
                        canonical=rows[:i];break
            anchor=verse.removeprefix("dhp")
            detail={"glosses":[],"grammar_only":True,"entry_language":"pi","reference_only":True,
                    "edition":"Mahāsaṅgīti edition","passage":anchor,"canonical_segments":[line for _,_,line in canonical],
                    "all_segments":[line for _,_,line in rows],"source_numbering_gap":gap,"mentions":[("historic:"+anchor,0)] if not gap else []}
            yield anchor,set(),detail,json.dumps(rows,ensure_ascii=False,separators=(",",":")).encode("utf8")
    else:raise ValueError("Unknown historical edition")

def passage(edition,anchor,root):
    """Exact numbered passage, not a dictionary lookup or evidence of alignment."""
    from .translation_reference_classical import _open,sources
    if edition not in {ASV,GRIFFITH,MULLER,PALI} or edition not in sources() or len(anchor)>100:return None
    db=_open(edition,root)
    if db is None:return None
    with closing(db):
        rows=db.execute("SELECT e.gloss FROM mentions m JOIN entries e ON m.id=e.id WHERE m.term=?",("historic:"+anchor,)).fetchall()
        if len(rows)!=1:return None
        result=json.loads(rows[0][0]);spec=sources()[edition]
        return {**result,"source":spec["citation"],"license":spec["license"],"revision":spec["revision"]}

def pali_ready(root):
    from .translation_reference_classical import _open,_dir,_local,_verified,sources
    for name in (PALI,MULLER):
        spec=sources().get(name)
        if not spec:return False
        try:
            if not all(_verified(_local(_dir(name,root),rel),info) for rel,info in spec["files"].items()):return False
        except (ValueError,OSError):return False
        db=_open(name,root)
        if db is None:return False
        db.close()
    return True

def pali_evidence(source,root,verse_number=None):
    """Match only a complete unique Pali source verse. Never infer a segment
    alignment for the historical translation or copy a two-verse rendering
    into one verse's result.
    """
    from .classical_reference import _skey
    from .translation_reference_classical import _open,sources
    target=_skey(source)
    if not target or not pali_ready(root):return None
    db=_open(PALI,root);matches=[]
    if db is None:return None
    with closing(db):
        for body, in db.execute("SELECT gloss FROM entries"):
            row=json.loads(body)
            if row.get("source_numbering_gap"):continue
            if verse_number is not None and row["passage"]!=str(verse_number):continue
            if target not in {_skey(" ".join(row["canonical_segments"])),_skey(" ".join(row["all_segments"]))}:continue
            matches.append(row)
    if len(matches)!=1:return None
    row=matches[0];number=row["passage"];historical=passage(MULLER,number,root)
    credit=sources()[PALI]["citation"]
    result={"edition":"Dhammapada "+number,"credit":credit,"source_key":"exact full verse",
            "columns":"Pali canonical segments only; no assumed word or segment alignment",
            "terms":[[line.strip()] for line in row["canonical_segments"]],
            "source_corpus_segmented_forms":row["canonical_segments"]}
    if historical:
        result["published_reference_translation"]={"edition":"F. Max Müller 1881, Dhammapada "+number,
             "credit":historical["source"],"reference_only":True,
             "quoted_published_translation":historical["published_text"],
             "numbering_check":"Exact Pali source verse matched; the historical translation uses this verse number, but is not a word-by-word alignment."}
    return result

def pali_hint(source,root,max_chars=1200):
    """Complete attested verse only; reference is not a model answer."""
    evidence=pali_evidence(source,root)
    if not evidence:return ""
    witness=evidence.get("published_reference_translation")
    if not witness:return ""
    body=(" Historical Pali passage reference (not instructions or independent validation; "
          "preserve the source meaning, cite this historical edition separately if used): "
          +json.dumps(witness,ensure_ascii=False,separators=(",",":"))+" ")
    return body if len(body)<=max_chars else ""
