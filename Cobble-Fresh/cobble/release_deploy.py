"""Verified, non-destructive staging for a Cobble release.

This is the portable installation transaction, not the Windows installer UI.
"""
from contextlib import contextmanager
from hashlib import sha256
from pathlib import Path, PurePosixPath
from tempfile import TemporaryDirectory, NamedTemporaryFile
from zipfile import ZipFile
import io
import json
import os
import re
import stat


VERSION=re.compile(r'[0-9]+\.[0-9]+\.[0-9]+(?:-[a-z0-9]+)?\Z')
HASH=re.compile(r'[a-f0-9]{64}\Z')
MAX_ENTRY=256*1024*1024
MAX_TOTAL=512*1024*1024
MARKER='cobble-install.json'
RESERVED={'CON','PRN','AUX','NUL',*(f'COM{i}' for i in range(1,10)),*(f'LPT{i}' for i in range(1,10))}


def digest(data):
    return sha256(data).hexdigest()


def checked_path(value):
    if not isinstance(value,str) or not re.fullmatch(r'[a-zA-Z0-9_./-]{1,160}',value):
        raise ValueError('Invalid release member path')
    parts=value.split('/')
    if any(p in ('','.','..') or p.startswith('.') or p.endswith('.') or
           p.split('.')[0].upper() in RESERVED for p in parts):
        raise ValueError('Release paths must stay inside the immutable version folder')
    result=PurePosixPath(value)
    if result.is_absolute():
        raise ValueError('Absolute release member path')
    return result


def read_bundle(bundle,expected):
    if not isinstance(expected,str) or not HASH.fullmatch(expected):
        raise ValueError('The publisher archive hash is required')
    with Path(bundle).open('rb') as source:
        data=source.read(MAX_TOTAL+1)
    if len(data)>MAX_TOTAL or digest(data)!=expected:
        raise ValueError('Release archive does not match its expected SHA-256 or exceeds the portable staging limit')
    with ZipFile(io.BytesIO(data)) as z:
        infos=z.infolist()
        if len(infos)>256 or len({m.filename.casefold() for m in infos})!=len(infos):
            raise ValueError('Release has too many entries or path collisions')
        if any(m.flag_bits&1 or m.is_dir() or m.file_size>MAX_ENTRY or stat.S_ISLNK(m.external_attr>>16) for m in infos):
            raise ValueError('Encrypted, linked, oversized or directory-only release entries are unsupported')
        if sum(m.file_size for m in infos)>MAX_TOTAL:
            raise ValueError('Release expands past the portable staging limit')
        by_name={m.filename:m for m in infos}
        meta=by_name.get('manifest.json')
        if not meta or meta.file_size>16384:
            raise ValueError('A bounded release manifest is required')
        manifest=json.loads(z.read(meta),object_pairs_hook=unique)
        if type(manifest) is not dict or set(manifest)!={'version','members','launcher'}:
            raise ValueError('Release manifest is incomplete')
        version,members,launcher=(manifest[k] for k in ('version','members','launcher'))
        if not isinstance(version,str) or not VERSION.fullmatch(version) or type(members) is not dict or not members:
            raise ValueError('Release manifest version or members are invalid')
        if launcher!='Cobble.pyz' or launcher not in members or set(by_name)!=(set(members)|{'manifest.json'}):
            raise ValueError('Release must contain an exact, known launcher and no unlisted members')
        payload={}
        for filename,identity in members.items():
            checked_path(filename)
            if not isinstance(identity,str) or not HASH.fullmatch(identity):
                raise ValueError('A release member lacks a trusted hash')
            content=z.read(by_name[filename])
            if digest(content)!=identity:
                raise ValueError(f'Release member bytes changed: {filename}')
            payload[filename]=content
    return manifest,payload


def unique(pairs):
    record={}
    for key,value in pairs:
        if key in record:
            raise ValueError('Release contains duplicate manifest keys')
        record[key]=value
    return record


@contextmanager
def exclusive(root):
    file=root/'.deploy.lock'
    if file.is_symlink():
        raise ValueError('Install lock cannot be a link')
    with file.open('a+b') as handle:
        if os.name=='nt':
            import msvcrt
            if file.stat().st_size==0:
                handle.write(b'\0');handle.flush()
            handle.seek(0)
            msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
            try:
                yield
            finally:
                handle.seek(0)
                msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)
        else:
            import fcntl
            fcntl.flock(handle,fcntl.LOCK_EX|fcntl.LOCK_NB)
            try:
                yield
            finally:
                fcntl.flock(handle,fcntl.LOCK_UN)


def json_atomic(target,body):
    with NamedTemporaryFile(prefix='.deploy-',suffix='.json',dir=target.parent,delete=False) as f:
        stage=Path(f.name)
        f.write(json.dumps(body,sort_keys=True).encode())
        f.flush()
        os.fsync(f.fileno())
    try:
        os.replace(stage,target)
    finally:
        stage.unlink(missing_ok=True)


def deploy(bundle,expected,root,verify_launcher):
    manifest,payload=read_bundle(bundle,expected)
    root=Path(root)
    if root.is_symlink():
        raise ValueError('Install root may not be a symbolic link')
    root.mkdir(exist_ok=True)
    root=root.resolve(strict=True)
    marker=root/MARKER
    # An existing installation of another program is not a valid upgrade target.
    if not marker.exists() and any(p.name!='.deploy.lock' for p in root.iterdir()):
        raise ValueError('Refusing to change a non-empty unmanaged installation')
    with exclusive(root):
        old={'format':1,'active':None,'previous':None}
        if marker.is_symlink():
            raise ValueError('Install stamp must not be a symbolic link')
        if marker.exists():
            if marker.stat().st_size>4096:
                raise ValueError('Install stamp is not a Cobble marker')
            old=json.loads(marker.read_bytes(),object_pairs_hook=unique)
            if (type(old) is not dict or old.get('format')!=1 or set(old)!={'format','active','previous'} or
                    not isinstance(old['active'],str) or not VERSION.fullmatch(old['active'])):
                raise ValueError('Install stamp is not a Cobble marker')
        releases=root/'releases'
        userdata=root/'user-data'
        for directory in (releases,userdata):
            if directory.is_symlink() or (directory.exists() and not directory.is_dir()):
                raise ValueError('Managed staging locations must be ordinary directories')
        version=manifest['version']
        if old['active']==version:
            raise ValueError('Version is already active; an upgrade must have a new version identifier')
        # Run the caller-owned smoke check against staged bytes before publishing any pointer.
        with TemporaryDirectory(prefix='.staged-release-',dir=root) as temp:
            stage=Path(temp)
            payload_dir=stage/'payload'
            payload_dir.mkdir()
            for name,content in payload.items():
                path=payload_dir/checked_path(name)
                path.parent.mkdir(parents=True,exist_ok=True)
                with path.open('xb') as f:
                    f.write(content)
                if digest(path.read_bytes())!=manifest['members'][name]:
                    raise OSError('Staged release member changed after writing')
            verify_launcher(payload_dir/manifest['launcher'],stage)
            releases.mkdir(exist_ok=True)
            userdata.mkdir(exist_ok=True)
            target=releases/version
            if target.exists() or target.is_symlink():
                raise FileExistsError('This immutable release version already exists')
            payload_dir.rename(target)
            new={'format':1,'active':version,'previous':old['active']}
            json_atomic(marker,new)
        return {'active':version,'previous':old['active'],'installed_sha256':expected,
                'verified_launcher':True,'user_data_preserved':True,'native_windows_installer_verified':False}
