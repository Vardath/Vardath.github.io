"""Use the installed chat process after newer work completes during an older job."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

archive, receipt = (Path(arg).resolve() for arg in sys.argv[1:])
sys.path.insert(0,str(archive))
from cobble.state import State

with TemporaryDirectory(prefix='cobble-live-queue-') as tmp:
    root=Path(tmp).resolve()
    state_path=root/'cobble.sqlite'
    state=State(state_path)
    project=str(root)
    main='main'
    held=state.register_work(project,main,'Active first project',3)
    lease=state.claim_work(held)
    state.progress(held,'running','running','Checking the first report source.',1,lease=lease)
    other=state.register_work(project,main,'Queued next project',1)
    private=state.register_work(project,'private','Separate work',3)
    state.claim_work(private)
    (root/'newer.csv').write_text('name,total\nEntry,21\n',encoding='utf-8')

    def ask(text):
        run=subprocess.run([sys.executable,'-I',str(archive),'--state',str(state_path),
                            '--workspace',project,'--chat',main,'--ask',text],
                           check=True,capture_output=True,encoding='utf-8',timeout=45)
        return json.loads(run.stdout)['response']

    assert 'Job #' in ask('Build a local web report from newer.csv.')
    assert b'<td>21</td>' in (root/'newer-report.html').read_bytes()
    later=next(job['id'] for job in state.list_work(project,main) if job['state']=='complete')
    assert later>held
    count=len(state.list_work(project,main))
    summary=ask('Progress?')
    assert f'Job #{held} is running.' in summary, summary
    assert 'Checking the first report source.' in summary and '1/3 planned files saved' in summary,summary
    snapshot=ask('What are my jobs doing right now?')
    assert '2 unfinished jobs' in snapshot,snapshot
    assert f'Job #{other} is queued.' in snapshot and f'Job #{held} is running.' in snapshot,snapshot
    assert f'Job #{private} ' not in snapshot and f'Job #{later} ' not in snapshot,snapshot
    assert f'Job #{later} is complete.' in ask(f'What is the status of job #{later}?')
    assert len(state.list_work(project,main))==count

proof=dict(platform=sys.platform, bare_progress_preferred_older_running_job=True,
           newer_real_report_completed_and_reopened=True, queued_and_running_distinguished=True,
           private_chat_excluded=True, explicit_completed_job_status_available=True,
           status_never_dispatched_work=True, app_archive_sha256=sha256(archive.read_bytes()).hexdigest())
receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
print(json.dumps(proof))
