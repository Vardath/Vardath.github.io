"""A single real Cobble process sends work to separately named folders from chat."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

archive,receipt=(Path(x).resolve() for x in sys.argv[1:])
bootstrap=r"""
import sys,time
from pathlib import Path
archive,first,second,state,ready=sys.argv[1:]
sys.path.insert(0,archive)
from cobble.__main__ import main,scoped_work_queue
from cobble.project_dispatch import ProjectDispatch
from cobble.state import State

checkpoint=State.verify_bundle_child
send=ProjectDispatch.submit
def verified(self,token,lease,stage,files):
    checkpoint(self,token,lease,stage,files)
    if stage=='alpha':
        Path(ready).touch()
        deadline=time.monotonic()+20
        while not (Path(second)/'other-report.html').exists() and time.monotonic()<deadline:
            time.sleep(.05)
        if not (Path(second)/'other-report.html').is_file():
            raise RuntimeError('Second project did not produce independent work')
def stable_probe(self,message):
    if message.startswith('How is job'):
        deadline=time.monotonic()+15
        while not Path(ready).is_file() and time.monotonic()<deadline:
            time.sleep(.05)
    reply=send(self,message)
    if message.startswith('What is the status of job #3'):
        rows=scoped_work_queue(self.home,self)
        assert {owner.project for owner,row in rows}=={first,second}
        assert {row['id'] for owner,row in rows}=={1,2,3}
    return reply

State.verify_bundle_child=verified
ProjectDispatch.submit=stable_probe
destination=second if sys.platform=='win32' else '"'+second+'"'
raise SystemExit(main(['--state',state,'--workspace',first,
    '--ask','Build a local project bundle from launch.json.',
    '--ask','How is job #1 going?',
    '--ask','Build a local web report from other.csv in '+destination+'.',
    '--ask','What is the status of job #3 in '+destination+'?']))
"""
with TemporaryDirectory(prefix='cobble-named-projects-') as raw:
    root=Path(raw).resolve()
    first=root/'first project'
    second=root/'second project'
    first.mkdir()
    second.mkdir()
    db_path=root/'state.sqlite'
    ready=root/'first-stage-verified'
    (first/'source.csv').write_text('name,value\nstart,31\n',encoding='utf-8')
    (second/'other.csv').write_text('name,value\nanother,97\n',encoding='utf-8')
    (first/'launch.json').write_text(json.dumps({'bundle':'submission.zip','tasks':[
        {'id':'alpha','kind':'report','input':'source.csv','after':[]}]}),encoding='utf-8')
    result=subprocess.run([sys.executable,'-I','-c',bootstrap,archive,first,second,db_path,ready],
                          capture_output=True,text=True,encoding='utf-8',check=False,timeout=55)
    assert result.returncode==0,(result.stdout,result.stderr)
    replies=[json.loads(line) for line in result.stdout.splitlines()]
    assert len(replies)==4,replies
    assert 'Job #1 is running' in replies[1]['response'] and '1 project stage verified' in replies[1]['response'],replies
    assert replies[2]['response'].startswith(f'In {second}: Job #'),replies
    assert replies[3]['response'].startswith(f'In {second}: Job #3'),replies
    with ZipFile(first/'submission.zip') as final:
        assert b'<td>31</td>' in final.read('alpha/source-report.html')
    assert b'<td>97</td>' in (second/'other-report.html').read_bytes()
    assert not (first/'other-report.html').exists() and not (second/'source-report.html').exists()
    with closing(sqlite3.connect(db_path)) as db:
        jobs=db.execute('SELECT project,state FROM work ORDER BY id').fetchall()
        prompts=db.execute('SELECT project,request FROM chats ORDER BY id').fetchall()
        owner_turns=db.execute('SELECT work_id,chat_turn FROM work_originating_turn ORDER BY work_id').fetchall()
    assert owner_turns==[(1,1),(3,3)],owner_turns
    assert jobs==[(str(first),'complete'),(str(first),'complete'),(str(second),'complete')],jobs
    assert prompts[2][0]==str(second) and str(second) in prompts[2][1],prompts
    def ask_in(directory,text):
        query=f'{text} in folder "{directory}".'
        result=subprocess.check_output([sys.executable,'-I',archive,'--state',db_path,'--workspace',first,'--ask',query],
                                       encoding='utf-8',timeout=35)
        return json.loads(result)['response']
    replay=ask_in(second,'What did I ask for in job #3')
    assert replay==f'In {second}: Original request for job #3:\n\n'+prompts[2][1],replay
    assert 'no linked original request' in ask_in(first,'What did I ask for in job #3')
    with closing(sqlite3.connect(db_path)) as db:
        assert db.execute('SELECT COUNT(*) FROM work').fetchone()[0]==3
    proof={'platform':sys.platform,'same_cobble_process':True,'explicit_chat_destination':True,
           'exact_owner_turn_retrieved_from_named_job_after_restart':True,
           'original_destination_retained_in_chat':True,'no_folder_picker_required':True,
           'two_native_outputs_reopened':True,'live_status_did_not_queue_work':True,
           'one_queue_snapshot_included_both_projects':True,
           'app_archive_sha256':sha256(archive.read_bytes()).hexdigest()}
    print(json.dumps(proof))
    receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
