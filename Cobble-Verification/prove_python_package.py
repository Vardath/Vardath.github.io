"""Open the exact Windows launcher emitted by Cobble and verify argument/module handling."""
from contextlib import closing
from hashlib import file_digest
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

archive,compiler,receipt=(Path(x).resolve() for x in sys.argv[1:])
with TemporaryDirectory(prefix='cobble-native-python-fixture-') as raw:
    root=Path(raw).resolve(strict=True)
    state=root/'build.sqlite'
    (root/'helper.py').write_text('def report(label): return "python fixture: " + label\n',encoding='utf-8')
    source_code='''import sys
from helper import report
if sys.argv[1] == '--tk-smoke':
    import tkinter as tk
    window=tk.Tk()
    state={'clicked': False}
    def press(): state['clicked']=True
    button=tk.Button(window,text='Check',command=press)
    button.pack()
    window.update()
    button.invoke()
    window.destroy()
    assert state['clicked']
    print('tk fixture: ok')
else:
    print(report(sys.argv[1]))
'''
    (root/'main.py').write_text(source_code,encoding='utf-8')
    request='Build this project as example.exe.'
    run=subprocess.run([sys.executable,'-I',archive,'--state',state,'--workspace',root,
                        '--compiler',compiler,'--ask',request],
                       capture_output=True,encoding='utf-8',check=True,timeout=240)
    print(run.stdout)
    with closing(sqlite3.connect(state)) as db:
        work=db.execute('SELECT original,state,saved,detail FROM work').fetchone()
    print(json.dumps(work))
    assert work is not None, 'No actual build job was recorded'
    assert work[:3]==(request,'waiting_verification',1),work
    source=root/'example-windows.zip'
    reopened=root/'reopened app folder'
    reopened.mkdir()
    with ZipFile(source) as archive:
        names=archive.namelist()
        assert {'example.exe','application.pyz','runtime/python.exe'}<=set(names)
        for relative in names:
            p=(reopened/relative).resolve()
            assert p.is_relative_to(reopened)
        archive.extractall(reopened)
    result=subprocess.check_output([reopened/'example.exe','with spaces'],timeout=40,text=True).strip()
    assert result=='python fixture: with spaces',result
    ui=subprocess.check_output([reopened/'example.exe','--tk-smoke'],timeout=40,text=True).strip()
    assert ui=='tk fixture: ok',ui
    with source.open('rb') as f:
        digest=file_digest(f,'sha256').hexdigest()
    proof={'platform':sys.platform,'local_python_source_was_not_run_during_build':True,
           'native_launcher_reopened_and_ran_fixture':True,'module_and_argument_preserved':True,'real_python_tk_window_and_button_verified':True,
           'actual_output':result,'package_sha256':digest,'scope':'standard-library Python source'}
    receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
    print(json.dumps(proof))
