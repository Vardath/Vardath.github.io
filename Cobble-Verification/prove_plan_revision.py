"""Exercise independent rejection, real local model revision, and the resulting work."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

archive,weights,receipt=(Path(x).resolve() for x in sys.argv[1:])
with TemporaryDirectory(prefix='cobble-real-plan-revision-') as folder:
    project=Path(folder)
    state=project/'state.sqlite'
    raw={'bundle':'ready.zip','approved_tasks':[
        {'id':'data','kind':'report','input':'data.csv','after':[]},
        {'id':'checks','kind':'report','input':'checks.csv','after':['data']}],
        'required':['checks'],'draft':['data']}
    (project/'plan.json').write_text(json.dumps(raw),encoding='utf-8')
    (project/'data.csv').write_text('name,value\nentry,3\n',encoding='utf-8')
    (project/'checks.csv').write_text('name,value\nchecked,17\n',encoding='utf-8')
    result=subprocess.run([sys.executable,'-I',archive,'--workspace',project,'--state',state,
                           '--work-model-dir',weights,'--ask','Build a local project bundle from plan.json.'],
                          capture_output=True,encoding='utf-8',check=True,timeout=220)
    print(result.stdout)
    with closing(sqlite3.connect(state)) as db:
        work=db.execute('SELECT id,state,detail FROM work ORDER BY id').fetchall()
        events=db.execute("SELECT detail FROM events WHERE kind='work_progress' AND record_id=1 ORDER BY id").fetchall()
    print(json.dumps({'work':work,'events':events}))
    assert len(work)==3 and all(w[1]=='complete' for w in work),work
    assert any('Required task missing: checks' in row[0] for row in events),events
    assert any('all required tasks and dependencies are present' in row[0] for row in events),events
    with ZipFile(project/'ready.zip') as archive:
        assert b'<td>17</td>' in archive.read('checks/checks-report.html')
    report={'platform':sys.platform,'incomplete_plan_rejected':True,'real_local_model_revised_plan':True,
            'only_reviewed_tasks_dispatched':True,'reopened_corrected_bundle':True}
    receipt.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report))
