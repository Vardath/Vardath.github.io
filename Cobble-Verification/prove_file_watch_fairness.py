"""Prove the packaged app keeps checking healthy files when a full batch cannot be read."""
from hashlib import file_digest
import json
import os
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory

archive, receipt = (Path(value).resolve() for value in sys.argv[1:])
with TemporaryDirectory(prefix='cobble-watch-proof-') as data:
    root = Path(data).resolve()
    base = [sys.executable, '-I', str(archive), '--state', str(root / 'watch.db'),
            '--workspace', str(root)]

    def app(*args):
        result = subprocess.run(base + list(args), capture_output=True, encoding='utf-8',
                                check=True, timeout=25)
        return json.loads(result.stdout)

    targets = [root / f'progress-{num:02}.txt' for num in range(26)]
    for file in targets:
        file.write_text('First version', encoding='ascii')
        if file == targets[0]:
            named = file.stat()
            with file.open('rb') as stream:
                opened = os.fstat(stream.fileno())
            fields = ('st_dev', 'st_ino', 'st_size', 'st_mtime_ns',
                      'st_ctime_ns', 'st_birthtime_ns')
            print(json.dumps({'metadata_equal_by_field': {
                field: getattr(named, field, None) == getattr(opened, field, None)
                for field in fields}}), flush=True)
        response = app('--ask', f'Notify me when "{file.name}" changes.')['response']
        assert 'content changes' in response, (file.name, response)
    for file in targets[:24]:
        file.unlink()
        file.mkdir()
    targets[-1].write_text('Updated output', encoding='ascii')
    assert app('--dispatch-due') == []
    assert app('--dispatch-due') == ['File content changed: progress-25.txt.']
    targets[0].rmdir()
    targets[0].write_text('Newly accessible version', encoding='ascii')
    assert app('--dispatch-due') + app('--dispatch-due') == ['File content changed: progress-00.txt.']
    assert app('--dispatch-due') + app('--dispatch-due') == []

with archive.open('rb') as stream:
    digest = file_digest(stream, 'sha256').hexdigest()
summary = dict(platform=sys.platform, app_archive_sha256=digest, unavailable_watches=24,
               healthy_watch_reported=True, recovered_watch_reported=True,
               duplicates=False, app_reopened_before_dispatch=True)
print(json.dumps(summary))
receipt.write_text(json.dumps(summary, indent=2), encoding='utf-8')
