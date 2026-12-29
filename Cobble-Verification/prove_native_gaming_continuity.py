"""Exercise exact Windows game discovery, CPU transitions and live work together."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

archive,compiler,receipt=(Path(value).resolve() for value in sys.argv[1:])
assert sys.platform=='win32'

game_source=r"""
#define WIN32_LEAN_AND_MEAN
#include <windows.h>

static unsigned score;
static HWND button;
static LRESULT CALLBACK event(HWND window, UINT type, WPARAM w, LPARAM l) {
    switch (type) {
    case WM_CREATE:
        button=CreateWindowW(L"BUTTON",L"Score: 0",WS_CHILD|WS_VISIBLE|BS_PUSHBUTTON,
             35,35,185,50,window,(HMENU)(UINT_PTR)1,((LPCREATESTRUCTW)l)->hInstance,NULL);
        return button ? 0 : -1;
    case WM_COMMAND:
        if (LOWORD(w)==1 && HIWORD(w)==BN_CLICKED) {
            wchar_t label[60];
            wsprintfW(label,L"Score: %u",++score);
            SetWindowTextW(button,label);
        }
        return 0;
    case WM_DESTROY: PostQuitMessage(0); return 0;
    default: return DefWindowProcW(window,type,w,l);
    }
}
int WINAPI WinMain(HINSTANCE h,HINSTANCE previous,LPSTR command,int shown) {
    WNDCLASSW cls={0};
    cls.hInstance=h; cls.lpfnWndProc=event; cls.lpszClassName=L"CobbleCheckedGameFixture";
    cls.hbrBackground=(HBRUSH)(COLOR_WINDOW+1);
    if (!RegisterClassW(&cls)) return 2;
    HWND window=CreateWindowW(cls.lpszClassName,L"Click Sprint",WS_OVERLAPPEDWINDOW,
                 CW_USEDEFAULT,CW_USEDEFAULT,310,175,NULL,NULL,h,NULL);
    if (!window) return 3;
    ShowWindow(window,SW_SHOWNA);
    UpdateWindow(window);
    MSG msg;
    while (GetMessageW(&msg,NULL,0,0)>0) { TranslateMessage(&msg); DispatchMessageW(&msg); }
    return 0;
}
"""
verify=r"""
import json,sys,time
from pathlib import Path
from zipfile import ZipFile
archive,game,root,ready,closed=sys.argv[1:]
sys.path.insert(0,archive)
from cobble.gaming import configured_games,set_game,wanted_game_mode
from cobble.reception import Reception
from cobble.software_work import WorkHub
from cobble.spreadsheet import WorkbookWorker
from cobble.state import State
from cobble.windows_resources import cap_current_windows_process
settings=Path(root)/'settings'
set_game(settings,game)
selected=configured_games(settings)
job=cap_current_windows_process()
def wait_for(expect,current):
    limit=time.monotonic()+20
    while time.monotonic()<limit:
        if wanted_game_mode(False,selected,current)==expect:
            return
        time.sleep(.12)
    raise RuntimeError(f'Windows did not observe the selected game window as {expect}')
try:
    normal=job.snapshot()
    wait_for(True,False)
    gaming=job.set_gaming_mode(True)
    workspace=Path(root)
    (workspace/'game-costs.csv').write_text('Item,Cost\nSound,8\nArt,24\n',encoding='utf-8')
    prompt='Create a spreadsheet from "game-costs.csv" as "game-costs.xlsx" and total the "Cost" column.'
    state=State(workspace/'state.sqlite')
    worker=WorkbookWorker(state,root,'main',workspace)
    reception=Reception(state,root,'main',None,work=WorkHub(spreadsheet=worker))
    try:
        assert 'Job #1' in reception.submit(prompt).result(timeout=10)
        worker.pool.submit(lambda: None).result(timeout=25)
        assert 'is complete' in reception.submit('What is the status of job #1?').result(timeout=10)
    finally:
        reception.close()
    with ZipFile(workspace/'game-costs.xlsx') as workbook:
        assert b'SUM(B2:B3)' in workbook.read('xl/worksheets/sheet1.xml')
    assert wanted_game_mode(False,selected,True)
    assert job.snapshot()['cpu_percent']==12
    Path(ready).touch()
    wait_for(False,True)
    assert Path(closed).is_file()
    restored=job.set_gaming_mode(False)
    assert [entry['cpu_percent'] for entry in (normal,gaming,restored)]==[40,12,40]
    assert len({entry['job_commit_bytes'] for entry in (normal,gaming,restored)})==1
    assert all(entry['cpu_hard_cap'] and entry['job_commit_cap'] for entry in (normal,gaming,restored))
    print(json.dumps({'checked_exact_game_window':True,'ordinary_work_continued_at_gaming_cap':True,
                      'normal_cap_restored_after_game_exit':True,'commit_cap_unchanged':True,
                      'cap_sequence':[40,12,40]}),flush=True)
finally:
    job.close()
"""

verify_native_gui=r'''import json,sys,time,traceback
from pathlib import Path
from zipfile import ZipFile
import tkinter as tk
archive,game,root,ready,result=sys.argv[1:]
sys.path.insert(0,archive)
from cobble import windows_resources
from cobble.gaming import set_game
from cobble.state import State
from cobble.__main__ import main

workspace=Path(root).resolve(strict=True)
state_path=workspace/'state.sqlite'
store=State(state_path)
set_game(workspace,game)
(workspace/'art-work.csv').write_text('Item,Cost\nInk,9\nPaper,12\n',encoding='utf-8')
attach=windows_resources.cap_current_windows_process
holder=[]
def capture(*args,**kwargs):
    job=attach(*args,**kwargs)
    holder.append((job,job.snapshot()))
    return job
windows_resources.cap_current_windows_process=capture

def walk(widget):
    for child in widget.winfo_children():
        yield child
        yield from walk(child)

class Probe(tk.Tk):
    def __init__(self):
        super().__init__()
        self.expires=time.monotonic()+48
        self.phase=0
        self.active_caps=None
        self.after(180,self.check)
    def check(self):
        try:
            assert time.monotonic()<self.expires,('Automatic gaming UI timed out',self.phase,self.title())
            assert len(holder)==1
            job,initial=holder[0]
            cap=job.snapshot()
            assert initial['cpu_percent']==40
            if self.phase==0 and self.title().startswith('Cobble • Gaming mode'):
                assert cap['cpu_percent']==12 and cap['cpu_hard_cap']
                self.active_caps=cap
                field=next(w for w in walk(self) if isinstance(w,tk.Text) and w['state']==tk.NORMAL)
                field.focus_force()
                self.update_idletasks()
                assert field.winfo_ismapped() and self.focus_get()==field
                field.insert('1.0','Create a spreadsheet from "art-work.csv" as "art-work.xlsx" and total the "Cost" column.')
                field.event_generate('<Return>',when='now')
                assert field.get('1.0','end-1c')==''
                self.phase=1
            elif self.phase==1:
                row=store.latest_work(str(workspace),'main',1)
                if row is not None:
                    assert row['state'] not in ('failed','cancelled','interrupted'),dict(row)
                if row is not None and row['state']=='complete':
                    assert cap['cpu_percent']==12 and self.title().startswith('Cobble • Gaming mode')
                    with ZipFile(workspace/'art-work.xlsx') as workbook:
                        assert b'SUM(B2:B3)' in workbook.read('xl/worksheets/sheet1.xml')
                    assert len(store.list_work(str(workspace),'main'))==1
                    Path(ready).touch()
                    self.phase=2
            elif self.phase==2 and self.title()=='Cobble':
                assert cap['cpu_percent']==40 and cap['cpu_hard_cap']
                assert initial['job_commit_bytes']==self.active_caps['job_commit_bytes']==cap['job_commit_bytes']
                assert all(snapshot['job_commit_cap'] for snapshot in (initial,self.active_caps,cap))
                Path(result).write_text(json.dumps({'native_ui_applied_automatic_gaming_cap':True,
                    'real_chat_submission_worked_under_automatic_cap':True,
                    'native_ui_restored_cap_after_real_game_closed':True,
                    'cap_sequence':[40,12,40],'memory_ceiling_unchanged':True}),encoding='utf-8')
                self.destroy()
                return
            self.after(180,self.check)
        except Exception:
            traceback.print_exc()
            self.destroy()

tk.Tk=Probe
raise SystemExit(main(['--state',str(state_path),'--workspace',str(workspace)]))
'''

def check_actual_window(game,root,archive):
    scope=root/'foreground-window-check'
    scope.mkdir()
    ready=scope/'guicheck-ready'
    route=scope/'graphic-result.json'
    game_process=subprocess.Popen([game],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    app=subprocess.Popen([sys.executable,'-I','-c',verify_native_gui,archive,game,scope,ready,route],
                         stdout=subprocess.PIPE,stderr=subprocess.PIPE,encoding='utf-8')
    try:
        import time
        deadline=time.monotonic()+43
        while not ready.is_file() and app.poll() is None and game_process.poll() is None and time.monotonic()<deadline:
            time.sleep(.12)
        passed_under_cap=ready.is_file() and game_process.poll() is None
        if game_process.poll() is None:
            game_process.terminate()
        game_process.wait(timeout=10)
        output,error=app.communicate(timeout=20)
        assert passed_under_cap and app.returncode==0 and route.is_file(),(output,error)
        return json.loads(route.read_text(encoding='utf-8'))
    finally:
        for child in (game_process,app):
            if child.poll() is None:
                child.kill()
                child.wait(timeout=8)


with TemporaryDirectory(prefix='cobble-real-game-cap-') as directory:
    root=Path(directory).resolve()
    source=root/'sprint.c'
    game=root/'click-sprint.exe'
    ready=root/'report-finished'
    closed=root/'closing-game'
    source.write_text(game_source,encoding='utf-8')
    compiled=subprocess.run([compiler,'cc','-target','x86_64-windows-gnu',source,'-o',game,'-luser32',
                             '-Wl,--subsystem,windows'],capture_output=True,encoding='utf-8',timeout=120)
    assert compiled.returncode==0 and game.is_file(),(compiled.stdout,compiled.stderr)
    independent=subprocess.Popen([game],stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
    probe=subprocess.Popen([sys.executable,'-I','-c',verify,archive,game,root,ready,closed],
                           stdout=subprocess.PIPE,stderr=subprocess.PIPE,encoding='utf-8')
    try:
        import time
        give_up=time.monotonic()+68
        while not ready.is_file() and probe.poll() is None and independent.poll() is None and time.monotonic()<give_up:
            time.sleep(.1)
        reached=ready.is_file() and independent.poll() is None
        closed.touch()
        if independent.poll() is None:
            independent.terminate()
        independent.wait(timeout=10)
        output,error=probe.communicate(timeout=25)
        assert reached and probe.returncode==0,(output,error)
    finally:
        for proc in (independent,probe):
            if proc.poll() is None:
                proc.kill()
                proc.wait(timeout=8)
    gui_proof=check_actual_window(game,root,archive)
proof=dict(json.loads(output),**{key:value for key,value in gui_proof.items() if key!='cap_sequence'},
           platform=sys.platform,real_owner_hardware_tested=False,
           app_archive_sha256=sha256(archive.read_bytes()).hexdigest())
receipt.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof))
