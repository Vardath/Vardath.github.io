"""Use the installed technical model for a small real cited-reading job."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

archive, model, receipt = (Path(arg).resolve() for arg in sys.argv[1:])
with TemporaryDirectory(prefix='cobble-real-book-') as tmp:
    root=Path(tmp).resolve()
    source=root/'Short.md'
    source.write_text('## Transit\nThe Cedar tram leaves Pier Road at nine in the morning.\n'
                      '## Food\nThe Fern Café serves rye bread with pear jam.\n',encoding='utf-8')
    state=root/'book.sqlite'
    run=subprocess.run([sys.executable,'-I',str(archive),'--state',str(state),'--workspace',str(root),
                        '--work-model-dir',str(model),'--ask',
                        'Read all of "Short.md" and write a cited outline to "reading.md".'],
                       capture_output=True,encoding='utf-8',check=True,timeout=280)
    assert 'Job #1' in json.loads(run.stdout)['response'],run.stdout
    with closing(sqlite3.connect(state)) as db:
        status=db.execute('SELECT state,detail FROM work WHERE id=1').fetchone()
        saved=db.execute('SELECT part,quote FROM book_review_passages ORDER BY part').fetchall()
    assert status[0]=='complete',status
    assert [part for part,_ in saved]==[1,2],saved
    lookup=['The Cedar tram leaves Pier Road at nine in the morning.',
            'The Fern Café serves rye bread with pear jam.']
    assert all(quote in lookup[i] for i,(_,quote) in enumerate(saved)),saved
    outline=(root/'reading.md').read_text(encoding='utf-8')
    assert 'Checked extracted passages: 2' in outline and 'Passage 1: Transit' in outline and 'Passage 2: Food' in outline
proof=dict(platform=sys.platform, used_exact_installed_technical_model=True,
           all_two_extracted_passages_cited_and_outline_reopened=True,
           app_archive_sha256=sha256(archive.read_bytes()).hexdigest())
receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
print(json.dumps(proof))
