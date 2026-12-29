"""Kill a real app process at a recorded checkpoint, then resume without duplicate work."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from zipfile import ZipFile

archive,receipt=(Path(x).resolve() for x in sys.argv[1:])
# Test-only pause and short lease; the first worker still produces and verifies a real report.
CHECKPOINT=r"""
import sys,time
from pathlib import Path
archive,flag,state,workspace=sys.argv[1:]
sys.path.insert(0,archive)
from cobble.state import State
from cobble.__main__ import main
checkpoint=State.verify_bundle_child
claim=State.claim_work
def stop_after_checkpoint(self,token,lease,stage,files):
    checkpoint(self,token,lease,stage,files)
    if stage=='first':
        Path(flag).write_text('first child checkpoint committed',encoding='utf-8')
        time.sleep(300)
def short_test_lease(self,token):
    return claim(self,token,ttl=7)
State.verify_bundle_child=stop_after_checkpoint
State.claim_work=short_test_lease
raise SystemExit(main(['--state',state,'--workspace',workspace,
    '--ask','Build a local project bundle from launch.json.']))
"""
with TemporaryDirectory(prefix='cobble-project-restart-') as folder:
    root=Path(folder)
    state=root/'state.sqlite'
    flag=root/'checkpoint.flag'
    workspace=root/'work'
    workspace.mkdir()
    (workspace/'alpha.csv').write_text('stage,value\nalpha,43\n',encoding='utf-8')
    (workspace/'beta.csv').write_text('stage,value\nbeta,63\n',encoding='utf-8')
    plan={'bundle':'submission.zip','tasks':[
        {'id':'first','kind':'report','input':'alpha.csv','after':[]},
        {'id':'second','kind':'report','input':'beta.csv','after':['first']}]}
    (workspace/'launch.json').write_text(json.dumps(plan),encoding='utf-8')
    starter=subprocess.Popen([sys.executable,'-c',CHECKPOINT,archive,flag,state,workspace],
                             stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    try:
        deadline=time.monotonic()+18
        while not flag.is_file() and time.monotonic()<deadline and starter.poll() is None:
            time.sleep(.1)
        if not flag.is_file():
            starter.kill()
            stdout,stderr=starter.communicate(timeout=6)
            raise AssertionError((stdout,stderr))
        first=workspace/'alpha-report.html'
        observed=sha256(first.read_bytes()).hexdigest()
        assert not (workspace/'beta-report.html').exists()
        starter.kill()
        starter.communicate(timeout=8)
    finally:
        if starter.poll() is None:
            starter.kill()
            starter.wait(timeout=8)
    with closing(sqlite3.connect(state)) as db:
        lease=db.execute('SELECT expires FROM work_leases WHERE work_id=1').fetchone()[0]
        assert db.execute('SELECT child FROM bundle_children WHERE work_id=1').fetchall()==[(2,)]
    time.sleep(max(0,lease-time.time()+0.3))
    resumed=subprocess.run([sys.executable,archive,'--state',state,'--workspace',workspace,
                            '--ask','Continue interrupted job #1.'],capture_output=True,encoding='utf-8',
                           check=True,timeout=30)
    assert 'Continued the same job #1' in json.loads(resumed.stdout)['response']
    assert sha256(first.read_bytes()).hexdigest()==observed
    with closing(sqlite3.connect(state)) as db:
        rows=db.execute('SELECT id,state FROM work ORDER BY id').fetchall()
    assert rows==[(1,'complete'),(2,'complete'),(3,'complete')],rows
    with ZipFile(workspace/'submission.zip') as artifact:
        assert b'<td>43</td>' in artifact.read('first/alpha-report.html')
        assert b'<td>63</td>' in artifact.read('second/beta-report.html')
    summary={'platform':sys.platform,'real_process_killed_after_commit':True,'old_artifact_preserved':True,
             'same_job_resumed_only_after_explicit_continue':True,'no_duplicate_jobs':True,
             'reopened_project_bundle_verified':True}
    receipt.write_text(json.dumps(summary,indent=2),encoding='utf-8')
    print(json.dumps(summary))
