"""Run a recurring read-only file check from chat across a real process restart."""
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
from datetime import datetime, timedelta, timezone
from hashlib import file_digest
from pathlib import Path
from tempfile import TemporaryDirectory
import json,sqlite3,subprocess,sys,time

archive,receipt=(Path(v).resolve() for v in sys.argv[1:])
with TemporaryDirectory(prefix='cobble-scheduled-file-proof-') as directory:
    root=Path(directory).resolve()
    state=root/'state.sqlite'
    project=root/'test project'
    project.mkdir()
    other=root/'separate project'
    other.mkdir()
    file=project/'progress.txt'

    def app(*arguments,workspace=project):
        result=subprocess.run([sys.executable,'-I',archive,'--state',state,'--workspace',workspace,*arguments],
                              capture_output=True,encoding='utf-8',timeout=30,check=True)
        return json.loads(result.stdout)

    when=datetime.now(timezone.utc).replace(second=0,microsecond=0)+timedelta(minutes=1)
    if when.timestamp()-time.time()<12:
        when+=timedelta(minutes=1)
    request=f'Check local file "progress.txt" every day starting {when:%Y-%m-%d %H:%M} UTC.'
    file.write_text('Old',encoding='ascii')
    assert 'Recurring file check #1 saved' in app('--ask',request)['response']
    assert app('--dispatch-due')==[]
    # Change input after the scheduling process has closed. Both new processes
    # race to deliver the same due observation; only one transaction may do so.
    file.write_text('New fixture',encoding='ascii')
    time.sleep(max(0,when.timestamp()-time.time()+.3))
    assert app('--dispatch-due',workspace=other)==[]
    with ThreadPoolExecutor(2) as workers:
        futures=[workers.submit(app,'--dispatch-due') for _ in range(2)]
        observations=[f.result() for f in futures]
    assert sorted(map(len,observations))==[0,1],observations
    actual=next(rows[0] for rows in observations if rows)
    assert 'is present, 11 bytes, modified' in actual,actual
    assert app('--dispatch-due')==[]
    assert file.read_text(encoding='ascii')=='New fixture'
    with closing(sqlite3.connect(state)) as db:
        schedule=db.execute('SELECT original,next_number,next_due FROM recurring_local_reminders').fetchone()
        trace=db.execute('SELECT ordinal,occurrence_due FROM recurring_reminder_occurrences').fetchall()
        jobs=db.execute('SELECT count(*) FROM work').fetchone()[0]
    assert schedule==(request,1,when.timestamp()+86400),schedule
    assert trace==[(0,when.timestamp())] and jobs==0,(trace,jobs)
    with archive.open('rb') as source:
        identity=file_digest(source,'sha256').hexdigest()
    summary=dict(platform=sys.platform,app_archive_sha256=identity,real_wall_clock=True,
                 file_metadata_after_restart=True,duplicate_dispatch_blocked=True,
                 isolated_project=True,next_recurrence_persisted=True,external_accounts_used=False)
print(json.dumps(summary))
receipt.write_text(json.dumps(summary,indent=2),encoding='utf-8')
