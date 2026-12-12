"""A real recurring reminder in a chat-named folder survives application restart."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

archive,receipt=(Path(x).resolve(strict=False) for x in sys.argv[1:])
with TemporaryDirectory(prefix='cobble-project-restart-') as temp:
    root=Path(temp).resolve()
    first=root/'default'
    named=root/'named project'
    first.mkdir()
    named.mkdir()
    state=root/'state.sqlite'

    def app(*args):
        run=subprocess.run([sys.executable,'-I',archive,'--state',state,'--workspace',first,*args],
                           capture_output=True,encoding='utf-8',check=True,timeout=30)
        return json.loads(run.stdout)

    start=datetime.now(timezone.utc).replace(second=0,microsecond=0)+timedelta(minutes=1)
    if start.timestamp()-time.time()<12:
        start+=timedelta(minutes=1)
    timestamp=start.strftime('%Y-%m-%d %H:%M UTC')
    request='Remind me to check the sound mix every day starting '+timestamp+' in folder "'+str(named)+'".'
    created=app('--ask',request)
    assert f'In {named}: Recurring reminder #1 saved' in created['response'],created
    assert app('--dispatch-due')==[]
    time.sleep(max(0,start.timestamp()-time.time()+0.50))
    with ThreadPoolExecutor(max_workers=2) as runner:
        attempts=[runner.submit(app,'--dispatch-due') for _ in range(2)]
        delivered=[result.result() for result in attempts]
    assert sorted(map(len,delivered))==[0,1],delivered
    assert next(x for x in delivered if x)==[f'In {named}: Reminder: check the sound mix'],delivered
    assert app('--dispatch-due')==[]

    named.rename(root/'retired project')
    named.mkdir()
    blocked=app('--ask','Check progress in folder "'+str(named)+'".')
    assert 'changed identity' in blocked['response'],blocked
    assert app('--dispatch-due')==[]
    with closing(sqlite3.connect(state)) as db:
        records=db.execute('SELECT project,next_number,next_due,state FROM recurring_local_reminders').fetchall()
        occurrences=db.execute('SELECT ordinal,occurrence_due FROM recurring_reminder_occurrences').fetchall()
        whole=db.execute("SELECT request FROM chats WHERE project=? AND request=?",(str(named),request)).fetchall()
        jobs=db.execute('SELECT COUNT(*) FROM work').fetchone()[0]
    assert records==[(str(named),1,start.timestamp()+86400,'active')],records
    assert occurrences==[(0,start.timestamp())],occurrences
    assert whole==[(request,)]
    assert jobs==0
    proof={'platform':sys.platform,'real_clock':True,'separate_application_processes':True,
           'second_project_restored_under_original_default_scope':True,
           'delivered_once_after_restart':True,'recurrence_retained':True,
           'replacement_directory_not_reopened':True,'no_work_queued':True,
           'app_archive_sha256':sha256(archive.read_bytes()).hexdigest()}
    print(json.dumps(proof))
    receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
