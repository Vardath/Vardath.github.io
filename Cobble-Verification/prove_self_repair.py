"""Ask real Cobble to prepare a scoped contrast repair; verify before and after approval."""
from contextlib import closing
from hashlib import sha256
import io
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

app,receipt=(Path(value).resolve() for value in sys.argv[1:])
THEME='cobble/ui/chat_interface.py'
INFO='cobble/build-info.json'
WINDOW=r"""
import json,sys,tkinter as tk
sys.path.insert(0,sys.argv[1])
from cobble.ui.chat_interface import create_chat
root=tk.Tk()
root.geometry('780x500')
chat=create_chat(root,lambda _ :None)
chat.pack(expand=True,fill='both')
root.update()
def colors():
    result=[]
    for item in chat.winfo_children():
        if isinstance(item,tk.Canvas):
            lines=item.find_withtag('lattice')
            assert lines
            result.append(sorted(set(item.itemcget(line,'fill') for line in lines)))
    assert len(result)==3,result
    return result
startup=colors()
palette=next(frame for frame in chat.winfo_children()
             if isinstance(frame,tk.Frame) and [w['text'] for w in frame.winfo_children() if isinstance(w,tk.Button)]==['Light','Dark'])
palette.winfo_children()[0].invoke()
root.update()
light=colors()
palette.winfo_children()[1].invoke()
root.update()
dark=colors()
root.destroy()
print(json.dumps({'startup':startup,'light':light,'restored_dark':dark}))
"""


def hexhash(content):
    return sha256(content).hexdigest()


def invoke(*args,error=False):
    result=subprocess.run([sys.executable,'-I',app,*args],text=True,encoding='utf-8',
                          capture_output=True,timeout=90)
    if error:
        assert result.returncode!=0,result.stdout
        return result.stderr
    assert result.returncode==0,(result.stdout,result.stderr)
    return json.loads(result.stdout)


def visual(selected):
    run=subprocess.run([sys.executable,'-I','-c',WINDOW,selected],text=True,
                       encoding='utf-8',capture_output=True,timeout=35)
    assert run.returncode==0,(run.stdout,run.stderr)
    return json.loads(run.stdout)


with TemporaryDirectory(prefix='cobble-self-source-repair-') as folder:
    root=Path(folder).resolve()
    state=root/'work.sqlite'
    bundle=root/'contrast.zip'
    prior=root/'prior.zip'
    original=app.read_bytes()
    wanted='Prepare a separate trial to fix Cobble\'s dark lattice contrast as contrast.zip at version 0.2.0.'
    reply=invoke('--state',state,'--workspace',root,'--ask',wanted)
    assert 'will not install anything' in reply['response'],reply
    with closing(sqlite3.connect(state)) as store:
        order=store.execute('SELECT original,state,saved FROM work').fetchone()
    assert order==(wanted,'complete',1),order
    assert app.read_bytes()==original and bundle.is_file()
    with ZipFile(bundle) as release:
        prepared=release.read('Cobble.pyz')
        changes=json.loads(release.read('change.json'))
    assert changes['before_ratio']<3.0<changes['after_ratio'] and not changes['activation_approved'],changes
    with ZipFile(io.BytesIO(original)) as a, ZipFile(io.BytesIO(prepared)) as b:
        assert set(a.namelist())==set(b.namelist())
        diff={name for name in a.namelist() if a.read(name)!=b.read(name)}
        assert diff=={THEME,INFO},diff
        original_theme=a.read(THEME)
        assert original_theme.count(changes['before'].encode())==2
        assert b.read(THEME)==original_theme.replace(changes['before'].encode(),changes['after'].encode())
    with ZipFile(prior,'x') as base:
        base.writestr('manifest.json',json.dumps({'version':'0.1.0','launcher':'Cobble.pyz',
                                                 'members':{'Cobble.pyz':hexhash(original)}}))
        base.writestr('Cobble.pyz',original)
    key=hexhash(bundle.read_bytes())
    old_key=hexhash(prior.read_bytes())
    trial=root/'Separate Trial'
    target=['--trial-folder',trial]
    def install(file,digest):
        return invoke('--release-trial','install',file,'--sha256',digest,'--approve-sha256',digest,*target)
    assert not trial.exists()
    assert invoke('--release-trial','review',bundle,'--sha256',key)['candidate_executed'] is False
    assert not trial.exists()
    assert install(prior,old_key)['active']=='0.1.0'
    user_data=trial/'user-data'/'fixture.txt'
    user_data.write_bytes(b'unchanged user data')
    before_native=visual(trial/'releases'/'0.1.0'/'Cobble.pyz') if sys.platform=='win32' else None
    if before_native:
        assert before_native['startup']==[[changes['before']]]*3 and before_native['restored_dark']==before_native['startup']
    assert install(bundle,key)['active']=='0.2.0'
    new=trial/'releases'/'0.2.0'/'Cobble.pyz'
    if sys.platform=='win32':
        native=visual(new)
        assert native=={'startup':[[changes['after']]]*3,'light':before_native['light'],
                        'restored_dark':[[changes['after']]]*3},native
        assert invoke('--release-trial','open',*target,'--window-check')['gui_verified'] is True
    assert invoke('--release-trial','rollback',*target,'--approve-rollback')['active']=='0.1.0'
    if before_native:
        assert visual(trial/'releases'/'0.1.0'/'Cobble.pyz')==before_native
    assert user_data.read_bytes()==b'unchanged user data' and app.read_bytes()==original
    proof={'platform':sys.platform,'app_archive_sha256':hexhash(original),
           'chat_prepared_distinct_reviewed_candidate':True,'only_scoped_runtime_source_changed':True,
           'owner_digest_approval_and_rollback_verified':True,'trial_and_source_data_preserved':True,
           'native_all_three_borders_verified':sys.platform=='win32',
           'contrast_before':changes['before_ratio'],'contrast_after':changes['after_ratio'],
           'scope':'controlled dark palette defect; not unrestricted self-development'}
    receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
    print(json.dumps(proof))
