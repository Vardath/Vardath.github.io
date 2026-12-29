"""Submit one ordinary multi-section brief and reopen two independently verified outputs."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile


archive,compiler,receipt=(Path(arg).resolve() for arg in sys.argv[1:])

BRIEF='''Build a local Windows app with the supporting project files below. Run the marked independent deliverables now.

## Workshop capacity
Deliverable: Build an integer calculator from capacity.json and package as calculator.zip.

## Workshop numbers
Deliverable: Build a web report from usage.csv and package as report.zip.

## Calendar and installer
Build a durable appointment manager that can be reopened without remote access. The final installer needs a separate clean native acceptance run.

### Scenario A — Calendar
Reopen a saved appointment. A calculation program or a report does not satisfy the calendar requirement.
'''

with TemporaryDirectory(prefix='cobble-brief-dispatch-') as folder:
    root=Path(folder).resolve()
    workspace=root/'workshop'
    workspace.mkdir()
    state=root/'state.sqlite'

    def ask(text,where=workspace):
        result=subprocess.run([sys.executable,'-I',archive,'--state',state,'--workspace',where,
                               '--compiler',compiler,'--ask',text],encoding='utf-8',capture_output=True,timeout=230)
        assert result.returncode==0,(result.stdout,result.stderr)
        return json.loads(result.stdout)['response']

    formula={'name':'capacity','inputs':[{'name':'hours','min':1,'max':12}],
             'formula':'hours * 6 + 1','examples':[{'args':[4],'expected':25}]}
    (workspace/'capacity.json').write_text(json.dumps(formula),encoding='utf-8')
    (workspace/'usage.csv').write_text('hour,capacity\n4,25\n',encoding='utf-8')
    assert 'No executable has been built' in ask(BRIEF)
    with closing(sqlite3.connect(state)) as db:
        original,stage=db.execute('SELECT original,state FROM work WHERE id=1').fetchone()
        links=db.execute('SELECT brief_id,section,work_id,section_sha256 FROM commission_milestones ORDER BY section').fetchall()
        states=db.execute('SELECT state FROM work ORDER BY id').fetchall()
    assert original==BRIEF and stage=='waiting_verification',(original,stage)
    assert states==[('waiting_verification',)]+[('complete',)]*4,states
    assert [(row[0],row[1]) for row in links]==[(1,1),(1,2)],links
    assert not list(workspace.glob('*.exe'))
    assert {p.name for p in workspace.glob('*.json')}=={'capacity.json'}
    raw=BRIEF.encode()
    for i,section_start,section_end,filename in (
        (0,b'## Workshop capacity',b'## Workshop numbers','calculator.zip'),
        (1,b'## Workshop numbers',b'## Calendar and installer','report.zip')
    ):
        assert links[i][3]==sha256(raw[raw.index(section_start):raw.index(section_end)]).hexdigest()
        with ZipFile(workspace/filename) as z:
            evidence=json.loads(z.read('verified-output.json'))
            assert evidence['brief_milestone']=={'brief_job':1,'section':i+1,
                     'section_sha256':links[i][3],'brief_sha256':sha256(raw).hexdigest()}
            if i==0:
                name='capacity/capacity.exe' if sys.platform=='win32' else 'capacity/capacity'
                binary=root/('exercise.exe' if sys.platform=='win32' else 'exercise')
                binary.write_bytes(z.read('step-1/'+name))
                binary.chmod(0o700)
                assert subprocess.check_output([binary,'4'],text=True,timeout=10).strip()=='25'
            else:
                assert b'<td>25</td>' in z.read('step-1/usage-report.html')
    status=ask('What is holding up job #1?')
    assert '2/3 sections have a checked milestone, 0 active, 0 stopped or unverified, 1 not started' in status,status
    assert 'The whole brief and its 1 acceptance scenario is not verified' in status,status
    assert 'Job #2 recorded a checked deliverable' in ask('What is the status of section 1 of brief job #1?')
    assert 'No linked work has been started' in ask('How is section 3 of brief job #1 going?')
    with closing(sqlite3.connect(state)) as db:
        assert db.execute('SELECT COUNT(*) FROM work').fetchone()==(5,)
    assert 'Job #1 is waiting for verification' in ask('Is it ready?')

    # Validation of every section happens before any is dispatched.
    bad=root/'bad'
    bad.mkdir()
    for name in ('capacity.json','usage.csv'):
        (bad/name).write_bytes((workspace/name).read_bytes())
    blocked=BRIEF.replace('report.zip','calculator.zip')
    reply=ask(blocked,bad)
    assert 'No executable' in reply,reply
    with closing(sqlite3.connect(state)) as db:
        reason=db.execute('SELECT state,detail FROM work WHERE project=?',(str(bad),)).fetchall()
    assert len(reason)==1 and reason[0][0]=='failed' and 'share output' in reason[0][1],reason
    assert sorted(p.name for p in bad.iterdir())==['capacity.json','usage.csv']
    result={'platform':sys.platform,'one_submit_starts_both_linked_deliverables':True,
            'actual_executable_run_and_web_report_reopened':True,'live_read_only_section_status':True,'original_preserved':True,
            'invalid_second_step_blocks_entire_dispatch':True,'unsupported_requirements_still_open':True,
            'app_archive_sha256':sha256(archive.read_bytes()).hexdigest()}
    receipt.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result))
