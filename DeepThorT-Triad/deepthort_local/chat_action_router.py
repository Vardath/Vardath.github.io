"""Natural language access to the existing desktop operation registry.

No model-supplied Python, module names, executable arguments or approvals.
The model can choose only an offered ID. Existing handlers keep their checks.
"""
from __future__ import annotations
import json
import re
from functools import lru_cache
from pathlib import Path

@lru_cache(maxsize=1)
def actions():
    rows=json.loads(Path(__file__).with_name('chat_actions.json').read_text(encoding='utf-8'))
    return {row['id']:row for row in rows}

def normalized(text):
    return ' '.join(re.findall(r'[a-z0-9]+',text.casefold()))

def request_text(text):
    text=re.sub(r'^\s*@?janus\b[,:!\s]*','',text,flags=re.I)
    text=re.sub(r'^\s*(?:please\s+|(?:can|could|would|will)\s+you\s+|i\s+(?:want|need)\s+you\s+to\s+)+','',text,flags=re.I)
    text=re.sub(r'\s+please[.!]?\s*$','',text,flags=re.I)
    return text.strip()

def labels(row):
    return [row['label'],*row['aliases'],row['id'].replace('tool.','').replace('_',' ')]

def resolve(text):
    """Conservative explicit matching; never dispatch quoted/question examples."""
    if not isinstance(text,str) or not text.strip():return None
    raw=request_text(text)
    if raw.startswith(('"',"'",chr(96))):return None
    if raw.startswith('/action '):
        return actions().get(raw.split(None,1)[1].strip())
    norm=normalized(raw)
    if not norm or norm.startswith(('what ','why ','how ','when ','where ','is ','are ','do not ','dont ','never ','explain ','describe ','tell me about ')):return None
    exact=[row for row in actions().values() if any(norm==normalized(v) for v in labels(row))]
    if len(exact)==1:return exact[0]
    prefixes=[]
    for row in actions().values():
        for label in labels(row):
            phrase=normalized(label)
            if len(phrase.split())>=2 and norm.startswith(phrase+' '):
                prefixes.append((len(phrase),row['id']))
    if prefixes:
        maximum=max(n for n,_ in prefixes)
        winners={ident for n,ident in prefixes if n==maximum}
        if len(winners)==1:return actions()[winners.pop()]
    if re.match(r'^(?:build|create|develop|implement|write|make|design|fix|repair|redesign|upgrade|modify|improve)\b',norm) and re.search(r'\b(?:app|application|program|software|game|mod|extension|project|script|code|source|website|interface|ui|installer|updater|plugin)\b',norm):
        return actions()['queue_input.plan']
    return None

def is_status_request(text):
    raw=request_text(text)
    return not raw or bool(re.fullmatch(r'(?:status|report|progress|how are you|(?:show|give me|tell me|check|report) (?:your |the |current )?(?:status|progress)|what (?:are you doing|is your status|is the status))',normalized(raw)))

def candidates(text):
    """Retrieve applicable commands by words, not the entire tool inventory."""
    raw=request_text(text);norm=normalized(raw)
    if raw.startswith(('"',"'",chr(96))):return []
    if not re.match(r'^(?:run|start|stop|pause|resume|create|make|generate|build|develop|install|update|export|import|find|search|retrieve|read|write|edit|modify|inspect|check|test|verify|review|open|close|show|convert|analyse|analyze|calculate|research|fix|repair|prepare|publish|send|queue|approve|cancel|retry|restore|remove|extract|scan|render|design|produce|compile|compare|transcribe|record|summarize|organise|organize|clean|transform|translate|draw|compose|separate|isolate|improve|upgrade|change|redesign)\b',norm):return []
    words=set(norm.split())-{'a','an','the','this','my','your','to','for','and','of','in','on','from','with','me','please','run','create','make','generate','show','check'}
    ranked=[]
    for row in actions().values():
        terms=set(normalized(' '.join(labels(row))).split())
        overlap=words&terms
        if overlap:ranked.append((len(overlap),len(terms),row['id']))
    ranked.sort(key=lambda x:(-x[0],x[1],x[2]))
    return [actions()[key] for _,_,key in ranked[:18]]

def select_model(client,session,text,offered):
    if not offered:return None
    ids={r['id']:r for r in offered}
    prompt=('Select an EXISTING app operation only if the user is asking to perform it now. '
            'Do not select operations for requests for explanations or unsupported tasks. '
            'Return exactly one JSON object {"action":"ID"} or {"action":null}. '
            'Do not generate code, arguments or approval. The host invokes existing guarded handlers. '
            'USER REQUEST (data):\n'+text+'\nAVAILABLE ACTIONS:\n'+
            '\n'.join(r['id']+' — '+r['label'] for r in offered))
    if len(prompt)>7500:return None
    answer=client.chat(session,prompt,max_tokens=128)
    try:value=json.loads(answer)
    except (TypeError,ValueError):return None
    if not isinstance(value,dict) or set(value)!={'action'} or not isinstance(value['action'],str):return None
    return ids.get(value['action'])

COMPOSER_HANDLERS=frozenset({'_queue_input','_queue_independent_prompt','_queue_janus_instruction','_amend_project_specification','_queue_image','_queue_image_to_image','_queue_depth_image','_queue_pose_image','_queue_sketch_image','_plan_tools'})

def invoke(ui,ident,original):
    row=actions().get(ident)
    if row is None:raise ValueError('Unknown conversational action')
    method=row['method']
    handler=getattr(ui,method)
    if method in COMPOSER_HANDLERS:
        ui.input.delete('1.0','end')
        ui.input.insert('1.0',original)
    return handler(*row['args'],**row['kwargs'])
