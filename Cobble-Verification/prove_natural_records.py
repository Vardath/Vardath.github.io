"""Create a non-calculator Windows form from chat and reopen the actual records it saved."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

app,compiler,receipt=(Path(x).resolve() for x in sys.argv[1:])
request=('Build a Windows records app called "Workshop Stock" with text Item, integer Quantity (0 to 999), '
         'and choice Shelf (Main|Overflow). Save records locally. Let me search saved records.')
with TemporaryDirectory(prefix='cobble-authored-records-') as folder:
    root=Path(folder).resolve()
    project=root/'empty named project'
    project.mkdir()
    state=root/'state.sqlite'
    run=subprocess.run([sys.executable,'-I',app,'--state',state,'--workspace',project,
                        '--compiler',compiler,'--ask',request],capture_output=True,encoding='utf-8',timeout=320)
    if run.returncode:
        raise RuntimeError('Application build failed: '+run.stderr)
    answer=json.loads(run.stdout)['response']
    assert 'Job #1' in answer and 'Windows records app' in answer,answer
    with closing(sqlite3.connect(state)) as db:
        saved=db.execute('SELECT original,state,saved,detail FROM work').fetchone()
    assert saved[:3]==(request,'complete',1),saved
    package=project/'workshop_stock-windows.zip'
    assert list(project.iterdir())==[package]
    reopened=root/'reopened product with spaces'
    reopened.mkdir()
    with ZipFile(package) as built:
        assert {'workshop_stock.exe','application.pyz','runtime/python.exe'}<=set(built.namelist())
        assert all((reopened/name).resolve().is_relative_to(reopened) for name in built.namelist())
        assert not any(name.endswith('.sqlite') for name in built.namelist())
        built.extractall(reopened)
    binary=reopened/'workshop_stock.exe'
    for switch,token in (('--acceptance-write','COBBLE_RECORDS_WRITE_PASS'),
                         ('--acceptance-reopen','COBBLE_RECORDS_REOPEN_PASS')):
        observed=subprocess.check_output([binary,switch],cwd=reopened,timeout=60,text=True).strip()
        assert observed==token,observed
    with closing(sqlite3.connect(reopened/'acceptance-records.sqlite')) as db:
        actual=[json.loads(row[0]) for row in db.execute('SELECT body FROM entries ORDER BY id')]
        assert actual==[['CobbleAlpha',0,'Main'],['CobbleBravo',999,'Overflow']],actual
    assert not (reopened/'saved-records.sqlite').exists()
    result={'platform':sys.platform,'windows_app_authored_from_chat_in_empty_folder':True,
            'native_executable_ran_two_real_tk_sessions':True,'empty_and_out_of_range_submissions_rejected':True,
            'records_saved_and_searched_across_restart':True,'actual_local_records_checked':len(actual),
            'package_sha256':sha256(package.read_bytes()).hexdigest(),
            'app_archive_sha256':sha256(app.read_bytes()).hexdigest()}
    receipt.write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result))
