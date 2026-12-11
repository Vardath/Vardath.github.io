"""Read-only, bounded detection of declared project build systems and local tools."""
from dataclasses import dataclass
import os
from pathlib import Path
import re
import shutil

MANIFESTS={
    'pyproject.toml':('Python','python'),
    'package.json':('Node.js','node'),
    'cargo.toml':('Rust','cargo'),
    'go.mod':('Go','go'),
    'project.godot':('Godot','godot'),
    'build.gradle':('Gradle','gradle'),
    'build.gradle.kts':('Gradle','gradle'),
    'pom.xml':('Maven','mvn'),
    'cmakelists.txt':('CMake','cmake'),
    'pubspec.yaml':('Flutter','flutter'),
}
SUFFIXES={'.csproj':('.NET','dotnet'),'.sln':('.NET','dotnet'),'.blend':('Blender','blender')}
KNOWN_NAMES=re.compile(r'[A-Za-z0-9_.() -]{1,120}\Z')


@dataclass(frozen=True)
class Detected:
    file:str
    kind:str
    tool:str
    discoverable:bool


def detect_workspace(root,lookup=shutil.which,maximum=600):
    if type(maximum) is not int or not 1<=maximum<=4000:
        raise ValueError('Invalid project inventory limit')
    folder=Path(root).resolve(strict=True)
    if not folder.is_dir():
        raise ValueError('No selected project folder')
    choices=[]
    found=[]
    with os.scandir(folder) as entries:
        for count,entry in enumerate(entries,1):
            if count>maximum:
                break
            if not KNOWN_NAMES.fullmatch(entry.name) or entry.is_symlink() or not entry.is_file(follow_symlinks=False):
                continue
            candidate=entry.name.casefold()
            pair=MANIFESTS.get(candidate) or SUFFIXES.get(Path(candidate).suffix)
            if pair is not None:
                choices.append((entry.name,pair))
    available={}
    for filename,(kind,tool) in sorted(choices,key=lambda x:x[0].casefold()):
        if tool not in available:
            available[tool]=lookup(tool) is not None
        found.append(Detected(filename,kind,tool,available[tool]))
    return tuple(found)


def explain_inventory(root):
    records=detect_workspace(root)
    if not records:
        return ('I didn’t find a recognised build manifest at this workspace’s top level. '
                'I haven’t run a build or scanned other folders.')
    lines=[f'{row.kind}: {row.file}. {row.tool} is '+
           ('available on PATH.' if row.discoverable else 'not available on PATH.')
           for row in records[:12]]
    return '\n'.join(lines+['This is a local inventory. I haven’t run a build.'])
