"""Build and verify a user-level installer for a Cobble-generated native Windows tool."""
from hashlib import file_digest
import os
from pathlib import Path
import stat
import subprocess
import sys
from tempfile import TemporaryDirectory

from .formula_build import IDENTIFIER, WIN_NAMES

TEMPLATE=r'''
Unicode true
RequestExecutionLevel user
Name "@@APP@@"
InstallDir "$LOCALAPPDATA\Programs\@@APP@@"
OutFile "@@APP@@-Setup.exe"
Page directory
Page instfiles

Function VerifyTarget
  IfFileExists "$INSTDIR\*.*" existing clean
existing:
  ClearErrors
  FindFirst $0 $1 "$INSTDIR\*"
  IfErrors blocked
loop:
  StrCmp $1 "." next
  StrCmp $1 ".." next
  StrCmp $1 "" empty
  FindClose $0
  Goto blocked
next:
  ClearErrors
  FindNext $0 $1
  IfErrors empty
  Goto loop
empty:
  FindClose $0
  Goto clean
blocked:
  SetErrorLevel 1
  MessageBox MB_OK|MB_ICONSTOP "Choose an empty folder; the existing files were not overwritten." /SD IDOK
  Abort
clean:
FunctionEnd

Section
  Call VerifyTarget
  SetOverwrite off
  SetOutPath "$INSTDIR"
  File "@@APP@@.exe"
  IfFileExists "$INSTDIR\@@APP@@.exe" done
  SetErrorLevel 1
  Abort
done:
SectionEnd
'''


def configured_nsis(selected=None):
    if sys.platform!='win32':
        return None
    if selected is not None:
        path=Path(selected)
        return path.resolve() if path.is_absolute() and path.is_file() and path.name.casefold()=='makensis.exe' else None
    for label in ('ProgramFiles(x86)','ProgramFiles'):
        home=os.environ.get(label)
        if not home or not Path(home).is_absolute():
            continue
        path=Path(home)/'NSIS'/'makensis.exe'
        if path.is_file() and not path.is_symlink():
            return path
    return None


def hash_file(path):
    with path.open('rb') as contents:
        return file_digest(contents,'sha256').hexdigest()


def build_checked_installer(root,name,binary,gui_case,nsis,expected_binary_sha256):
    if sys.platform!='win32' or not IDENTIFIER.fullmatch(name) or name in WIN_NAMES:
        raise ValueError('Only a named verified Windows app may be packaged')
    root=Path(root).resolve(strict=True)
    if Path(binary).is_symlink():
        raise ValueError('The validated binary cannot be a link')
    binary=Path(binary).resolve(strict=True)
    if (binary.parent!=root or binary.name!=name+'.exe' or binary.is_symlink() or not stat.S_ISREG(binary.stat().st_mode)):
        raise ValueError('The checked executable must be an ordinary file in its build stage')
    if gui_case is None or not gui_case.arguments or gui_case.arguments[0]!='--gui-smoke':
        raise ValueError('A tested native GUI case is required before packaging')
    tool=configured_nsis(nsis)
    if tool is None:
        raise ValueError('A trusted local Windows NSIS compiler must be selected')
    incoming=hash_file(binary)
    if incoming!=expected_binary_sha256:
        raise ValueError('The desktop binary changed after its tests')
    setup=root/(name+'-Setup.exe')
    if setup.exists() or setup.is_symlink():
        raise ValueError('Installer target already exists')
    nsi=root/'verified-installer.nsi'
    with nsi.open('x',encoding='ascii',newline='\n') as source:
        source.write(TEMPLATE.replace('@@APP@@',name))
    build=subprocess.run([tool,'/NOCONFIG','/V2',nsi],cwd=root,capture_output=True,text=True,timeout=60)
    if build.returncode or not setup.is_file():
        raise RuntimeError('The Windows installer compiler failed: '+(build.stderr+build.stdout)[:300])
    with TemporaryDirectory(prefix='.installer-proof-',dir=root) as folder:
        target=Path(folder)/'fresh'
        silent=f'"{setup}" /S /D={target}'
        install=subprocess.run(silent,executable=setup,cwd=folder,capture_output=True,timeout=45)
        reopened=target/binary.name
        if install.returncode or not reopened.is_file() or hash_file(reopened)!=incoming:
            raise RuntimeError('The generated installer did not reinstall the checked executable bytes')
        test=subprocess.run([reopened,*gui_case.arguments],capture_output=True,text=True,timeout=10,cwd=target)
        if test.returncode!=gui_case.code or test.stdout!=gui_case.stdout or test.stderr:
            raise RuntimeError('The installed desktop program failed its reopened form test')
    return setup
