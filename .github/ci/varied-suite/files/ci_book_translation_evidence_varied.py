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

# Alternate authored test passages, no published source text.
VARIED_CASES = (
    Case('Beacon.txt', 'Nora carries four green lamps. The northern gate is closed.',
         ((r'\bnora\b', r'\b(?:cuatro|4)\s+lámparas?\s+verdes?\b'),
          (r'\b(?:puerta|portón|portal|entrada)\b', r"\b(?:norte|septentrional)\b", r'\bcerrad[ao]\b')),
         (r'\b(?:tres|3|cinco|5)\s+lámparas?',r'\b(?:rojas?|azules?|abiert[ao])\b')),
    Case('Mapa.txt', 'Leo não vende o mapa. O mapa está molhado.',
         ((r'\bleo\b', r'\bno\s+(?:lo\s+)?vende\b', r'\bmapa\b'),
          (r'\bmapa\b', r'\b(?:mojado|húmedo|empapado)\b')),
         (r'\bmapa\b.{0,30}\bseco\b',)),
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


def verify(report, fixtures, *, cases=CASES):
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
    if reader.article is not None or len(reader.rows) != len(cases):
        raise ValueError('Wrong number of independently identified indexed passages')
    identifiers=set()
    for case, row in zip(cases, reader.rows, strict=True):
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
        missing=[(index+1,[term for term in terms if not re.search(term,piece)])
                 for index,(terms,piece) in enumerate(zip(case.clauses,pieces))]
        missing=[item for item in missing if item[1]]
        rejected=[term for term in case.reject if re.search(term,words)]
        if len(pieces) != len(case.clauses) or missing or rejected:
            # This checker only accepts the two fixed public synthetic source
            # editions above. Report the bounded actual synthetic draft to
            # diagnose real semantic errors without exposing owner material.
            raise ValueError('Translation missed or changed a checked name, property, or polarity: '
                             f'{case.filename}; clauses={len(pieces)}/{len(case.clauses)}; '
                             f'missing={missing!r}; rejected={rejected!r}; '
                             f'synthetic draft={row["pre"][1][:800]!r}')
    return {'fixture_passages':len(reader.rows),'clauses_checked':sum(len(c.clauses) for c in cases),
            'source_and_edition_provenance_checked':True,'unselected_book_excluded':True,
            'report_sha256':sha256(blob).hexdigest(),
            'book_length_translation_verified':False,'unseen_language_verified':False}

