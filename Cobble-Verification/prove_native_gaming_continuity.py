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
proof=dict(json.loads(output),platform=sys.platform,real_owner_hardware_tested=False,
           app_archive_sha256=sha256(archive.read_bytes()).hexdigest())
receipt.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof))
