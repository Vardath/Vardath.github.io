"""Cancel active work after a completed stage without publishing the revoked stage."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

archive,receipt=(Path(x).resolve() for x in sys.argv[1:])
bootstrap=r"""
import sys,time
from pathlib import Path
archive,state,project,ready,released=sys.argv[1:]
sys.path.insert(0,archive)
from cobble.state import State
from cobble.__main__ import main
check=State.publish_work
def hold(self,token,lease,write,**kwargs):
    with self.db() as db:
        pending=db.execute('SELECT original FROM work WHERE id=?',(token,)).fetchone()[0]
    if 'beta.csv' in pending:
        Path(ready).touch()
        end=time.monotonic()+35
        while not Path(released).exists() and time.monotonic()<end:
            time.sleep(.05)
        if not Path(released).exists():
            raise AssertionError('The competing stop command never finished')
    return check(self,token,lease,write,**kwargs)
State.publish_work=hold
raise SystemExit(main(['--state',state,'--workspace',project,
                       '--ask','Build a local project bundle from launch.json.']))
"""
with TemporaryDirectory(prefix='cobble-cancel-publishing-') as temp:
    root=Path(temp).resolve()
    project=root/'current project'
    other=root/'other project'
    project.mkdir()
    other.mkdir()
    state=root/'state.sqlite'
    ready=root/'second-stage-ready'
    released=root/'stop-finished'
    (project/'alpha.csv').write_text('name,value\nalpha,13\n',encoding='utf-8')
    (project/'beta.csv').write_text('name,value\nbeta,52\n',encoding='utf-8')
    (other/'extra.csv').write_text('name,value\nindependent,71\n',encoding='utf-8')
    (project/'launch.json').write_text(json.dumps({'bundle':'held.zip','tasks':[
        {'id':'first','kind':'report','input':'alpha.csv','after':[]},
        {'id':'second','kind':'report','input':'beta.csv','after':['first']}]}),encoding='utf-8')
    def ask(folder,text):
        app=subprocess.run([sys.executable,'-I',archive,'--state',state,'--workspace',folder,'--ask',text],
                           capture_output=True,encoding='utf-8',check=True,timeout=22)
        return json.loads(app.stdout)['response']

    process=subprocess.Popen([sys.executable,'-I','-c',bootstrap,archive,state,project,ready,released],
                             stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8')
    try:
        end=time.monotonic()+25
        while not ready.exists() and process.poll() is None and time.monotonic()<end:
            time.sleep(.08)
        assert ready.exists() and process.poll() is None,'The second real artifact did not reach publication'
        first=project/'alpha-report.html'
        assert b'<td>13</td>' in first.read_bytes()
        digest=sha256(first.read_bytes()).hexdigest()
        assert 'No active or interrupted job #1' in ask(other,'Cancel job #1.')
        with closing(sqlite3.connect(state)) as db:
            assert db.execute('SELECT state FROM work WHERE id=1').fetchone()==('running',)
        assert 'Cancelled job #1' in ask(project,'Stop the current job.')
        assert 'cancelled' in ask(project,'How is job #1 going?').lower()
        assert not (project/'beta-report.html').exists()
        ask(other,'Build a local web report from extra.csv.')
        assert b'<td>71</td>' in (other/'extra-report.html').read_bytes()
        released.touch()
        out,err=process.communicate(timeout=28)
        assert process.returncode==0,(out,err)
    finally:
        if process.poll() is None:
            process.kill()
            process.communicate(timeout=10)
    assert not (project/'beta-report.html').exists() and not (project/'held.zip').exists()
    assert sha256(first.read_bytes()).hexdigest()==digest
    with closing(sqlite3.connect(state)) as db:
        rows=db.execute('SELECT id,state FROM work ORDER BY id').fetchall()
        leases=db.execute('SELECT COUNT(*) FROM work_leases').fetchone()[0]
    assert rows==[(1,'cancelled'),(2,'complete'),(3,'cancelled'),(4,'complete')],rows
    assert leases==0,leases
    report={'platform':sys.platform,'active_parent_and_child_stopped':True,'revoked_publication_blocked':True,
            'existing_verified_file_unchanged':True,'separate_project_unaffected':True,
            'ordinary_stop_selected_sole_active_project':True,
            'stop_stayed_out_of_work_queue':True,'app_archive_sha256':sha256(archive.read_bytes()).hexdigest()}
    print(json.dumps(report))
    receipt.write_text(json.dumps(report,indent=2),encoding='utf-8')
