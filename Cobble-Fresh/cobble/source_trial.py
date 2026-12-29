"""Build a reviewable portable candidate from a separate, explicitly trusted checkout.

Preparation reads and compiles source to check syntax, but never runs it. The
existing exact-hash trial approval is the only route to candidate execution.
"""
from contextlib import contextmanager
import io
import json
import os
from pathlib import Path
import stat
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZipInfo

from .release_deploy import VERSION, checked_path, digest, read_bundle


MAIN='__main__.py'
IDENTITY='cobble/build-info.json'
START=b'from cobble.__main__ import main\nraise SystemExit(main())\n'
MAX_SOURCES=512
MAX_SOURCE_BYTES=32*1024*1024
WINDOWS=os.name=='nt'


def canonical(value):
    return json.dumps(value,sort_keys=True,separators=(',',':')).encode()


def snapshot(info):
    # Windows synthesizes the file permission bits differently for paths
    # and handles. Type and reparse status are checked separately.
    return (info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns)


def regular_snapshot(info,label,*,directory=False):
    is_type=stat.S_ISDIR if directory else stat.S_ISREG
    if not is_type(info.st_mode) or getattr(info,'st_file_attributes',0)&0x400:
        raise ValueError(f'Not an ordinary {"directory" if directory else "file"}: {label}')
    return snapshot(info)


def ordinary(path,*,directory=False):
    return regular_snapshot(path.lstat(),path.name,directory=directory)


def read_source(path,limit):
    before=ordinary(path)
    if before[2]>limit:
        raise ValueError('The source snapshot exceeds its size limit')
    fd=os.open(path,os.O_RDONLY|getattr(os,'O_NOFOLLOW',0)|getattr(os,'O_NONBLOCK',0)|getattr(os,'O_BINARY',0))
    with os.fdopen(fd,'rb') as stream:
        def opened():
            return regular_snapshot(os.fstat(stream.fileno()),path.name)
        initial=opened()
        # Windows returned different creation/change times for the same
        # installed archive through lstat and fstat. Compare that field
        # longitudinally within each view, not between the two APIs.
        width=4 if WINDOWS else len(before)
        if initial[:width]!=before[:width]:
            fields=('volume','file identity','size','modification time','creation/change time')
            differences=', '.join(field for field,a,b in zip(fields,before[:width],initial[:width]) if a!=b)
            raise ValueError(f'Source changed before reading {path.name} ({differences}); prepare again')
        data=stream.read(limit+1)
        if len(data)!=before[2] or opened()!=initial or ordinary(path)!=before:
            raise ValueError('Source changed during reading; prepare again')
    return data,before


@contextmanager
def source_tree(root):
    files={MAIN:START}
    pins=[]
    available=MAX_SOURCE_BYTES-len(START)
    pending=[root/'cobble']
    walked=0
    while pending:
        folder=pending.pop()
        if folder.resolve(strict=True)!=folder:
            raise ValueError('Source directories cannot point outside the checkout')
        pins.append((folder,True,ordinary(folder,directory=True)))
        for item in folder.iterdir():
            walked+=1
            if walked>MAX_SOURCES*4 or len(files)>=MAX_SOURCES:
                raise ValueError('Too many source tree entries')
            info=item.lstat()
            if stat.S_ISLNK(info.st_mode) or getattr(info,'st_file_attributes',0)&0x400:
                raise ValueError('Linked checkout entries are not accepted')
            if stat.S_ISDIR(info.st_mode):
                if item.name!='__pycache__':
                    pending.append(item)
            elif not stat.S_ISREG(info.st_mode):
                raise ValueError('Special files are not accepted in the source tree')
            elif item.suffix=='.py':
                name=item.relative_to(root).as_posix()
                checked_path(name)
                body,identity=read_source(item,available)
                available-=len(body)
                pins.append((item,False,identity))
                body=body.replace(b'\r\n',b'\n')
                compile(body,name,'exec',dont_inherit=True)
                files[name]=body
    if not {'cobble/__main__.py','cobble/__init__.py'}<=files.keys():
        raise ValueError('A complete Cobble runtime source folder is required')
    if len({name.casefold() for name in files})!=len(files):
        raise ValueError('Source paths collide on Windows')
    yield files
    for path,is_dir,previous in pins:
        if ordinary(path,directory=is_dir)!=previous or path.resolve(strict=True)!=path:
            raise ValueError('Checkout changed during packaging; prepare again')


def baseline_files(path):
    data,_=read_source(path,MAX_SOURCE_BYTES*2)
    with ZipFile(io.BytesIO(data)) as archive:
        entries=archive.infolist()
        if (len(entries)>MAX_SOURCES+1 or sum(row.file_size for row in entries)>MAX_SOURCE_BYTES or
                len({row.filename.casefold() for row in entries})!=len(entries)):
            raise ValueError('Invalid baseline archive size or paths')
        for row in entries:
            checked_path(row.filename)
        if IDENTITY not in archive.namelist() or archive.read(MAIN)!=START:
            raise ValueError('The baseline is not a versioned Cobble launcher')
        hashes={row.filename:digest(archive.read(row)) for row in entries if row.filename!=IDENTITY}
        info=json.loads(archive.read(IDENTITY))
        if (info.get('format')!=1 or info.get('app_source_sha256')!=digest(canonical(hashes)) or
                info.get('runtime_source_files')!=len(hashes)):
            raise ValueError('The baseline source identity did not match its archive')
    return hashes,digest(data)


def prepare_checkout(source,baseline,out,version):
    """Return checks and release hash without loading a single candidate module."""
    source=Path(source).absolute()
    ordinary(source,directory=True)
    source=source.resolve(strict=True)
    requested=Path(out).absolute()
    parent=requested.parent.resolve(strict=True)
    out=parent/requested.name
    if (not VERSION.fullmatch(version) or out.suffix.lower()!='.zip' or
            out.exists() or out.is_symlink() or
            out.is_relative_to(source) or any((p/'Launch-Cobble.cmd').exists() or
            (p/'cobble-install.json').exists() for p in (parent,*parent.parents))):
        raise ValueError('Use a new versioned ZIP outside the checkout and all Cobble installs')
    before,baseline_digest=baseline_files(Path(baseline))
    with source_tree(source) as files:
        after={name:digest(body) for name,body in files.items()}
        changed=sorted(name for name in before.keys()&after.keys() if before[name]!=after[name])
        added=sorted(after.keys()-before.keys())
        removed=sorted(before.keys()-after.keys())
        if not (changed or added or removed):
            raise ValueError('The checkout runtime is already identical to the baseline')
        source_sha=digest(canonical(after))
        files[IDENTITY]=canonical({'format':1,'source_commit':None,'app_source_sha256':source_sha,
                                   'runtime_source_files':len(after)})
        rebuilt=io.BytesIO()
        with ZipFile(rebuilt,'w') as launcher:
            for name,body in sorted(files.items()):
                launcher.writestr(ZipInfo(name),body)
    summary={'version':version,'baseline_archive_sha256':baseline_digest,'trial_source_sha256':source_sha,
             'changed':changed,'added':added,'removed':removed,'syntax_checked':True,
             'candidate_executed':False,'activation_approved':False}
    payload={'Cobble.pyz':rebuilt.getvalue(),'change.json':canonical(summary)}
    manifest={'version':version,'launcher':'Cobble.pyz','members':{name:digest(data) for name,data in payload.items()}}
    with TemporaryDirectory(prefix='.cobble-source-candidate-',dir=parent) as stage:
        path=Path(stage)/'candidate.zip'
        with ZipFile(path,'x') as archive:
            archive.writestr(ZipInfo('manifest.json'),canonical(manifest))
            for name,body in payload.items():
                archive.writestr(ZipInfo(name),body)
        expected=digest(path.read_bytes())
        if read_bundle(path,expected)!=(manifest,payload):
            raise ValueError('Prepared candidate did not match the reviewed bytes')
        os.link(path,out)
    return {**summary,'archive_sha256':expected}
