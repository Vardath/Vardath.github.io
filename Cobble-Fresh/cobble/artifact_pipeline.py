"""Controlled native build/test orchestration for pre-reviewed C source.

The caller supplies trusted source review and exact test cases. Never execute a
model verdict or an executable without both a defined boundary and real tests.
"""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import subprocess
import sys


@dataclass(frozen=True)
class CommandCase:
    arguments: tuple[str,...]
    stdout: str
    code: int=0
    stderr_contains: str=''


@dataclass(frozen=True)
class BuildOutput:
    binary: Path
    build_log: str
    checked_cases: int
    sha256: str


def native_binary_name(stem, platform=None):
    platform=platform or sys.platform
    return stem+'.exe' if platform=='win32' else stem


def executable_observation(case_count,target=None,platform=None):
    platform=platform or sys.platform
    if platform=='win32':
        return f'{case_count} native Windows executable tests passed.'
    text=f'{case_count} native Linux executable tests passed.'
    if target=='windows-cross':
        text+=' Windows PE header verified; native Windows execution not verified.'
    return text


def build_reviewed_c(project:Path, sources:tuple[str,...], binary_name:str, cases:tuple[CommandCase,...],
                     *, provenance:dict[str,str], cc='/usr/bin/gcc', windows_form=False):
    root=Path(project).resolve(strict=True)
    if not cases:
        raise ValueError('An executable requires explicit acceptance cases')
    if not sources or set(sources)!=set(provenance):
        raise ValueError('A trusted source hash is required for every source')
    if len(set(sources))!=len(sources):
        raise ValueError('Conflicting source ownership')
    if Path(binary_name).name!=binary_name or binary_name in ('','.','..'):
        raise ValueError('Binary must be in the isolated project')
    inputs=[]
    for identifier in sources:
        if Path(identifier).name!=identifier or not identifier.endswith('.c'):
            raise ValueError('Allowed source must be on an exact relative C path')
        file=root/identifier
        if file.is_symlink() or not file.is_file():
            raise ValueError('Reviewed source must be a regular local file')
        if sha256(file.read_bytes()).hexdigest()!=provenance[identifier]:
            raise ValueError('Source bytes changed after review')
        inputs.append(file)
    out=root/binary_name
    if out.exists() or out.is_symlink():
        raise FileExistsError('Refusing to overwrite an artifact')
    executable=Path(cc)
    if not executable.is_absolute() or not executable.is_file():
        raise ValueError('The compiler must be an explicitly configured executable')
    flags=['-std=c11','-Wall','-Wextra','-Werror','-pedantic']
    if sys.platform!='win32':
        flags+=['-fsanitize=undefined','-fno-sanitize-recover=all']
    zig=executable.name.casefold() in ('zig','zig.exe')
    command=[executable,'cc'] if zig else [executable]
    if windows_form and sys.platform!='win32':
        raise ValueError('A native desktop form must be verified on Windows')
    link=['-luser32','-lgdi32'] if windows_form else []
    # The packaged Windows Zig has to build its system libraries on first use.
    timeout=180 if zig and sys.platform=='win32' else 30
    try:
        tool=subprocess.run([*command,*flags,'-o',out,*inputs,*link],cwd=root,
                            capture_output=True,text=True,timeout=timeout)
    except subprocess.TimeoutExpired as error:
        raise TimeoutError(f'Local compiler did not finish within {timeout} seconds; source was not published') from error
    build_log=tool.stderr+tool.stdout
    if tool.returncode:
        raise RuntimeError('Compiler failed: '+build_log[:800])
    identity=sha256(out.read_bytes()).hexdigest()
    for case in cases:
        result=subprocess.run([out,*case.arguments],cwd=root,timeout=3,capture_output=True,text=True)
        if (result.returncode!=case.code or result.stdout!=case.stdout or
                (case.stderr_contains not in result.stderr if case.stderr_contains else bool(result.stderr))):
            raise RuntimeError(
                f'Artifact failed command case {case.arguments!r}: '
                f'exit {result.returncode}, stdout {result.stdout[:100]!r}, stderr {result.stderr[:100]!r}'
            )
    if sha256(out.read_bytes()).hexdigest()!=identity:
        raise RuntimeError('Executable changed during tests')
    return BuildOutput(out,build_log,len(cases),identity)


def cross_compile_reviewed_windows(project, sources, name, *, provenance, zig):
    """Produce and inspect an AMD64 Windows PE, without claiming native execution."""
    import os
    import struct
    root=Path(project).resolve(strict=True)
    tool=Path(zig)
    if not tool.is_absolute() or not tool.is_file():
        raise ValueError('Configure a local cross-compiler explicitly')
    if Path(name).name!=name or not name.lower().endswith('.exe'):
        raise ValueError('Expected a scoped Windows executable path')
    if not sources or len(set(sources))!=len(sources) or set(sources)!=set(provenance):
        raise ValueError('Expected one reviewed hash per exact source')
    inputs=[]
    for key in sources:
        path=root/key
        if (Path(key).name!=key or path.suffix!='.c' or path.is_symlink()
                or not path.is_file() or sha256(path.read_bytes()).hexdigest()!=provenance[key]):
            raise ValueError('Source bytes changed or are outside their reviewed scope')
        inputs.append(path)
    dest=root/name
    if dest.exists() or dest.is_symlink():
        raise FileExistsError('Refusing to overwrite a Windows executable')
    cache=root/'cross-compiler-cache'
    env=dict(os.environ,ZIG_GLOBAL_CACHE_DIR=str(cache/'global'),ZIG_LOCAL_CACHE_DIR=str(cache/'local'))
    result=subprocess.run([tool,'cc','-target','x86_64-windows-gnu','-O1','-Wall','-Wextra',
                           '-Werror','-pedantic','-std=c11',*inputs,'-o',dest],cwd=root,
                           capture_output=True,text=True,env=env,timeout=180)
    if result.returncode:
        raise RuntimeError('Windows target compilation failed: '+(result.stderr+result.stdout)[:800])
    data=dest.read_bytes()
    if len(data)<512 or not data.startswith(b'MZ'):
        raise ValueError('Output is not a Windows executable')
    offset=struct.unpack_from('<I',data,0x3c)[0]
    if (offset>len(data)-26 or data[offset:offset+4]!=b'PE\0\0'
            or struct.unpack_from('<H',data,offset+4)[0]!=0x8664
            or struct.unpack_from('<H',data,offset+24)[0]!=0x20b):
        raise ValueError('Output is not an AMD64 Windows PE32+ executable')
    return BuildOutput(dest,result.stderr+result.stdout,0,sha256(data).hexdigest())
