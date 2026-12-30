"""Publisher-attested Egyptian sentence and token evidence (AES, CC BY-SA 4.0).

Read full published records. Missing writing/translation is not reconstructed,
and attestations do not prove a novel sentence has the same meaning.
"""
from contextlib import closing
import html
import json
import unicodedata
import zlib

NAME = "aes-egyptian-context"
LANGS = {"egy", "egyptian", "ancient egyptian", "middle egyptian", "late egyptian"}

def _exact(text):
    return unicodedata.normalize("NFC", text).strip()

def _forms(token):
    # MdC is case-sensitive: A and a describe different consonants.
    for field in ("written_form", "lemma_form", "mdc", "hiero", "lemmaID", "_id"):
        value = token.get(field, "")
        if isinstance(value, str) and value.strip():
            yield field, _exact(value)
    # The publisher only encodes complete hieroglyphic writing in this field.
    # The inventory itself is not a complete ordered sign sequence.
    value = html.unescape(token.get("hiero_unicode", ""))
    if value.strip():
        yield "hiero_unicode", _exact(value)

def entries(path):
    with path.open(encoding="utf-8-sig") as f:
        data = json.load(f)
    for ident, sentence in data.items():
        tokens = sentence["token"]
        indexed = {}
        for i, token in enumerate(tokens):
            for field, form in _forms(token):
                indexed.setdefault("aes:" + field + ":" + form, i)
        indexed["aes:sentence:" + ident] = 0
        detail = {
            "glosses": [], "context_only": True, "entry_language": "egy",
            "sentence_id": ident, "token_count": len(tokens),
            "complete_hieroglyph_tokens": sum(bool(x.get("hiero_unicode")) for x in tokens),
            "has_editor_translation": bool(sentence.get("sentence_translation")),
            "mentions": list(indexed.items()),
        }
        # Preserve all publisher fields, including damaged text and missing values.
        yield ident, set(), detail, json.dumps(sentence, ensure_ascii=False, separators=(",", ":")).encode("utf-8")

def lookup(term, root, *, limit=6, exclude_sentence=None):
    from .translation_reference_classical import _open, sources
    spec = sources().get(NAME)
    if not spec or not isinstance(term, str) or not 0 < len(term) <= 512:
        return []
    db = _open(NAME, root)
    if db is None:
        return []
    term = _exact(html.unescape(term))
    cap = max(1, min(20, limit))
    fields = ("written_form", "lemma_form", "mdc", "hiero", "hiero_unicode", "lemmaID", "_id", "sentence")
    results, seen = [], set()
    with closing(db):
        for field in fields:
            query = "aes:" + field + ":" + term
            for file, ident, raw in db.execute(
                "SELECT e.file,e.head,e.raw FROM mentions m JOIN entries e ON e.id=m.id "
                "WHERE m.term=? ORDER BY m.rank,e.id LIMIT ?", (query, cap + 20)
            ):
                if ident in seen or ident == exclude_sentence:
                    continue
                seen.add(ident)
                record = json.loads(zlib.decompress(raw))
                matches = [dict(t) for t in record["token"] if any(f == field and v == term for f,v in _forms(t))]
                results.append({"sentence_id": ident, "file": file, "source": spec["citation"],
                                "license": spec["license"], "revision": spec["revision"],
                                "match_field": field, "matched_tokens": matches, "record": record})
                if len(results) >= cap:
                    return results
    return results

def hint(language, text, root, max_chars=1100):
    if language.casefold().strip() not in LANGS or max_chars < 350:
        return ""
    # Full-form matches first, then exact tokens including internal Egyptological
    # punctuation. Avoid an arbitrary case-folded or accent-stripped match.
    terms = list(dict.fromkeys([text.strip(), *text.split()]))[:24]
    prefix = (" AES published Egyptian contextual attestations (CC BY-SA 4.0; "
              "editor's translation in source language, not an English gloss or verified translation of new text): ")
    packed, seen, texts = [], set(), set()
    query = {_exact(t) for t in text.split()}
    candidates = []
    for term in terms:
        for hit in lookup(term, root, limit=8):
            sent = hit["record"]
            if hit["sentence_id"] in seen or not hit["matched_tokens"]:
                continue
            seen.add(hit["sentence_id"])
            transcription = " ".join(t.get("written_form", "") for t in sent["token"])
            # Exact full-sentence retrieval is not an independent unseen example.
            if _exact(transcription) == _exact(text):
                continue
            actual = {_exact(t.get("written_form","")) for t in sent["token"]}
            score = len(actual & query) / max(1, len(actual | query))
            matched = hit["matched_tokens"][0]
            row = {"id": hit["sentence_id"], "editor": sent.get("owner"),
                   "source_text_id": sent.get("text"), "date": sent.get("date"),
                   "match": {k: matched[k] for k in ("written_form","lemma_form","lemmaID","cotext_translation","pos","morphology","inflection","genus","numerus","name") if k in matched},
                   "attested_transcription_excerpt": transcription[:220], "editor_translation_excerpt": sent.get("sentence_translation","")[:220]}
            candidates.append((score,row))
    def fits(row):
        return len(prefix + json.dumps(packed+[row], ensure_ascii=False,separators=(",", ":"))) <= max_chars
    for _, row in sorted(candidates,key=lambda x:-x[0]):
        if row["source_text_id"] in texts:
            continue
        if not fits(row):
            row["attested_transcription_excerpt"]=row["attested_transcription_excerpt"][:100]
            row["editor_translation_excerpt"]=row["editor_translation_excerpt"][:100]
        if fits(row):
            packed.append(row); texts.add(row["source_text_id"])
        if len(packed) == 4: break
    return prefix + json.dumps(packed, ensure_ascii=False,separators=(",", ":")) + " " if packed else ""
