"""Pinned 1972 Wolff Cebuano dictionary (publisher's original public-domain notice).

Index explicitly printed headwords and source subentries; the mixed-language
articles and grammatical introduction remain evidence, not generated translations.
"""
from html.parser import HTMLParser
import re
import unicodedata

URL = "https://www.gutenberg.org/files/40074/40074-h/40074-h.htm"
_SECTIONS = re.compile(r'<div\b[^>]*class="div1(?: [^"]*)?"[^>]*>', re.I)
_PARAGRAPHS = re.compile(r'<p\b[^>]*>.*?</p>', re.I | re.S)

class Article(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts = []
        self.bold = []
        self.current = None
        self.sub = 0
    def handle_starttag(self, tag, attrs):
        if tag == "b":
            self.current = [dict(attrs).get("lang"), [], []]
        elif tag == "sub":
            self.sub += 1
    def handle_endtag(self, tag):
        if tag == "b" and self.current is not None:
            lang, head, marker = self.current
            self.bold.append((lang, " ".join("".join(head).split()), "".join(marker)))
            self.current = None
        elif tag == "sub":
            self.sub = max(0, self.sub - 1)
    def handle_data(self, data):
        self.parts.append(data)
        if self.current is not None:
            self.current[2 if self.sub else 1].append(data)

def _sections(source):
    boundaries = list(_SECTIONS.finditer(source))
    for index, match in enumerate(boundaries):
        ident = re.search(r'\bid="([^"]+)"', match.group())
        if ident:
            yield ident.group(1), source[match.end():boundaries[index+1].start() if index+1 < len(boundaries) else len(source)]

def _bare(value):
    return "".join(c for c in unicodedata.normalize("NFD", value) if not unicodedata.combining(c))

def entries(path):
    source = path.read_text(encoding="utf8")
    for section, body in _sections(source):
        if not (section.startswith("letter.") or section == "addenda"):
            continue
        for index, para in enumerate(_PARAGRAPHS.finditer(body), 1):
            raw = para.group()
            article = Article()
            article.feed(raw)
            # The single addendum introduction is not a headword. The source's
            # letter y is a single explicitly printed untagged headword.
            if not re.match(r'<p\b[^>]*>\s*<b\b', raw, re.I):
                if section == "addenda" or re.fullmatch(r'<p>\s*<span class="pagenum">.*?</span>\s*</p>', raw, re.S):
                    continue
                raise ValueError("Unexpected Wolff non-entry paragraph")
            if not article.bold:
                raise ValueError("Missing Wolff entry headword")
            lang, head, homonym = article.bold[0]
            if not head or (lang != "ceb" and not (section == "letter.y" and head == "y")):
                raise ValueError("Unexpected Wolff entry language")
            forms = [head]
            for entry_lang, form, _marker in article.bold[1:]:
                if entry_lang == "ceb" and form and not any(c in form for c in "—–←[]"):
                    forms.append(form)
            forms = list(dict.fromkeys(forms))
            aliases = list(dict.fromkeys(forms + [_bare(form) for form in forms]))
            text = " ".join("".join(article.parts).split())
            yield head, aliases, {
                "entry_language": "ceb", "source_section": section,
                "source_paragraph": index, "source_homonym_marker": homonym,
                "source_forms": forms,
                "glosses": ["Mixed Cebuano/English dictionary article: " + text],
            }, raw.encode("utf8")

def grammar_sections(path):
    """All introduction paragraphs and abbreviation rows, without invented rules."""
    for section, body in _sections(path.read_text(encoding="utf8")):
        if section not in {"intro", "abbr"}:
            continue
        pattern = _PARAGRAPHS if section == "intro" else re.compile(r"<tr\b[^>]*>.*?</tr>", re.S | re.I)
        for index, para in enumerate(pattern.finditer(body), 1):
            raw = para.group()
            if re.fullmatch(r'<p>\s*<span class="pagenum">.*?</span>\s*</p>', raw, re.S):
                continue
            article = Article()
            article.feed(raw)
            yield section, index, " ".join("".join(article.parts).split()), raw.encode("utf8")

def all_entries(path):
    yield from entries(path)
    for section, index, text, raw in grammar_sections(path):
        yield f"{section}:{index}", [], {
            "entry_language": "ceb", "source_section": section,
            "source_paragraph": index, "grammar_only": True,
            "glosses": [text],
        }, raw
