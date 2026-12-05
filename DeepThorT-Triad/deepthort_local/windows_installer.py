"""Compile a per-user setup EXE from a registered Cobble source workspace."""
from pathlib import Path
import hashlib
import os
import re
import struct
import subprocess
import tempfile
import time

from . import github_self_workspace as checkout, typed_project_tool as tool
from . import windows_executable as exe
from .source_security import linked

OUTPUT='Cobble-Setup.exe'
MAX_PAYLOAD=128*1024*1024
COMMAND=re.compile(r'(?i)(?:please\s+)?(?:build|compile|create|make|package)\s+'
                   r'(?:(?:it\s+as)\s+)?(?:(?:an?|the)\s+)?(?:Windows\s+)?'
                   r'(?:Cobble\s+)?(?:installer|setup(?:\.exe)?)(?:\s+for\s+Cobble)?\.?')

def request(text):
    return isinstance(text,str) and bool(COMMAND.fullmatch(text.strip()))


def _iscc():
    if os.name!='nt':raise ValueError('Building a Windows installer requires Cobble running on Windows.')
    import winreg
    root=r'SOFTWARE\Microsoft\Windows\CurrentVersion'
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE,root,0,winreg.KEY_READ|winreg.KEY_WOW64_64KEY) as key:
        for value in ('ProgramFilesDir (x86)','ProgramFilesDir'):
            try:base=Path(winreg.QueryValueEx(key,value)[0])
            except FileNotFoundError:continue
            path=base/'Inno Setup 6'/'ISCC.exe'
            if (path.is_file() and path.resolve(strict=True)==path
                    and not any(linked(p) for p in (path,*path.parents))):return path
    raise ValueError('Inno Setup 6 is not installed in Windows Program Files. No installer was built.')


def _destination(name):
    # Do not pass workspace filenames, preprocessor code or paths to ISCC.
    checkout.name_ok(name)
    if any(c in name for c in '{};%'):raise ValueError('Unsupported installer path: '+name)
    return name.rpartition('/')[::2]


def _script(names):
    lines=['[Setup]','AppId=Cobble.SeparateRebuild','AppName=Cobble Rebuild','AppVersion=1.0',
           'DefaultDirName={localappdata}\\Programs\\CobbleRebuild',
           'DefaultGroupName=Cobble Rebuild','PrivilegesRequired=lowest',
           'OutputDir=.','OutputBaseFilename=setup','Compression=lzma2','SolidCompression=yes','',
           '[Files]']
    for index,name in enumerate(names):
        folder,leaf=_destination(name)
        dest='{app}'+('\\'+folder.replace('/','\\') if folder else '')
        lines.append(f'Source: "payload\\{index:05d}.bin"; DestDir: "{dest}"; DestName: "{leaf}"; Flags: ignoreversion')
    lines.extend(['','[Icons]',
                  'Name: "{group}\\Cobble Rebuild"; Filename: "{app}\\Cobble.exe"; WorkingDir: "{app}"',''])
    return ('\ufeff'+'\r\n'.join(lines)).encode('utf-8')


def _compile(stage,cancelled):
    iscc=_iscc()
    with (stage/'compiler.log').open('w+b') as log,subprocess.Popen(
           [str(iscc),'/Q',str(stage/'setup.iss')],cwd=stage,stdin=subprocess.DEVNULL,
           stdout=log,stderr=subprocess.STDOUT,creationflags=subprocess.CREATE_NO_WINDOW) as proc:
        deadline=time.monotonic()+180
        try:
            while proc.poll() is None:
                if cancelled() or time.monotonic()>deadline:
                    raise ValueError('Windows installer build cancelled or timed out.')
                try:proc.wait(timeout=.25)
                except subprocess.TimeoutExpired:pass
        finally:
            if proc.poll() is None:proc.kill();proc.wait()
        if proc.returncode:
            log.seek(0)
            reason=log.read(2000).decode('utf-8','replace').replace(str(stage),'[build]')
            raise ValueError('Inno Setup did not build an installer. '+reason.strip())
    raw=tool.read_bound(stage/'setup.exe',tool.MAX_OUTPUT)
    try:
        offset=struct.unpack_from('<I',raw,60)[0]
        flags=struct.unpack_from('<H',raw,offset+22)[0]
        if raw[:2]!=b'MZ' or offset<64 or raw[offset:offset+4]!=b'PE\0\0' or not flags&2 or flags&0x2000:
            raise ValueError('Result is not a Windows installer executable.')
    except struct.error as error:raise ValueError('Installer file was truncated.') from error
    return raw


def build(live,state,project,*,exclude=(),cancelled=lambda:False):
    root=exe.rebuild_project(live,state,project)
    installed=Path(live).resolve(strict=True)
    if root==installed or root in installed.parents or installed in root.parents:
        raise ValueError('The installer must be built in the separate source workspace.')
    meta=checkout.lookup(live,state,root)
    exclude=set(exclude)
    names=sorted(meta['files'])+['Cobble.exe']
    if len(names)>5000 or any(n.casefold() in exclude for n in names):
        raise ValueError('The installer cannot include a file excluded from this workspace.')
    if not set(exe.STARTUP).issubset(names) or any(n.casefold() in {'cobble.exe',OUTPUT.casefold()} for n in names[:-1]):
        raise ValueError('The checkout has no valid Cobble startup source list.')
    output=tool.path_for(root,OUTPUT,exclude,{'.exe'},exists=False)
    _iscc()  # Report unavailable packager before spending time on compilation.
    seen={}
    with tempfile.TemporaryDirectory(prefix='cobble-setup-build-') as scratch:
        stage=Path(scratch)
        box=stage/'payload';box.mkdir()
        total=0
        launcher=exe._compile(exe.LAUNCHER_SOURCE,cancelled)
        for index,name in enumerate(names):
            if cancelled():raise ValueError('Installer build cancelled; no setup output was saved.')
            _destination(name)
            if name=='Cobble.exe':raw=launcher
            else:
                path=checkout._target(root,name)
                with path.open('rb') as stream:raw=stream.read(tool.MAX_INPUT+1)
                if len(raw)>tool.MAX_INPUT:raise ValueError('Installer input exceeds size allowance: '+name)
                seen[name]=hashlib.sha256(raw).hexdigest()
            total+=len(raw)
            if total>MAX_PAYLOAD:raise ValueError('Installer payload exceeds the allowed size.')
            (box/f'{index:05d}.bin').write_bytes(raw)
        (stage/'setup.iss').write_bytes(_script(names))
        raw=_compile(stage,cancelled)
    def verify():
        if cancelled():raise ValueError('Installer build cancelled; no setup output was saved.')
        if linked(root) or linked(root.parent):raise ValueError('The installer workspace changed.')
        if checkout.lookup(live,state,root)!=meta or tool.path_for(root,OUTPUT,exclude,{'.exe'},exists=False)!=output:
            raise ValueError('The installer scope changed.')
        for name,digest in seen.items():
            with checkout._target(root,name).open('rb') as stream:
                if hashlib.sha256(stream.read(tool.MAX_INPUT+1)).hexdigest()!=digest:
                    raise ValueError('Installer input changed during build: '+name)
    digest=tool.publish(raw,output,verify)
    return {'output':str(output),'sha256':digest,'bytes':len(raw),'files':len(names),
            'installed':False,'executed':False}
