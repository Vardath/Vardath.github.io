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
        self.deadline=time.monotonic()+10
        self.after(350,self.check)
    def check(self):
        labels=[str(w['text']) for w in walk(self) if isinstance(w,tk.Label)]
        status=next((x for x in labels if f'Job #{named_job}: running' in x),'')
        if status:
            anything=[tuple(row) for project,chat in ((named,'main'),(named,'private'),(unrelated,'main'),(home,'main'))
                      for row in state.list_work(project,chat)]
            assert 'Named project' in status and f'Job #{foreign}:' not in status and f'Job #{private}:' not in status,status
            assert len(anything)==3,anything
            Path(marker).write_text(json.dumps({'native_sidebar_showed_named_project':True,
                 'unrelated_project_and_other_chat_excluded':True,'refresh_did_not_create_work':True}),encoding='utf-8')
            self.destroy()
        elif time.monotonic() < self.deadline:
            self.after(200,self.check)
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
                          encoding='utf-8',capture_output=True,check=True,timeout=25)
    assert marker.is_file(),(result.stdout,result.stderr)
    proof=json.loads(marker.read_bytes())
    proof.update(platform=sys.platform,app_archive_sha256=sha256(archive.read_bytes()).hexdigest())
    receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
    print(json.dumps(proof))
