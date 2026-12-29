"""Prove a saved build brief can drive a real, narrowly approved project milestone."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

archive,compiler,receipt=(Path(x).resolve() for x in sys.argv[1:4])
natural=sys.argv[4:]==['natural']
BRIEF='''Build a local Windows desktop application and provide its eventual installer after verification.

# Workshop capacity

## Calculate workshop capacity

The integer hours value is from 1 to 12. Capacity is six times hours plus one. Provide a companion HTML report for the recorded example.

## Manage calendars

Calendar records must be durable and survive restart without contacting any external provider. This is a separate requirement.

## Ship and verify

### Scenario A — Reopen

The full application must be reopened after installation. A single companion executable does not count as the complete application.
'''

with TemporaryDirectory(prefix='cobble-brief-milestone-') as tmp:
    root=Path(tmp).resolve()
    project=root/'workshop'
    other=root/'unrelated'
    project.mkdir(); other.mkdir()
    state=root/'state.sqlite'
    def ask(scope,question):
        result=subprocess.run([sys.executable,archive,'--state',state,'--workspace',scope,
                               '--compiler',compiler,'--ask',question],
                              capture_output=True,encoding='utf-8',timeout=200)
        if result.returncode:
            raise RuntimeError(result.stderr)
        return json.loads(result.stdout)['response']
    def write(name,value):
        (project/name).write_text(json.dumps(value),encoding='utf-8')
    write('capacity.json',{'name':'capacity','inputs':[{'name':'hours','min':1,'max':12}],
                           'formula':'hours * 6 + 1','examples':[{'args':[4],'expected':25}]})
    (project/'data.csv').write_text('hour,capacity\n4,25\n',encoding='utf-8')
    if not natural:
        write('launch.json',{'bundle':'milestone.zip','tasks':[
            {'id':'native','kind':'formula','input':'capacity.json','after':[]},
            {'id':'table','kind':'report','input':'data.csv','after':['native']}]})
    status=ask(project,BRIEF)
    assert 'Job #1' in status and 'No executable has been built' in status,status
    owner_request=('Run section 1 of brief job #1: Build a calculator from capacity.json and make an HTML report '
                   'from data.csv. Package their checked outputs as milestone.zip.' if natural else
                   'Run section 1 of brief job #1 using launch.json.')
    assert 'No milestone was started' in ask(other,owner_request)
    assert 'has only 3 requirement sections' in ask(project,'Run section 99 of brief job #1 using launch.json.')
    reply=ask(project,owner_request)
    assert 'Job #2 will verify a build plan for brief job #1, section 1' in reply,reply
    with closing(sqlite3.connect(state)) as db:
        assert db.execute('SELECT original FROM work WHERE id=1').fetchone()[0]==BRIEF
        rows=db.execute('SELECT id,original,state,saved,detail FROM work ORDER BY id').fetchall()
        link=db.execute('SELECT brief_id,section,section_sha256,plan_sha256 FROM commission_milestones WHERE work_id=2').fetchone()
    assert [(r[0],r[2],r[3]) for r in rows]==[(1,'failed',0),(2,'complete',1),(3,'complete',3),(4,'complete',1)],rows
    assert rows[1][1]==owner_request,rows
    brief=BRIEF.encode()
    section=brief[brief.index(b'## Calculate'):brief.index(b'## Manage')]
    assert link[:3]==(1,1,sha256(section).hexdigest())
    if natural:
        assert not (project/'launch.json').exists()
        with closing(sqlite3.connect(state)) as db:
            frozen=json.loads(db.execute('SELECT input_hashes FROM bundle_frozen_inputs WHERE work_id=2').fetchone()[0])
        assert frozen=={label:sha256((project/name).read_bytes()).hexdigest()
                        for label,name in [('step-1','capacity.json'),('step-2','data.csv')]}
    else:
        assert link[3]==sha256((project/'launch.json').read_bytes()).hexdigest()
    with ZipFile(project/'milestone.zip') as zipped:
        evidence=json.loads(zipped.read('verified-output.json'))
        left,right=('step-1','step-2') if natural else ('native','table')
        assert evidence['jobs']=={left:3,right:4},evidence
        assert evidence['brief_milestone']=={'brief_job':1,'section':1,'section_sha256':link[2],
                                            'brief_sha256':sha256(brief).hexdigest()},evidence
        assert evidence['original_manifest_sha256']==link[3],evidence
        name='capacity/capacity.exe' if sys.platform=='win32' else 'capacity/capacity'
        raw=zipped.read(left+'/'+name)
        assert evidence['files'][left][name]==sha256(raw).hexdigest(),evidence
        assert b'<td>25</td>' in zipped.read(right+'/data-report.html')
    binary=root/('exercise.exe' if sys.platform=='win32' else 'exercise')
    binary.write_bytes(raw)
    binary.chmod(0o700)
    assert subprocess.check_output([binary,'4'],timeout=10,text=True).strip()=='25'
    reopened=ask(project,'What is holding up job #1?')
    assert '1/3 sections have a checked milestone, 0 active, 0 stopped or unverified, 2 not started' in reopened,reopened
    assert 'The whole brief and its 1 acceptance scenario is not verified' in reopened,reopened
    scoped=ask(project,'What is the status of section 1 of brief job #1?')
    assert 'Job #2 recorded a checked deliverable' in scoped and 'does not verify the entire section' in scoped,scoped
    with closing(sqlite3.connect(state)) as db:
        assert db.execute('SELECT COUNT(*) FROM work').fetchone()==(4,)
    assert 'already exists' in ask(project,owner_request)
    assert not (other/'milestone.zip').exists()
    result={'platform':sys.platform,'original_brief_preserved':True,'approval_scoped_to_original_section':True,
            'inaccessible_from_another_project':True,'executable_and_report_reopened':True,
            'parent_status_reopened_without_claiming_complete':True,'actual_executable_result':25,
            'no_workflow_manifest_written_by_owner':natural,
            'app_archive_sha256':sha256(archive.read_bytes()).hexdigest()}
    receipt.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result))
