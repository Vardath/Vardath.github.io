"""Run the packaged WebView2 host against one owned offline fixture."""
import json
from pathlib import Path
import re
import sys
import time

from .owned_browser_fixture import EXPECTED
from .owned_webview_payload import HOST, PREFIX
from .source_security import linked

MAX_LOG = 8192
TRUE_FIELDS = {'embedded_webview2', 'owned_offline_fixture', 'separate_profile'}
FALSE_FIELDS = {'personal_tabs_used', 'from_cobble_chat', 'full_browser_feature_verified'}
FIELDS = TRUE_FIELDS | FALSE_FIELDS | {'source_commit', 'runtime_version', 'observed_text'}


def verify_result(data):
    if (not isinstance(data, dict) or data.keys() != FIELDS
            or data['source_commit'] is not None or data['observed_text'] != EXPECTED
            or not isinstance(data['runtime_version'], str)
            or not re.fullmatch(r'[0-9]+(?:\.[0-9]+){3}', data['runtime_version'])
            or any(data[name] is not True for name in TRUE_FIELDS)
            or any(data[name] is not False for name in FALSE_FIELDS)):
        raise ValueError('Unexpected installed WebView2 diagnostic result')
    return data['observed_text']


def render(root, state, cancelled=lambda: False):
    if sys.platform != 'win32':
        raise RuntimeError('The built-in browser diagnostic requires Windows')
    from .browser_devtools import disposable_browser_directory
    from .triad_job import child_server, verify_root_cap

    verify_root_cap(include_cpu=True)
    root = Path(root).resolve(strict=True)
    state = Path(state).absolute()
    if state.parent != root or state.is_symlink() or state.resolve() != state:
        raise RuntimeError('Built-in browser state is not owned by this app')
    state.mkdir(exist_ok=True)
    if linked(state):
        raise RuntimeError('Built-in browser state is linked')
    exe = root / PREFIX / (HOST + '.exe')
    if (not exe.is_file() or exe.resolve(strict=True) != exe
            or any(linked(p) for p in (exe, exe.parent, exe.parent.parent))):
        raise RuntimeError('The built-in browser host is not installed')
    if cancelled():
        raise RuntimeError('Built-in browser diagnostic cancelled')
    with disposable_browser_directory(prefix='cobble-offline-webview-', dir=state) as tmp:
        stage = Path(tmp)
        output = stage / 'browser-output.txt'
        with child_server([str(exe), '--owned-offline'], stage, output) as (pid, alive):
            if not alive.member(pid):
                raise RuntimeError('Built-in browser is not job-supervised')
            deadline = time.monotonic() + 65
            while alive():
                if cancelled():
                    raise RuntimeError('Built-in browser diagnostic cancelled')
                if time.monotonic() >= deadline or (output.exists() and output.stat().st_size > MAX_LOG):
                    raise RuntimeError('Built-in browser diagnostic exceeded its limit')
                time.sleep(.15)
            with output.open('rb') as stream:
                raw = stream.read(MAX_LOG + 1)
            code = alive.code()
            if len(raw) > MAX_LOG:
                raise RuntimeError('Built-in browser output exceeded its inspection bound')
            if code != 0:
                markers = (b'Unexpected WebView2 profile.', b'Owned embedded fixture did not load',
                           b'Unexpected embedded fixture origin.', b'Embedded runtime did not compute',
                           b'Embedded fixture timed out.')
                marker = next((value.decode('ascii') for value in markers if value in raw), None)
                raise RuntimeError(f'Built-in browser host exited with code {code}' +
                                   (f': {marker}' if marker else ''))
            if any(stage.glob('cobble-webview-*')):
                raise RuntimeError('The built-in browser did not cleanly finish the fixture')
            observed = verify_result(json.loads(raw.decode('utf-8-sig')))
    if cancelled():
        raise RuntimeError('Built-in browser diagnostic cancelled')
    return observed
