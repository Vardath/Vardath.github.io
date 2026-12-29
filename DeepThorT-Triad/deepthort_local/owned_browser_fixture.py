"""Offline contract for a future Cobble-owned rendered browser check.

No launcher, desktop control, external pages, arbitrary scripts or URLs.
The browser host must render the supplied local fixture before it can claim
rendered-page support; obtaining its source alone cannot pass.
"""
from html.parser import HTMLParser
import re

MARKER = 'cobble-rendered-answer'
EXPECTED = 'Preview length: 42 seconds'
STATIC = 'The preview has not loaded.'
MAX_HTML = 256 * 1024


def fixture(nonce):
    if not isinstance(nonce, str) or not re.fullmatch('[a-zA-Z0-9]{24,64}', nonce):
        raise ValueError('Use an internally generated fixture nonce')
    return f"""<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; script-src 'nonce-{nonce}'; base-uri 'none'; form-action 'none'">
<title>Offline preview</title></head><body><main>
<h1 id="{MARKER}" data-rendered="no">{STATIC}</h1>
</main><script nonce="{nonce}">
const heading = document.getElementById('{MARKER}');
heading.textContent = ['Preview length: ', 6 * 7, ' seconds'].join('');
heading.setAttribute('data-rendered', 'yes');
</script></body></html>"""


class Heading(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.reading = False
        self.rows = []
        self.chunks = []

    def handle_starttag(self, tag, attrs):
        if tag == 'h1' and dict(attrs).get('id') == MARKER:
            self.reading = True
            self.chunks = []
            self.rows.append((dict(attrs).get('data-rendered'), self.chunks))

    def handle_endtag(self, tag):
        if tag == 'h1':
            self.reading = False

    def handle_data(self, data):
        if self.reading:
            self.chunks.append(data)


def verify_rendered_document(serialized_dom):
    if not isinstance(serialized_dom, str) or not 0 < len(serialized_dom) <= MAX_HTML:
        raise ValueError('Invalid synthetic DOM result')
    parsed = Heading()
    parsed.feed(serialized_dom)
    parsed.close()
    if len(parsed.rows) != 1 or parsed.reading:
        raise ValueError('Expected exactly one complete visible heading')
    state, chunks = parsed.rows[0]
    if state != 'yes' or ''.join(chunks) != EXPECTED:
        raise ValueError('Static source or unexpected output is not rendered evidence')
    return EXPECTED
