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
VERSION_RECEIPT='verified-release.json'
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
        if (launcher!='Cobble.pyz' or launcher not in members or
                any(name.casefold()==VERSION_RECEIPT for name in members) or
                set(by_name)!=(set(members)|{'manifest.json'})):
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
    if not marker.exists() and any(p.name!='.deploy.lock' for p in root.iterdir()):
        raise ValueError('Refusing to change a non-empty unmanaged installation')
    with exclusive(root):
        # Check again against the current contents after acquiring the trial lock.
        # An existing installation of another program is not a valid upgrade target.
        if not marker.exists() and any(p.name!='.deploy.lock' for p in root.iterdir()):
            raise ValueError('Refusing to change a non-empty unmanaged installation')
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
            if (directory.is_symlink() or directory.resolve()!=directory or
                    (directory.exists() and not directory.is_dir())):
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
            json_atomic(payload_dir/VERSION_RECEIPT,{'archive_sha256':expected,**manifest})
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


def verified_version(base,version):
    if not isinstance(version,str) or not VERSION.fullmatch(version):
        raise ValueError('The selected version is invalid')
    releases=base/'releases'
    selected=releases/version
    receipt=selected/VERSION_RECEIPT
    if (releases.is_symlink() or selected.is_symlink() or selected.resolve()!=selected or
            receipt.is_symlink() or not receipt.is_file() or receipt.stat().st_size>32768):
        raise ValueError('The selected version has no trusted local verification receipt')
    saved=json.loads(receipt.read_bytes(),object_pairs_hook=unique)
    if (type(saved) is not dict or set(saved)!={'version','members','launcher','archive_sha256'} or
            saved['version']!=version or saved['launcher']!='Cobble.pyz' or
            not isinstance(saved['archive_sha256'],str) or not HASH.fullmatch(saved['archive_sha256']) or
            type(saved['members']) is not dict or 'Cobble.pyz' not in saved['members']):
        raise ValueError('The local verification receipt does not match its release')
    verify_version_files(selected,saved)
    return selected,saved


def verify_version_files(folder,saved):
    for name,wanted in saved['members'].items():
        file=folder/checked_path(name)
        if (not isinstance(wanted,str) or not HASH.fullmatch(wanted) or not file.is_file() or
                file.is_symlink() or file.resolve(strict=True)!=file or file.stat().st_size>MAX_ENTRY):
            raise ValueError('Invalid released file location or identity')
        with file.open('rb') as source:
            if sha256_source(source)!=wanted:
                raise ValueError(f'Release bytes changed: {name}')


def active_trial(root):
    base=Path(root).resolve(strict=True)
    marker=base/MARKER
    if not marker.is_file() or marker.is_symlink() or marker.stat().st_size>4096:
        raise ValueError('No managed Cobble release marker exists')
    with exclusive(base):
        current=json.loads(marker.read_bytes(),object_pairs_hook=unique)
        if (type(current) is not dict or set(current)!={'format','active','previous'} or
                current['format']!=1):
            raise ValueError('The trial release marker is invalid')
        selected,receipt=verified_version(base,current['active'])
        data=base/'user-data'
        state=data/'state.sqlite'
        if (not data.is_dir() or data.is_symlink() or data.resolve()!=data or
                any((data/('state.sqlite'+suffix)).is_symlink() for suffix in ('','-wal','-shm','-journal'))):
            raise ValueError('The trial data folder or state file is not safe to open')
    return selected/receipt['launcher'],state


def rollback(root,verify_launcher):
    """Explicitly switch to the previously verified immutable version, not to user data."""
    base=Path(root)
    if base.is_symlink():
        raise ValueError('Install directory cannot be a link')
    base=base.resolve(strict=True)
    marker=base/MARKER
    if not marker.is_file() or marker.is_symlink() or marker.stat().st_size>4096:
        raise ValueError('No managed Cobble release marker exists')
    with exclusive(base):
        state=json.loads(marker.read_bytes(),object_pairs_hook=unique)
        if (type(state) is not dict or set(state)!={'format','active','previous'} or
                state['format']!=1 or
                any(not isinstance(state[k],str) or not VERSION.fullmatch(state[k]) for k in ('previous','active')) or
                state['previous']==state['active']):
            raise ValueError('No prior verified release was recorded')
        previous=state['previous']
        selected,saved=verified_version(base,previous)
        with TemporaryDirectory(prefix='.rollback-check-',dir=base) as folder:
            smoke_root=Path(folder)
            staged=smoke_root/'payload'
            staged.mkdir()
            for name in saved['members']:
                path=checked_path(name)
                target=staged/path
                target.parent.mkdir(exist_ok=True,parents=True)
                with (selected/path).open('rb') as source, target.open('xb') as out:
                    for block in iter(lambda:source.read(1024*1024),b''):
                        out.write(block)
            verify_version_files(staged,saved)
            verify_launcher(staged/saved['launcher'],smoke_root)
        updated={'format':1,'active':previous,'previous':state['active']}
        json_atomic(marker,updated)
    return {'active':previous,'previous':state['active'],'user_data_preserved':True,'verified_launcher':True}


def sha256_source(source):
    identity=sha256()
    while block:=source.read(1024*1024):
        identity.update(block)
    return identity.hexdigest()
