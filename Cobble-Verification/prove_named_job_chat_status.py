"""Ask the installed Windows chat about exact linked-project job numbers."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

archive,receipt=(Path(arg).resolve() for arg in sys.argv[1:])
assert sys.platform=='win32'
BOOTSTRAP=r"""
import json,sys,time,traceback
from pathlib import Path
import tkinter as tk
archive,state_path,home,named,unrelated,marker=sys.argv[1:]
sys.path.insert(0,archive)
from cobble.__main__ import main
from cobble.project_dispatch import ProjectDispatch
from cobble.state import State
state=State(state_path)
assert state.register_named_project(home,'main',named,ProjectDispatch.identify(Path(named)))
named_job=state.register_work(named,'main','Named job',3)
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
        self.deadline=time.monotonic()+17
        self.step=0
        self.after(350,self.check)
    def send(self,question):
        entry=next(w for w in walk(self) if isinstance(w,tk.Text) and w['state']==tk.NORMAL)
        self.update_idletasks()
        entry.focus_force()
        self.update()
        assert entry.winfo_ismapped() and self.focus_get()==entry
        entry.insert('1.0',question)
        entry.event_generate('<Return>',when='now')
        assert entry.get('1.0','end-1c')==''
    def check(self):
        try:
            assert time.monotonic()<self.deadline, ('Direct status timed out',self.step)
            log=next(w for w in walk(self) if isinstance(w,tk.Text) and w['state']==tk.DISABLED).get('1.0','end')
            if self.step==0:
                self.send(f'What is the progress on job #{named_job}?')
                self.step=1
            elif self.step==1 and f'In {named}: Job #{named_job} is running.' in log:
                assert '0/3 planned files saved' in log
                self.send(f'What is the status of job #{private}?')
                self.step=2
            elif self.step==2 and "don't have a record" in log.rsplit('You:',1)[-1]:
                self.send(f'What is the status of job #{foreign}?')
                self.step=3
            elif self.step==3 and "don't have a record" in log.rsplit('You:',1)[-1]:
                self.send(f'Cancel job #{named_job}.')
                self.step=4
            elif self.step==4 and 'No active or interrupted job' in log.rsplit('You:',1)[-1]:
                scopes=((named,'main'),(named,'private'),(unrelated,'main'),(home,'main'))
                assert sum(len(state.list_work(project,chat)) for project,chat in scopes)==3
                assert state.latest_work(named,'main',named_job)['state']=='running'
                assert len(state.history(home,'main'))==4
                Path(marker).write_text(json.dumps({'native_chat_queried_running_named_job':True,
                    'read_real_saved_count':True,'unrelated_project_and_other_chat_excluded':True,
                    'status_did_not_start_work':True,'status_scope_did_not_authorize_cancellation':True}),
                    encoding='utf-8')
                self.destroy()
                return
            self.after(160,self.check)
        except Exception:
            traceback.print_exc()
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
                          encoding='utf-8',capture_output=True,check=True,timeout=40)
    assert marker.is_file(),(result.stdout,result.stderr)
    proof=json.loads(marker.read_bytes())
    proof.update(platform=sys.platform,app_archive_sha256=sha256(archive.read_bytes()).hexdigest())
    receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
    print(json.dumps(proof))
