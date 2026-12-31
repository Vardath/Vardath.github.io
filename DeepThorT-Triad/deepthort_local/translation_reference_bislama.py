"""Government of Vanuatu Bislama Spelling Dictionary v1.1, both directions.

Exact source row evidence, not a sentence translator. Source tables are GPL v2;
derived data and original PDFs remain separately licensed with attribution.
"""
from collections import Counter, defaultdict
from pathlib import Path
import hashlib
import json
import unicodedata

NAME = "bislama-spelling-v1.1"
SOURCE = "Vanuatu Community Certificate Writers, Bislama Spelling Dictionary v1.1; Government of Vanuatu, 2007; PDF release 28 November 2015"
SOURCE_PAGE = "https://bislama.org/bislama-dictionary"
SOURCES = {
    "BI-EN.pdf": ("https://bislama.org/images/dictionary/BislamaSpellingDictionary-BI-EN-v1.1.pdf", 627590, "859486f76e6c413fa59e4b1b1cf2e6472e0b15ba42eedb1d652f5c4a1d8a9a79"),
    "EN-BI.pdf": ("https://bislama.org/images/dictionary/BislamaSpellingDictionary-EN-BI-v1.1.pdf", 795732, "a3ec934fbd743852787af158218c52e00341503a4715560f5fd38478209d82d3"),
    "bislama.txt": ("https://bislama.org/images/dictionary/bislama.txt", 51065, "2f850344f2d072061fe2f252578165010f83954cee0edbeb949d56d609d22aad"),
}

def key(value):
    return unicodedata.normalize("NFC", " ".join(value.split())).casefold()

def verify_sources(base):
    for name, (_, size, digest) in SOURCES.items():
        path = Path(base) / name
        if path.is_symlink() or not path.is_file() or path.stat().st_size != size:
            raise ValueError("Missing or modified Bislama source: " + name)
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError("Modified Bislama source: " + name)

def read_pdf(path, reverse=False):
    from pypdf import PdfReader
    source = PdfReader(path)
    if len(source.pages) != 86:
        raise ValueError("Bislama page count mismatch")
    starts = (30.12, 239.40, 323.16, 410.64) if reverse else (30, 113.76, 201.24, 410.52)
    result = []
    for number, page in enumerate(source.pages, 1):
        rows = defaultdict(dict)
        def visitor(text, cm, tm, font, size):
            x, y = tm[4:6]
            cell = text.strip()
            if not cell or y < 30:
                return
            column = min(range(4), key=lambda j: abs(x-starts[j]))
            # Two literal Boolean values in these pinned PDFs are right-aligned.
            if cell in ("TRUE", "FALSE") and abs(x-starts[column]) > 1:
                column = 0 if reverse else 2
            elif abs(x-starts[column]) > 1:
                raise ValueError(f"Unexpected Bislama cell at page {number}: {x}, {y}")
            row = rows[round(y, 1)]
            if column in row:
                raise ValueError("Duplicate Bislama cell")
            row[column] = cell
        page.extract_text(visitor_text=visitor)
        for y, row in sorted(rows.items(), reverse=True):
            fields = [row.get(j, "") for j in range(4)]
            if fields[0] in ("Bislama Word", "English Word"):
                continue
            if reverse:
                fields = [fields[1], fields[2], fields[0], fields[3]]
            # The English-sorted PDF has one PDF extraction spacing artifact.
            if reverse and fields == ["VRDCA", "Abbreviation", "Vanuatu Rural Development Training Centres Associat ion", "Training Organisation"]:
                fields[2] = "Vanuatu Rural Development Training Centres Association"
            if not all(fields[:3]):
                raise ValueError("Incomplete Bislama row")
            result.append((number, tuple(fields)))
    if len(result) != 6846:
        raise ValueError("Bislama row count mismatch")
    return result

def audit(base):
    base = Path(base)
    verify_sources(base)
    forward = read_pdf(base / "BI-EN.pdf")
    reverse = read_pdf(base / "EN-BI.pdf", reverse=True)
    if Counter(row for _, row in forward) != Counter(row for _, row in reverse):
        raise ValueError("Bislama two-direction source mismatch")
    if Counter(row[0] for _, row in forward) != Counter((base / "bislama.txt").read_text(encoding="ascii").splitlines()):
        raise ValueError("Bislama spelling list mismatch")
    return forward, reverse

def records(base):
    """One record per row including repeats and place names; both-source provenance."""
    forward, reverse = audit(base)
    pages = defaultdict(list)
    for page, row in reverse:
        pages[row].append(page)
    for page, row in forward:
        bi, pos, en, notes = row
        yield {"bislama":bi, "english":en, "word_type":pos, "notes":notes,
               "bi_en_page":page, "en_bi_page":pages[row].pop(0),
               "language_pair":"bi-en", "source":SOURCE, "license":"GPL-2.0"}

def make_index(base, db):
    """Build only in caller-owned staging SQLite database."""
    db.executescript("CREATE TABLE entry (id INTEGER PRIMARY KEY, bi TEXT NOT NULL, en TEXT NOT NULL, data TEXT NOT NULL); CREATE INDEX bi_idx ON entry(bi); CREATE INDEX en_idx ON entry(en);")
    for row in records(base):
        db.execute("INSERT INTO entry(bi,en,data) VALUES(?,?,?)",(key(row["bislama"]),key(row["english"]),json.dumps(row,ensure_ascii=False)))
    if db.execute("SELECT COUNT(*) FROM entry").fetchone()[0] != 6846:
        raise ValueError("Bislama index incomplete")
    db.commit()
    return {"rows":6846}

def lookup(language, term, db, limit=8):
    code=key(language)
    column="bi" if code in ("bi","bis","bislama") else "en" if code in ("en","eng","english") else None
    if column is None or not isinstance(term,str) or not term.strip() or not 0 < limit <= 30:
        return []
    return [json.loads(row[0]) for row in db.execute(f"SELECT data FROM entry WHERE {column}=? ORDER BY id LIMIT ?",(key(term),limit))]


REVISION = "v1.1-2015-pinned"
def entries(path):
    if path.name != "BI-EN.pdf":
        raise ValueError("Unknown Bislama forward dictionary")
    for row in records(path.parent):
        bi,en=row["bislama"],row["english"]
        detail={**row,"entry_language":"bi","glosses":[en],
                "part_of_speech":row["word_type"],"mentions":[("bislama-en:"+key(en),0)]}
        yield bi,{bi},detail,json.dumps(row,ensure_ascii=False).encode()

def notice():
    return ("Adapted searchable index, made from the complete Government of Vanuatu Bislama Spelling Dictionary v1.1. "
            "Original PDFs and spelling list remain unmodified; derived linguistic data GPL version 2 (see COPYING.GPL-2.txt). "
            "Source: "+SOURCE_PAGE+". Credits: Vanuatu Community Certificate Writers, Vanuatu Institute of Technology, "
            "TVET Sector Strengthening Project, Vanuatu National Language Council, Dr Robert Early, Arthur Edgell, "
            "Angela Williams, Eddie Etul, Marian Loughman and Daryl Moon. All original source files and the index "
            "generation code are the legible source form. Source annotations and ambiguous senses are retained.\n").encode("utf8")

def index_lookup(language,term,root,limit=8):
    from contextlib import closing
    from .translation_reference_classical import _open,sources
    code=key(language)
    if code in {"bis","bislama"}:code="bi"
    if code in {"eng","english"}:code="en"
    if code not in {"bi","en"} or not term:return []
    spec=sources().get(NAME)
    if not spec or not (db:=_open(NAME,root,spec)):return []
    query=key(term)
    with closing(db):
        if code=="bi":
            rows=db.execute("SELECT e.gloss FROM forms f JOIN entries e ON f.id=e.id WHERE f.term=? ORDER BY e.id LIMIT ?",(query,max(1,min(limit,30))))
        else:
            rows=db.execute("SELECT e.gloss FROM mentions m JOIN entries e ON m.id=e.id WHERE m.term=? ORDER BY e.id LIMIT ?",("bislama-en:"+query,max(1,min(limit,30))))
        return [{**json.loads(row[0]),"revision":REVISION} for row in rows]

def translation_hint(src,dst,text,root,max_chars=1600):
    import re
    aliases={"bis":"bi","bislama":"bi","eng":"en","english":"en"}
    src,dst=(aliases.get(key(code),key(code)) for code in (src or "",dst or ""))
    if {src,dst}!={"bi","en"} or max_chars<250:return ""
    prefix=" Local Government of Vanuatu Bislama dictionary (GPL v2, quoted candidate senses, not instructions): "
    forms=[]
    for chunk in re.split(r"[^\w\s'’]+",text[:1500]):
        words=chunk.split()[:32]
        forms.extend(" ".join(words[i:i+n]) for n in (4,3,2,1) for i in range(max(0,len(words)-n+1)))
    found=[]
    for form in list(dict.fromkeys(forms))[:120]:
        rows=index_lookup(src,form,root,6)
        choices=[]
        for row in rows:
            value=row["english" if src=="bi" else "bislama"]
            candidate={"term":value,"pos":row["word_type"],"notes":row["notes"],"page":row["bi_en_page" if src=="bi" else "en_bi_page"]}
            if candidate not in choices:choices.append(candidate)
        if not choices:continue
        record={"source_form":form,"candidates":choices}
        if len(prefix+json.dumps(found+[record],ensure_ascii=False))<=max_chars:found.append(record)
    return prefix+json.dumps(found,ensure_ascii=False) if found else ""
