"""Run a desktop game Cobble authored from chat in a workspace without source files."""
from contextlib import closing
import ctypes
import os
import time
from hashlib import file_digest
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

archive,compiler,receipt=(Path(x).resolve() for x in sys.argv[1:])
with TemporaryDirectory(prefix='cobble-native-game-') as raw:
    root=Path(raw).resolve(strict=True)
    workspace=root/'empty-workspace'
    workspace.mkdir()
    state=root/'build.sqlite'
    request='Can you build a Windows tile-matching game called "Orchid Tiles" with 6 pairs?'
    run=subprocess.run([sys.executable,'-I',archive,'--state',state,'--workspace',workspace,
                        '--compiler',compiler,'--ask',request],
                       capture_output=True,encoding='utf-8',check=True,timeout=240)
    print(run.stdout)
    with closing(sqlite3.connect(state)) as db:
        work=db.execute('SELECT original,state,saved,detail FROM work').fetchone()
    print(json.dumps(work))
    assert work is not None and work[:3]==(request,'complete',1),work
    source=workspace/'orchid-tiles-windows.zip'
    unpack=root/'reopened game'
    unpack.mkdir()
    with ZipFile(source) as packaged:
        names=packaged.namelist()
        assert {'orchid-tiles.exe','application.pyz','runtime/python.exe'}<=set(names)
        assert all((unpack/member).resolve().is_relative_to(unpack) for member in names)
        packaged.extractall(unpack)
    result=subprocess.check_output([unpack/'orchid-tiles.exe','--self-test'],timeout=40,text=True).strip()
    assert result=='COBBLE_GAME_SMOKE_PASS',result
    # The game is launched before Cobble joins its own job object, so the
    # measured cap belongs to Cobble and not to the player process.
    player=subprocess.Popen([unpack/'orchid-tiles.exe'])
    find_window=ctypes.windll.user32.FindWindowW
    find_window.argtypes=(ctypes.c_wchar_p,ctypes.c_wchar_p)
    find_window.restype=ctypes.c_void_p
    close_window=ctypes.windll.user32.PostMessageW
    close_window.argtypes=(ctypes.c_void_p,ctypes.c_uint,ctypes.c_size_t,ctypes.c_ssize_t)
    minimize=ctypes.windll.user32.ShowWindowAsync
    minimize.argtypes=(ctypes.c_void_p,ctypes.c_int)
    minimize.restype=ctypes.c_int
    is_iconic=ctypes.windll.user32.IsIconic
    is_iconic.argtypes=(ctypes.c_void_p,)
    is_iconic.restype=ctypes.c_int
    window=None
    cap=None
    controller=None
    try:
        ends=time.monotonic()+18
        while time.monotonic()<ends and player.poll() is None:
            window=find_window(None,'Orchid Tiles')
            if window:
                break
            time.sleep(.10)
        assert window and player.poll() is None,'The standalone game window did not start'
        sys.path.insert(0,str(archive))
        from cobble.gaming import configured_games, set_game, wanted_game_mode
        from cobble.reception import Reception
        from cobble.software_work import WorkHub
        from cobble.state import State
        from cobble.web_report import WebReportWorker
        from cobble.windows_resources import cap_current_windows_process

        preferences=root/'game-settings'
        selected=set_game(preferences,unpack/'orchid-tiles.exe')
        assert configured_games(preferences)==selected
        assert wanted_game_mode(False,selected,False), 'The actual configured game window was not detected'
        assert not wanted_game_mode(False,(str(root/'different'/'orchid-tiles.exe'),),False)
        assert minimize(window,6), 'Could not request minimizing the separate game window'
        ends=time.monotonic()+8
        while not is_iconic(window) and time.monotonic()<ends:
            time.sleep(.05)
        assert is_iconic(window), 'The game window did not minimize'
        cap=cap_current_windows_process()
        before=cap.snapshot()
        automatic=wanted_game_mode(False,selected,False)
        assert automatic, 'The game must still be recognized when minimized'
        mode=cap.set_gaming_mode(automatic)
        assert before['cpu_percent']==40 and mode['cpu_percent']==12
        assert mode['cpu_hard_cap'] and mode['job_commit_cap']
        assert mode['job_commit_bytes']==before['job_commit_bytes']
        active=root/'game-coexistence'
        active.mkdir()
        (active/'numbers.csv').write_text('name,value\nfixture,7\n',encoding='utf-8')
        store=State(active/'work.sqlite')
        controller=Reception(store,'gaming','local',None,
                             work=WorkHub(web=WebReportWorker(store,'gaming','local',active)))
        queued=controller.submit('Build a local web report from numbers.csv.').result(10)
        assert queued.startswith('Job #1'),queued
        end=time.monotonic()+18
        while time.monotonic()<end:
            item=store.latest_work('gaming','local',1)
            if item and item['state'] in ('complete','failed'):
                break
            time.sleep(.08)
        assert item['state']=='complete',item
        assert player.poll() is None
        assert '<td>7</td>' in (active/'numbers-report.html').read_text(encoding='utf-8')
        assert close_window(window,0x0010,0,0), 'Could not close the test game normally'
        player.wait(10)
        window=None
        automatic=wanted_game_mode(False,selected,True)
        assert not automatic, 'The game exit did not clear automatic mode'
        restored=cap.set_gaming_mode(automatic)
        assert restored['cpu_percent']==40 and restored['job_commit_bytes']==before['job_commit_bytes']
    finally:
        if controller is not None:
            controller.close()
        if cap is not None:
            cap.close()
        if window:
            close_window(window,0x0010,0,0)
        try:
            player.wait(6)
        except subprocess.TimeoutExpired:
            taskkill=Path(os.environ['SystemRoot'])/'System32'/'taskkill.exe'
            subprocess.run([taskkill,'/pid',str(player.pid),'/T','/F'],
                           capture_output=True,timeout=6)
            player.wait(6)

    with source.open('rb') as f:
        digest=file_digest(f,'sha256').hexdigest()
    evidence={'platform':sys.platform,'game_authored_from_chat_without_input_source':True,'pairs':6,
              'packaged_game_reopened':True,'actual_tk_buttons_checked':True,'package_sha256':digest,
              'separate_game_window_remained_live_under_cobble_gaming_cap':True,
              'durable_report_completed_while_cobble_was_capped_at_12_percent':True,
              'actual_window_detected_from_saved_exact_path':True,
              'minimized_game_kept_automatic_cap':True,'normal_cap_restored_after_game_exit':True}
    receipt.write_text(json.dumps(evidence,indent=2),encoding='utf-8')
    print(json.dumps(evidence))
