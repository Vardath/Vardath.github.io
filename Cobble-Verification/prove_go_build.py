"""Build a benign local Go project and independently launch only its fixture executable."""
from contextlib import closing
from hashlib import file_digest
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

archive,go,receipt=(Path(v).resolve() for v in sys.argv[1:])
with TemporaryDirectory(prefix='cobble-offline-go-fixture-') as folder:
    root=Path(folder)
    state=root/'app.sqlite'
    (root/'go.mod').write_text('module example.org/answer\n\ngo 1.24\n',encoding='ascii')
    (root/'main.go').write_text('package main\nimport "fmt"\nfunc main(){fmt.Println("native Go result: 47")}\n',encoding='ascii')
    request='Build this Go application as example.exe.'
    reply=subprocess.run([sys.executable,archive,'--workspace',root,'--state',state,'--go',go,'--ask',request],
                         capture_output=True,encoding='utf-8',timeout=335,check=True)
    print(reply.stdout)
    with closing(sqlite3.connect(state)) as db:
        job=db.execute('SELECT original,state,saved,detail FROM work').fetchone()
    print(json.dumps(job))
    assert job is not None, 'No actual build job was recorded'
    assert job[:3]==(request,'waiting_verification',1),job
    assert 'Windows x64 PE' in job[3]
    assert 'did not run' in job[3]
    program=root/'example.exe'
    value=subprocess.check_output([program],text=True,encoding='utf-8',timeout=15).strip()
    assert value=='native Go result: 47',value
    with program.open('rb') as f:
        digest=file_digest(f,'sha256').hexdigest()
    assert digest in job[3]
    proof={'platform':sys.platform,'built_from_a_local_go_project_offline':True,
           'external_fixture_reopened':True,'actual_stdout':value,'windows_program_sha256':digest}
    receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
    print(json.dumps(proof))
