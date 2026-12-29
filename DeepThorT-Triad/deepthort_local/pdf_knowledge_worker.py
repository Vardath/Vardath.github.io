"""Fixed subprocess entry point for local text-layer PDF extraction.

No document paths, shell, network, rendering, OCR, attachments or JavaScript.
The parent sends exact source bytes on stdin and accepts bounded JSON only.
"""
from __future__ import annotations

import io
import json
import sys

PARSER_VERSION = '7.1.1'
MAX_PDF_BYTES = 4 * 1024 * 1024
MAX_PAGES = 128
MAX_TEXT = 512 * 1024
MAX_LINES = 20000
MAX_RESPONSE = 4 * 1024 * 1024


BOOK_LIMITS=(24*1024*1024,1500,8*1024*1024,180000,48*1024*1024)
DEFAULT_LIMITS=(MAX_PDF_BYTES,MAX_PAGES,MAX_TEXT,MAX_LINES,MAX_RESPONSE)

def extract(raw,limits=DEFAULT_LIMITS):
    byte_limit,page_limit,text_limit,line_limit,_=limits
    from pypdf import PdfReader, __version__
    if __version__ != PARSER_VERSION:
        raise ValueError('Unsupported PDF parser version')
    if not raw.startswith(b'%PDF-') or len(raw) > byte_limit:
        raise ValueError('Invalid or oversized PDF')
    reader = PdfReader(io.BytesIO(raw), strict=True)
    if reader.is_encrypted:
        raise ValueError('Encrypted PDFs are unsupported')
    count = len(reader.pages)
    if not 1 <= count <= page_limit:
        raise ValueError('PDF exceeds page limit or contains no pages')
    rows = []
    total = 0
    for number, page in enumerate(reader.pages, 1):
        text = page.extract_text() or ''
        total += len(text)
        if total > text_limit:
            raise ValueError('PDF extracted text exceeds budget')
        for line, value in enumerate(text.splitlines(), 1):
            if len(rows) >= line_limit:
                raise ValueError('PDF exceeds line budget')
            if value.strip():
                rows.append([number, line, value])
    if not rows:
        raise ValueError('No extractable text layer; OCR is not supported')
    return rows


def main():
    try:
        book=sys.argv[1:]==["--book"]
        if sys.argv[1:] and not book:return 2
        limits=BOOK_LIMITS if book else DEFAULT_LIMITS
        # Windows children inherit the supervised desktop Job Object. On
        # POSIX the fixed subprocess also has its own conservative limits.
        if sys.platform != 'win32':
            import resource
            resource.setrlimit(resource.RLIMIT_AS, ((768 if book else 512) * 1024 * 1024,) * 2)
            resource.setrlimit(resource.RLIMIT_CPU, ((100 if book else 12),) * 2)
        raw = sys.stdin.buffer.read(limits[0] + 1)
        rows = extract(raw,limits)
        output = json.dumps({'schema': 1, 'parser': PARSER_VERSION, 'rows': rows},
                            ensure_ascii=True, separators=(',', ':')).encode('ascii')
        if len(output) > limits[4]:
            raise ValueError('PDF response exceeds budget')
        sys.stdout.buffer.write(output)
        return 0
    except Exception:
        # Do not relay source-controlled diagnostic strings into a prompt.
        return 2


if __name__ == '__main__':
    raise SystemExit(main())
