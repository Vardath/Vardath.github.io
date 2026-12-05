"""Resolve a Windows build request against an existing project's own language."""
from pathlib import Path
import re

from . import windows_executable, windows_installer, windows_python_build
from .source_security import linked

PATH=r'[\w.-]+(?:/[\w.-]+)*'
NAMED=re.compile(rf'(?i)(?:please\s+)?(?:build|package|freeze|compile|turn)\s+'
    rf'[`"]?({PATH}\.[a-z][a-z0-9]{{0,7}})[`"]?\s+(?:as|to|into)\s+'
    rf'(?:(?:an?|the)\s+)?(?:windows\s+)?(?:executable\s+)?(?:(?:[`"]?({PATH}\.exe)[`"]?)|(?:executable|exe|\.exe))\.?')
FROM=re.compile(rf'(?i)(?:please\s+)?(?:build|package|freeze|compile|make|create)\s+'
    rf'(?:(?:an?|the)\s+)?(?:windows\s+)?(?:executable|exe|\.exe)\s+from\s+[`"]?({PATH}\.[a-z][a-z0-9]{{0,7}})[`"]?\.?')
CURRENT=re.compile(r'(?i)(?:please\s+)?(?:build|package|compile|turn)\s+'
    r'(?:this|the|my)\s+(?:app|application|project)\s+(?:as|to|into)\s+'
    r'(?:(?:an?|the)\s+)?(?:windows\s+)?(?:executable|exe|\.exe)\.?')
FOR_PROJECT=re.compile(r'(?i)(?:please\s+)?(?:make|create|build|give me)\s+'
    r'(?:(?:an?|the)\s+)?(?:windows\s+)?(?:executable|exe|\.exe)\s+'
    r'for\s+(?:this|my|the)\s+(?:app|application|project)\.?')
LANGUAGE={'.rs':'Rust/Cargo','.go':'Go','.cpp':'C++','.c':'C','.java':'Java',
          '.js':'JavaScript','.ts':'TypeScript','.sln':'Visual Studio','.csproj':'MSBuild'}


def request(raw):
    if not isinstance(raw,str):return None
    if windows_installer.request(raw):return 'installer',None,'Cobble-Setup.exe'
    text=raw.strip().replace('\\','/')
    match=NAMED.fullmatch(text) or FROM.fullmatch(text)
    if match:
        source=match.group(1)
        output=match.group(2) if len(match.groups())==2 else None
        return 'entry',source,output or Path(source).with_suffix('.exe').as_posix()
    if CURRENT.fullmatch(text) or FOR_PROJECT.fullmatch(text):return 'auto',None,None
    result=windows_executable.request(raw)
    if result:
        source,output=result
        return ('entry' if source else 'launcher'),source,output
    return None


def detect(project):
    if project=='(general)':raise ValueError('Open the project containing the application first.')
    root=Path(project)
    if not root.is_dir() or linked(root):raise ValueError('No unlinked application project is selected.')
    # Project recipes such as Cargo, Electron and MSBuild are not the same as
    # a single source file, even if a helper main.py happens to coexist.
    manifests=('Cargo.toml','go.mod','CMakeLists.txt','package.json','pom.xml','build.gradle')
    recipes=[n for n in manifests if (root/n).is_file()]
    recipes+=sorted(n.name for n in root.glob('*.csproj') if n.is_file())[:8]
    if recipes:
        raise ValueError('Found the project build recipe '+', '.join(recipes)+
                         '. This project needs its own Windows toolchain; it was not switched to another language.')
    candidates=[n for n in (*windows_python_build.ENTRY,'main.cs','Program.cs','src/main.cs')
                if (root/n).is_file() and not linked(root/n)]
    if len(candidates)==1:return candidates[0]
    if candidates:raise ValueError('More than one application entry point was found: '+', '.join(candidates)+'. Name the one to build.')
    raise ValueError('No single runnable application entry point was identified. Name its source file and target Windows EXE.')


def build(kind,project,source,output,*,live,state,exclude,cancelled):
    if kind=='auto':
        source=detect(project)
        output=Path(source).with_suffix('.exe').as_posix()
    suffix=Path(source).suffix.casefold() if source else ''
    if suffix=='.py':
        return windows_python_build.build(project,source,output,live=live,state=state,exclude=exclude,cancelled=cancelled)
    if kind=='launcher' or suffix=='.cs':
        return windows_executable.build(project,source,output,live=live,state=state,exclude=exclude,cancelled=cancelled)
    language=LANGUAGE.get(suffix,suffix or 'unknown entry type')
    raise ValueError(f'This is a {language} source. A Windows build backend for that project language is not configured. No source was converted or executable produced.')
