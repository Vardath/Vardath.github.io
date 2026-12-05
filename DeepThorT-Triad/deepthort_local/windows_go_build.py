"""Build an existing Go app for Windows using its own local Go toolchain."""
from pathlib import Path
import os
import shutil
import tempfile

from . import github_self_workspace as checkout, typed_project_tool as tool
from .source_security import excluded
from .windows_executable import validate_project
from .windows_python_build import _run, verify_native_x64


def _go(project):
    candidates=[Path(value) for value in [
        str(Path(os.environ['GOROOT'])/'bin'/'go.exe') if os.environ.get('GOROOT') else '',
        shutil.which('go.exe') or ''] if value]
    for candidate in candidates:
        if not candidate.is_absolute() or not candidate.is_file() or checkout.linked(candidate):
            continue
        exe=candidate.resolve(strict=True)
        # A system installer/CI may mount a tool cache through a directory
        # junction. Execute the exact canonical compiler, never the alias,
        # and retain the separate prohibition on compilers inside the project.
        if any(checkout.linked(x) for x in (exe,*exe.parents)) or project in exe.parents:
            continue
        tools=exe.parent.parent/'pkg'/'tool'
        if tools.is_dir() and not checkout.linked(tools) and tools.resolve(strict=True)==tools:return exe
    raise ValueError('The Go compiler was not found outside the project. Install Go for Windows or add its bin directory to PATH.')


def _snapshot(root,entry,exclude,cancelled):
    out={};total=0;excluded_paths=set(exclude)
    checkout.name_ok(entry)
    tool.path_for(root,entry,excluded_paths,{'.go'},exists=True)
    def ignore(relative):
        value=relative.casefold()
        if any(value==x or value.startswith(x+'/') for x in excluded_paths):return True
        return value!='vendor' and excluded(value.removeprefix('vendor/'),set())
    for directory,dirs,files in os.walk(root,followlinks=False):
        parent=Path(directory)
        dirs[:]=sorted(n for n in dirs if not n.startswith('.') and n.casefold() not in checkout.DENIED
                        and not checkout.linked(parent/n) and not ignore((parent/n).relative_to(root).as_posix()))
        for name in sorted(files):
            if cancelled():raise ValueError('Go build cancelled.')
            path=parent/name;relative=path.relative_to(root).as_posix()
            if not (name.endswith('.go') or relative in ('go.mod','go.sum','vendor/modules.txt')):continue
            if ignore(relative):continue
            checkout.name_ok(relative)
            path=checkout._target(root,relative) if relative.startswith('vendor/') else tool.path_for(
                root,relative,excluded_paths,{path.suffix},exists=True)
            with path.open('rb') as stream:raw=stream.read(tool.MAX_INPUT+1)
            total+=len(raw)
            if len(raw)>tool.MAX_INPUT or total>32*1024*1024 or len(out)>=1800:
                raise ValueError('Go build source set is too large for the current packager.')
            out[relative]=raw
    if entry not in out:raise ValueError('Go entry point was excluded.')
    return out


def _compile(project,files,entry,cancelled):
    if os.name!='nt':raise ValueError('The Go EXE build route requires x64 Windows.')
    go=_go(project)
    with tempfile.TemporaryDirectory(prefix='cobble-go-build-') as folder:
        stage=Path(folder);source=stage/'project';source.mkdir()
        for name,raw in files.items():
            path=source/name;path.parent.mkdir(parents=True,exist_ok=True);path.write_bytes(raw)
        output=stage/'program.exe'
        env={k:v for k,v in os.environ.items() if not k.upper().startswith(('GO','CGO')) and k.upper() not in {'CC','CXX'}}
        env.update(GOOS='windows',GOARCH='amd64',CGO_ENABLED='0',GOWORK='off',GOPROXY='off',
                   GOVCS='*:off',GOSUMDB='off',GOENV='off',GOTOOLCHAIN='local',GOROOT=str(go.parent.parent),
                   GOCACHE=str(stage/'cache'),GOPATH=str(stage/'gopath'),TEMP=str(stage),TMP=str(stage),
                   GO111MODULE='on' if 'go.mod' in files else 'off')
        if 'SystemRoot' in env:env['PATH']=str(go.parent)+os.pathsep+str(Path(env['SystemRoot'])/'System32')
        directory=Path(entry).parent.as_posix()
        selector='.' if directory=='.' else './'+directory
        flags=['-mod=vendor'] if 'go.mod' in files else []
        _run([str(go),'build','-trimpath','-buildvcs=false','-o',str(output),*flags,selector],source,
             420,cancelled,label='Go Windows executable build',env=env)
        return verify_native_x64(tool.read_bound(output,64*1024*1024))


def build(project,entry,output,*,live,state,exclude=(),cancelled=lambda:False):
    root=validate_project(project,entry,live)
    checkout.name_ok(output)
    dest=tool.path_for(root,output,exclude,{'.exe'},exists=False)
    files=_snapshot(root,entry,exclude,cancelled)
    payload=_compile(root,files,entry,cancelled)
    def recheck():
        if validate_project(root,entry,live)!=root or tool.path_for(root,output,exclude,{'.exe'},exists=False)!=dest:
            raise ValueError('The Go project or build destination changed.')
        if _snapshot(root,entry,exclude,cancelled)!=files:raise ValueError('Go sources changed during the build.')
        if cancelled():raise ValueError('Build cancelled; no executable was saved.')
    digest=tool.publish(payload,dest,recheck,max_output=64*1024*1024)
    return {'output':str(dest),'sha256':digest,'bytes':len(payload),'format':'PE32+ x64 Go',
            'launcher':False,'executed':False}
