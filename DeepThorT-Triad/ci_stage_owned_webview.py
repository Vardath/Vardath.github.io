"""Hosted acceptance: stage only allowlisted publish members before execution."""
import json
import os
from pathlib import Path
import sys

from deepthort_local.owned_webview_payload import stage_members


def main(published, destination):
    if sys.platform != 'win32' or os.environ.get('GITHUB_ACTIONS') != 'true':
        raise ValueError('Disposable hosted Windows required.')
    temp = Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    if (published != temp / 'cobble-webview-published'
            or destination != temp / 'cobble-webview-smoke-build'
            or destination.is_symlink()):
        raise ValueError('Expected the two dedicated hosted publishing folders.')
    files, receipt = stage_members(published)
    destination.mkdir()
    for name, data in files.items():
        with (destination / Path(name).name).open('xb') as stream:
            stream.write(data)
    print(json.dumps({'staged_webview_sha256': receipt}, sort_keys=True))


if __name__ == '__main__':
    if len(sys.argv) != 3:
        raise SystemExit('Expected published and staged directories.')
    main(*(Path(arg).absolute() for arg in sys.argv[1:]))
