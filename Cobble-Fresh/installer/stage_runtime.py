"""Stage the app and pinned Windows Python/Tk payload into a fresh isolated directory.

This is build tooling, not a verified installer and not permission to write to a
user's Windows system. Runtime and application input digests are required.
"""
import argparse
from hashlib import sha256
import json
from pathlib import Path, PurePosixPath
import re
import shutil
import struct
import tarfile
from tempfile import TemporaryDirectory
from zipfile import ZipFile

PUBLISHED_RUNTIME = '7e10570ab4d0c7b21560f86ddf8b2214f4192a9ec4428c57b8250adab68755cd'
RUNTIME_ASSET = ('https://github.com/astral-sh/python-build-standalone/releases/download/20261211/'
                 'cpython-3.12.16%2B20261211-x86_64-pc-windows-msvc-install_only_stripped.tar.gz')
HASH = re.compile(r'[a-f0-9]{64}\Z')
RESERVED = {'aux','prn','con','nul',*(f'com{i}' for i in range(1,10)),*(f'lpt{i}' for i in range(1,10))}


def identity(path):
    h=sha256()
    with path.open('rb') as f:
        while data:=f.read(1024*1024):
            h.update(data)
    return h.hexdigest()


def pe_architecture(path):
    with path.open('rb') as f:
        header=f.read(64)
        if len(header)!=64 or header[:2]!=b'MZ':
            raise ValueError(f'{path.name} is not a Portable Executable')
        f.seek(struct.unpack_from('<I',header,60)[0])
        sig=f.read(6)
    if len(sig)!=6 or sig[:4]!=b'PE\0\0':
        raise ValueError(f'{path.name} has an invalid PE header')
    return struct.unpack_from('<H',sig,4)[0]


def relative_member(name):
    p=PurePosixPath(name)
    if (p.is_absolute() or not p.parts or p.parts[0]!='python' or
        any(not re.fullmatch('[A-Za-z0-9_.+ -]+',x) or x in ('.','..') or
            x.endswith(('.', ' ')) or x.split('.')[0].lower() in RESERVED for x in p.parts)):
        raise ValueError(f'Unsafe runtime member: {name}')
    return p


def stage(runtime, app, app_sha256, destination, expected_runtime=PUBLISHED_RUNTIME):
    destination=Path(destination)
    if destination.exists() or destination.is_symlink():
        raise FileExistsError('Choose a new disposable staging directory')
    if not HASH.fullmatch(app_sha256) or identity(app)!=app_sha256:
        raise ValueError('Unexpected application hash')
    if not HASH.fullmatch(expected_runtime) or identity(runtime)!=expected_runtime:
        raise ValueError('Unexpected Python distribution hash')
    with ZipFile(app) as z:
        if not {'__main__.py','cobble/__main__.py','cobble/reception.py'}<=set(z.namelist()) or z.testzip():
            raise ValueError('Missing or corrupt Cobble entry point')
    with TemporaryDirectory(prefix='.cobble-fresh-stage-',dir=destination.parent) as tmp:
        root=Path(tmp)/'payload'
        root.mkdir()
        seen=set()
        members=0
        size=0
        with tarfile.open(runtime,'r:gz') as archive:
            for item in archive:
                target=relative_member(item.name)
                k=target.as_posix().casefold()
                if k in seen or not(item.isfile() or item.isdir()):
                    raise ValueError(f'Collision or link in runtime archive: {item.name}')
                seen.add(k)
                members+=1
                size+=item.size
                if members>30000 or size>400*1024*1024:
                    raise ValueError('Runtime expanded past its construction limits')
                filename=root/target
                if item.isdir():
                    filename.mkdir(parents=True,exist_ok=True)
                    continue
                filename.parent.mkdir(parents=True,exist_ok=True)
                with archive.extractfile(item) as source, filename.open('xb') as out:
                    shutil.copyfileobj(source,out)
        py=root/'python/python.exe'
        tkinter=next((p for p in (root/'python').rglob('_tkinter.pyd') if p.is_file()),None)
        if not py.is_file() or not tkinter or pe_architecture(py)!=0x8664 or pe_architecture(tkinter)!=0x8664:
            raise ValueError('Windows x64 Python/Tk binaries missing from portable runtime')
        names={p.name.casefold() for p in (root/'python').rglob('*') if p.is_file()}
        if not {'init.tcl','tk.tcl'}<=names or not any(n.startswith('tcl') and n.endswith('.dll') for n in names) or not any(n.startswith('tk') and n.endswith('.dll') for n in names):
            raise ValueError('Tk runtime scripts or libraries missing; cannot stage a GUI runtime')
        shutil.copyfile(app,root/'Cobble.pyz')
        receipt={'runtime_sha256':expected_runtime,'app_sha256':app_sha256,'win_x64_layout_checked':True,
                 'runtime_members':members,'native_windows_execution_verified':False,'installer_verified':False,
                 'models_and_windows_inference_dependencies_provisioned':False}
        (root/'packaging-receipt.json').write_text(json.dumps(receipt,indent=2))
        root.rename(destination)
        return receipt


if __name__=='__main__':
    p=argparse.ArgumentParser()
    p.add_argument('--runtime',required=True,type=Path)
    p.add_argument('--app',required=True,type=Path)
    p.add_argument('--app-sha256',required=True)
    p.add_argument('--destination',required=True,type=Path)
    a=p.parse_args()
    print(json.dumps(stage(a.runtime,a.app,a.app_sha256,a.destination),indent=2))
