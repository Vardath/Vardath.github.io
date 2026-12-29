"""Build conventional trusted C/C++ sources offline, without running the resulting program."""
from concurrent.futures import ThreadPoolExecutor
from hashlib import file_digest, sha256
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory, TemporaryFile
from threading import Event, Thread

from .go_build import binary_kind, RESERVED
from .work_receipt import Submitted

CXX={'.cc','.cpp','.cxx'}
HEADERS={'.h','.hh','.hpp','.hxx','.inc'}
ENTRY={'C':{'main.c'},'C++':{'main'+suffix for suffix in CXX}}
NAME=re.compile(r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,94}\Z')
REQUEST=re.compile(r'''(?i)(?:(?:please|can you|could you) )?(?:build|compile) (?:this |the |my )?'''
                   r'''(?:local )?(c\+\+|c) (?:project|application|program|executable) (?:as|into) '''
                   r'''["']?([a-z][a-z0-9_-]{0,38})(\.exe)?["']?[.!?]?''')
VERIFY=re.compile(r'''(?i)(?:please )?(?:verify|test) native job #?([1-9][0-9]{0,14}) '''
                  +r'''(?:returns|expecting) "([^"]{1,120})"[.!?]?''')
MAX_SOURCE=12*1024*1024
MAX_FILES=256


def choose_compiler(language, configured, cross, windows):
    is_win=sys.platform=='win32'
    wanted=cross if windows and not is_win else configured
    if wanted is None and not windows and not is_win:
        wanted=Path('/usr/bin')/('g++' if language=='C++' else 'gcc')
    if wanted is None:
        return None
    path=Path(wanted)
    if not path.is_absolute() or not path.is_file():
        return None
    filename=path.name.casefold()
    if filename in ('zig','zig.exe'):
        flags=['c++' if language=='C++' else 'cc']
        if windows and not is_win:
            flags+=['-target','x86_64-windows-gnu']
        return [path.resolve(),*flags]
    if not windows and not is_win:
        driver=re.fullmatch(r'((?:[a-z0-9_]+-)*)(gcc|clang|g\+\+|clang\+\+)(-\d+(?:\.\d+)*)?',filename)
        if driver is None:
            return None
        prefix,kind,version=driver.groups()
        if language=='C++' and kind in ('gcc','clang'):
            desired='g++' if kind=='gcc' else 'clang++'
            candidates=(path.with_name(prefix+desired+(version or '')),path.with_name(prefix+desired))
            path=next((item for item in candidates if item.is_file()),None)
            if path is None:
                return None
        elif language=='C' and kind not in ('gcc','clang'):
            return None
        # Preserve the C++ driver name; clang and clang++ can be symlinks to
        # the same binary but select different link defaults through argv[0].
        return [path]
    return None


def linked(path):
    return path.is_symlink() or (hasattr(path,'is_junction') and path.is_junction())


def ordinary_directory(path):
    if not path.is_dir() or linked(path) or path.resolve()!=path:
        raise ValueError('Source and include directories must be ordinary folders inside the project')
    return path


def native_entries(root,language):
    """Find conventional entry points without following a linked source folder."""
    names=ENTRY[language]
    directories=[root]
    src=root/'src'
    if src.exists() or linked(src):
        if src.is_dir() and not linked(src) and src.resolve()==src:
            directories.append(src)
    entries=[]
    for directory in directories:
        for at,path in enumerate(directory.iterdir(),1):
            if at>800:
                raise ValueError('Too many entries to find a conventional native project unambiguously')
            if (path.name.casefold() in names and path.is_file() and not linked(path)
                    and path.resolve()==path):
                entries.append(path)
    return tuple(entries)


def snapshot(root,target,language):
    suffixes={'.c'} if language=='C' else CXX
    entries=native_entries(root,language)
    if len(entries)!=1:
        raise ValueError('Choose exactly one conventional main source in the project root or src')
    source_dir=entries[0].parent
    scopes=[(source_dir,source_dir!=root,True)]
    header_dir=root/'include'
    if header_dir.exists() or linked(header_dir):
        scopes.append((ordinary_directory(header_dir),True,False))
    if source_dir!=root:
        scopes.append((root,False,False)) # local root headers, not root translation units
    compiled=[]
    bytes_left=MAX_SOURCE
    seen=set()
    directories_seen=set()
    identities={}
    scanned=0
    while scopes:
        directory,descend,compile_sources=scopes.pop(0)
        if directory in directories_seen:
            raise ValueError('Ambiguous source directory layout')
        directories_seen.add(directory)
        for path in sorted(directory.iterdir()):
            scanned+=1
            if scanned>2048:
                raise ValueError('Too many filesystem entries in the conventional source layout')
            relative=path.relative_to(root)
            if descend and (path.is_dir() or linked(path)):
                if len(relative.parts)>5 or not NAME.fullmatch(path.name):
                    raise ValueError('A source subdirectory is too deep or is not conventionally named')
                scopes.append((ordinary_directory(path),True,compile_sources))
                continue
            extension=path.suffix.casefold()
            if extension not in HEADERS and not (compile_sources and extension in suffixes):
                continue
            key=relative.as_posix().casefold()
            if key in seen or len(seen)>=MAX_FILES:
                raise ValueError('Too many inputs or ambiguous Windows source names')
            seen.add(key)
            if (not NAME.fullmatch(path.name) or not path.is_file() or linked(path) or path.resolve()!=path):
                raise ValueError('Project inputs must be ordinary, safely named files inside the workspace')
            with path.open('rb') as source:
                data=source.read(bytes_left+1)
            bytes_left-=len(data)
            if bytes_left<0:
                raise ValueError('The C/C++ project exceeds the 12 MiB checked source limit')
            new=target/relative
            new.parent.mkdir(parents=True,exist_ok=True)
            with new.open('xb') as output:
                output.write(data)
            identities[relative.as_posix()]=sha256(data).hexdigest()
            if compile_sources and extension in suffixes:
                compiled.append(new)
    if target/entries[0].relative_to(root) not in compiled:
        raise ValueError('The native entry point changed while its source was collected')
    return compiled,identities


class NativeSourceWorker:
    def __init__(self,store,project,chat,root,compiler=None,cross=None):
        self.store,self.project,self.chat=store,project,chat
        self.root=Path(root).resolve(strict=True)
        self.compiler,self.cross=compiler,cross
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='cobble-native-source')

    def enqueue(self,request,*,original_request=None):
        requested=VERIFY.fullmatch(request.strip())
        if requested:
            token=int(requested[1])
            expected=requested[2]
            if not expected.isprintable():
                return 'Use a single printable expected output line. No program was run.'
            artifact=self.store.claim_native_test(self.project,self.chat,token)
            if artifact is None:
                return f'No saved native executable from job #{token} is awaiting a runtime check in this conversation.'
            lease,record=artifact
            self.pool.submit(self.verify,token,lease,record,expected)
            return Submitted(f'Checking the saved executable for job #{token} without arguments, as requested.',token)
        match=REQUEST.fullmatch(request.strip())
        if match is None:
            return None
        language,stem,suffix=match.groups()
        language=language.upper()
        windows=sys.platform=='win32' or suffix is not None
        name=stem+('.exe' if windows else '')
        compiler=choose_compiler(language,self.compiler,self.cross,windows)
        if not compiler:
            return 'No native build was queued. Configure the trusted local Zig compiler for Windows, or GCC/Clang for Linux.'
        if stem.casefold() in RESERVED:
            return 'No native build was queued. Choose a non-reserved executable name.'
        if (self.root/name).exists() or (self.root/name).is_symlink():
            return f'I did not overwrite the existing output {name}.'
        try:
            entries=native_entries(self.root,language)
        except (OSError,ValueError) as error:
            return f'No {language} build was queued: {error}.'
        if len(entries)!=1:
            return f'No {language} build was queued. Use exactly one conventional main source in the project root or src.'
        token=self.store.register_work(self.project,self.chat,original_request or request,1)
        self.pool.submit(self.build,token,language,name,windows,compiler)
        return Submitted(f'Job #{token} will build the local {language} project without fetching dependencies or launching the output.',token)

    def build(self,token,language,name,windows,compiler):
        lease=self.store.claim_work(token)
        if lease is None:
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
            with TemporaryDirectory(prefix='.cobble-native-source-',dir=self.root) as temp:
                stage=Path(temp)
                scope=stage/'source'
                scope.mkdir()
                sources,observed=snapshot(self.root,scope,language)
                target=stage/name
                standard='c++17' if language=='C++' else 'c11'
                cache=stage/'cache'
                env=dict(os.environ,ZIG_GLOBAL_CACHE_DIR=str(cache/'global'),ZIG_LOCAL_CACHE_DIR=str(cache/'local'))
                # Do not inherit compiler injection options or project-controlled search paths.
                for key in ('CPATH','C_INCLUDE_PATH','CPLUS_INCLUDE_PATH','COMPILER_PATH','LIBRARY_PATH','GCC_EXEC_PREFIX'):
                    env.pop(key,None)
                self.store.progress(token,'running','running',
                                    f'Captured {len(observed)} scoped build files for the local compiler.',0,lease=lease)
                result=subprocess.run([*compiler,f'-std={standard}','-I',scope/'include','-I',scope/'src',
                                       '-I',scope,'-o',target,*sources],
                                      cwd=scope,env=env,capture_output=True,text=True,errors='replace',timeout=300)
                if result.returncode or not target.is_file():
                    detail=(result.stderr or result.stdout).strip().replace(str(scope),'.').replace(str(stage),'.')
                    raise ValueError('Native compilation failed: '+detail[:280])
                actual=binary_kind(target,windows)
                if not actual:
                    raise ValueError('The compiler output did not match the requested native executable format')
                with target.open('rb') as source:
                    identity=file_digest(source,'sha256').hexdigest()
                dest=self.root/name
                if not self.store.publish_work(token,lease,lambda:os.link(target,dest)):
                    return
                with dest.open('rb') as source:
                    if file_digest(source,'sha256').hexdigest()!=identity:
                        raise ValueError('Saved executable no longer matches its checked bytes')
                saved=1
            self.store.progress(token,'running','waiting_verification',
                                f'Saved {name} ({actual}, SHA-256 {identity}). Format checked; program logic was not run or certified.',
                                saved,lease=lease,native_receipt=(name,identity,actual))
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as error:
            try:
                self.store.progress(token,'running','failed',str(error)[:400],saved,lease=lease)
            except RuntimeError:
                pass
        finally:
            ended.set()
            timer.join(1)

    def verify(self,token,lease,record,expected):
        source=self.root/record['relative_path']
        try:
            allowed='Windows x64 PE' if sys.platform=='win32' else 'Linux ELF'
            if record['format']!=allowed:
                raise ValueError('This runtime check needs a matching native operating system')
            if not source.is_file() or source.is_symlink() or source.resolve()!=source:
                raise ValueError('The logged executable is missing or no longer a regular workspace file')
            with TemporaryDirectory(prefix='cobble-native-check-') as folder:
                cwd=Path(folder).resolve()
                binary=cwd/source.name
                with source.open('rb') as src,binary.open('xb') as out:
                    shutil.copyfileobj(src,out,length=1024*1024)
                binary.chmod(0o700)
                with binary.open('rb') as src:
                    if file_digest(src,'sha256').hexdigest()!=record['sha256']:
                        raise ValueError('The saved executable changed. No program was run')
                if not self.store.heartbeat(token,lease):
                    return
                env={key:value for key,value in os.environ.items()
                     if key.upper() in {'SYSTEMROOT','SYSTEMDRIVE','WINDIR','PATH','LANG','LC_ALL'}}
                env.update(TEMP=str(cwd),TMP=str(cwd),TMPDIR=str(cwd))
                with TemporaryFile(dir=cwd) as output,TemporaryFile(dir=cwd) as errors:
                    # This is a disposable working folder, not a security sandbox.
                    # Only run a binary the owner trusts and explicitly asks to check.
                    result=subprocess.run([binary],cwd=cwd,env=env,stdin=subprocess.DEVNULL,
                                          stdout=output,stderr=errors,timeout=8)
                    output.seek(0)
                    errors.seek(0)
                    reply=output.read(512)
                    matched=(result.returncode==0 and not errors.read(1) and
                             reply in (expected.encode(),expected.encode()+b'\n',expected.encode()+b'\r\n'))
                    if not matched:
                        raise ValueError(f'The native check did not match: exit {result.returncode}, output or stderr differed')
            if source.is_symlink() or source.resolve()!=source:
                raise ValueError('The original executable moved before the check could be recorded')
            with source.open('rb') as handle:
                if file_digest(handle,'sha256').hexdigest()!=record['sha256']:
                    raise ValueError('The original executable changed while the check was running')
            self.store.progress(token,'running','complete',
                f'{source.name} passed the requested native stdout check and exited successfully. SHA-256 {record["sha256"]}.',
                1,lease=lease,native_verification=record['sha256'])
        except (OSError,ValueError,RuntimeError,subprocess.SubprocessError) as error:
            try:
                self.store.progress(token,'running','waiting_verification',str(error)[:400],1,lease=lease)
            except RuntimeError:
                pass

    def close(self):
        self.pool.shutdown(wait=True)
