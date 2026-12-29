"""Use the real report worker across process death, not just a queued-state fixture."""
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
archive,root,state,flag,mode=sys.argv[1:]
sys.path.insert(0,archive)
from cobble.__main__ import main
from cobble.state import State
original=State.publish_work
def pause(self,key,lease,action,**kwargs):
    if mode=='wrote':
        accepted=original(self,key,lease,action,**kwargs)
        if not accepted:
            raise AssertionError('No real report was published')
    Path(flag).touch()
    time.sleep(90)
    return False
State.publish_work=pause
raise SystemExit(main(['--state',state,'--workspace',root,
                       '--ask','Build a local web report from ledger.csv.']))
"""
with TemporaryDirectory(prefix='cobble-report-resume-') as raw:
    def competing(root,state):
        other=subprocess.run([sys.executable,'-I',archive,'--state',state,'--workspace',root,'--chat','another',
                              '--ask','Build a local web report from ledger.csv.'],
                             capture_output=True,encoding='utf-8',check=True,timeout=35)
        answer=json.loads(other.stdout)['response']
        assert 'already has an unfinished report' in answer,answer
        assert 'Job #' not in answer,answer
        with closing(sqlite3.connect(state)) as db:
            assert db.execute('SELECT COUNT(*) FROM work').fetchone()==(1,)
    for mode in ('wrote','staged'):
        root=Path(raw).resolve()/mode
        root.mkdir()
        data=root/'ledger.csv'
        data.write_text('item,total\nPine,37\n',encoding='utf-8')
        final=root/'ledger-report.html'
        state=root/'state.sqlite'
        mark=root/'ready'
        running=subprocess.Popen([sys.executable,'-I','-c',bootstrap,archive,root,state,mark,mode],
                                 stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8')
        try:
            deadline=time.monotonic()+20
            while not mark.exists() and time.monotonic()<deadline and running.poll() is None:
                time.sleep(.05)
            assert mark.is_file() and running.poll() is None,mode
            if mode=='wrote':
                verified=sha256(final.read_bytes()).hexdigest()
                time_written=final.stat().st_mtime_ns
                assert b'<td>37</td>' in final.read_bytes()
            else:
                assert not final.exists()
                competing(root,state)
                assert not final.exists()
            running.kill()
            running.communicate(timeout=8)
        finally:
            if running.poll() is None:
                running.kill()
                running.communicate(timeout=8)
        with closing(sqlite3.connect(state)) as db:
            owner,chat,status,saved=db.execute('SELECT project,chat,state,saved FROM work WHERE id=1').fetchone()
        assert status=='running' and saved==0,(mode,status,saved)
        sys.path.insert(0,str(archive))
        from cobble.state import State
        persisted=State(state)
        assert persisted.detect_expired(owner,chat,clock=lambda:time.time()+7200)==(1,)
        if mode=='staged':
            competing(root,state)
            data.write_text('item,total\nPine,59\n',encoding='utf-8')
        started=subprocess.run([sys.executable,'-I',archive,'--state',state,'--workspace',root,'--ask',
                                'Continue job #1.'],capture_output=True,encoding='utf-8',check=True,timeout=35)
        assert 'Continued the same job #1' in json.loads(started.stdout)['response']
        result=persisted.latest_work(owner,chat,1)
        assert len(persisted.list_work(owner,chat))==1
        if mode=='wrote':
            assert result['state']=='complete' and result['saved']==1,dict(result)
            assert sha256(final.read_bytes()).hexdigest()==verified and final.stat().st_mtime_ns==time_written
        else:
            assert result['state']=='failed' and 'CSV changed' in result['detail'],dict(result)
            assert not final.exists()
    proof={'platform':sys.platform,'resumed_same_report_job':True,'adopted_exact_file_without_overwrite':True,
           'same_project_other_chat_cannot_compete_before_recovery':True,
           'changed_csv_refused_after_restart':True,'no_replacement_jobs':True,
           'app_archive_sha256':sha256(archive.read_bytes()).hexdigest()}
    print(json.dumps(proof))
    receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
