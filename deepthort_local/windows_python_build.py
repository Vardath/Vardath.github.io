"""Freeze a selected Python application on Windows, without running its EXE."""
from pathlib import Path
import hashlib
import os
import struct
import subprocess
import sys
import tempfile
import time

from . import github_self_workspace as checkout, typed_project_tool as tool
from .source_security import excluded
from .github_self_workspace import linked

LOCK='requirements-windows-packager.txt'
LOCK_SHA='a4311ab4279cf9c16f44d72ac0a20372d64cdf3e295e93cac788bb291df7654b'
ENTRY=('main.py','app.py','src/main.py','src/app.py')
MAX_SOURCE=32*1024*1024
HIDDEN={'test','tests','testing','build','dist','bin','out','env','examples','docs','tooling',
        'hooks','hook','tools','scripts','state','runtime','vendor','third_party'}
TRUSTED_RUN=('import sys; sys.path.insert(0, sys.argv.pop(1)); '
             'from PyInstaller.__main__ import run; run(sys.argv[1:])')


def _snapshot(root,entry,exclude,cancelled):
    checkout.name_ok(entry)
    tool.path_for(root,entry,exclude,{'.py'},exists=True)
    files={};total=0
    for directory,dirs,names in os.walk(root,followlinks=False):
        base=Path(directory)
        dirs[:]=sorted(d for d in dirs if not d.startswith('.') and d.casefold() not in HIDDEN|checkout.DENIED
                       and not linked(base/d) and not excluded((base/d).relative_to(root).as_posix(),set(exclude)))
        for name in sorted(names):
            if cancelled():raise ValueError('Build cancelled before compilation.')
            if not name.casefold().endswith('.py') or name.startswith(('.', 'hook-')):continue
            relative=(base/name).relative_to(root).as_posix()
            if excluded(relative,set(exclude)) or name.casefold() in checkout.SECRETS:continue
            path=tool.path_for(root,relative,exclude,{'.py'},exists=True)
            with path.open('rb') as stream:raw=stream.read(tool.MAX_INPUT+1)
            if len(raw)>tool.MAX_INPUT:raise ValueError('A Python source file exceeds the packaging allowance.')
            files[relative]=raw;total+=len(raw)
            if len(files)>1800 or total>MAX_SOURCE:raise ValueError('The Python source set is too large for this packaging route.')
    if entry not in files:raise ValueError('The entry file is outside the eligible Python source tree.')
    return files


def _run(args,work,timeout,cancelled,*,label,env=None):
    with (work/'compiler.log').open('w+b') as log,subprocess.Popen(args,cwd=work,
        stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,env=env,
        creationflags=subprocess.CREATE_NO_WINDOW) as proc:
        end=time.monotonic()+timeout
        try:
            while proc.poll() is None:
                if cancelled() or time.monotonic()>end:raise ValueError(label+' cancelled or timed out.')
                try:proc.wait(timeout=.25)
                except subprocess.TimeoutExpired:pass
        finally:
            if proc.poll() is None:proc.kill();proc.wait()
        if proc.returncode:
            log.seek(max(0,log.seek(0,2)-2300))
            raise ValueError(label+' failed. '+log.read(2300).decode('utf-8','replace').replace(str(work),'[build]').strip())


def _tools(live,state,cancelled):
    # No package install to shared/global Python. Pip sees only the audited
    # host lock, wheels from PyPI, and a private temporary target.
    if linked(state):raise ValueError('Invalid linked Cobble tool state.')
    live,state=Path(live).resolve(strict=True),Path(state).resolve(strict=True)
    if state!=live/'state':raise ValueError('Invalid Cobble tool state.')
    lock=live/LOCK
    if linked(lock) or not lock.is_file():raise ValueError('The Python packager lock is missing; apply the dependency update.')
    lock_bytes=lock.read_bytes()
    digest=hashlib.sha256(lock_bytes.replace(b'\r\n',b'\n')).hexdigest()
    if digest!=LOCK_SHA:raise ValueError('The Windows packager lock differs from the reviewed version.')
    parent=state/'windows-packager'
    if linked(parent):raise ValueError('Python packager cache must not be linked.')
    parent.mkdir(exist_ok=True)
    target=parent/digest
    stamp=target/'COBBLE_PACKAGER.txt'
    if linked(target) or linked(stamp):raise ValueError('Python packager cache must not be linked.')
    if stamp.is_file() and stamp.read_text('ascii')==digest:return target
    if target.exists():raise ValueError('The private Python packager cache is incomplete.')
    with tempfile.TemporaryDirectory(prefix='.provision-',dir=parent) as folder:
        work=Path(folder)
        src=work/'lock.txt';src.write_bytes(lock_bytes)
        out=work/'site'
        _run([sys.executable,'-I','-m','pip','--isolated','install','--no-input',
              '--disable-pip-version-check','--only-binary=:all:','--require-hashes',
              '--no-deps','--index-url','https://pypi.org/simple','--target',str(out),
              '-r',str(src)],work,300,cancelled,label='Python packaging tool setup')
        if not (out/'PyInstaller'/'__main__.py').is_file():raise ValueError('Pinned Python packager was not installed.')
        if cancelled():raise ValueError('Build cancelled before tool setup completed.')
        (out/stamp.name).write_text(digest,encoding='ascii')
        try:os.rename(out,target)
        except FileExistsError:
            if not stamp.is_file() or stamp.read_text('ascii')!=digest:raise
    return target


def compile_snapshot(files,entry,*,live,state,cancelled):
    if os.name!='nt' or struct.calcsize('P')!=8:raise ValueError('Building a Windows Python EXE requires Cobble on x64 Windows.')
    compiler=_tools(live,state,cancelled)
    with tempfile.TemporaryDirectory(prefix='cobble-python-build-') as folder:
        work=Path(folder)
        src=work/'app';src.mkdir()
        for path,raw in files.items():
            target=src/path;target.parent.mkdir(parents=True,exist_ok=True);target.write_bytes(raw)
        dist=work/'dist'
        _run([sys.executable,'-I','-c',TRUSTED_RUN,str(compiler),'--onefile','--noupx',
              '--noconfirm','--name','program','--paths',str(src),'--distpath',str(dist),
              '--workpath',str(work/'work'),'--specpath',str(work),str(src/entry)],
             work,420,cancelled,label='Python executable build')
        return verify_native_x64(tool.read_bound(dist/'program.exe',64*1024*1024))


def verify_native_x64(binary):
    h=int.from_bytes(binary[60:64],'little')
    machine=int.from_bytes(binary[h+4:h+6],'little')
    flags=int.from_bytes(binary[h+22:h+24],'little')
    magic=binary[h+24:h+26]
    if (binary[:2]!=b'MZ' or h<64 or binary[h:h+4]!=b'PE\0\0' or machine!=0x8664
            or magic!=b'\x0b\x02' or not flags&2 or flags&0x2000):
        raise ValueError('The packager did not return a verified x64 Windows executable.')
    return binary


def build(root,entry,output,*,live,state,exclude=(),cancelled=lambda:False):
    # Reuse compiler scope checks and one atomic, non-overwriting publisher.
    from .windows_executable import validate_project
    root=validate_project(root,entry,live)
    checkout.name_ok(output)
    dest=tool.path_for(root,output,exclude,{'.exe'},exists=False)
    files=_snapshot(root,entry,exclude,cancelled)
    payload=compile_snapshot(files,entry,live=live,state=state,cancelled=cancelled)
    def recheck():
        if validate_project(root,entry,live)!=root or tool.path_for(root,output,exclude,{'.exe'},exists=False)!=dest:
            raise ValueError('The project or output path changed during the build.')
        if _snapshot(root,entry,exclude,cancelled)!=files:raise ValueError('Python app sources changed during the build.')
        if cancelled():raise ValueError('Build cancelled; no executable was saved.')
    digest=tool.publish(payload,dest,recheck,max_output=64*1024*1024)
    return {'output':str(dest),'sha256':digest,'bytes':len(payload),'format':'PE32+ x64 bundled Python',
            'launcher':False,'executed':False}
