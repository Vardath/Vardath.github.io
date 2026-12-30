"""Attested Tapanta Abaza corpus annotations (Russian glosses, not English definitions).

The corpus includes code-switching and repeated token-level rows; preserve all
published rows, and retrieve only annotated forms as contextual evidence.
"""
from contextlib import closing
import csv
import json
from .translation_reference_db import ROOT, key

NAME = "spoken-abaza-tapanta"
FILENAME = "data_oral_abaza_corpus.csv"
COLUMNS = ("filename","time_start","time_end","speaker","sentence_id","text","translation",
           "word_forms","morphonology","gloss","language","dataset_creator","dataset_provider")

def entries(path):
    if path.name != FILENAME:
        raise ValueError("Unknown Abaza corpus file")
    with path.open(encoding="utf-8-sig",newline="") as f:
        rows=csv.DictReader(f)
        if tuple(rows.fieldnames or ())!=COLUMNS:
            raise ValueError("Unexpected Abaza corpus header")
        for index,row in enumerate(rows,1):
            if row.get("language")!="abaz1241" or set(row)!=set(COLUMNS) or any(v is None for v in row.values()):
                raise ValueError("Unexpected Abaza corpus record")
            form=row["word_forms"].strip()
            usable=(any(c.isalpha() for c in form) and
                    all(row[k].strip() not in {"","NA"} for k in ("gloss","morphonology")))
            detail={"entry_language":"abq","dialect":"Tapanta","source_row":index,
                    "source_gloss":row["gloss"],"gloss_language":"ru","morphonology":row["morphonology"],
                    "source_sentence":row["text"],"source_sentence_translation":row["translation"],
                    "usable":usable,"sentence_id":row["filename"]+":"+row["sentence_id"],
                    "glosses":[],"annotation_note":"Annotated corpus token; source may contain code switching. Russian gloss, not an English definition."}
            yield form,{form} if usable else set(),detail,json.dumps(row,ensure_ascii=False).encode()

def lookup(term,root=ROOT,limit=4):
    from .translation_reference_classical import _open, sources
    spec=sources().get(NAME)
    if not spec or not (db:=_open(NAME,root,spec)):return []
    with closing(db):
        rows=db.execute("SELECT DISTINCT e.head,e.gloss FROM forms f JOIN entries e ON f.id=e.id WHERE f.term=? LIMIT ?",(key(term),max(1,min(limit,12))))
        return [{"form":head,**json.loads(data),"source":spec["citation"],"license":spec["license"],"revision":spec["revision"]} for head,data in rows]

def hint(code,text,root=ROOT,max_chars=1200):
    if key(code) not in {"abq","abaza","tapanta abaza"} or max_chars<250:return ""
    prefix=" Local attested Tapanta Abaza corpus evidence (Russian annotations; code-switching possible, not an authoritative translation): "
    terms=list(dict.fromkeys(x.strip(".,!?;:()[]\u201c\u201d") for x in text.split()))
    found=[]
    for term in terms[:30]:
        for row in lookup(term,root,2):
            record={k:row[k] for k in ("form","source_gloss","gloss_language","morphonology","source_row","source","license")}
            candidate=prefix+json.dumps(found+[record],ensure_ascii=False,separators=(",",":"))
            if len(candidate)>max_chars:continue
            if record not in found:found.append(record)
    return prefix+json.dumps(found,ensure_ascii=False,separators=(",",":")) if found else ""
