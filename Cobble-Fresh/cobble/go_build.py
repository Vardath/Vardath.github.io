"""Build a local Go project without fetching dependencies or running its output."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest
import os
from pathlib import Path
import re
import struct
import subprocess
import sys
from tempfile import TemporaryDirectory
from threading import Event,Thread

from .work_receipt import Submitted

REQUEST=re.compile(r'''(?ix)(?:please\ )?(?:build|compile)\ (?:this\ |the\ |my\ )?(?:local\ )?go\ 
          (?:application|program|executable)\ (?:as|into)\ ["']?([a-z][a-z0-9_-]{0,38}(?:\.exe)?)["']?[.!?]?''')
RESERVED={'con','prn','aux','nul',*(f'com{i}' for i in range(1,10)),*(f'lpt{i}' for i in range(1,10))}
LIMIT=48*1024*1024
MAX_ITEMS=3200


def go_tool(configured=None):
    if configured is not None:
        p=Path(configured)
        if not p.is_absolute() or not p.is_file() or p.name.casefold() not in ('go.exe','go'):
            return None
        return p.resolve()
    options=[]
    if (value:=os.environ.get('GOROOT')) and Path(value).is_absolute():
        options.append(Path(value)/'bin'/('go.exe' if sys.platform=='win32' else 'go'))
    if sys.platform=='win32':
        home=os.environ.get('ProgramFiles')
        if home and Path(home).is_absolute():
            options.append(Path(home)/'Go'/'bin'/'go.exe')
    else:
        options.append(Path('/usr/local/go/bin/go'))
    return next((p.resolve() for p in options if p.is_file()),None)


def source_snapshot(root,target):
    if not (root/'go.mod').is_file() or (root/'go.mod').is_symlink():
        raise ValueError('Choose a local Go module with an ordinary go.mod file')
    total=count=0
    hashes={}
    go_files=0
    for directory,folders,names in os.walk(root,followlinks=False):
        current=Path(directory)
        depth=len(current.relative_to(root).parts)
        folders[:]=[name for name in sorted(folders)
                    if depth<8 and not name.startswith('.') and name not in ('node_modules','build','dist','outputs')
                    and not (current/name).is_symlink()
                    and not getattr(current/name,'is_junction',lambda:False)()]
        for name in sorted(names):
            if not (name.endswith('.go') or name in ('go.mod','go.sum','modules.txt') and
                    (current==root or current==root/'vendor')):
                continue
            source=current/name
            if source.is_symlink() or not source.is_file() or not source.resolve(strict=True).is_relative_to(root):
                raise ValueError('Go build inputs must be ordinary files inside the selected module')
            relative=source.relative_to(root)
            count+=1
            with source.open('rb') as f:
                raw=f.read(min(8*1024*1024,LIMIT-total)+1)
            if len(raw)>8*1024*1024 or count>MAX_ITEMS or total+len(raw)>LIMIT:
                raise ValueError('Split this large Go workspace into smaller verified build modules')
            total+=len(raw)
            if name.endswith('.go'):
                go_files+=1
            where=target/relative
            where.parent.mkdir(parents=True,exist_ok=True)
            with where.open('xb') as f:
                f.write(raw)
            hashes[relative.as_posix()]=len(raw)
    if not go_files:
        raise ValueError('No Go sources were found in the selected module')
    return hashes


def binary_kind(path,windows):
    with path.open('rb') as f:
        first=f.read(64)
        if not windows:
            return 'Linux ELF' if first.startswith(b'\x7fELF') else None
        if len(first)!=64 or first[:2]!=b'MZ':
            return None
        offset=struct.unpack_from('<I',first,60)[0]
        if offset>path.stat().st_size-26:
            return None
        f.seek(offset)
        header=f.read(26)
        return ('Windows x64 PE' if header[:4]==b'PE\0\0' and struct.unpack_from('<H',header,4)[0]==0x8664
                and struct.unpack_from('<H',header,24)[0]==0x20b else None)


class GoWorker:
    def __init__(self,store,project,chat,root,compiler=None):
        self.store,self.project,self.chat=store,project,chat
        self.root=Path(root).resolve(strict=True)
        self.compiler=go_tool(compiler)
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='cobble-go')

    def enqueue(self,request,*,original_request=None):
        match=REQUEST.fullmatch(request.strip())
        if match is None:
            return None
        subject=match[1]
        if subject.split('.')[0].casefold() in RESERVED:
            return 'I did not queue this Go build. Choose a non-reserved output name.'
        if self.compiler is None:
            return 'I did not queue this Go build. Choose the installed official Go compiler in Project Settings.'
        if not (self.root/'go.mod').is_file():
            return 'I did not queue this Go build. Choose a workspace containing a Go module.'
        windows=sys.platform=='win32' or subject.lower().endswith('.exe')
        name=subject if not windows or subject.lower().endswith('.exe') else subject+'.exe'
        dest=self.root/name
        if dest.exists() or dest.is_symlink():
            return f'I did not overwrite the existing output {name}.'
        token=self.store.register_work(self.project,self.chat,original_request or request,1)
        self.pool.submit(self.build,token,name,windows)
        return Submitted(f'Job #{token} will compile the local Go module offline. The program will not be launched.',token)

    def build(self,token,name,windows):
        lease=self.store.claim_work(token)
        if not lease:
            return
        ended=Event()
        def renew():
            while not ended.wait(20):
                if not self.store.heartbeat(token,lease):
                    return
        timer=Thread(target=renew,daemon=True)
        timer.start()
        saved=0
        try:
            with TemporaryDirectory(prefix='.cobble-go-',dir=self.root) as directory:
                stage=Path(directory)
                source=stage/'source'
                source.mkdir()
                captured=source_snapshot(self.root,source)
                target=stage/name
                home=stage/'go-environment'
                home.mkdir()
                env=dict(os.environ,GOOS='windows' if windows else 'linux',GOARCH='amd64',
                         CGO_ENABLED='0',GOWORK='off',GOENV='off',GOTMPDIR=str(home),
                         GOFLAGS='',GOTOOLCHAIN='local',GOPROXY='off',GONOPROXY='none',GOSUMDB='off',
                         GOVCS='*:off',GOROOT=str(self.compiler.parent.parent),GOCACHE=str(stage/'compiler-cache'),
                         GOPATH=str(stage/'go-path'),GOMODCACHE=str(stage/'modules'),GOTELEMETRY='off')
                vendor=(source/'vendor'/'modules.txt').is_file()
                self.store.progress(token,'running','running',
                    f'Captured {len(captured)} Go source and module files; compiling without network dependencies.',0,lease=lease)
                built=subprocess.run([self.compiler,'build','-trimpath','-buildvcs=false',
                                      '-mod=vendor' if vendor else '-mod=readonly','-o',target,'.'],
                                     cwd=source,env=env,capture_output=True,text=True,timeout=300)
                if built.returncode or not target.is_file():
                    raise RuntimeError('Offline Go compiler did not build an executable: '+(built.stderr or built.stdout).strip()[:300])
                kind=binary_kind(target,windows)
                if kind is None:
                    raise ValueError('Compiler output did not match the requested target')
                with target.open('rb') as f:
                    expected=file_digest(f,'sha256').hexdigest()
                if not self.store.heartbeat(token,lease):
                    return
                dest=self.root/name
                if not self.store.publish_work(token,lease,lambda:os.link(target,dest)):
                    return
                with dest.open('rb') as f:
                    if file_digest(f,'sha256').hexdigest()!=expected:
                        raise OSError('The saved Go executable changed after compilation')
                saved=1
            self.store.progress(token,'running','waiting_verification',
                f'Saved and checked {name} ({kind}, SHA-256 {expected}). Cobble did not run this project’s code.',
                saved,lease=lease)
        except Exception as error:
            try:
                self.store.progress(token,'running','failed',str(error)[:320],saved,lease=lease)
            except RuntimeError:
                pass
        finally:
            ended.set()
            timer.join(1)

    def close(self):
        self.pool.shutdown(wait=False)
