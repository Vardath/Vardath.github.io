"""Exercise independent rejection, real local model revision, and the resulting work."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

archive,weights,receipt=(Path(x).resolve() for x in sys.argv[1:4])
initial=sys.argv[4:]==["initial"]
with TemporaryDirectory(prefix='cobble-real-plan-revision-') as folder:
    project=Path(folder)
    state=project/'state.sqlite'
    raw={'bundle':'ready.zip','approved_tasks':[
        {'id':'data','kind':'report','input':'data.csv','after':[]},
        {'id':'checks','kind':'report','input':'checks.csv','after':['data']},
        {'id':'optional','kind':'vision','input':'not-required.json','after':[]}],
        'required':['checks'],'draft':'model' if initial else ['data','optional']}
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
    with closing(sqlite3.connect(state)) as db:
        submitted=db.execute('SELECT manifest FROM bundle_work WHERE work_id=1').fetchone()[0]
        approved=db.execute('SELECT manifest FROM bundle_plan_revisions WHERE work_id=1 ORDER BY sequence DESC').fetchone()[0]
        assert json.loads(submitted)==raw
        assert [row['id'] for row in json.loads(approved)['tasks']]==['data','checks']
    if initial:
        assert any('Drafting the initial local plan; no child has been queued' in row[0] for row in events),events
    else:
        assert any('Required task missing: checks' in row[0] for row in events),events
        assert any('Task is not needed for the requested result: optional' in row[0] for row in events),events
    assert any('all required tasks and dependencies are present' in row[0] for row in events),events
    with ZipFile(project/'ready.zip') as result_zip:
        assert b'<td>17</td>' in result_zip.read('checks/checks-report.html')
        assert 'optional' not in json.loads(result_zip.read('verified-output.json'))['jobs']
    report={'platform':sys.platform,'app_archive_sha256':sha256(archive.read_bytes()).hexdigest(),
            'initial_candidate_from_local_model':initial,
            'incomplete_plan_rejected':any('Required task missing:' in row[0] or
                                           ' missing:' in row[0] and 'Dependency of ' in row[0]
                                           for row in events),
            'unrequested_task_rejected':any('Task is not needed for the requested result:' in row[0]
                                            for row in events),
            'model_revised_plan':any('Plan 2 checked' in row[0] or 'Plan 3 checked' in row[0] or
                                     'Plan 4 checked' in row[0] or 'Plan 5 checked' in row[0]
                                     for row in events),
            'only_reviewed_tasks_dispatched':True,'reopened_corrected_bundle':True}
    receipt.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report))
