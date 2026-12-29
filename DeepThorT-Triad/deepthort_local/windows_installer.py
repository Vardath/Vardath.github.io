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
PORTABLE_PAYLOAD_LIMIT=512*1024*1024
# The packaged desktop Python is compressed by Setup; keep the ceiling
# within the existing atomic publisher's supported 64 MiB range.
PORTABLE_SETUP_LIMIT=64*1024*1024
DESKTOP_RUNTIME_PREFIX='runtime/desktop-python/'
from .owned_webview_payload import PREFIX as WEBVIEW_PREFIX, FILES as WEBVIEW_FILES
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


def _destination(name,*,portable=False):
    # Do not pass workspace filenames, preprocessor code or paths to ISCC.
    if portable and name.startswith(WEBVIEW_PREFIX):
        if name not in {WEBVIEW_PREFIX+entry for entry in WEBVIEW_FILES}:
            raise ValueError('Unsupported WebView installer path: '+name)
    elif portable and name.startswith(DESKTOP_RUNTIME_PREFIX):
        from .desktop_runtime_payload import relative_member
        relative_member('python/'+name[len(DESKTOP_RUNTIME_PREFIX):])
    else:
        checkout.name_ok(name)
    if any(c in name for c in '{};%'):raise ValueError('Unsupported installer path: '+name)
    return name.rpartition('/')[::2]


FRESH_DIRECTORY_CHECK = (
    '[Code]',
    'function PrepareToInstall(var NeedsRestart: Boolean): String;',
    'var',
    '  Entry: TFindRec;',
    '  Destination: String;',
    'begin',
    "  Result := '';",
    "  Destination := ExpandConstant('{app}');",
    '  if DirExists(Destination) and FindFirst(AddBackslash(Destination) + \'*\', Entry) then',
    '    try',
    '      repeat',
    "        if (Entry.Name <> '.') and (Entry.Name <> '..') then",
    '        begin',
    "          Result := 'Choose a new or empty folder. Cobble setup will not overwrite another installation.';",
    '          Exit;',
    '        end;',
    '      until not FindNext(Entry);',
    '    finally',
    '      FindClose(Entry);',
    '    end;',
    'end;',
    '',
)

def _script(names,*,portable=False):
    name='Cobble' if portable else 'Cobble Rebuild'
    lines=['[Setup]',f'AppId=Cobble.{"Fresh" if portable else "SeparateRebuild"}',
           f'AppName={name}','AppVersion=2.0' if portable else 'AppVersion=1.0',
           'DefaultDirName={localappdata}\\Programs\\'+('Cobble' if portable else 'CobbleRebuild'),
           f'DefaultGroupName={name}','PrivilegesRequired=lowest',
           'OutputDir=.','OutputBaseFilename=setup','Compression=lzma2','SolidCompression=yes']
    if portable:
        lines+=['ArchitecturesAllowed=x64compatible','ArchitecturesInstallIn64BitMode=x64compatible',
                'UsePreviousAppDir=no','CloseApplications=no','RestartApplications=no']
    lines.extend(['','[Files]'])
    for index,path in enumerate(names):
        folder,leaf=_destination(path,portable=portable)
        dest='{app}'+('\\'+folder.replace('/','\\') if folder else '')
        flags='onlyifdoesntexist' if portable else 'ignoreversion'
        lines.append(f'Source: "payload\\{index:05d}.bin"; DestDir: "{dest}"; DestName: "{leaf}"; Flags: {flags}')
    lines.extend(['','[Icons]',
                  f'Name: "{{group}}\\{name}"; Filename: "{{app}}\\Cobble.exe"; WorkingDir: "{{app}}"',''])
    if portable:lines.extend(FRESH_DIRECTORY_CHECK)
    return ('\ufeff'+'\r\n'.join(lines)).encode('utf-8')


def _read_runtime_member(path):
    """A verified runtime includes valid zero-length package markers."""
    with path.open('rb') as stream:
        raw=stream.read(PORTABLE_PAYLOAD_LIMIT+1)
    if len(raw)>PORTABLE_PAYLOAD_LIMIT:
        raise ValueError('Verified runtime member exceeds installer payload limit: '+path.name)
    return raw


def _compile(stage,cancelled,*,max_output=tool.MAX_OUTPUT):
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
    raw=tool.read_bound(stage/'setup.exe',max_output)
    try:
        offset=struct.unpack_from('<I',raw,60)[0]
        flags=struct.unpack_from('<H',raw,offset+22)[0]
        if raw[:2]!=b'MZ' or offset<64 or raw[offset:offset+4]!=b'PE\0\0' or not flags&2 or flags&0x2000:
            raise ValueError('Result is not a Windows installer executable.')
    except struct.error as error:raise ValueError('Installer file was truncated.') from error
    return raw


def build(live,state,project,*,exclude=(),cancelled=lambda:False,desktop_runtime=None,webview_publish=None,mobile_wheels=None):
    if mobile_wheels is not None and desktop_runtime is None:
        raise ValueError('Mobile wheels require the verified fresh desktop runtime.')
    if webview_publish is not None and desktop_runtime is None:
        raise ValueError('A WebView payload requires the verified fresh desktop runtime.')
    root=exe.rebuild_project(live,state,project)
    installed=Path(live).resolve(strict=True)
    if root==installed or root in installed.parents or installed in root.parents:
        raise ValueError('The installer must be built in the separate source workspace.')
    meta=checkout.lookup(live,state,root)
    exclude=set(exclude)
    names=sorted(meta['files'])+['Cobble.exe']
    if len(names)>5000 or any(n.casefold() in exclude or n.casefold()==checkout.SOURCE_ORIGIN.casefold() for n in names):
        raise ValueError('The installer cannot include a file excluded from this workspace.')
    if not set(exe.STARTUP).issubset(names) or any(n.casefold() in {'cobble.exe',OUTPUT.casefold()} for n in names[:-1]):
        raise ValueError('The checkout has no valid Cobble startup source list.')
    output=tool.path_for(root,OUTPUT,exclude,{'.exe'},exists=False)
    _iscc()  # Report unavailable packager before spending time on compilation.
    seen={}
    with tempfile.TemporaryDirectory(prefix='cobble-setup-build-') as scratch:
        stage=Path(scratch)
        box=stage/'payload';box.mkdir()
        extras={}
        runtime_receipt=None
        if desktop_runtime is not None:
            from .desktop_runtime_payload import stage_desktop_runtime
            runtime=stage/'verified-desktop-python'
            runtime_receipt=stage_desktop_runtime(desktop_runtime,runtime)
            if mobile_wheels is not None:
                from .mobile_runtime_payload import stage_mobile_wheels
                runtime_receipt['mobile_wheels']=stage_mobile_wheels(mobile_wheels,runtime)
            extras={DESKTOP_RUNTIME_PREFIX+path.relative_to(runtime).as_posix():path
                    for path in runtime.rglob('*') if path.is_file()}
            if not extras or set(extras)&set(names):
                raise ValueError('Runtime and app payload names must not overlap')
            names=names+sorted(extras)
        webview={}
        webview_receipt=None
        if webview_publish is not None:
            from .owned_webview_payload import stage_members
            webview,webview_receipt=stage_members(webview_publish)
            if set(webview)&set(names) or any(name.casefold() in exclude for name in webview):
                raise ValueError('WebView payload collides with or is excluded from the installer.')
            names=names+sorted(webview)
        total=0
        origin_sha=None
        launcher=exe._compile(exe.LAUNCHER_SOURCE,cancelled)
        for index,name in enumerate(names):
            if cancelled():raise ValueError('Installer build cancelled; no setup output was saved.')
            _destination(name,portable=desktop_runtime is not None)
            if name=='Cobble.exe':raw=launcher
            elif name in webview:raw=webview[name]
            elif name in extras:raw=_read_runtime_member(extras[name])
            else:
                path=checkout._target(root,name)
                with path.open('rb') as stream:raw=stream.read(tool.MAX_INPUT+1)
                if len(raw)>tool.MAX_INPUT:raise ValueError('Installer input exceeds size allowance: '+name)
                seen[name]=hashlib.sha256(raw).hexdigest()
            total+=len(raw)
            if total>(PORTABLE_PAYLOAD_LIMIT if extras else MAX_PAYLOAD):
                raise ValueError('Installer payload exceeds the allowed size.')
            (box/f'{index:05d}.bin').write_bytes(raw)
        if extras:
            origin=checkout.source_origin_bytes(meta,seen)
            origin_sha=hashlib.sha256(origin).hexdigest()
            if checkout.SOURCE_ORIGIN.casefold() in exclude or total+len(origin)>PORTABLE_PAYLOAD_LIMIT:
                raise ValueError('Installed source origin is excluded or exceeds the payload allowance')
            (box/f'{len(names):05d}.bin').write_bytes(origin)
            names=names+[checkout.SOURCE_ORIGIN]
        (stage/'setup.iss').write_bytes(_script(names,portable=bool(extras)))
        raw=(_compile(stage,cancelled,max_output=PORTABLE_SETUP_LIMIT) if extras
             else _compile(stage,cancelled))
    def verify():
        if cancelled():raise ValueError('Installer build cancelled; no setup output was saved.')
        if linked(root) or linked(root.parent):raise ValueError('The installer workspace changed.')
        if checkout.lookup(live,state,root)!=meta or tool.path_for(root,OUTPUT,exclude,{'.exe'},exists=False)!=output:
            raise ValueError('The installer scope changed.')
        for name,digest in seen.items():
            with checkout._target(root,name).open('rb') as stream:
                if hashlib.sha256(stream.read(tool.MAX_INPUT+1)).hexdigest()!=digest:
                    raise ValueError('Installer input changed during build: '+name)
    digest=(tool.publish(raw,output,verify,max_output=PORTABLE_SETUP_LIMIT) if runtime_receipt
            else tool.publish(raw,output,verify))
    return {'output':str(output),'sha256':digest,'bytes':len(raw),'files':len(names),
            'installed':False,'executed':False,'desktop_runtime':runtime_receipt,'webview_sha256':webview_receipt,
            'source_origin_sha256':origin_sha}
