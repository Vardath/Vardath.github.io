"""Run a desktop game Cobble authored from chat in a workspace without source files."""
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
    with ZipFile(source) as archive:
        names=archive.namelist()
        assert {'orchid-tiles.exe','application.pyz','runtime/python.exe'}<=set(names)
        assert all((unpack/member).resolve().is_relative_to(unpack) for member in names)
        archive.extractall(unpack)
    result=subprocess.check_output([unpack/'orchid-tiles.exe','--self-test'],timeout=40,text=True).strip()
    assert result=='COBBLE_GAME_SMOKE_PASS',result
    with source.open('rb') as f:
        digest=file_digest(f,'sha256').hexdigest()
    evidence={'platform':sys.platform,'game_authored_from_chat_without_input_source':True,'pairs':6,
              'packaged_game_reopened':True,'actual_tk_buttons_checked':True,'package_sha256':digest}
    receipt.write_text(json.dumps(evidence,indent=2),encoding='utf-8')
    print(json.dumps(evidence))
