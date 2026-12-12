"""Verify responsive, scoped chat while a real project is between two completed work stages."""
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
checkpoint=r"""
import sys,time
from pathlib import Path
archive,state,workspace,ready,resume=sys.argv[1:]
sys.path.insert(0,archive)
from cobble.state import State
from cobble.__main__ import main
original=State.verify_bundle_child
def await_owner_test(self,token,lease,stage,files):
    original(self,token,lease,stage,files)
    if stage=='first':
        Path(ready).touch()
        deadline=time.monotonic()+70
        while not Path(resume).exists() and time.monotonic()<deadline:
            time.sleep(.05)
        if not Path(resume).exists():
            raise RuntimeError('Parallel-project test did not release the checkpoint')
State.verify_bundle_child=await_owner_test
raise SystemExit(main(['--state',state,'--workspace',workspace,
    '--ask','Build a local project bundle from launch.json.']))
"""

with TemporaryDirectory(prefix='cobble-parallel-projects-') as raw:
    root=Path(raw).resolve()
    first=root/'first'
    second=root/'second'
    first.mkdir()
    second.mkdir()
    state=root/'shared.sqlite'
    ready=root/'first-report-verified'
    resume=root/'resume'
    (first/'alpha.csv').write_text('name,value\nalpha,41\n',encoding='utf-8')
    (first/'quick.csv').write_text('name,value\nquick,103\n',encoding='utf-8')
    (first/'beta.csv').write_text('name,value\nbeta,67\n',encoding='utf-8')
    (second/'other.csv').write_text('name,value\nother,83\n',encoding='utf-8')
    spec={'bundle':'parallel.zip','tasks':[
        {'id':'first','kind':'report','input':'alpha.csv','after':[]},
        {'id':'second','kind':'report','input':'beta.csv','after':['first']}]}
    (first/'launch.json').write_text(json.dumps(spec),encoding='utf-8')

    def ask(workspace,request):
        out=subprocess.run([sys.executable,'-I',archive,'--state',state,'--workspace',workspace,'--ask',request],
                           capture_output=True,encoding='utf-8',timeout=20,check=True)
        return json.loads(out.stdout)['response']

    process=subprocess.Popen([sys.executable,'-c',checkpoint,archive,state,first,ready,resume],
                             stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8')
    try:
        deadline=time.monotonic()+20
        while not ready.exists() and process.poll() is None and time.monotonic()<deadline:
            time.sleep(.05)
        assert ready.exists(),'The first report did not reach a verified checkpoint'
        digest=sha256((first/'alpha-report.html').read_bytes()).hexdigest()
        response=ask(first,'How is job #1 going?')
        print('First status:',response)
        assert '#1' in response and 'running' in response.lower() and '1 project stage verified' in response.lower(),response
        for followup in ('is it ready or are you still testing and improving?',
                         'Did it get past planning yet?', 'And how many files have been saved so far?'):
            answer=ask(first,followup)
            assert 'Job #1 is running' in answer and '1 project stage verified' in answer,(followup,answer)
        no_cross_talk=ask(second,'What is the status of job #1?')
        print('Second status before work:',no_cross_talk)
        assert "don't have a record" in no_cross_talk.lower(),no_cross_talk
        second_response=ask(second,'Build a local web report from other.csv.')
        print('Second project:',second_response)
        assert b'<td>83</td>' in (second/'other-report.html').read_bytes()
        quick=ask(first,'Build a local web report from quick.csv.')
        assert 'Job #' in quick and b'<td>103</td>' in (first/'quick-report.html').read_bytes()
        for followup in ('still going?', 'are you?', 'Confirm whether you are still working or not.'):
            answer=ask(first,followup)
            assert 'Job #1 is running' in answer and '1 project stage verified' in answer,(followup,answer)
        with closing(sqlite3.connect(state)) as db:
            first_states=db.execute('SELECT state FROM work WHERE project=? ORDER BY id',(str(first),)).fetchall()
            second_states=db.execute('SELECT state FROM work WHERE project=? ORDER BY id',(str(second),)).fetchall()
        assert first_states==[('running',),('complete',),('complete',)] and second_states==[('complete',)],(first_states,second_states)
        assert process.poll() is None and not (first/'parallel.zip').exists()
        assert not (first/'other-report.html').exists() and not (second/'alpha-report.html').exists()
        resume.touch()
        out,err=process.communicate(timeout=25)
        assert process.returncode==0,(out,err)
    finally:
        if process.poll() is None:
            process.kill()
            process.communicate(timeout=10)
    assert sha256((first/'alpha-report.html').read_bytes()).hexdigest()==digest
    assert 'complete' in ask(first,'What is the status of job #1?').lower()
    with ZipFile(first/'parallel.zip') as bundle:
        assert b'<td>41</td>' in bundle.read('first/alpha-report.html')
        assert b'<td>67</td>' in bundle.read('second/beta-report.html')
    with closing(sqlite3.connect(state)) as db:
        final=db.execute('SELECT state FROM work ORDER BY id').fetchall()
    assert final==[('complete',)]*5,final
    result={'platform':sys.platform,'first_project_running_during_status':True,
            'second_project_completed_before_first_resumed':True,'short_status_followups_use_live_work_over_newer_finished_job':True,'status_and_artifacts_isolated':True,
            'both_project_outputs_reopened':True,'app_archive_sha256':sha256(archive.read_bytes()).hexdigest(),
            'test_only_checkpoint_barrier':True}
    print(json.dumps(result))
    receipt.write_text(json.dumps(result,indent=2),encoding='utf-8')
