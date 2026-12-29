"""Amend a genuinely running project without publishing its obsolete report."""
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

archive,receipt=(Path(x).resolve() for x in sys.argv[1:3])
assert len(sys.argv) in (3,4)
model=Path(sys.argv[3]).resolve(strict=True) if len(sys.argv)==4 else None
BOOTSTRAP=r'''
import sys,time
from pathlib import Path
archive,state,folder,ready,release=sys.argv[1:]
sys.path.insert(0,archive)
from cobble.state import State
from cobble.__main__ import main
publication=State.publish_work
def hold(self,token,lease,write,**kwargs):
    with self.db() as db:
        original=db.execute('SELECT original FROM work WHERE id=?',(token,)).fetchone()[0]
    if 'obsolete.csv' in original:
        Path(ready).touch()
        limit=time.monotonic()+150
        while not Path(release).exists() and time.monotonic()<limit:
            time.sleep(.05)
        if not Path(release).exists():
            raise AssertionError('Test never released the obsolete worker')
    return publication(self,token,lease,write,**kwargs)
State.publish_work=hold
raise SystemExit(main(['--workspace',folder,'--state',state,'--ask','Build a local project bundle from original.json.']))
'''
with TemporaryDirectory(prefix='cobble-amend-running-') as tmp:
    root=Path(tmp).resolve(); project=root/'project'; project.mkdir(); outsider=root/'outside'; outsider.mkdir()
    state=root/'state.sqlite'; ready=root/'ready'; release=root/'release'
    for label,value in [('verified',13),('obsolete',22),('revised',37),('unaffected',41)]:
        (project/(label+'.csv')).write_text(f'name,value\n{label},{value}\n',encoding='utf-8')
    def manifest(name):
        return {'bundle':'project.zip','tasks':[
            {'id':'first','kind':'report','input':'verified.csv','after':[]},
            {'id':'second','kind':'report','input':name+'.csv','after':['first']},
            {'id':'third','kind':'report','input':'unaffected.csv','after':['second']} ]}
    for file,source in [('original','obsolete'),('revision','revised')]:
        (project/(file+'.json')).write_text(json.dumps(manifest(source)),encoding='utf-8')
    (outsider/'elsewhere.csv').write_text('name,value\nother project,94\n',encoding='utf-8')
    def command(folder,text,converse=False):
        args=[sys.executable,'-I',archive,'--state',state,'--workspace',folder,'--ask',text]
        return args+(['--model-dir',model] if converse else [])
    def ask(folder,text):
        run=subprocess.run(command(folder,text),capture_output=True,encoding='utf-8',timeout=20,check=True)
        return json.loads(run.stdout)['response']
    original=subprocess.Popen([sys.executable,'-I','-c',BOOTSTRAP,archive,state,project,ready,release],
                              stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8')
    revision=None
    try:
        limit=time.monotonic()+26
        while not ready.exists() and original.poll() is None and time.monotonic()<limit:
            time.sleep(.05)
        assert ready.exists() and original.poll() is None,'Obsolete stage never reached actual publication barrier'
        first=project/'verified-report.html'; old_first=first.read_bytes(); original_mtime=first.stat().st_mtime_ns
        assert b'<td>13</td>' in old_first
        status=ask(project,'What is happening with job #1?')
        assert 'Job #1 is running' in status and '1 project stage verified' in status,status
        if model is not None:
            question='I am comparing Birch at $64 and Harbour at $51. Which costs less and by how much?'
            check=subprocess.run(command(project,question,True),capture_output=True,encoding='utf-8',
                                 check=True,timeout=95)
            answer=json.loads(check.stdout)['response']
            assert 'Harbour' in answer and '13' in answer,answer
        assert original.poll() is None and not (project/'obsolete-report.html').exists()
        with closing(sqlite3.connect(state)) as db:
            assert db.execute('SELECT COUNT(*) FROM work').fetchone()==(3,)
        assert 'Job #4' in ask(outsider,'Build a local web report from elsewhere.csv.')
        assert b'<td>94</td>' in (outsider/'elsewhere-report.html').read_bytes()
        assert not (project/'elsewhere-report.html').exists()
        assert original.poll() is None
        assert 'already started' in ask(project,'Amend job #1: use revised project plan revision.json.')
        revision_request='Amend job #1: use revised project plan revision.json and replace unpublished work.'
        outside_reply=ask(outsider,revision_request)
        assert 'No document worker' in outside_reply or 'No editable document job' in outside_reply,outside_reply
        with closing(sqlite3.connect(state)) as db:
            assert db.execute('SELECT COUNT(*) FROM amendments WHERE work_id=1').fetchone()==(0,)
        revision=subprocess.Popen(command(project,revision_request),stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                                  text=True,encoding='utf-8')
        end=time.monotonic()+20
        current=None
        while revision.poll() is None and time.monotonic()<end:
            with closing(sqlite3.connect(state)) as db:
                current=db.execute('SELECT state FROM work WHERE id=3').fetchone()
            if current==('cancelled',):
                break
            time.sleep(.05)
        with closing(sqlite3.connect(state)) as db:
            current=db.execute('SELECT state FROM work WHERE id=3').fetchone()
        assert current==('cancelled',),revision.communicate(timeout=5)
        release.touch()
        out,error=revision.communicate(timeout=35)
        assert revision.returncode==0,(out,error)
        assert 'changed, unpublished report stage was stopped' in json.loads(out)['response'],out
        out,error=original.communicate(timeout=30)
        assert original.returncode==0,(out,error)
    finally:
        release.touch()
        for process in [original,revision]:
            if process is not None and process.poll() is None:
                process.kill()
                process.communicate(timeout=10)
    assert not (project/'obsolete-report.html').exists()
    assert first.read_bytes()==old_first and first.stat().st_mtime_ns==original_mtime
    assert b'<td>37</td>' in (project/'revised-report.html').read_bytes()
    assert b'<td>41</td>' in (project/'unaffected-report.html').read_bytes()
    with closing(sqlite3.connect(state)) as db:
        assert db.execute('SELECT id,state FROM work ORDER BY id').fetchall()==[
            (1,'complete'),(2,'complete'),(3,'cancelled'),(4,'complete'),(5,'complete'),(6,'complete')]
        assert db.execute('SELECT task,child FROM bundle_superseded_children WHERE work_id=1').fetchall()==[('second',3)]
        assert db.execute('SELECT body FROM amendments WHERE work_id=1').fetchone()==(
            'use revised project plan revision.json and replace unpublished work.',)
        assert db.execute('SELECT original FROM work WHERE id=1').fetchone()[0]=='Build a local project bundle from original.json.'
    with ZipFile(project/'project.zip') as product:
        manifest_receipt=json.loads(product.read('verified-output.json'))
        assert manifest_receipt['jobs']=={'first':2,'second':5,'third':6}
        assert product.read('first/verified-report.html')==old_first
        assert b'<td>37</td>' in product.read('second/revised-report.html')
        assert not any('obsolete' in path for path in product.namelist())
    result={'platform':sys.platform,'amended_really_running_project':True,
            'unrelated_local_model_reply_during_active_build':model is not None,
            'live_read_only_status_during_build':True,
            'independent_project_finished_before_amendment':True,
            'preserved_accepted_work_bytes_and_mtime':True,'revised_stage_was_executed':True,
            'obsolete_worker_reached_barrier_but_could_not_publish':True,
            'original_and_amendment_remain_in_same_scoped_project':True,
            'app_archive_sha256':sha256(archive.read_bytes()).hexdigest()}
    receipt.write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result))
