"""Show real scoped job state in the installed Windows sidebar."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

archive,receipt=(Path(arg).resolve() for arg in sys.argv[1:])
assert sys.platform=='win32'
BOOTSTRAP=r"""
import json,sys,time
from hashlib import sha256
from pathlib import Path
import tkinter as tk
archive,state_path,home,named,unrelated,marker=sys.argv[1:]
sys.path.insert(0,archive)
from cobble.__main__ import main
from cobble.project_dispatch import ProjectDispatch
from cobble.state import State
state=State(state_path)
assert state.register_named_project(home,'main',named,ProjectDispatch.identify(Path(named)))
named_job=state.register_work(named,'main','Named job',1)
foreign=state.register_work(unrelated,'main','Should stay outside the connected projects',1)
private=state.register_work(named,'private','Should stay outside the current conversation',1)
for job in (named_job,foreign,private):
    assert state.claim_work(job)
def walk(widget):
    for child in widget.winfo_children():
        yield child
        yield from walk(child)
class Probe(tk.Tk):
    def __init__(self):
        super().__init__()
        self.deadline=time.monotonic()+18
        self.phase=0
        self.after(350,self.check)
    def send(self,text):
        entry=next(w for w in walk(self) if isinstance(w,tk.Text) and w['state']==tk.NORMAL)
        entry.focus_force()
        self.update()
        assert self.focus_get()==entry
        entry.insert('1.0',text)
        entry.event_generate('<Return>',when='now')
        assert entry.get('1.0','end-1c')==''
    def state_of(self,project,chat,job):
        return state.latest_work(project,chat,job)['state']
    def check(self):
        labels=[str(w['text']) for w in walk(self) if isinstance(w,tk.Label)]
        status=next((x for x in labels if f'Job #{named_job}: running' in x),'')
        log=next(w for w in walk(self) if isinstance(w,tk.Text) and w['state']==tk.DISABLED).get('1.0','end')
        if self.phase==0 and status:
            anything=[tuple(row) for project,chat in ((named,'main'),(named,'private'),(unrelated,'main'),(home,'main'))
                      for row in state.list_work(project,chat)]
            assert 'Named project' in status and f'Job #{foreign}:' not in status and f'Job #{private}:' not in status,status
            assert len(anything)==3,anything
            self.phase=10
            self.send('Are you still working?')
        elif self.phase==10 and f'In {named}: Job #{named_job} is running' in log:
            self.local=state.register_work(home,'main','Concurrent home work',1)
            assert state.claim_work(self.local)
            self.phase=1
            self.send('Stop.')
        elif self.phase==1 and 'Nothing was stopped' in log:
            assert self.state_of(named,'main',named_job)==self.state_of(home,'main',self.local)=='running'
            self.phase=12
            self.send(f'Stop job #{named_job}.')
        elif self.phase==12 and 'No active or interrupted job was changed' in log:
            assert self.state_of(named,'main',named_job)=='running'
            self.phase=2
            self.send(f'Stop job #{named_job} in "{named}".')
        elif self.phase==2 and f'In {named}: Cancelled job #{named_job}' in log:
            assert self.state_of(named,'main',named_job)=='cancelled'
            assert self.state_of(home,'main',self.local)=='running'
            csv=b'item,total\nchalk,31\n'
            (Path(named)/'restart.csv').write_bytes(csv)
            self.resume=state.register_work(named,'main','Build a local web report from restart.csv.',1,
                report_input=('restart.csv',sha256(csv).hexdigest()))
            assert state.claim_work(self.resume)
            with state.db() as db:
                db.execute('UPDATE work_leases SET expires=0 WHERE work_id=?',(self.resume,))
            self.phase=3
            self.send(f'Continue job #{self.resume} in "{named}".')
        elif (self.phase==3 and f'In {named}: Continued the same job #{self.resume}' in log and
                self.state_of(named,'main',self.resume)=='complete'):
            assert b'<td>31</td>' in (Path(named)/'restart-report.html').read_bytes()
            assert len(state.list_work(named,'main'))==2
            assert self.state_of(unrelated,'main',foreign)==self.state_of(named,'private',private)=='running'
            assert self.state_of(home,'main',self.local)=='running'
            Path(marker).write_text(json.dumps({'native_sidebar_showed_named_project':True,
                 'unrelated_project_and_other_chat_excluded':True,'refresh_did_not_create_work':True,
                 'ordinary_status_checked_the_named_job':True,
                 'ambiguous_stop_left_both_jobs_running':True,
                 'project_must_be_named_for_cross_scope_control':True,
                 'exact_chat_stop_changed_only_linked_job':True,
                 'home_chat_continued_same_named_job_and_reopened_report':True}),encoding='utf-8')
            self.destroy()
            return
        if time.monotonic()<self.deadline:
            self.after(120,self.check)
        else:
            self.destroy()

tk.Tk=Probe
raise SystemExit(main(['--workspace',home,'--state',state_path]))
"""
with TemporaryDirectory(prefix='cobble-named-live-progress-') as scratch:
    root=Path(scratch).resolve()
    paths=[root/name for name in ('Home project','Named project','Unrelated project')]
    for path in paths:path.mkdir()
    marker=root/'observed.json'
    result=subprocess.run([sys.executable,'-I','-c',BOOTSTRAP,archive,root/'state.sqlite',*paths,marker],
                          encoding='utf-8',capture_output=True,check=True,timeout=35)
    assert marker.is_file(),(result.stdout,result.stderr)
    proof=json.loads(marker.read_bytes())
    proof.update(platform=sys.platform,app_archive_sha256=sha256(archive.read_bytes()).hexdigest())
    receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
    print(json.dumps(proof))
