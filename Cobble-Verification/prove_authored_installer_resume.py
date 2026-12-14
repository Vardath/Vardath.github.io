"""Recover a source-free desktop app installer after the real build process dies."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

archive,installed,receipt=(Path(value).resolve(strict=False) for value in sys.argv[1:])
assert sys.platform=='win32'
assert archive==installed/'Cobble.pyz'
runtime=Path(sys.executable).resolve()
assert runtime.is_relative_to(installed)
sys.path.insert(0,str(archive))
from cobble.state import State

request=('Build a Windows records app called "Workshop Stock" with text Part, '
         'integer Count (0 to 90), choice Shelf (Main|Overflow). And make an installer.')
boot=r"""
from pathlib import Path
import sys,time
archive,marker,*args=sys.argv[1:]
sys.path.insert(0,archive)
from cobble.state import State
from cobble.__main__ import main
progress=State.progress
def hold(self,token,expected,new,detail,saved,*args,**options):
    result=progress(self,token,expected,new,detail,saved,*args,**options)
    if detail=='Authored the requested fields and local storage; building the Windows launcher.':
        Path(marker).touch()
        time.sleep(180)
    return result
State.progress=hold
raise SystemExit(main(args))
"""

with TemporaryDirectory(prefix='cobble-resume-original-installer-') as folder:
    root=Path(folder).resolve(strict=True)
    working=root/'Windows creation project'
    working.mkdir()
    working=working.resolve(strict=True)
    state_path=root/'state.sqlite'
    marker=root/'compilation-boundary'
    options=['--installed-root',installed,'--state',state_path,'--workspace',working]
    process=subprocess.Popen([runtime,'-I','-c',boot,archive,marker,*options,'--ask',request],
                             stdout=subprocess.PIPE,stderr=subprocess.PIPE,encoding='utf-8')
    try:
        deadline=time.monotonic()+35
        while process.poll() is None and not marker.exists() and time.monotonic()<deadline:
            time.sleep(.05)
        if not marker.exists():
            raise RuntimeError('Saved installer did not reach the boundary before its compiler ran')
        assert not (working/'workshop_stock').exists()
    finally:
        if process.poll() is None:
            process.kill()
        stdout,stderr=process.communicate(timeout=20)
    assert 'Job #1' in json.loads(stdout)['response'],(stdout,stderr)
    store=State(state_path)
    project=str(working)
    assert store.detect_expired(project,'main',clock=lambda:time.time()+7200)==(1,)
    assert store.pending_authored_installer(project,'main',1)['original']==request
    assert store.pending_authored_installer(project,'other',1) is None

    def ask(question,chat='main'):
        result=subprocess.run([runtime,'-I',archive,*options,'--chat',chat,'--ask',question],
                              capture_output=True,encoding='utf-8',check=True,timeout=260)
        return json.loads(result.stdout)['response']

    assert 'cannot be continued' in ask('Continue job #1.','other')
    assert 'Continued the same job #1.' in ask('Continue job #1.')
    row=store.latest_work(project,'main',1)
    assert row['state']=='complete' and row['saved']==1,dict(row)
    assert len(store.list_work(project,'main'))==1 and not store.list_work(project,'other')
    setup=working/'workshop_stock'/'workshop_stock-Setup.exe'
    assert setup.is_file()
    fresh=root/'separate empty Windows install'
    installed_copy=subprocess.run(f'"{setup}" /S /D={fresh}',executable=setup,capture_output=True,
                                  encoding='utf-8',timeout=75)
    assert installed_copy.returncode==0,(installed_copy.stdout,installed_copy.stderr)
    app=fresh/'workshop_stock.exe'
    for switch,marker in [('--acceptance-write','COBBLE_RECORDS_WRITE_PASS'),
                          ('--acceptance-reopen','COBBLE_RECORDS_REOPEN_PASS')]:
        result=subprocess.run([app,switch],capture_output=True,encoding='utf-8',check=True,timeout=45)
        assert marker in result.stdout,(result.stdout,result.stderr)
    assert (fresh/'acceptance-records.sqlite').is_file()
    proof=dict(platform=sys.platform,real_process_killed_before_first_publication=True,
               resumed_exact_original_direct_chat_job=True,foreign_chat_could_not_resume=True,
               one_job_only_after_restart=True,reinstalled_generated_records_app=True,
               real_records_write_and_reopen_after_restart=True,
               setup_sha256=sha256(setup.read_bytes()).hexdigest(),
               app_archive_sha256=sha256(archive.read_bytes()).hexdigest())
receipt.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof))
