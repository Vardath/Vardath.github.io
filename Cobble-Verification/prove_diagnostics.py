"""Exercise both local diagnostic exports from the packaged executable."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

archive,receipt=(Path(x).resolve() for x in sys.argv[1:])
with TemporaryDirectory(prefix='cobble-diagnostics-') as folder:
    root=Path(folder).resolve()
    workspace=root/'fixture'
    workspace.mkdir()
    state=root/'state.sqlite'
    base=[sys.executable,'-I',archive,'--workspace',workspace,'--state',state]
    prompt='Private fixture notes. Password: "fake-only-sample-password"'
    subprocess.run(base+['--ask',prompt],check=True,capture_output=True,timeout=45)
    with closing(sqlite3.connect(state)) as db:
        with db:
            db.execute("INSERT INTO work(project,chat,original,state,detail,planned,saved) VALUES(?, 'main', 'Fake input', 'failed', ?, 1, 0)",
                       (str(workspace),'Could not read local file fixture-private-name. access_token=fake-only-local-value'))
            db.execute("INSERT INTO chats(project,chat,request,state) VALUES(?, 'other', 'Private fixture from another chat', 'pending')",
                       (str(workspace),))
    for name,extra in (('support',[]),('private',['--include-conversation'])):
        output=root/(name+'.zip')
        result=subprocess.run(base+['--export-diagnostics',output,*extra],check=True,capture_output=True,timeout=45)
        metadata=json.loads(result.stdout)
        before=sha256(output.read_bytes()).hexdigest()
        with ZipFile(output) as z:
            assert metadata==json.loads(z.read('manifest.json'))
            data=b' '.join(z.read(item) for item in z.namelist())
            for secret in (b'fake-only-sample-password',b'fake-only-local-value',b'Private fixture from another chat'):
                assert secret not in data
            assert len(metadata['exporter_build']['app_source_sha256'])==64
            assert metadata['runtime']['platform']==sys.platform
            assert metadata['work_items']==1 and metadata['event_count']>=3
            if name=='support':
                assert set(z.namelist())=={'manifest.json','events.jsonl','work.jsonl'}
                assert b'Private fixture notes' not in data and b'fixture-private-name' not in data
                assert b'"state": "failed"' in data
            else:
                assert b'Private fixture notes' in data and b'fixture-private-name' in data
                assert data.count(b'[credential removed]')>=2
        repeat=subprocess.run(base+['--export-diagnostics',output,*extra],capture_output=True,timeout=45)
        assert repeat.returncode!=0 and sha256(output.read_bytes()).hexdigest()==before
result={'platform':sys.platform,'packaged_support_omits_private_free_text':True,'private_export_requires_opt_in':True,
        'known_credential_shapes_removed':True,'scope_and_no_overwrite_verified':True,
        'app_archive_sha256':sha256(archive.read_bytes()).hexdigest()}
receipt.write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result))
