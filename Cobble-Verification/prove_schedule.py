from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from pathlib import Path
import json, sqlite3, subprocess, sys, time

archive=Path(sys.argv[1]).resolve(strict=True)
proof=Path(sys.argv[2]).resolve()
proof.mkdir()
state=proof/'schedule.sqlite'
workspace=proof/'workspace'
workspace.mkdir()

def app(*arguments):
    completed=subprocess.run([sys.executable,str(archive),'--state',str(state),
                              '--workspace',str(workspace),*arguments],
                             capture_output=True,encoding='utf-8',check=True,timeout=20)
    return json.loads(completed.stdout)

next_minute=datetime.now(timezone.utc).replace(second=0,microsecond=0)+timedelta(minutes=1)
if next_minute.timestamp()-time.time()<12:
    next_minute+=timedelta(minutes=1)
request='Remind me to check the release log every day starting '+next_minute.strftime('%Y-%m-%d %H:%M UTC')+'.'
first=app('--ask',request)
assert 'Recurring reminder #1 saved' in first['response'], first
assert app('--dispatch-due')==[]
time.sleep(max(0,next_minute.timestamp()-time.time()+0.4))
with ThreadPoolExecutor(2) as pool:
    submitted=[pool.submit(app,'--dispatch-due') for _ in range(2)]
    dispatch=[future.result() for future in submitted]
assert sorted(map(len,dispatch))==[0,1]
assert next(rows for rows in dispatch if rows)==['Reminder: check the release log']
assert app('--dispatch-due')==[]
with sqlite3.connect(state) as db:
    delivered=db.execute('SELECT ordinal,occurrence_due FROM recurring_reminder_occurrences').fetchall()
    next_record=db.execute('SELECT original,next_number,next_due,state FROM recurring_local_reminders').fetchone()
assert delivered==[(0,next_minute.timestamp())]
assert next_record==(request,1,next_minute.timestamp()+86400,'active')
report={'package_sha256':sha256(archive.read_bytes()).hexdigest(),
        'actual_wall_clock_used':True,'creation_exit_restart_verified':True,
        'concurrent_dispatches':2,'delivered_occurrences':len(delivered),
        'next_daily_occurrence_persisted':True,'external_accounts_used':False}
(proof/'receipt.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
print(json.dumps(report))
