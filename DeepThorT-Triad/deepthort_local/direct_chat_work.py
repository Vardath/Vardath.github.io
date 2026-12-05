"""Bind explicit desktop composer commands to isolated LOCAL source work."""
import hashlib
from pathlib import Path
import re
from uuid import uuid4

from .github_self_workspace import linked

def fresh_request(text):
    from .production_intent import is_complete_project_request
    if not isinstance(text,str) or not is_complete_project_request(text):return False
    # The default workspace applies only to a new build, never arbitrary paths
    # neither the app nor the user has selected for this request.
    if re.search(r'(?i)(?:[a-z]:[\\/]|\\\\|https?://|\b(?:existing|publish|deploy|upload|install|send|delete|overwrite|exploit)\b)',text):
        return False
    words=re.findall(r'[a-z]+',text.casefold())
    # Engine/reference-driven builds retain separate resource decisions.
    return not set(words).intersection({'game','games','mod','installer','updater','extension'})


def new_workspace(root):
    root=Path(root).resolve(strict=True)
    base=root/'projects'/'chat-work'
    for parent in (base.parent,base):
        if linked(parent):raise ValueError('Chat workspace cannot be a linked folder')
        parent.mkdir(exist_ok=True)
        if not parent.is_dir() or linked(parent):raise ValueError('Invalid chat workspace directory')
    project=base/('project-'+uuid4().hex[:12])
    project.mkdir(exist_ok=False)
    return project


def prompt_digest(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


def preflight(project,steps):
    from .project_authority import _safe_auto_path
    root=Path(project)
    if not root.is_dir() or linked(root) or linked(root.parent):
        raise ValueError('Direct chat work needs an intact non-linked workspace')
    root=root.resolve(strict=True)
    for step in steps:_safe_auto_path(root,step['path'])


def static_checks(project,steps):
    """Parse source without importing anything or invoking a program."""
    import ast
    import json
    from .project_authority import _safe_auto_path
    root=Path(project).resolve(strict=True)
    failures=[];checked=0
    for step in steps:
        rel,path=_safe_auto_path(root,step['path'])
        if path.suffix.casefold() not in {'.py','.json'}:continue
        try:
            with path.open('rb') as stream:raw=stream.read(2*1024*1024+1)
            if len(raw)>2*1024*1024:raise ValueError('Source exceeds static parsing limit')
            if path.suffix.casefold()=='.py':compile(raw,rel,'exec',flags=ast.PyCF_ONLY_AST,dont_inherit=True)
            else:json.loads(raw)
            checked+=1
        except (SyntaxError,ValueError,OSError,RecursionError) as error:
            failures.append((rel,type(error).__name__))
    return checked,failures
