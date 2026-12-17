"""Independent acceptance checker for a deliberately small multilingual fixture.

A passing result checks these clauses only. It does not certify translation
quality in general or infer that the report was produced by a native model.
"""
from dataclasses import dataclass
from hashlib import sha256
from html.parser import HTMLParser
from pathlib import Path
import re
import unicodedata


@dataclass(frozen=True)
class Case:
    filename: str
    source: str
    clauses: tuple
    reject: tuple = ()


CASES = (
    Case('Port.txt', 'Mira has two red keys. The eastern door is closed.',
         ((r'\bmira\b', r'\b(?:deux|2)\s+(?:clé|clef)s?\s+rouges?\b'),
          (r'\bporte\b', r"\b(?:est|orientale)\b", r'\bfermée\b')),
         (r'\b(?:trois|3)\s+clés',r'\b(?:bleues?|ouverte)\b')),
    Case('Ponte.txt', 'Lea non attraversa il ponte. Il ponte è pericoloso.',
         ((r'\blea\b', r"\b(?:ne|n['’])\s*(?:traverse|franchit)\b.{0,40}\bpas\b", r'\bpont\b'),
          (r'\bpont\b', r'\bdangereux\b')),
         (r'\bsans danger\b',r'\bpont\b.{0,28}\bsûr\b')),
)
MAX_REPORT = 120_000
OUTSIDE_FIXTURE = 'LEAVE_THIS_UNRELATED_BOOK_UNOPENED'


class ReportReader(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.article = None
        self.field = None
        self.rows = []

    def handle_starttag(self, tag, attrs):
        if tag == 'article':
            if self.article is not None:
                raise ValueError('Nested report article')
            self.article = {'id': dict(attrs).get('id'), 'h2': '', 'code': '', 'pre': []}
        if self.article is not None and tag in ('h2', 'code', 'pre'):
            self.field = tag
            if tag == 'pre':
                self.article[tag].append('')

    def handle_endtag(self, tag):
        if self.article is not None and tag == 'article':
            self.rows.append(self.article)
            self.article = None
        if tag == self.field:
            self.field = None

    def handle_data(self, data):
        if self.article is None or self.field is None:
            return
        if self.field == 'pre':
            self.article['pre'][-1] += data
        else:
            self.article[self.field] += data


def verify(report, fixtures):
    """Read the reported output independently; never treat a success marker as proof."""
    report = Path(report)
    if not report.is_file() or report.is_symlink() or report.suffix != '.html':
        raise ValueError('Expected a local native report')
    if report.stat().st_size > MAX_REPORT:
        raise ValueError('Report too large for the tiny reference fixture')
    blob = report.read_bytes()
    raw = blob.decode('utf-8')
    if OUTSIDE_FIXTURE in raw:
        raise ValueError('Unselected material reached the report')
    reader = ReportReader()
    reader.feed(raw)
    reader.close()
    if reader.article is not None or len(reader.rows) != len(CASES):
        raise ValueError('Wrong number of independently identified indexed passages')
    identifiers=set()
    for case, row in zip(CASES, reader.rows, strict=True):
        if (not re.fullmatch(r'p[0-9]+-0', row['id'] or '') or row['id'] in identifiers
                or not row['h2'].startswith(case.filename+' · line 1,')
                or len(row['pre']) != 2 or row['pre'][0] != case.source):
            raise ValueError('Wrong edition, anchor, source text or order')
        identifiers.add(row['id'])
        data=(Path(fixtures)/case.filename).read_bytes()
        if data != case.source.encode('utf-8') or row['code'] != sha256(data).hexdigest():
            raise ValueError('Source bytes or source edition digest changed')
        words=unicodedata.normalize('NFC', row['pre'][1]).casefold()
        pieces=[p for p in re.split(r'[.!?;\n]+',words) if p.strip()]
        if (len(pieces) != len(case.clauses)
                or any(not all(re.search(term, piece) for term in terms)
                       for terms,piece in zip(case.clauses,pieces,strict=True))
                or any(re.search(term,words) for term in case.reject)):
            raise ValueError('Translation missed or changed a checked name, property, or polarity')
    return {'fixture_passages':len(reader.rows),'clauses_checked':sum(len(c.clauses) for c in CASES),
            'source_and_edition_provenance_checked':True,'unselected_book_excluded':True,
            'report_sha256':sha256(blob).hexdigest(),
            'book_length_translation_verified':False,'unseen_language_verified':False}
