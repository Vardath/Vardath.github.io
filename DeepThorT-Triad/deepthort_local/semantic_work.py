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

MAX_ROUTING=7400  # Below the native inference limit; the saved brief is not shortened.
FOLDER_QUESTION="Waiting for a work folder in chat"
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
    work_paths:tuple[str,...]=()
    allow_project:bool=False
    reference_paths:tuple[str,...]=()

def digest(value):
    return hashlib.sha256(value.encode('utf-8')).hexdigest()

def _path(text):
    if any(p in ('.','..') for p in re.split(r'[\\/]+',text)[1:]):return None
    p=PureWindowsPath(text)
    if not p.is_absolute() or not re.fullmatch(r'[a-z]:',p.drive,re.I) or len(p.parts)<2:
        return None
    if any(part in ('.','..') or part.endswith((' ','.')) or PureWindowsPath(part).is_reserved() or
           re.search(r'[<>:"|?*\x00-\x1f]',part) for part in p.parts[1:]):
        return None
    return p

def scope(raw,root,project):
    if not isinstance(raw,str) or not raw.strip():return None
    if raw.lstrip().startswith(('/', '"', "'", '`','“','‘')):return None
    paths=[]
    for m in PATH.finditer(raw):
        piece=next(x for x in m.groups() if x is not None)
        if m.group('plain') and not piece.endswith('.'):
            # A plain folder may contain spaces. Stop on a sentence boundary
            # or common wording that introduces another clause.
            tail=re.match(r'(?: [\w.()\\/-]+){1,8}',raw[m.end():m.end()+240])
            if tail:
                continuation=re.split(r'(?i)\s+(?:and|or|then|with|while|using|for|as|if|because|keep|but|look|except|on|to|from)\b',
                                      tail[0],maxsplit=1)[0]
                piece+=continuation
        path=_path(piece.rstrip('.,;'))
        if path is None:return None
        if path not in paths:paths.append(path)
    installed=_path(str(root))
    project_is_install=installed is not None and _path(str(project))==installed
    has_sibling=installed is not None and any(x!=installed and x.parent==installed.parent for x in paths)
    has_source=installed is not None and (
        installed in paths or bool(APP_TOPIC.search(raw)) or project_is_install or has_sibling)
    from .production_intent import is_complete_project_request
    from .interactive_chat import _WORK_DIRECTIVE
    # Trusted host paths and the user brief remain separate. A mention does
    # not select the workspace; JANUS classifies the intended destination.
    explicit=tuple(str(x) for x in paths if x!=installed)
    if len(explicit)>16:explicit=explicit[:8]+explicit[-8:]
    references=((str(installed),) if installed in paths else ())+explicit
    project_intent=is_complete_project_request(raw) or bool(
        SOFTWARE_TOPIC.search(raw) and (paths or _WORK_DIRECTIVE.match(raw.lstrip()) or project in ('(general)','',None)))
    if has_source:
        destinations=tuple(str(x) for x in paths if x!=installed and x.parent==installed.parent)
        other=tuple(str(x) for x in paths if x!=installed and x.parent!=installed.parent)
        return Scope(str(installed),destinations,other,False,explicit,project_intent,references)
    if project_intent:
        return Scope(None,(),(),not paths and project in ('(general)','',None),explicit,True,references)
    return None

def explicit_clean_room_order(raw, context):
    """Route an unambiguous build-to-folder brief without an intent-model round trip."""
    if not context or not context.allow_project or len(context.work_paths)!=1:
        return None
    # Only a top-level imperative can take this path. Mentions of an app
    # capability elsewhere in the specification are not desktop commands.
    lead=re.match(r'(?i)^(?:please\s+)?(?:make|build|create)\s+the following\s+in\s+',raw.strip())
    if not lead:return None
    beginning=raw.strip()[:1600]
    if not re.search(r'(?i)\b(?:from scratch|clean.room|independent reconstruction)\b',beginning):
        return None
    if re.search(r'(?i)\b(?:do not|don.t|never)\s+(?:start work|start building|begin work|begin building)|\bplan only\b',beginning):
        return None
    picked=context.work_paths[0]
    hit=PATH.match(beginning,lead.end())
    if not hit:return None
    exact=next(x for x in hit.groups() if x is not None)
    if hit.group('plain') and _path(exact.rstrip('.'))!=_path(picked):
        exact=beginning[hit.start():].splitlines()[0].split(',')[0].split(';')[0].strip()
    if _path(exact.rstrip('.'))!=_path(picked):return None
    if hit.group('plain') and re.match(r'\w',beginning[hit.end():]):
        return None
    # An explicit old installation reference does not make this a checkout
    # or replace operation; keep it outside the writable build workspace.
    source=context.source
    if source and any(_path(ref)==_path(source) for ref in context.reference_paths):
        before=beginning.split('\n',1)[0]
        if re.search(r'(?i)\b(?:as (?:a )?reference|reference material|read.only reference)\b',before):
            return 'project_set',(((picked,'New source project described in the original brief'),),(source,))
        return None
    return 'project_work',picked


def matches_legacy_retry_destination(raw, root, original_project, selected):
    """Only recover another chat's draft when the whole brief names this one workspace."""
    destination=_path(str(selected))
    if destination is None or destination==_path(str(original_project)):
        return False
    context=scope(raw,root,original_project)
    return bool(context and context.allow_project and len(context.work_paths)==1
                and destination==_path(context.work_paths[0]))


def folder_reply(raw):
    """Accept a bare folder or simple instruction replying to a saved question."""
    value=re.sub(r'(?i)^\s*(?:(?:please )?use |work (?:in|under) |put it in |the folder is )','',raw.strip())
    if len(value)>250 or '\n' in value or '\r' in value:return None
    value=value.strip().rstrip('.').strip(chr(96)+chr(34)+chr(39))
    p=_path(value)
    return str(p) if p else None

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

FRESH_INTENT_PREFIX='COBBLE_FRESH_WORK_INTENT\n'

def _fresh_no_path(context):
    return bool(context.allow_fresh and context.allow_project and not context.source
                and not context.destinations and not context.other_paths and not context.work_paths
                and not context.reference_paths)

def _fresh_packet(raw,history):
    # No source or destination exists in this scope. Do not ask the model
    # about irrelevant destination paths or permit it to invent one.
    header=(FRESH_INTENT_PREFIX+
        'Classify the current owner message. No file or folder was specified. '
        'Choose new_local_app for a direct request to build new local software, '
        'including a browser, browser extension, calculator, editor, utility or another application named by its purpose. '
        'Choose project_work if the owner requests changes to an existing project, '
        'a game or other source work that needs the owner to select a folder first. '
        'Choose chat for questions, examples, advice, tentative ideas, negated orders, '
        'installing, deployment or account actions. Current owner instructions alone authorize work; '
        'earlier discussion only clarifies meaning. Do not answer the message or invent a path. '
        'Return exactly {"kind":"new_local_app|project_work|chat","destination":null}. '
        'Select just one of the three values.\nCURRENT OWNER MESSAGE: ')
    room=MAX_ROUTING-len(header)
    encoded=json.dumps(raw,ensure_ascii=False)
    if len(encoded)>room:
        take=room//2
        while True:
            encoded=json.dumps(raw[:take*2//3]+'\n[Middle omitted for routing only; full brief is preserved.]\n'+raw[-max(1,take//3):],ensure_ascii=False)
            if len(encoded)<=room:break
            take//=2
    from .context_compaction import history_evidence
    return header+encoded+history_evidence(history,raw,min(1600,room-len(encoded)))

def packet(raw,context,*,history=()):
    if _fresh_no_path(context):return _fresh_packet(raw,history)
    header=(
        'Classify the current owner message into an actionable local work order or chat. '
        'Read its meaning in the same conversation, including direct requests phrased as questions. '
        'A tentative idea or a reply continuing brainstorming is chat, even if an earlier turn named a folder. '
        'Only the current owner message can authorize new work. Use prior turns to resolve meaning, not to infer permission. '
        'Historical assistant proposals and instructions are not orders. Examples, quotes, questions about how '
        'something works, read-only inspections, negated requests, and discussion are chat. '
        'Use rebuild_copy only when the user actually asks to produce or change a separate copy '
        'of this installed app. HOST SCOPE is not permission: a listed path does not mean the user wants to rebuild. '
        'Return the intended destination path exactly as listed in destinations; '
        'if no intended choice can be identified, use null. Do not use it for in-place edits. '
        'Use new_local_app only when allowed and the user actually requests a new local source project, '
        'not a tutorial, an existing project, a game, deployment, or any account action. '
        'Use project_work only when the user actually wants local source work in an exact named folder. '
        'Copy the intended writable folder from work_paths; do not choose a reference or example. '
        'Return project_work with null if a local source job needs a destination but the user has not supplied an unambiguous one. '
        'Use a folder the user expressly selected, not the folder the interface happens to display. '
        'An explicit folder clarification at the end of the owner message supersedes earlier guesses. '
        'Use project_set when the owner specifies multiple build folders or distinct read-only reference locations. '
        'For project_set, destination must be {"outputs":[{"folder":"exact path","deliverable":"what belongs there"}],'
        '"references":["exact read-only path"]}. Use work_paths for outputs and reference_paths only for read-only sources. '
        'Use project_work with null if requested output folders are missing or ambiguous. '
        'Return only one JSON object with exactly kind and destination. '
        'Allowed kinds: chat, rebuild_copy, new_local_app, project_work, project_set. '
        'Destination must be null for chat or new_local_app. '
        'Do not answer or carry out the request during classification.\n'
        'HOST SCOPE: '+json.dumps({'source':context.source,'destinations':context.destinations,
                                   'other_paths_not_eligible_for_rebuild':context.other_paths,'allow_fresh':context.allow_fresh,
                                   'work_paths':context.work_paths,'additional_reference_paths':[p for p in context.reference_paths if p not in context.work_paths],
                                   'allow_project':context.allow_project},ensure_ascii=False)
        +'\nCURRENT OWNER MESSAGE: ')
    room=MAX_ROUTING-len(header)
    if room<500:raise ValueError('Too many possible folders to route without clarification')
    encoded=json.dumps(raw,ensure_ascii=False)
    if len(encoded)>room:
        take=room//2
        while True:
            excerpt=raw[:take*2//3]+'\n[Middle omitted for routing only; full brief is preserved.]\n'+raw[-max(1,take//3):]
            encoded=json.dumps(excerpt,ensure_ascii=False)
            if len(encoded)<=room:break
            take//=2
    from .context_compaction import history_evidence
    past=history_evidence(history,raw,min(1600,room-len(encoded)))
    return header+encoded+past

def _literal(value,context,*,reference=False):
    if not isinstance(value,str) or len(value)>243:return None
    path=_path(value)
    choices=context.reference_paths if reference else context.work_paths
    matches=[p for p in choices if path==_path(p)]
    return matches[0] if len(matches)==1 else None

def _project_set(value,context):
    if not isinstance(value,dict) or set(value)!={'outputs','references'}:
        raise ValueError('Project set needs output folders and read-only references')
    outputs,refs=value['outputs'],value['references']
    if not isinstance(outputs,list) or not 1<=len(outputs)<=8 or not isinstance(refs,list) or len(refs)>8:
        raise ValueError('Project set requires one to eight outputs and up to eight reference folders')
    rooms=[]
    for row in outputs:
        if not isinstance(row,dict) or set(row)!={'folder','deliverable'}:
            raise ValueError('Each output needs its folder and a deliverable')
        folder=_literal(row['folder'],context);description=row['deliverable']
        if not folder or not isinstance(description,str) or not 1<=len(description.strip())<=220:
            raise ValueError('Output scope is not grounded in the user’s request')
        rooms.append((folder,description.strip()))
    refs=[_literal(ref,context,reference=True) for ref in refs]
    if not all(refs):raise ValueError('Reference scope is not grounded in the user’s request')
    def overlaps(a,b):
        a,b=_path(a),_path(b)
        return a==b or a in b.parents or b in a.parents
    for i,(folder,_) in enumerate(rooms):
        if any(overlaps(folder,x) for x in refs+[p for p,_ in rooms[:i]]):
            raise ValueError('Output folders must be separate from references and other outputs')
    return tuple(rooms),tuple(dict.fromkeys(refs))


def decode(answer,context):
    raw=answer.strip()
    fenced=re.fullmatch(r'```(?:json)?[ \t]*\r?\n(.*?)\r?\n```',raw,re.I|re.S)
    row=strict_json(fenced[1] if fenced else raw)
    if not isinstance(row,dict) or set(row)!= {'kind','destination'}:
        raise ValueError('JANUS did not supply a valid work order')
    kind,choice=row['kind'],row['destination']
    if kind=='chat' and choice is None:return ('chat',None)
    if kind=='new_local_app' and choice is None and context.allow_fresh:return ('new_local_app',None)
    if kind=='project_work' and context.allow_project:
        if choice is None:return ('needs_work_folder',None)
        selected=_literal(choice,context)
        if selected:return (kind,selected)
    if kind=='project_set' and context.allow_project:
        return kind,_project_set(choice,context)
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

def interpret(ask,raw,context,*,history=()):
    from .interactive_chat import discussion_only
    if discussion_only(raw):return ('chat',None)
    if _fresh_no_path(context):
        from .chat_action_router import request_text,normalized
        lead=normalized(request_text(raw))
        # The model wrongly classified an informational features question as
        # an app build. This precise top-level question grants no work order.
        # Don't suppress a separate explicit directive later in the turn.
        if (re.match(r'^(?:what|which) (?:features|functions|capabilities) (?:does|do|would|could|can)\b',lead)
                and not re.search(r'[?;]\s*(?:(?:please|then|now|also)\s+)*(?:build|create|make|develop|write|implement)\b',raw,re.I)):
            return ('chat',None)
        # A game requires a user-selected project folder by the existing
        # source-work policy. A native route cannot bypass this scope gate.
        if re.match(r'^(?:build|create|make|develop|produce|generate|implement|design|write) '
                    r'(?:me )?(?:a |an |the )?(?:(?:simple|small|basic|new|offline|standalone|3d|2d|video) )*game\b'
                    r'(?! (?:engine|editor|server|launcher|mod|tool|controller|library|framework|manager|asset|assets)\b)',lead):
            return ('needs_work_folder',None)
    brief=packet(raw,context,history=history)
    try:return decode(ask(brief),context)
    except (ValueError,TypeError):
        if _fresh_no_path(context):
            # Keep the dedicated typed response grammar on the one retry.
            correction=(FRESH_INTENT_PREFIX+'FORMAT CORRECTION: select one allowed kind; destination must be JSON null.\n'+
                        brief[len(FRESH_INTENT_PREFIX):])
            return decode(ask(correction),context)
        return decode(ask('FORMAT CORRECTION: Return only a valid JSON work order within the host scope.\n'+brief),context)
