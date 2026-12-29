"""Read-only operator guide sourced from the shipped app, not model consultation."""
from functools import lru_cache
import re

from .chat_action_router import actions, labels, normalized, search_terms

# Describe product surfaces not exposed as a single desktop action.
WORKFLOWS = (
    ('software code app build project executable exe windows installer',
     'Source work: the Planner interprets the brief, the independent Reviewer checks scope, the Coding model engineers and tests in the intended workspace. '
     'Packaging uses the project toolchain; a Windows executable needs a supported, available build path and a verified artifact.'),
    ('attachment document specification book books pdf read EPUB'
     ' markdown series document review requirements',
     'Documents: index attached specs for requirement-by-requirement build planning; analyse books/passages separately. '
     'Text extraction, indexing and analysis are distinct from starting a build.'),
    ('image music video audio animation geometry multimedia 3d',
     'Media: Gemma and local tools can prepare supported images, audio, MIDI, video or 3D outputs when dependencies are present.'),
    ('schedule reminder monitoring queue progress task status',
     'Work control: queue, inspect, pause or cancel work; supported scheduled and event-triggered workflows are separate from ordinary chat.'),
    ('github repo repository drive gmail email files account',
     'Integrations: GitHub, Drive and Gmail operations depend on sign-in, scoped grants and existing handlers. '
     'A listed integration is not evidence the current account is connected.'),
    ('reason reasoning logic math arithmetic memory knowledge search library',
     'Intelligence: local memory and project retrieval plus typed mathematics, logic, data and scientific tools through the shared library runtime.'),
    ('diagnostic log trace export install dependency update testing tests verification',
     'Operations: review test results and readiness, export diagnostics and manage dependencies and updates. '
     'An installed or registered feature does not prove a successful run.'),
)
ROSTER = (
    'Receptionist: answer and explain from the catalogue and observed state; relay clear orders. '
    'Planner: interpret, plan and coordinate. Reviewer: preserve the original brief/plan and verify alignment and results. '
    'Coding: inspect, implement, test and repair code. Gemma: media. Memory: Active and Long-term recall; Planner/Reviewer assess relevance.'
)
_QUESTION = re.compile(
    r'^(?:who (?:does what|handles|is (?:janus|sentinel|granite|gemma|memory|the receptionist))\b|'
    r'what (?:are (?:the (?:team )?roles|your capabilities|you capable of)|'
    r'(?:can|could) (?:cobble|the app|you|the team|the receptionist|janus|sentinel|granite|gemma|memory)\b)|'
    r'(?:how (?:would|does|could)|could|can) (?:cobble|the app|the team|gemma|granite|janus|sentinel|memory)\b|'
    r'what does (?:cobble|the app|janus|sentinel|granite|gemma|memory)\b)',re.I)
_DIRECTIVE = re.compile(r'\b(?:then|also|and)\s+(?:please\s+)?(?:go ahead|build|make|start|send|run|install|publish|delete|change)\b',re.I)
_STOP = frozenset(('about app can cobble could does explain handle how would with which you your since the what and are '
                   'receptionist team could capability capabilities know actually does want doing').split())


def question(text):
    """Recognize informational requests, not an addressed order to start work."""
    raw=re.sub(r'^\s*@?receptionist[,:]\s*','',text.strip(),flags=re.I)
    if not _QUESTION.match(raw) or _DIRECTIVE.search(raw):return False
    from .interactive_chat import _WORK_DIRECTIVE
    # "Can you build this?" remains a normal request; "What can you build?"
    # and "Can Cobble build executables?" ask about capabilities.
    return not _WORK_DIRECTIVE.match(raw)


@lru_cache(maxsize=1)
def catalogue():
    """Index every registered desktop route, including small specialist tools."""
    entries=[]
    for row in actions().values():
        label=str(row['label'])
        text=' '.join(labels(row))
        if row['method']=='_review_typed_tool':
            text+=' '+' '.join(row['args'])
        terms=set(normalized(text).split())-_STOP
        entries.append((row['id'],label,terms,row['method']=='_review_typed_tool'))
    return tuple(entries)


def overview(text, budget):
    if budget<120:return ''
    entries=catalogue()
    query,related=search_terms(text)
    query-=_STOP
    related-=_STOP
    chosen=[]
    for keys,summary in WORKFLOWS:
        overlap=len(query & set(keys.casefold().split()))
        if overlap:chosen.append((overlap,summary))
    intro='Shipped app guide (read-only; registration is not proof of readiness or execution):'
    lines=[intro,'Team: '+ROSTER,
           f'Catalogue: {len(entries)} registered actions. Prerequisites and current job evidence are separate.']
    if not chosen:
        lines.append('Areas: software development and packaging, documents and books, media, work queues and scheduling, accounts, reasoning and memory, diagnostics and updates.')
    else:
        lines.extend(summary for _,summary in sorted(chosen,key=lambda x:-x[0])[:2])
    ranked=[]
    for ident,label,terms,typed in entries:
        score=4*len(query&terms)+len((related-query)&terms)
        if score:ranked.append((-score,len(terms),ident,label,typed))
    if ranked:
        lines.append('Relevant registered actions (not run):')
        lines.extend(f'{label} ({ident})'+(' [typed inputs]' if typed else '')
                     for _,_,ident,label,typed in sorted(ranked)[:8])
    out=''
    for line in lines:
        if len(out)+len(line)+1<=budget:out+=line+'\n'
    return out
