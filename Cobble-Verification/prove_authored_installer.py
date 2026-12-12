"""Follow a named-folder chat request through authoring, setup, and real installed UI."""
from contextlib import closing
from hashlib import file_digest
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

app,compiler,nsis,receipt=(Path(x).resolve() for x in sys.argv[1:])
assert sys.platform=='win32' and nsis.is_file(), 'Native Windows runtime and NSIS required'
with TemporaryDirectory(prefix='cobble-records-setup-') as data:
    root=Path(data).resolve()
    home,project=root/'home',root/'empty records project'
    home.mkdir()
    state=root/'state.sqlite'
    command=[sys.executable,'-I',app,'--state',state,'--workspace',home,'--compiler',compiler,'--nsis',nsis]
    def ask(request):
        observed=subprocess.run([*command,'--ask',request],capture_output=True,encoding='utf-8',timeout=350)
        assert observed.returncode==0,(observed.stdout,observed.stderr)
        return json.loads(observed.stdout)['response']
    body=('Build a Windows records app called "Parts Bench" with text Part, integer Count (0 to 50), '
          'and choice Shelf (Main|Overflow). Save records locally. Let me search saved records. '
          'Let me edit and delete saved records.')
    # The typed request describes the product rather than supplying source code.
    original=f'{body} And make an installer in a new project folder "{project}".'
    response=ask(original)
    assert response.startswith(f'In {project}: Job #1 will build the Windows app'),response
    with closing(sqlite3.connect(state)) as db:
        row=db.execute('SELECT w.state,w.planned,w.saved,c.request,i.relative_path,i.sha256,i.size_bytes '
                       'FROM work w JOIN work_originating_turn t ON t.work_id=w.id '
                       'JOIN chats c ON c.id=t.chat_turn JOIN work_installers i ON i.work_id=w.id').fetchone()
    assert row is not None and row[:5]==('complete',1,1,original,'parts_bench/parts_bench-Setup.exe'),row
    setup=project/row[4]
    assert setup.is_file() and set(home.iterdir())==set() and set(project.iterdir())=={setup.parent}
    assert set(setup.parent.iterdir())=={setup}
    with setup.open('rb') as contents:
        identity=file_digest(contents,'sha256').hexdigest()
    assert row[5:]==(identity,setup.stat().st_size),row
    destination=root/'second fresh destination'
    destination.mkdir()
    installed=subprocess.run(f'"{setup}" /S /D={destination}',executable=setup,capture_output=True,timeout=90)
    assert installed.returncode==0,installed
    assert not list(destination.glob('*.sqlite'))
    executable=destination/'parts_bench.exe'
    assert executable.is_file() and (destination/'runtime'/'python.exe').is_file()
    for flag,wanted in (('--acceptance-write','COBBLE_RECORDS_WRITE_PASS'),
                        ('--acceptance-reopen','COBBLE_RECORDS_REOPEN_PASS')):
        observed=subprocess.run([executable,flag],cwd=destination,capture_output=True,text=True,timeout=55)
        assert observed.returncode==0 and observed.stdout.strip()==wanted,(observed.stdout,observed.stderr)
    with closing(sqlite3.connect(destination/'acceptance-records.sqlite')) as db:
        actual=[json.loads(row[0]) for row in db.execute('SELECT body FROM entries ORDER BY id')]
    assert actual==[['CobbleAlpha',0,'Main'],['CobbleBravo',50,'Overflow']],actual
    status=ask(f'Where is my installer in folder "{project}"?')
    assert 'has a verified installer' in status and 'parts_bench-Setup.exe' in status,status
    duplicate=ask(original)
    assert 'already has project history' in duplicate and 'No job was started' in duplicate,duplicate
    overwrite=ask(original.replace('in a new project folder ','in folder '))
    assert 'did not overwrite' in overwrite,overwrite
    with closing(sqlite3.connect(state)) as db:
        assert db.execute('SELECT COUNT(*) FROM work').fetchone()==(1,)
    with setup.open('rb') as contents:
        assert file_digest(contents,'sha256').hexdigest()==identity
    occupied=root/'occupied destination'
    occupied.mkdir()
    marker=occupied/'owner.txt'
    marker.write_bytes(b'original')
    refused=subprocess.run(f'"{setup}" /S /D={occupied}',executable=setup,capture_output=True,timeout=60)
    assert refused.returncode!=0 and marker.read_bytes()==b'original' and set(occupied.iterdir())=={marker}
    report={'platform':sys.platform,'single_named_chat_request':True,'created_only_the_named_project_folder':True,'no_source_supplied':True,
            'work_receipt_contains_original_and_setup_digest':True,'fresh_install_reopened_real_records':True,
            'nonempty_folder_not_overwritten':True,'setup_sha256':identity}
    receipt.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report))
