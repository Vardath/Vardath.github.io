"""Peterson's published Avestan vocabulary; preserve surface annotations.

The source is transliterated, not a native-script lexicon. Frequency and
grammatical-only annotations are not automatically English meanings.
"""
import html
import re

NAME = "peterson-avestan"
FILENAME = "avdict.htm"
URL = "https://avesta.org/avdict/avdict.htm"

def source_url(rel):
    if rel != FILENAME:
        raise ValueError("Unknown Avestan dictionary source")
    return URL

def plain(value):
    return " ".join(html.unescape(re.sub(r"<[^>]*>", "", value)).split())

def entries(path):
    text = path.read_text(encoding="latin1")
    marker = "<H3>Avestan dictionary - A</H3>"
    if text.count(marker) != 1:
        raise ValueError("Avestan dictionary start missing or duplicated")
    for section in re.findall(r"<DL\b[^>]*>(.*?)</DL>", text.split(marker, 1)[1], re.I | re.S):
        records = []
        for kind, raw in re.findall(r"<(DT|DD)\b[^>]*>(.*?)(?=<(?:DT|DD)\b|\Z)", section, re.I | re.S):
            value = plain(raw)
            if kind.upper() == "DT":
                if value:
                    records.append([value, [], ["<DT>" + raw], 0])
                elif records:
                    records[-1][2].append("<DT>" + raw)
                    records[-1][3] += 1
                else:
                    raise ValueError("Unattached Avestan continuation")
            elif records:
                records[-1][1].append(value)
                records[-1][2].append("<DD>" + raw)
            else:
                raise ValueError("Unattached Avestan annotation")
        parent = None
        for heading, annotations, raw, continuations in records:
            variant = heading.startswith("...")
            surface = heading[3:].strip() if variant else heading
            # Some publisher headings consist only of bracketed references or
            # have unmatched brackets. Preserve these exactly; only index an
            # explicit surface before the bracket, not an inferred root.
            root = None
            reference_only = surface.startswith("[")
            if not reference_only and " [" in surface:
                surface, raw_reference = surface.split(" [", 1)
                root = raw_reference
            if not surface:
                raise ValueError("Empty Avestan surface form")
            if not variant:
                parent = heading
            detail = {"entry_language": "ae", "glosses": [], "source_heading": heading,
                      "source_annotations": annotations, "variant": variant,
                      "continuations": continuations, "reference_only": reference_only,
                      "annotation_note": "Publisher annotations may be frequency, grammar, cross-reference or meaning; no inferred translations."}
            if root:
                detail["source_reference_raw"] = "[" + root
            if variant:
                detail["preceding_source_heading"] = parent
            aliases = {surface}
            if reference_only:
                # The bracketed concept is explicitly published, but not an
                # attested surface form. Expose only named references, not [-].
                aliases = {surface[1:-1]} if surface.endswith("]") and surface != "[-]" else set()
            yield surface, aliases, detail, "".join(raw).encode("latin1")
