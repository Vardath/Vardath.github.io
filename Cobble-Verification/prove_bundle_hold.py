"""Check durable parent-bundle admission across real Cobble process restarts."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

archive,compiler,receipt=(Path(x).resolve() for x in sys.argv[1:])
with TemporaryDirectory(prefix='cobble-bundle-hold-') as name:
    root=Path(name).resolve()
    state=root/'state.sqlite'
    project=root/'held'
    other=root/'other'
    for folder in (project,other):
        folder.mkdir()
        for key,n in (('first',21),('second',45),('cancelled',81)):
            (folder/(key+'.csv')).write_text(f'item,count\n{key},{n}\n',encoding='utf-8')
            (folder/(key+'.json')).write_text(
                json.dumps({'bundle':key+'.zip','tasks':[{'id':'report','kind':'report','input':key+'.csv','after':[]}]}),
                encoding='utf-8')

    def ask(folder,*messages,chat='main'):
        command=[sys.executable,'-I',archive,'--workspace',folder,'--state',state,'--compiler',compiler,'--chat',chat]
        for message in messages:
            command.extend(('--ask',message))
        output=subprocess.run(command,check=True,capture_output=True,text=True,encoding='utf-8',timeout=80)
        return [json.loads(line)['response'] for line in output.stdout.splitlines()]

    assert 'on hold' in ask(project,'Hold project bundles.')[0]
    received=ask(project,*[f'Build a local project bundle from {key}.json.' for key in ('first','second','cancelled')])
    assert all('no worker was started' in row for row in received)
    assert 'on hold' in ask(project,'What is the status of job #2?')[0]
    assert 'have a record' in ask(project,'What is the status of job #2?',chat='other')[0]
    (project/'stray.csv').write_text('item,count\nstray,99\n',encoding='utf-8')
    (project/'collision.json').write_text(
        json.dumps({'bundle':'first.zip','tasks':[{'id':'report','kind':'report','input':'stray.csv','after':[]}]}),
        encoding='utf-8')
    collision=ask(project,'Build a local project bundle from collision.json.',chat='other')[0]
    assert 'already has an unfinished bundle' in collision and 'Job #' not in collision,collision
    assert not (project/'stray-report.html').exists()
    with closing(sqlite3.connect(state)) as db:
        assert db.execute('SELECT id,state,saved FROM work ORDER BY id').fetchall()==[(1,'queued',0),(2,'queued',0),(3,'queued',0)]
    assert not list(project.glob('*.zip')) and not list(project.glob('*.html'))

    # An unrelated project must not inherit this project's hold.
    assert 'will verify' in ask(other,'Build a local project bundle from first.json.')[0]
    assert (other/'first.zip').is_file()
    assert 'Cancelled job #3' in ask(project,'Cancel job #3.')[0]
    assert 'not a queued bundle' in ask(project,'Move job #3 to the front.')[0]
    assert 'not a queued bundle' in ask(other,'Hold project bundles.','Move job #2 first.')[1]
    assert 'first in the bundle queue' in ask(project,'Move job #2 to the front of the queue.')[0]
    assert 'position is 1 of 2' in ask(project,'What is the status of job #2?')[0]
    assert 'position is 2 of 2' in ask(project,'What is the status of job #1?')[0]
    assert not list(project.glob('*.zip')), 'Changing order must not release the hold'
    (project/'first.json').write_text('not the manifest originally accepted',encoding='utf-8')
    assert 'Scheduled queued jobs #2, #1' in ask(project,'Resume project bundles.')[0]
    for key,n in (('first',21),('second',45)):
        with ZipFile(project/(key+'.zip')) as archive_file:
            assert f'<td>{n}</td>'.encode() in archive_file.read(f'report/{key}-report.html')
    assert not (project/'cancelled.zip').exists()
    with closing(sqlite3.connect(state)) as db:
        assert db.execute('SELECT state FROM work WHERE id<=3 ORDER BY id').fetchall()==[('complete',),('complete',),('cancelled',)]
        assert db.execute("SELECT record_id FROM events WHERE project=? AND kind='work_progress' AND new_state='running' "
                          'AND old_state=\'queued\' AND record_id<=3 ORDER BY id',(str(project),)).fetchall()==[(2,),(1,)]
    again=ask(project,'Resume project bundles.')[0]
    assert 'Scheduled queued jobs' not in again
result={'platform':sys.platform,'hold_survived_process_restarts':True,'no_held_worker_claim_or_artifact':True,
        'other_project_kept_working':True,'same_project_bundle_destination_reserved_across_chats':True,'cancelled_work_not_restarted':True,'same_saved_plans_completed_in_queue_order':True,
        'owner_reorder_survived_process_restart':True,'held_queue_positions_from_state':True,
        'foreign_or_cancelled_jobs_cannot_be_promoted':True,
        'app_archive_sha256':sha256(archive.read_bytes()).hexdigest()}
receipt.write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result))
