"""Lose a child worker while its parent is alive; resume the same verified project."""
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
HOOK=r'''
import sys,time
from pathlib import Path
archive,state,folder,ready,release=sys.argv[1:]
sys.path.insert(0,archive)
from cobble.state import State
from cobble.__main__ import main
publication=State.publish_work
def hold(self,token,lease,write,**kwargs):
    if token==3:
        Path(ready).touch()
        limit=time.monotonic()+35
        while not Path(release).exists() and time.monotonic()<limit:
            time.sleep(.05)
        if not Path(release).exists():
            raise AssertionError('Test did not release the expired worker')
    return publication(self,token,lease,write,**kwargs)
State.publish_work=hold
raise SystemExit(main(['--workspace',folder,'--state',state,'--ask','Build a local project bundle from project.json.']))
'''
with TemporaryDirectory(prefix='cobble-child-expiry-') as tmp:
    root=Path(tmp).resolve()
    project=root/'project'; project.mkdir()
    state=root/'state.sqlite'; ready=root/'ready'; release=root/'release'
    for name,value in [('first',11),('second',41)]:
        (project/(name+'.csv')).write_text(f'name,value\n{name},{value}\n',encoding='utf-8')
    (project/'project.json').write_text(json.dumps({'bundle':'project.zip','tasks':[
        {'id':'first','kind':'report','input':'first.csv','after':[]},
        {'id':'second','kind':'report','input':'second.csv','after':['first']}]}),encoding='utf-8')
    one=subprocess.Popen([sys.executable,'-I','-c',HOOK,archive,state,project,ready,release],
                         stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8')
    def read(query):
        with closing(sqlite3.connect(state)) as db:
            return db.execute(query).fetchall()
    try:
        until=time.monotonic()+20
        while not ready.exists() and one.poll() is None and time.monotonic()<until:
            time.sleep(.05)
        assert ready.exists() and one.poll() is None
        first=project/'first-report.html'; kept=first.read_bytes(); stamp=first.stat().st_mtime_ns
        assert b'<td>11</td>' in kept
        with closing(sqlite3.connect(state)) as db,db:
            assert db.execute('UPDATE work_leases SET expires=0 WHERE work_id=3').rowcount==1
        until=time.monotonic()+12
        states=[]
        while time.monotonic()<until:
            states=read('SELECT id,state FROM work ORDER BY id')
            if states==[(1,'interrupted'),(2,'complete'),(3,'interrupted')]:
                break
            time.sleep(.05)
        assert states==[(1,'interrupted'),(2,'complete'),(3,'interrupted')],states
        assert 'Choose Continue or Cancel' in read('SELECT detail FROM work WHERE id=1')[0][0]
        release.touch()
        output,error=one.communicate(timeout=20)
        assert one.returncode==0,(output,error)
    finally:
        release.touch()
        if one.poll() is None:
            one.kill();one.communicate(timeout=10)
    assert not (project/'second-report.html').exists() and not (project/'project.zip').exists()
    resumed=subprocess.run([sys.executable,'-I',archive,'--workspace',project,'--state',state,
                            '--ask','Continue interrupted job #1.'],capture_output=True,text=True,
                           encoding='utf-8',timeout=25,check=True)
    assert 'Continued the same job #1' in json.loads(resumed.stdout)['response']
    assert read('SELECT id,state FROM work ORDER BY id')==[(1,'complete'),(2,'complete'),(3,'complete')]
    assert first.read_bytes()==kept and first.stat().st_mtime_ns==stamp
    with ZipFile(project/'project.zip') as product:
        assert b'<td>41</td>' in product.read('second/second-report.html')
        assert json.loads(product.read('verified-output.json'))['jobs']=={'first':2,'second':3}
    result={'platform':sys.platform,'detected_lost_worker_without_status_polls':True,
            'parent_paused_without_replacing_original_request':True,'accepted_artifact_unchanged':True,
            'same_parent_and_child_ids_resumed_and_finished':True,
            'app_archive_sha256':sha256(archive.read_bytes()).hexdigest()}
    receipt.write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result))
