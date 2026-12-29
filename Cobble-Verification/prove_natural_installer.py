"""Build from plain chat into a named empty Windows workspace and reopen the setup."""
from contextlib import closing
from hashlib import file_digest
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

archive,installed_root,receipt=(Path(x).resolve() for x in sys.argv[1:])
assert sys.platform=='win32'
runtime=Path(sys.executable).resolve()
assert runtime.is_relative_to(installed_root) and archive==installed_root/'Cobble.pyz'

def run(args, timeout=25):
    result=subprocess.run(args,capture_output=True,encoding='utf-8',check=False,timeout=timeout)
    assert result.returncode==0,(result.stdout,result.stderr)
    return result.stdout

with TemporaryDirectory(prefix='cobble-create-from-chat-') as raw:
    root=Path(raw).resolve()
    default=root/'default'
    workspace=root/'named empty folder'
    default.mkdir()
    workspace.mkdir()
    assert list(workspace.iterdir())==[]
    state=root/'state.sqlite'
    request=('Could you build a Windows desktop calculator installer named Fresh Quote. '
             'Inputs hours from 1 to 20 and price from 1 to 50. Formula hours * price + 13. '
             f'Check 3,5 gives 28 in folder {workspace}.')
    base=[runtime,'-I',archive,'--installed-root',installed_root,'--state',state,'--workspace',default]
    proposed=json.loads(run([*base,'--ask',request],timeout=240))
    assert f'In {workspace}: Job #1' in proposed['response'],proposed
    with closing(sqlite3.connect(state)) as db:
        saved=db.execute('SELECT project,request FROM chats').fetchone()
        jobs=db.execute('SELECT id,project,state,saved FROM work').fetchall()
    assert saved==(str(workspace),request),saved
    assert jobs==[(1,str(workspace),'complete',5)],jobs
    assert not any(default.iterdir())
    setup=workspace/'fresh_quote'/'fresh_quote-Setup.exe'
    destination=root/'independent fresh install'
    completed=subprocess.run(f'"{setup}" /S /D={destination}',executable=setup,
                             timeout=35,capture_output=True,text=True)
    assert completed.returncode==0,(completed.stdout,completed.stderr)
    form=destination/'fresh_quote.exe'
    assert run([form,'--gui-smoke','4','8']).strip()=='45'
    report=json.loads(run([*base,'--ask',f"Where's my installer in folder {workspace}?"]))
    assert 'has a verified installer' in report['response'] and setup.name in report['response'],report
    with setup.open('rb') as handle:
        digest=file_digest(handle,'sha256').hexdigest()
    proof={'platform':sys.platform,'started_with_empty_named_folder':True,'used_installed_toolchain':True,
           'actual_windows_form_reinstalled_and_run':True,'no_intermediate_manual_action':True,
           'chat_original_retained':True,'setup_sha256':digest}
    print(json.dumps(proof))
    receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
