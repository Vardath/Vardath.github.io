"""Use the pinned technical model through installed chat to propose a verified repair."""
from hashlib import file_digest, sha256
import json
from pathlib import Path
from contextlib import closing
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

archive, model, receipt = (Path(value).resolve(strict=False) for value in sys.argv[1:])
with archive.open('rb') as stream:
    original = file_digest(stream, 'sha256').hexdigest()
version = json.loads((model / 'source-receipt.json').read_text(encoding='utf-8-sig'))['revision']

with TemporaryDirectory(prefix='cobble-actual-technical-repair-') as name:
    project = Path(name).resolve()
    state = project / 'work.sqlite'
    command = [sys.executable, '-I', str(archive), '--work-model-dir', str(model),
               '--state', str(state), '--workspace', str(project), '--ask']
    request = 'Prepare a separate Cobble upgrade trial as model-repair.zip version 2.0.2.'
    result = subprocess.run(command + [request], capture_output=True, encoding='utf-8', timeout=360)
    if result.returncode:
        raise RuntimeError(f'The installed repair process exited {result.returncode}: {result.stderr[-750:]}')
    assert 'Job #1' in json.loads(result.stdout)['response'], result.stdout
    with closing(sqlite3.connect(state)) as db:
        row = db.execute('SELECT state,detail FROM work WHERE id=1').fetchone()
        assert row and row[0] == 'complete' and 'Nothing activated' in row[1], row
    with ZipFile(project / 'model-repair.zip') as archive_output:
        change = json.loads(archive_output.read('change.json'))
        launcher = archive_output.read('Cobble.pyz')
    assert change['selected_origin'] == 'local_model', (change['selected_origin'], change['model_note'])
    assert change['before_ratio'] < 3 <= change['after_ratio'], change
    assert change['verified_launcher_sha256'] == sha256(launcher).hexdigest() != original
    assert set(change['changed_source']) == {'cobble/ui/chat_interface.py'}
    assert not change['activation_approved']
    assert change['native_window_tested'] == (sys.platform == 'win32')
    with archive.open('rb') as stream:
        assert file_digest(stream, 'sha256').hexdigest() == original

proof = dict(platform=sys.platform, pinned_local_model_revision=version, actual_model_repair_proposal_used=True,
             independent_contrast_and_artifact_checks=True, separate_native_window_tested=change['native_window_tested'],
             baseline_unchanged=True, candidate_activated=False, scope='one known UI contrast defect',
             app_archive_sha256=original)
receipt.write_text(json.dumps(proof, indent=2) + '\n', encoding='utf-8')
print(json.dumps(proof))
