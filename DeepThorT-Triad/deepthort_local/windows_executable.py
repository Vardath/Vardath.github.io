"""Build x64 Windows EXEs with the Windows-installed Framework compiler.

No project build scripts, arbitrary compiler arguments, package restores,
compiler downloads, execution of generated binaries, or installation.
"""
from pathlib import Path
import hashlib
import os
import re
import struct
import subprocess
import tempfile
import time

from . import github_self_workspace, typed_project_tool
from .action_guards import snapshot_file
from .source_security import linked

FILE = r'[\w.-]+(?:/[\w.-]+)*'
CS_COMMAND = re.compile(
    rf'(?i)(?:please\s+)?(?:compile|build|turn)\s+[`"]?({FILE}\.cs)[`"]?'
    rf'(?:\s+(?:as|to|into)\s+(?:(?:an?|the)\s+)?(?:Windows\s+)?'
    rf'(?:(?:executable\s+)?[`"]?({FILE}\.exe)[`"]?|executable|exe|\.exe))?\.?')
LAUNCHER_COMMAND = re.compile(
    r'(?i)(?:please\s+)?(?:build|compile|create|make)\s+'
    r'(?:(?:a|the)\s+)?(?:windows\s+)?'
    r'(?:Cobble\s+(?:executable|launcher|\.exe)(?:\s+launcher)?|'
    r'(?:executable|\.exe)(?:\s+launcher)?(?:\s+for\s+(?:(?:this|the)\s+)?Cobble)?)\.?')
STARTUP = ('START COBBLE.cmd','START TRIAD.cmd','desktop_launcher.py')

LAUNCHER_SOURCE = br'''using System;
using System.Diagnostics;
using System.IO;
static class CobbleLauncher {
    static int Main() {
        string home = AppDomain.CurrentDomain.BaseDirectory;
        if (!File.Exists(Path.Combine(home, "START COBBLE.cmd"))) {
            Console.Error.WriteLine("Keep Cobble.exe beside START COBBLE.cmd.");
            return 2;
        }
        var start = new ProcessStartInfo(
            Path.Combine(Environment.SystemDirectory, "cmd.exe"),
            "/D /S /C \"\".\\START COBBLE.cmd\"\""
        );
        start.WorkingDirectory = home;
        start.UseShellExecute = false;
        using (var child = Process.Start(start)) {
            child.WaitForExit();
            return child.ExitCode;
        }
    }
}
'''


def request(raw):
    if not isinstance(raw,str):return None
    raw=raw.strip()
    match=CS_COMMAND.fullmatch(raw.replace('\\','/'))
    if match:
        source,output=match.groups()
        return source,output or Path(source).with_suffix('.exe').as_posix()
    if LAUNCHER_COMMAND.fullmatch(raw):return None,'Cobble.exe'
    return None


def _compiler():
    if os.name!='nt':raise ValueError('Building a Windows EXE requires Cobble running on Windows.')
    import ctypes
    buf=ctypes.create_unicode_buffer(32768)
    n=ctypes.windll.kernel32.GetSystemWindowsDirectoryW(buf,len(buf))
    if not 0<n<len(buf):raise OSError('Windows system directory could not be verified')
    parent=Path(buf.value)/'Microsoft.NET'/'Framework64'/'v4.0.30319'
    path=parent/'csc.exe'
    if (not path.is_file() or any(linked(p) for p in (path,*path.parents))
            or path.resolve(strict=True)!=path):
        raise ValueError('The Windows .NET Framework x64 C# compiler is not available (csc.exe).')
    return path


def _pe_x64(raw):
    try:
        if raw[:2]!=b'MZ':return False
        offset=struct.unpack_from('<I',raw,60)[0]
        if offset<64 or raw[offset:offset+4]!=b'PE\0\0':return False
        machine,sections,_,_,_,optional,flags=struct.unpack_from('<HHIIIHH',raw,offset+4)
        start=offset+24
        magic=struct.unpack_from('<H',raw,start)[0]
        cli_rva,cli_size=struct.unpack_from('<II',raw,start+112+14*8)
        return (machine==0x8664 and 0<sections<=96 and optional>=232 and magic==0x20b
                and start+optional+40*sections<=len(raw)
                and bool(flags&2) and not bool(flags&0x2000) and cli_rva>0 and cli_size>=72)
    except (struct.error,OverflowError):return False


def _compile(raw,cancelled):
    csc=_compiler()
    with tempfile.TemporaryDirectory(prefix='cobble-windows-build-') as folder:
        stage=Path(folder)
        source=stage/'source.cs'
        out=stage/'program.exe'
        source.write_bytes(raw)
        refs=[csc.parent/name for name in ('mscorlib.dll','System.dll','System.Core.dll')]
        if any(not p.is_file() or linked(p) for p in refs):raise ValueError('Required Windows .NET Framework reference assemblies are missing.')
        refs += [p for name in ('System.Drawing.dll','System.Windows.Forms.dll')
                 if (p:=csc.parent/name).is_file() and not linked(p)]
        args=[str(csc),'/nologo','/noconfig','/nostdlib+','/target:exe','/platform:x64','/optimize+',
              '/out:'+str(out),*('/reference:'+str(p) for p in refs),str(source)]
        if cancelled():raise ValueError('Windows build cancelled; no output was saved.')
        with (stage/'compiler.log').open('w+b') as log, subprocess.Popen(
                args,cwd=stage,stdin=subprocess.DEVNULL,stdout=log,stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW) as proc:
            deadline=time.monotonic()+90
            try:
                while proc.poll() is None:
                    if cancelled() or time.monotonic()>deadline:
                        raise ValueError('Windows build cancelled or timed out; no output was saved.')
                    try:proc.wait(timeout=0.25)
                    except subprocess.TimeoutExpired:pass
            finally:
                if proc.poll() is None:proc.kill();proc.wait()
            if proc.returncode!=0:
                log.seek(0)
                reason=log.read(2048).decode('utf-8','replace').replace(str(stage),'[build]')
                raise ValueError('C# compiler could not build the executable. '+reason.strip())
        binary=typed_project_tool.read_bound(out,typed_project_tool.MAX_OUTPUT)
        if not _pe_x64(binary):raise ValueError('Compiler did not produce a verified x64 Windows executable.')
        return binary


def rebuild_project(live,state,current):
    """Use only the selected registered rebuild or its unique registered child."""
    root=Path(current)
    if not root.is_dir() or linked(root) or linked(root.parent):raise ValueError('Select the separate Cobble source workspace to build its launcher.')
    root=root.resolve(strict=True)
    if github_self_workspace.lookup(live,state,root,optional=True) is not None:return root
    if root.parent!=Path(live).resolve(strict=True).parent or root==Path(live).resolve(strict=True):
        raise ValueError('Build the launcher in the separate verified Cobble source workspace.')
    choices=[child for child in root.glob('Cobble-Source*') if child.is_dir() and not linked(child)
             and re.fullmatch(r'Cobble-Source(?:-[a-z0-9_]{8})?',child.name,re.I)
             and github_self_workspace.lookup(live,state,child,optional=True)]
    if len(choices)!=1:raise ValueError('No unique verified Cobble source workspace is available here.')
    return choices[0]


def validate_project(project,source,live):
    if project=='(general)':raise ValueError('Open the project that contains the source first.')
    root=Path(project)
    if not root.is_dir() or linked(root) or linked(root.parent):raise ValueError('A real, unlinked project folder is required.')
    root=root.resolve(strict=True);live=Path(live).resolve(strict=True)
    fresh=(source is not None and root.parent==live/'projects'/'chat-work'
           and re.fullmatch(r'project-[0-9a-f]{12}',root.name) and not linked(root.parent.parent))
    if root==live or root in live.parents or (live in root.parents and not fresh):
        raise ValueError('Executable builds cannot write into the running Cobble installation.')
    return root


def build(project,source,output,*,live,state,exclude=(),cancelled=lambda:False):
    root=validate_project(project,source,live)
    root_check=root
    exclude=tuple(exclude)
    for name in [n for n in (source,output) if n is not None]:
        github_self_workspace.name_ok(name)
    dst=typed_project_tool.path_for(root,output,exclude,{'.exe'},exists=False)
    # Validate working-tree bytes, then compile a private snapshot only.
    inputs=STARTUP if source is None else (source,)
    paths=[typed_project_tool.path_for(root,n,exclude,{Path(n).suffix.casefold()},exists=True) for n in inputs]
    if source is None and github_self_workspace.lookup(live,state,root,optional=True) is None:
        raise ValueError('The Cobble launcher can only be built in the verified rebuild workspace.')
    if source is not None and Path(source).suffix.casefold()!='.cs':raise ValueError('This builder accepts C# source files (.cs).')
    snapshots=[snapshot_file(p) for p in paths]
    raw=LAUNCHER_SOURCE if source is None else typed_project_tool.exact(paths[0],snapshots[0],2*1024*1024)
    payload=_compile(raw,cancelled)
    def validate():
        if cancelled():raise ValueError('Windows build cancelled; no output was saved.')
        if linked(root) or linked(root.parent) or root.resolve(strict=True)!=root_check:
            raise ValueError('The build workspace changed.')
        if typed_project_tool.path_for(root,output,exclude,{'.exe'},exists=False)!=dst:
            raise ValueError('The build destination changed.')
        for name,path,before in zip(inputs,paths,snapshots):
            if typed_project_tool.path_for(root,name,exclude,{path.suffix.casefold()},exists=True)!=path or snapshot_file(path)!=before:
                raise ValueError('Source changed during the Windows build.')
    digest=typed_project_tool.publish(payload,dst,validate)
    return {'output':str(dst),'sha256':digest,'bytes':len(payload),'source_sha256':hashlib.sha256(raw).hexdigest(),
            'format':'PE32+ x64 .NET Framework','executed':False,'launcher':source is None}
