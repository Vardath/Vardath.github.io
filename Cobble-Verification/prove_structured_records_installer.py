"""Build and reinstall a Windows records app from a three-section ordinary brief."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

archive,installed,receipt=(Path(value).resolve() for value in sys.argv[1:])
assert sys.platform=='win32'
assert archive==installed/'Cobble.pyz'
runtime=Path(sys.executable).resolve()
assert runtime.is_relative_to(installed)

brief=('Build a Windows records app called "Workshop Stock".\n\n'
       '## Fields\n- Part: text\n- Count: integer (0 to 90)\n- Shelf: choice (Main|Overflow)\n\n'
       '## Records\nSave records locally.\nLet me search saved records.\nLet me edit and remove saved records.\n\n'
       '## Installer\nCreate a fresh Windows installer.\n')

with TemporaryDirectory(prefix='cobble-records-from-whole-brief-') as name:
    root=Path(name).resolve()
    project=root/'empty project folder'
    project.mkdir()
    state=root/'state.sqlite'
    base=[runtime,'-I',archive,'--installed-root',installed,'--state',state,'--workspace',project]
    def ask(prompt):
        result=subprocess.run([*base,'--ask',prompt],capture_output=True,encoding='utf-8',check=True,timeout=250)
        return json.loads(result.stdout)['response']
    assert 'Job #1' in ask(brief.replace('Let me search saved records.','Send all records to a supplier.'))
    assert list(project.iterdir())==[]
    assert 'Job #2' in ask(brief)
    with closing(sqlite3.connect(state)) as db:
        rows=db.execute('SELECT id,original,state FROM work ORDER BY id').fetchall()
        assert rows[0][2]=='failed' and rows[1]==(2,brief,'waiting_verification'),rows
        assert rows[2]==(3,brief,'complete'),rows
        link=db.execute('SELECT brief_id,section,work_id FROM commission_milestones').fetchone()
        assert link==(2,1,3),link
    setup=project/'workshop_stock'/'workshop_stock-Setup.exe'
    assert setup.is_file()
    fresh=root/'independent clean install'
    result=subprocess.run(f'"{setup}" /S /D={fresh}',executable=setup,capture_output=True,encoding='utf-8',timeout=50)
    assert result.returncode==0,(result.stdout,result.stderr)
    app=fresh/'workshop_stock.exe'
    for mode,marker in [('--acceptance-write','COBBLE_RECORDS_WRITE_PASS'),
                        ('--acceptance-reopen','COBBLE_RECORDS_REOPEN_PASS')]:
        r=subprocess.run([app,mode],capture_output=True,encoding='utf-8',check=True,timeout=40)
        assert marker in r.stdout,(r.stdout,r.stderr)
    assert (fresh/'acceptance-records.sqlite').is_file()
    proof=dict(platform=sys.platform, refused_unaccounted_action_before_build=True,
               one_initial_request_produced_verified_installer=True, installed_again_into_clean_folder=True,
               ran_real_desktop_record_write_and_reopen=True, complete_original_brief_retained=True,
               setup_sha256=sha256(setup.read_bytes()).hexdigest(),
               app_archive_sha256=sha256(archive.read_bytes()).hexdigest())
receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
print(json.dumps(proof))
