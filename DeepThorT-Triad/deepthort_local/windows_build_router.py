"""Resolve a Windows build request against an existing project's own language."""
from pathlib import Path
import json
import re

from . import windows_executable, windows_installer, windows_python_build, windows_go_build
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
    manifests=('Cargo.toml','CMakeLists.txt','package.json','pom.xml','build.gradle')
    recipes=[n for n in manifests if (root/n).is_file()]
    recipes+=sorted(n.name for n in root.glob('*.csproj') if n.is_file())[:8]
    if recipes:
        raise ValueError('Found the project build recipe '+', '.join(recipes)+
                         '. This project needs its own Windows toolchain; it was not switched to another language.')
    go_main=(['main.go'] if (root/'main.go').is_file() else
             [x.relative_to(root).as_posix() for x in sorted((root/'cmd').glob('*/main.go'))
              if not linked(x) and not linked(x.parent)])
    observed=go_main if (root/'go.mod').is_file() else [*windows_python_build.ENTRY,'main.cs','Program.cs','src/main.cs',*go_main]
    candidates=[n for n in observed if (root/n).is_file() and not linked(root/n)]
    if len(candidates)==1:return candidates[0]
    if candidates:raise ValueError('More than one application entry point was found: '+', '.join(candidates)+'. Name the one to build.')
    raise ValueError('No single runnable application entry point was identified. Name its source file and target Windows EXE.')


def build(kind,project,source,output,*,live,state,exclude,cancelled):
    if kind=='auto':
        source=detect(project)
        output=output or Path(source).with_suffix('.exe').as_posix()
    suffix=Path(source).suffix.casefold() if source else ''
    if suffix=='.py':
        return windows_python_build.build(project,source,output,live=live,state=state,exclude=exclude,cancelled=cancelled)
    if suffix=='.go':
        return windows_go_build.build(project,source,output,live=live,state=state,exclude=exclude,cancelled=cancelled)
    if kind=='launcher' or suffix=='.cs':
        return windows_executable.build(project,source,output,live=live,state=state,exclude=exclude,cancelled=cancelled)
    language=LANGUAGE.get(suffix,suffix or 'unknown entry type')
    raise ValueError(f'This is a {language} source. A Windows build backend for that project language is not configured. No source was converted or executable produced.')


def semantic_request(ask,raw,project):
    """Let JANUS interpret phrasing, never invent a path, permission or command."""
    from .structured_source import strict_json
    if (project in ('(general)','',None) or not 0<len(raw)<=2500
            or raw.lstrip().startswith(('/', '"', "'", '`', '“','‘'))
            or not re.search(r'(?i)\b(?:executable|exe)\b',raw)
            or re.search(r'(?i)(?:[a-z]:[\\/]|https?://|\\\\)',raw)):
        return None
    mentions=[]
    for m in re.finditer(rf'(?i)(?<![\w./\\:-])({PATH}\.[a-z][a-z0-9]{{0,7}})(?![\w/\\-]|\.[\w.])',raw.replace('\\','/')):
        mention=m[1]
        if mention not in mentions:mentions.append(mention)
    if len(mentions)>12:return None
    paths=[m for m in mentions if Path(m).suffix.casefold()!='.exe']
    outputs=[m for m in mentions if Path(m).suffix.casefold()=='.exe' and m.casefold()!='cobble.exe']
    prompt=('COBBLE_TYPED_WINDOWS_BUILD_INTENT\nClassify the intent of the current owner message. An immediate request to build a Windows executable from an Existing application already in the active project means build. '
            'A question about ability, a quotation, a request to create or redesign the app first, a future requirement, negation, deployment, installation, or another task is chat. '
            'Select an explicitly mentioned source and output only by their listed integer indices. Null source discovers the active project, null output uses the entry file name. '
            'Return one JSON object with exactly kind, source, output. For chat both choices must be null. No commands or path strings.\n'
            +'SOURCE CHOICES: '+json.dumps(paths)+'\nOUTPUT CHOICES: '+json.dumps(outputs)+'\nOWNER MESSAGE: '+json.dumps(raw))
    answer=ask(prompt).strip()
    fence=re.fullmatch(r'```(?:json)?[ \t]*\r?\n(.*?)\r?\n```',answer,re.I|re.S)
    row=strict_json(fence[1] if fence else answer)
    if not isinstance(row,dict) or set(row)!={'kind','source','output'}:
        raise ValueError('No valid Windows build intent returned')
    kind,source,output=row['kind'],row['source'],row['output']
    if kind=='chat' and source is None and output is None:return None
    if kind!='build':raise ValueError('Unsupported Windows build intent')
    if ((source is not None and (type(source) is not int or not 0<=source<len(paths)))
        or (output is not None and (type(output) is not int or not 0<=output<len(outputs)))):
        raise ValueError('The build intent did not match the filenames in the message')
    output=outputs[output] if output is not None else None
    if source is None:return 'auto',None,output
    source=paths[source]
    return 'entry',source,output or Path(source).with_suffix('.exe').as_posix()
