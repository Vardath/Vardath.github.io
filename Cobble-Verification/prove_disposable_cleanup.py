"""Replay real local cleanup through the packaged chat route, on disposable data."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

archive, receipt = (Path(arg).resolve(strict=False) for arg in sys.argv[1:])
sys.path.insert(0, str(archive))
from cobble.state import State
from cobble.storage import DisposableStorage


def invoke(root, state, *args):
    run = subprocess.run(
        [sys.executable, '-I', str(archive), '--state', str(state), '--workspace', str(root), *args],
        check=True, timeout=40, capture_output=True, encoding='utf-8',
    )
    return json.loads(run.stdout)


with TemporaryDirectory(prefix='cobble-disposable-scope-') as name:
    root = Path(name).resolve()
    project = root / 'Project One'
    another = root / 'Project Two'
    project.mkdir()
    another.mkdir()
    state_file = root / 'state.sqlite'
    state = State(state_file)
    storage = DisposableStorage(state, str(project), project)
    own_path = storage.create('preview')
    (own_path / 'generated.tmp').write_bytes(b'app-generated disposable test output')
    other_storage = DisposableStorage(state, str(another), another)
    other_path = other_storage.create('preview')
    other_storage.mark_unused('preview')
    (other_path / 'keep.txt').write_bytes(b'other project data')
    unrelated = project / 'preview'
    unrelated.mkdir()
    (unrelated / 'keep.txt').write_bytes(b'user file with same folder name')

    query = 'Delete the disposable folder preview if it is unused.'
    denied_while_active = invoke(project, state_file, '--ask', query)['response']
    assert 'did not delete' in denied_while_active.lower() and own_path.is_dir(), denied_while_active
    storage.mark_unused('preview')
    approved = invoke(project, state_file, '--ask', query)['response']
    assert 'Deleted the unused app-owned disposable folder preview' in approved, approved
    assert not own_path.exists()
    assert (other_path / 'keep.txt').read_bytes() == b'other project data'
    assert (unrelated / 'keep.txt').read_bytes() == b'user file with same folder name'
    assert invoke(project, state_file, '--disposable-usage') == [{'name': 'preview', 'state': 'deleted'}]
    assert invoke(another, state_file, '--disposable-usage') == [{'name': 'preview', 'state': 'unused'}]

proof = dict(platform=sys.platform, refused_active_application_folder=True,
             explicit_owner_chat_removed_registered_unused_folder=True,
             persisted_deleted_state=True, preserved_same_named_user_folder=True,
             preserved_other_project_app_folder=True,
             app_archive_sha256=sha256(archive.read_bytes()).hexdigest())
receipt.write_text(json.dumps(proof, indent=2), encoding='utf-8')
print(json.dumps(proof))
