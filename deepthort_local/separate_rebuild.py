"""Recognize a local installed-app audit with an explicit separate destination."""
from hashlib import sha256
import os
from pathlib import Path,PureWindowsPath
import re

PATH=r'[A-Za-z]:[\\/](?:[\w .-]+[\\/])*[\w.-]+'
INTENT=re.compile(r'^\s*(?:please\s+)?(?:examine|inspect|audit|review)\s+(?:the\s+)?(?:app|application)\s+(?:source\s+)?code\s+(?:in|at)\s+('+PATH+r')[,;\s]+[^\r\n]{0,700}\b(?:make|create)\s+(?:a\s+)?new\s+folder\s+(?:called|named|at)\s+('+PATH+r')\s+and\s+rebuild\s+(?:the\s+)?(?:app|application)\s+there\b',re.I)

# Accept natural audit-first phrasing with the same exact source and target.
# The verbs, path positions and sibling/path validation remain deterministic.
USE_INTENT=re.compile(
    r'^\s*(?:please\s+)?(?:examine|inspect|audit|review)\s+'
    r'(?:(?:the\s+)?(?:app|application)\s+(?:source\s+)?code\s+(?:in|at)\s+)?'
    r'('+PATH+r')(?=\s|[,;.])'
    r'[^\r\n]{0,700}?\b(?:then|next)\s+(?:use|work\s+in|create)\s+'
    r'('+PATH+r')\s+and\s+(?:rebuild|remake)\s+(?:the\s+)?(?:app|application)\b',re.I)

REUSE_INTENT=re.compile(
    r'^\s*(?:please\s+)?(?:examine|inspect|audit|review)\s+('+PATH+r')[,;]'
    r'[^\r\n]{0,700}?\b(?:create|make)\s+(?:a\s+)?new\s+folder\s+(?:called|named|at)\s+'
    r'('+PATH+r')\s+or\s+use\s+that\s+one\s+if\s+it\s+exists[,;]\s*'
    r'(?:rebuild|remake)\s+(?:the\s+)?(?:app|application)\b[^\r\n]{0,65}\bin\s+that\s+folder\b',re.I)

def request(raw):
    if not isinstance(raw,str):return None
    m=INTENT.match(raw) or USE_INTENT.match(raw) or REUSE_INTENT.match(raw)
    if not m:return None
    paths=tuple(PureWindowsPath(x) for x in m.groups())
    if paths[0]==paths[1] or any(p.parent==p for p in paths):return None
    if any(any(part.endswith(('.', ' ')) or PureWindowsPath(part).is_reserved() for part in p.parts[1:]) for p in paths):return None
    # No implicit scope expansion into an arbitrary destination or network share.
    if paths[0].parent!=paths[1].parent:return None
    return tuple(map(str,paths))


def destination(root,source,target,*,linked,allow_occupied=False):
    root=Path(root).resolve(strict=True)
    source,target=Path(source),Path(target)
    if linked(source) or linked(target) or linked(target.parent):raise ValueError('Linked paths are not allowed')
    if source.resolve(strict=True)!=root or target.parent.resolve(strict=True)!=root.parent:
        raise ValueError('The source must be this Cobble installation and the destination a sibling folder')
    if target.resolve()==root or (target.exists() and not target.is_dir()):
        raise ValueError('The destination must be a directory outside the live installation')
    if not allow_occupied and target.is_dir() and any(target.iterdir()):
        raise ValueError('The destination must be new or empty, outside the live installation')
    return target

def replacement_staging_path(workspace):
    """One temporary holding directory per destination, never one per run."""
    workspace=Path(workspace)
    identity=sha256(os.fsencode(os.path.normcase(str(workspace)))).hexdigest()[:24]
    return workspace.parent/('.cobble-replace-'+identity)
