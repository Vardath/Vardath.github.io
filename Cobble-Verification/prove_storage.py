"""Verify Windows app-owned cleanup through a real ordinary-language request."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

archive,receipt=(Path(x).resolve() for x in sys.argv[1:])
sys.path.insert(0,str(archive))
from cobble.state import State
from cobble.storage import DisposableStorage

with TemporaryDirectory(prefix='cobble-cleanup-proof-') as folder:
    root=Path(folder)
    project=root/'workspace'
    project.mkdir()
    db=root/'state.sqlite'
    inputs=project/'keep.txt'
    inputs.write_bytes(b'stays...')
    storage=DisposableStorage(State(db),str(project.resolve()),project)
    disposable=storage.create('obsolete-preview')
    active=storage.create('render-in-progress')
    (disposable/'generated.txt').write_bytes(b'app-generated preview')
    (active/'keep.txt').write_bytes(b'active work')
    storage.mark_unused('obsolete-preview')
    def ask(q):
        output=subprocess.check_output(
            [sys.executable,archive,'--state',db,'--workspace',project,'--ask',q],
            text=True,encoding='utf-8',timeout=15)
        return json.loads(output)['response']
    denied=ask('Delete the disposable folder render-in-progress if it is unused.')
    assert 'did not delete' in denied and active.is_dir(),denied
    removed=ask('Delete the disposable folder obsolete-preview if it is unused.')
    assert 'Deleted the unused app-owned' in removed and not disposable.exists(),removed
    assert inputs.read_bytes()==b'stays...' and (active/'keep.txt').read_bytes()==b'active work'
    with closing(sqlite3.connect(db)) as status:
        states=status.execute('SELECT name,state FROM disposable_storage ORDER BY name').fetchall()
    assert states==[('obsolete-preview','deleted'),('render-in-progress','active')]
    summary={'platform':sys.platform,'real_explicit_chat_cleanup':True,
             'only_unused_app_owned_folder_deleted':True,'active_and_unrelated_files_unchanged':True}
    receipt.write_text(json.dumps(summary,indent=2),encoding='utf-8')
    print(json.dumps(summary))
