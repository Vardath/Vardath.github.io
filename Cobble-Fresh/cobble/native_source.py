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


def snapshot(root,target,language):
    suffixes={'.c'} if language=='C' else CXX
    directories=[root]
    header_dir=root/'include'
    if header_dir.exists() or header_dir.is_symlink():
        if not header_dir.is_dir() or header_dir.is_symlink() or header_dir.resolve()!=header_dir:
            raise ValueError('Use an ordinary project include directory')
        directories.append(header_dir)
    compiled=[]
    bytes_left=MAX_SOURCE
    seen=set()
    identities={}
    for directory in directories:
        for path in sorted(directory.iterdir()):
            extension=path.suffix.casefold()
            if extension not in HEADERS and not (directory==root and extension in suffixes):
                continue
            relative=path.relative_to(root)
            key=relative.as_posix().casefold()
            if key in seen or len(seen)>=MAX_FILES:
                raise ValueError('Too many inputs or ambiguous Windows source names')
            seen.add(key)
            if (not NAME.fullmatch(path.name) or not path.is_file() or path.is_symlink() or
                    path.resolve()!=path):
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
            if extension in suffixes:
                compiled.append(new)
    if not any(path.name.casefold() in ENTRY[language] for path in compiled):
        raise ValueError('Name the primary source main.c, main.cc, main.cpp or main.cxx for this conventional build')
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
        if not any((self.root/entry).is_file() for entry in ENTRY[language]):
            return f'No {language} build was queued. This route needs a conventional main source in the project root.'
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
                result=subprocess.run([*compiler,f'-std={standard}','-I',scope/'include','-o',target,*sources],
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
