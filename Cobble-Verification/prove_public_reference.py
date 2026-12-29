"""Reopen a pinned public documentation page through the actual installed chat path."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

archive,receipt=(Path(arg).resolve() for arg in sys.argv[1:])
reference='https://raw.githubusercontent.com/Vardath/Vardath.github.io/f66785bca0cc1367f98524a3f7517d18e1886e99/Cobble-Fresh/README.md'
with TemporaryDirectory(prefix='cobble-public-reference-') as temp:
    root=Path(temp).resolve()
    state=root/'state.sqlite'
    base=[sys.executable,'-I',archive,'--state',state,'--workspace',root,'--ask']
    def ask(prompt):
        run=subprocess.run([*base,prompt],capture_output=True,encoding='utf-8',check=True,timeout=45)
        return json.loads(run.stdout)['response']
    denied=ask('Read the public page "https://127.0.0.1/": What is written here?')
    assert 'Use a public HTTPS hostname' in denied and 'No project work was queued' in denied,denied
    result=ask(f'Read the public page "{reference}": What does it say about Cobble?')
    assert f'Source: {reference}' in result and 'Passage' in result,result
    assert 'Cobble' in result.split('Passage',1)[1],result
    assert 'no recorded work' in ask('Progress?').lower()

proof=dict(platform=sys.platform, real_public_https_page_answered_with_source=True,
           local_address_rejected_before_connection=True,
           no_native_software_work_queued_for_research=True,
           app_archive_sha256=sha256(archive.read_bytes()).hexdigest())
receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
print(json.dumps(proof))
