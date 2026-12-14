"""Read two independently pinned documentation pages through one packaged chat request."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

archive,receipt=(Path(arg).resolve() for arg in sys.argv[1:])
base_url='https://raw.githubusercontent.com/Vardath/Vardath.github.io/f66785bca0cc1367f98524a3f7517d18e1886e99/Cobble-Fresh'
first,second=(base_url+'/'+path for path in ('README.md','ACCEPTANCE.md'))
with TemporaryDirectory(prefix='cobble-two-public-sources-') as temp:
    root=Path(temp).resolve()
    state=root/'state.sqlite'
    base=[sys.executable,'-I',archive,'--state',state,'--workspace',root,'--ask']
    def ask(prompt):
        run=subprocess.run([*base,prompt],capture_output=True,encoding='utf-8',check=True,timeout=65)
        return json.loads(run.stdout)['response']
    reply=ask(f'Compare public pages "{first}" and "{second}": What do they say about the Windows installer?')
    assert f'Source [1]: {first}' in reply and f'Source [2]: {second}' in reply,reply
    left,right=reply.split('Source [2]:')
    assert 'Passage' in left and 'Passage' in right,reply
    assert 'not the full product' in right.casefold(),right
    closed=ask(f'Compare public pages "{first}" and "https://127.0.0.1/": Windows installer?')
    assert 'did not read either public page' in closed,closed
    assert 'no recorded work' in ask('Progress?').casefold()
proof=dict(platform=sys.platform,one_chat_read_two_explicit_public_https_pages=True,
           separate_source_links_and_checked_passages=True,rejected_private_target_before_comparison=True,
           no_software_job_dispatched=True,model_reasoning_measured=False,
           app_archive_sha256=sha256(archive.read_bytes()).hexdigest())
receipt.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof))
