"""Select the exact offline browser binaries from a controlled win-x64 publish.

The installer integration consumes the checked bytes, not attacker-controlled
filenames or a recursive copy of the build directory.
"""
import hashlib
import json
from pathlib import Path

from .source_security import linked

PREFIX = 'runtime/cobble-webview/'
HOST = 'CobbleWebViewSmoke'
SDK = 'Microsoft.Web.WebView2/1.0.3351.48'
FILES = (
    HOST + '.exe',
    HOST + '.dll',
    HOST + '.deps.json',
    HOST + '.runtimeconfig.json',
    'Microsoft.Web.WebView2.Core.dll',
    'Microsoft.Web.WebView2.WinForms.dll',
    'WebView2Loader.dll',
)
MAX_FILE = 8 * 1024 * 1024
MAX_JSON = 128 * 1024


def stage_members(directory):
    """Return payload bytes and receipts; reject missing, linked or wrong-arch files."""
    directory = Path(directory).absolute()
    if (not directory.is_dir() or directory.resolve(strict=True) != directory
            or any(linked(path) for path in (directory, *directory.parents))):
        raise ValueError('Expected a real Windows x64 WebView publish directory.')
    members = {}
    for name in FILES:
        path = directory / name
        if name == 'WebView2Loader.dll' and not path.exists() and not path.is_symlink():
            path = directory / 'runtimes' / 'win-x64' / 'native' / name
        if not path.is_file() or any(linked(p) for p in (path, *path.parents)) or path.resolve(strict=True) != path:
            raise ValueError('Missing or linked WebView payload member: ' + name)
        limit = MAX_JSON if name.endswith('.json') else MAX_FILE
        with path.open('rb') as stream:
            data = stream.read(limit + 1)
        if not data or len(data) > limit:
            raise ValueError('Invalid WebView payload size: ' + name)
        if not name.endswith('.json'):
            _verify_pe(data, name in (HOST + '.exe', 'WebView2Loader.dll'))
        members[name] = data
    try:
        deps = json.loads(members[HOST + '.deps.json'])
        runtime = json.loads(members[HOST + '.runtimeconfig.json'])['runtimeOptions']
        target = deps['runtimeTarget']['name']
        frameworks = runtime.get('frameworks') or [runtime['framework']]
        if (not target.endswith('/win-x64') or SDK not in deps['targets'][target]
                or runtime['tfm'] != 'net8.0'
                or not any(f['name'] == 'Microsoft.WindowsDesktop.App'
                           and f['version'].startswith('8.0.') for f in frameworks)):
            raise ValueError('Incorrect WebView publish target, framework or SDK.')
    except (KeyError, AttributeError, TypeError) as error:
        raise ValueError('Invalid WebView publish metadata.') from error
    files = {PREFIX + name: value for name, value in members.items()}
    return files, {name: hashlib.sha256(data).hexdigest() for name, data in files.items()}


def _verify_pe(data, requires_x64):
    offset = int.from_bytes(data[60:64], 'little')
    if (data[:2] != b'MZ' or not 64 <= offset <= len(data) - 24
            or data[offset:offset + 4] != b'PE\x00\x00'
            or (requires_x64 and data[offset + 4:offset + 6] != b'\x64\x86')):
        raise ValueError('Unexpected Windows WebView binary.')
