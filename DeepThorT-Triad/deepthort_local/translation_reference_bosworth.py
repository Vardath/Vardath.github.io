"""Charles University's full 2021 Bosworth–Toller export, CC BY 4.0.

Historical dictionary evidence, not a validated Modern English translation.
All rows remain archived; records marked deleted by the publisher must not
be retrieved as active entries. The editorial checked flag is not proof of
semantic accuracy. The source includes Latin and other languages.
"""
import csv
import re
import xml.etree.ElementTree as ET

NAME = "bosworth-toller-2021"
FILENAME = "bosworth_entries_export.csv"
URL = "https://lindat.mff.cuni.cz/repository/server/api/core/bitstreams/3010b742-b2c4-4152-870a-716ce1652e7c/content"

def source_url(rel):
    if rel != FILENAME:
        raise ValueError("Unknown Bosworth–Toller source")
    return URL

def _text(node):
    return " ".join("".join(node.itertext()).split())

def _unique(values):
    return list(dict.fromkeys(x for x in values if x))

def entries(path):
    from .translation_reference_classical import _bare
    csv.field_size_limit(max(csv.field_size_limit(), 16*1024*1024))
    seen = set()
    with path.open(encoding="utf-8", newline="") as f:
        rows = csv.DictReader(f, delimiter=";", strict=True)
        if rows.fieldnames != ["id", "headword", "body"]:
            raise ValueError("Unexpected Bosworth–Toller CSV schema")
        for row in rows:
            ident, head, body = row["id"], row["headword"], row["body"]
            if None in row or not isinstance(ident,str) or not re.fullmatch(r"[0-9]+",ident) or ident in seen or not head.strip():
                raise ValueError("Invalid Bosworth–Toller source record")
            seen.add(ident)
            if re.search(r"<!\s*(?:DOCTYPE|ENTITY)",body,re.I):
                raise ValueError("Unexpected Bosworth–Toller XML declaration")
            entry = ET.fromstring(body)
            if entry.tag!="entry" or not entry.get("id","").isdigit() or int(entry.get("id"))!=int(ident) or entry.get("delete") not in {"0","1"}:
                raise ValueError("Invalid Bosworth–Toller entry identity")
            deleted=entry.get("delete")=="1"
            checked=entry.findtext("checked","").strip()
            if checked not in {"0","1"}:
                raise ValueError("Invalid Bosworth–Toller check marker")
            definitions=[_text(x) for x in entry.iter("def") if _text(x)]
            equivalents={}
            for element in entry.iter("equiv"):
                lang=(element.get("lang") or "unspecified").strip().casefold()
                value=_text(element)
                if value:
                    equivalents.setdefault(lang,[]).append(value)
            equivalents={k:_unique(v) for k,v in equivalents.items()}
            glosses=_unique([*equivalents.get("eng",[]), *("[Historical definition text; may include other languages] "+d for d in definitions)])
            forms=_unique([head,*(_text(x) for x in entry.findall("form/orth")),*(_text(x) for x in entry.findall("form/search"))])
            aliases=set(forms)
            aliases|={_bare(x) for x in forms}
            # Morphological variants are explicitly labeled in returned evidence.
            # Do not expand a suffix or a cross-reference into a headword.
            grammar=_unique([*(_text(x) for x in entry.findall("gramGrp")),*(_text(x) for x in entry.iter("grammar"))])
            etymologies=_unique(_text(x) for x in entry.iter("etym"))
            examples=[]
            for ex in entry.iter("ex"):
                source=_unique(_text(x) for x in ex.iter("oe"))
                translations=[{"language":(x.get("lang") or "unspecified").strip(),"text":_text(x)} for x in ex.iter("trans") if _text(x)]
                refs=_unique(_text(x) for x in ex.iter("references"))
                if source or translations:
                    examples.append({"source":source,"translations":translations,"references":refs})
            refs=_unique(x.get("href","") for x in entry.iter("a") if (x.get("href") or "").isdigit())
            detail={"entry_language":"ang","entry_id":ident,"editor_checked":checked=="1","publisher_deleted":deleted,
                    "glosses":glosses,"definitions_present":bool(definitions),"grammar":grammar,"etymologies":etymologies,
                    "source_forms":forms,"equivalents_by_source_language":equivalents,"attested_examples":examples,
                    "cross_reference_ids":refs,"source_entry":"https://bosworthtoller.com/"+ident}
            yield head, set() if deleted else aliases, detail, body.encode("utf-8")
