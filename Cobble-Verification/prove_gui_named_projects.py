"""Send ordinary Enter-key chat requests through Cobble's real Windows Tk UI."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

archive,receipt=(Path(x).resolve() for x in sys.argv[1:3])
model=Path(sys.argv[3]).resolve(strict=True) if len(sys.argv)==4 else None
bootstrap=r"""
import json,sys,threading,time,traceback
from pathlib import Path
import tkinter as tk
from tkinter import ttk

archive,first,second,state,probe,model=sys.argv[1:]
sys.path.insert(0,archive)
from cobble.state import State
from cobble.__main__ import main

first,second=Path(first),Path(second)
stage=threading.Event()
release=threading.Event()
verified=State.verify_bundle_child
def checkpoint(self,token,lease,name,files):
    verified(self,token,lease,name,files)
    if name=='alpha':
        stage.set()
        if not release.wait(170 if model else 50):
            raise AssertionError('Probe did not release the verified starting stage')
State.verify_bundle_child=checkpoint

def walk(widget):
    for c in widget.winfo_children():
        yield c
        yield from walk(c)

class ProbeRoot(tk.Tk):
    def __init__(self):
        super().__init__()
        self.start=time.monotonic()
        self.note={}
        self.step=0
        self.after(250,self.inspect)
    def send(self,request):
        entry=next(w for w in walk(self) if isinstance(w,tk.Text) and w['state']==tk.NORMAL)
        self.update_idletasks()
        entry.focus_force()
        # Windows delivers focus events separately from the synthetic key.
        # Dispatch them first, and still exercise the real mapped Entry binding.
        self.update()
        assert entry.winfo_ismapped() and self.focus_get()==entry, ('Composer focus',self.step,self.focus_get())
        entry.insert('1.0',request)
        entry.event_generate('<Return>',when='now')
        assert entry.get('1.0','end-1c')=='', ('The real chat Enter binding did not clear the submitted entry',self.step)
    def button(self,label):
        return next(w for w in walk(self) if isinstance(w,ttk.Button) and w['text']==label)
    def queue_rows(self):
        queue=next(w for w in walk(self) if isinstance(w,ttk.Treeview))
        return queue,{str(row[0]):row for row in (queue.item(x,'values') for x in queue.get_children())}
    def inspect(self):
        try:
            if time.monotonic()-self.start>(165 if model else 45):
                raise AssertionError('GUI evidence did not reach step '+str(self.step))
            if self.step==0:
                self.send('Build a local project bundle from launch.json.')
                self.step=1
            elif self.step==1 and stage.is_set():
                self.send('is it ready or are you still testing and improving?')
                self.step=2
            elif self.step==2:
                text=next(w for w in walk(self) if isinstance(w,tk.Text) and w['state']==tk.DISABLED).get('1.0','end')
                if 'Job #1 is running. 1 project stage verified.' in text:
                    self.note['live_status_visible']=True
                    if model:
                        self.send('I am comparing Amber at $61 and Cedar at $49. Which costs less and by how much?')
                        self.step=21
                    else:
                        self.send('Build a local web report from other.csv in '+str(second)+'.')
                        self.step=3
            elif self.step==21:
                text=next(w for w in walk(self) if isinstance(w,tk.Text) and w['state']==tk.DISABLED).get('1.0','end')
                answer=text.rsplit('Receptionist:',1)[-1]
                if 'Cedar' in answer and '12' in answer and 'You:' not in answer:
                    self.note['ordinary_local_model_reply_during_work']=True
                    self.send('Build a local web report from other.csv in '+str(second)+'.')
                    self.step=3
            elif self.step==3 and (second/'other-report.html').is_file():
                text=next(w for w in walk(self) if isinstance(w,tk.Text) and w['state']==tk.DISABLED).get('1.0','end')
                if f'In {second}: Job #3' in text:
                    menu=self.nametowidget(self['menu'])
                    menu.invoke(menu.index('Work Queue'))
                    self.step=4
            elif self.step==4:
                queue,rows=self.queue_rows()
                if (rows.get('1',())[1:3]==(first.name,'running') and
                    rows.get('3',())[1:3]==(second.name,'complete')):
                    self.note['queue_visible_for_both_projects']=True
                    self.note['second_completed_before_first']=True
                    release.set()
                    self.step=5
            elif self.step==5 and (first/'submission.zip').is_file():
                self.note['first_output_exists']=True
                self.button('Hold new bundles').invoke()
                self.send('Build a local project bundle from lower.json.')
                self.step=6
            elif self.step==6:
                self.button('Refresh').invoke()
                queue,rows=self.queue_rows()
                if rows.get('4',())[2:3]==('Queued (held)',):
                    self.send('Build a local project bundle from urgent.json.')
                    self.step=7
            elif self.step==7:
                self.button('Refresh').invoke()
                queue,rows=self.queue_rows()
                if rows.get('5',())[2:3]==('Queued (held)',):
                    assert rows['4'][4]=='Held bundle 1 of 2.'
                    assert rows['5'][4]=='Held bundle 2 of 2.'
                    queue.selection_set('5')
                    queue.event_generate('<<TreeviewSelect>>')
                    self.button('Move bundle first').invoke()
                    _,rows=self.queue_rows()
                    assert rows['5'][4]=='Held bundle 1 of 2.'
                    assert rows['4'][4]=='Held bundle 2 of 2.'
                    assert not (first/'urgent.zip').exists() and not (first/'lower.zip').exists()
                    self.note['held_queue_reordered_in_window']=True
                    self.button('Release bundles').invoke()
                    self.step=8
            elif self.step==8 and (first/'lower.zip').is_file() and (first/'urgent.zip').is_file():
                Path(probe).write_text(json.dumps(self.note),encoding='utf-8')
                self.destroy()
                return
            self.after(80,self.inspect)
        except Exception:
            traceback.print_exc()
            release.set()
            self.destroy()

tk.Tk=ProbeRoot
raise SystemExit(main(['--state',state,'--workspace',str(first)]+(['--model-dir',model] if model else [])))
"""
assert sys.platform=='win32','The actual Windows Tk receipt requires a Windows runner'
with TemporaryDirectory(prefix='cobble-visible-named-projects-') as scratch:
    root=Path(scratch).resolve()
    first=root/'default project'
    second=root/'named project'
    first.mkdir()
    second.mkdir()
    state=root/'state.sqlite'
    marker=root/'gui-result.json'
    (first/'launch.json').write_text(json.dumps({'bundle':'submission.zip','tasks':[
        {'id':'alpha','kind':'report','input':'source.csv','after':[]}]}),encoding='utf-8')
    (first/'source.csv').write_text('name,value\nfirst,29\n',encoding='utf-8')
    for key,n in (('lower',38),('urgent',57)):
        (first/(key+'.json')).write_text(json.dumps({'bundle':key+'.zip','tasks':[
            {'id':'report','kind':'report','input':key+'.csv','after':[]}]}),encoding='utf-8')
        (first/(key+'.csv')).write_text(f'name,value\n{key},{n}\n',encoding='utf-8')
    (second/'other.csv').write_text('name,value\nsecond,71\n',encoding='utf-8')
    output=subprocess.run([sys.executable,'-I','-c',bootstrap,archive,first,second,state,marker,str(model) if model else ''],
                          capture_output=True,encoding='utf-8',check=False,timeout=205 if model else 65)
    assert output.returncode==0 and marker.is_file(),(output.stdout,output.stderr)
    observed=json.loads(marker.read_bytes())
    expected={'live_status_visible':True,'queue_visible_for_both_projects':True,
              'second_completed_before_first':True,'first_output_exists':True,'held_queue_reordered_in_window':True}
    if model:
        expected['ordinary_local_model_reply_during_work']=True
    assert observed==expected,observed
    with ZipFile(first/'submission.zip') as bundle:
        assert b'<td>29</td>' in bundle.read('alpha/source-report.html')
    assert b'<td>71</td>' in (second/'other-report.html').read_bytes()
    with closing(sqlite3.connect(state)) as db:
        rows=db.execute('SELECT id,project,state FROM work ORDER BY id').fetchall()
        starts=db.execute("SELECT record_id FROM events WHERE kind='work_progress' AND old_state='queued' "
                          "AND new_state='running' AND record_id IN (4,5) ORDER BY id").fetchall()
    assert rows==[(i,str(second if i==3 else first),'complete') for i in range(1,8)],rows
    assert starts==[(5,),(4,)],starts
    for key,n in (('lower',38),('urgent',57)):
        with ZipFile(first/(key+'.zip')) as bundle:
            assert f'<td>{n}</td>'.encode() in bundle.read(f'report/{key}-report.html')
    proof={'platform':sys.platform,'actual_tk_enter_and_menu_bindings':True,'both_outputs_reopened':True,
           'app_archive_sha256':sha256(archive.read_bytes()).hexdigest(),**observed}
    print(json.dumps(proof))
    receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
