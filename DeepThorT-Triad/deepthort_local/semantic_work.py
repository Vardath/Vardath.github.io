"""Turn a saved owner-chat request into a bounded local source-work intent.

The model selects a typed workflow and one of the host-extracted paths.
It cannot name a process, choose an unmentioned path, or grant installation
or publishing authority. The full original brief remains the work order.
"""
from dataclasses import dataclass
import hashlib
import json
from pathlib import PureWindowsPath
import re

from .structured_source import strict_json

MAX_BRIEF=12000
PATH=re.compile(r'''(?ix)(?<![\\/\w])(?:
    "(?P<double>[a-z]:[\\/][^"\r\n]{1,240})" |
    '(?P<single>[a-z]:[\\/][^'\r\n]{1,240})' |
    `(?P<backtick>[a-z]:[\\/][^`\r\n]{1,240})` |
    (?P<plain>[a-z]:[\\/][\w.()\\/-]{1,240})
)''')
# Discovery cues decide whether to ask JANUS, not whether work is authorized.
# Phrasing, tense and word order do not select an operation.
APP_TOPIC=re.compile(r'\b(?:cobble|deepthortriad|deepthort)\b',re.I)
SOFTWARE_TOPIC=re.compile(r'\b(?:app|application|software|program|utility|tool|website|dashboard)\b',re.I)

@dataclass(frozen=True)
class Scope:
    source:str|None
    destinations:tuple[str,...]
    other_paths:tuple[str,...]
    allow_fresh:bool

def digest(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()

def _path(text):
    p=PureWindowsPath(text)
    if not p.is_absolute() or not re.fullmatch(r'[a-z]:',p.drive,re.I) or len(p.parts)<2:
        return None
    if any(part in ('.','..') or part.endswith((' ','.')) or PureWindowsPath(part).is_reserved() or
           re.search(r'[<>:"|?*\x00-\x1f]',part) for part in p.parts[1:]):
        return None
    return p

def scope(raw,root,project):
    if not isinstance(raw,str) or not raw.strip() or len(raw)>MAX_BRIEF:return None
    if raw.lstrip().startswith(('/', '"', "'", '`','“','‘')):return None
    paths=[]
    for m in PATH.finditer(raw):
        piece=next(x for x in m.groups() if x is not None).rstrip('.,;')
        path=_path(piece)
        if path is None:return None
        if path not in paths:paths.append(path)
    if len(paths)>10:return None
    installed=_path(str(root))
    project_is_install=installed is not None and _path(str(project))==installed
    has_sibling=installed is not None and any(x!=installed and x.parent==installed.parent for x in paths)
    has_source=installed is not None and (
        installed in paths or bool(APP_TOPIC.search(raw)) or project_is_install or has_sibling)
    if has_source:
        destinations=tuple(str(x) for x in paths if x!=installed and x.parent==installed.parent)
        other=tuple(str(x) for x in paths if x!=installed and x.parent!=installed.parent)
        return Scope(str(installed),destinations,other,False)
    if not paths and project in ('(general)','',None) and SOFTWARE_TOPIC.search(raw):
        return Scope(None,(),(),True)
    return None

def permits_destination_replacement(raw,context,target):
    """Bind explicit disposal permission to the single named sibling copy.

    This authorizes replacing the destination, never writing to the live
    install. The model can choose a destination but cannot grant replacement.
    """
    if context.destinations!=(target,) or context.other_paths:return False
    if re.search(r'\b(?:don.t|do not|must not|never|without|cannot|can.t)\s+'
                 r'(?:delete|remove|replace|overwrite|clear|wipe)\b',raw,re.I):
        return False
    action=r'(?:delete|remove|discard|clear out)'
    copy=r'(?:the (?:old |existing |previous )?(?:copy|contents)|what(?: is|\x27s) (?:already )?there)'
    for clause in re.split(r'[\n;.!?]+',raw):
        # Explicit permission for the old copy, not the running source.
        if re.fullmatch(rf'\s*(?:please\s+|(?:you (?:can|may)|feel free to)\s+)?'
                        rf'{action}\s+{copy}(?:\s+(?:and start fresh|if (?:it already exists|you (?:are not|aren.t) going to use it)))?\s*',
                        clause,re.I):
            return True
        # The observed brief explicitly identifies "it" as the older copy.
        if re.search(r'\bI (?:have )?copied\b[^;.!?\n]{1,240}\b(?:folder|destination)\b'
                     r'[^;.!?\n]{0,120}\b(?:so|but|and)\s+(?:feel free to|you (?:can|may))\s+'
                     rf'{action}\s+it\s+(?:and\s+(?:start fresh|start from scratch)|if\s+you (?:are not|aren.t) going to use it)'
                     r'(?:,\s+[^;.!?\n]*)?\s*$',clause,re.I):
            return True
    return False

def packet(raw,context):
    return (
        'Classify the current owner message into an actionable local work order or chat. '
        'Read its meaning, including requests phrased as questions. Examples, quotes, questions about how '
        'something works, read-only inspections, negated requests, and discussion are chat. '
        'Use rebuild_copy only when the user actually asks to produce or change a separate copy '
        'of this installed app. HOST SCOPE is not permission: a listed path does not mean the user wants to rebuild. '
        'Return the intended destination path exactly as listed in destinations; '
        'if no intended choice can be identified, use null. Do not use it for in-place edits. '
        'Use new_local_app only when allowed and the user actually requests a new local source project, '
        'not a tutorial, an existing project, a game, deployment, or any account action. '
        'Other requests are chat. Return only one JSON object with exactly kind and destination. '
        'Allowed kind values: chat, rebuild_copy, new_local_app. Destination must be null for chat or new_local_app. '
        'Do not answer or carry out the request during classification.\n'
        'HOST SCOPE: '+json.dumps({'source':context.source,'destinations':context.destinations,
                                   'other_paths_not_eligible':context.other_paths,'allow_fresh':context.allow_fresh},ensure_ascii=False)
        +'\nCURRENT OWNER MESSAGE: '+json.dumps(raw,ensure_ascii=False))

def decode(answer,context):
    raw=answer.strip()
    fenced=re.fullmatch(r'```(?:json)?[ \t]*\r?\n(.*?)\r?\n```',raw,re.I|re.S)
    row=strict_json(fenced[1] if fenced else raw)
    if not isinstance(row,dict) or set(row)!= {'kind','destination'}:
        raise ValueError('JANUS did not supply a valid work order')
    kind,choice=row['kind'],row['destination']
    if kind=='chat' and choice is None:return ('chat',None)
    if kind=='new_local_app' and choice is None and context.allow_fresh:return ('new_local_app',None)
    if kind=='rebuild_copy' and context.source:
        if choice is None:return ('needs_destination',None)
        if type(choice) is int and 0<=choice<len(context.destinations):
            return (kind,context.destinations[choice])
        if isinstance(choice,str) and len(choice)<=243:
            requested=_path(choice)
            # Match Windows drive/case/separators, but return only a literal
            # host-collected choice, never trust a model path for filesystem I/O.
            matches=[item for item in context.destinations if requested==_path(item)]
            if len(matches)==1:return (kind,matches[0])
    raise ValueError('JANUS selected a scope not supplied by the user')

def interpret(ask,raw,context):
    brief=packet(raw,context)
    try:return decode(ask(brief),context)
    except (ValueError,TypeError):
        return decode(ask('FORMAT CORRECTION: Return only a valid JSON work order within the host scope.\n'+brief),context)
