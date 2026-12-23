"""Bounded model-authored task graph for explicitly staged team requests.

The exact conversation remains authoritative. Nodes are proposals until
the independent reviewer assesses the graph. Only registered read-only/staged adapters run;
neither a model nor a task graph grants project write or tool authority.
"""
import json
import re
from .agent_contract import canonical_sha

TEAM_STAGES=(('plan','janus',()),('review_plan','sentinel',('plan',)))
KINDS={'design':'implementation','midi':'multimedia'}
MAX_TASKS=4

PLAN_PREFIX='COBBLE_STAGED_TEAM_PLAN\n'
DESIGN_PREFIX='COBBLE_STAGED_TEAM_DESIGN\n'
MIDI_DESIGN_PREFIX='COBBLE_STAGED_TEAM_MIDI_DESIGN\n'
TEAM_REVIEW_PREFIX='COBBLE_STAGED_TEAM_REVIEW\n'
_NATURAL_TEAM=r'^\s*(?:please\s+)?(?:ask|tell|have)\s+(?:the|your)\s+team\s+(?:to\s+)?'


def team_mode(brief):
    """Explicit advisory or private staged MIDI, never an arbitrary team command."""
    if not isinstance(brief,str) or len(brief)>1000:return None
    legacy=re.match(r'^\s*/delegate\s+(design|midi)\s+\S',brief,re.I)
    if legacy:return legacy[1].casefold()
    if re.match(_NATURAL_TEAM+r'(?:give|provide|produce)\s+(?:read-only\s+)?design advice\s+(?:on|for|about)\s+\S',brief,re.I):
        if re.search(r'\b(?:and|then|also)\s+(?:please\s+)?(?:build|create|write|run|install|send|upload|publish|delete|modify|execute)\b',brief,re.I):return None
        return 'design'
    if re.fullmatch(_NATURAL_TEAM+r'design\s+[^\n;?]{1,400}\bMIDI\b[^\n;?]{0,400}?,?\s+then\s+(?:compose|create|generate|produce)\s+(?:a\s+|the\s+)?(?:private\s+|staged\s+)?MIDI\s+(?:from|using|based on)\s+(?:that|the)\s+design[.!]?\s*',brief,re.I):
        return 'dependent_midi'
    return None


def is_team_request(brief):
    return team_mode(brief) is not None


def plan_schema(original):
    """Native syntax constraints only; host still validates dependency semantics."""
    mode=team_mode(original)
    if mode is None:raise ValueError('No authorized staged team operation')
    kinds=['design'] if mode=='design' else ['design','midi']
    ident={'type':'string','pattern':'^[a-z][a-z0-9_]{0,15}$'}
    task={'type':'object','properties':{'id':ident,'kind':{'enum':kinds},
          'brief':{'type':'string','minLength':1,'maxLength':240},
          'depends_on':{'type':'array','items':ident,'maxItems':3}},
          'required':['id','kind','brief','depends_on'],'additionalProperties':False}
    minimum=2 if mode=='dependent_midi' else 1
    maximum=2 if mode=='dependent_midi' else MAX_TASKS
    return json.dumps({'type':'object','properties':{'tasks':{'type':'array','items':task,'minItems':minimum,'maxItems':maximum}},
                       'required':['tasks'],'additionalProperties':False},separators=(',',':'))

def design_schema():
    return json.dumps({'type':'object','properties':{'advice':{'type':'string','minLength':1,'maxLength':400}},
                       'required':['advice'],'additionalProperties':False},separators=(',',':'))


def midi_design_schema():
    pair={'type':'array','items':{'type':'integer','minimum':0,'maximum':1920},'minItems':2,'maxItems':2}
    return json.dumps({'type':'object','properties':{'bpm':{'type':'integer','minimum':40,'maximum':220},
        'notes':{'type':'array','items':pair,'minItems':4,'maxItems':48}},
        'required':['bpm','notes'],'additionalProperties':False},separators=(',',':'))


def parse_midi_design(answer,original):
    from .creative_core import parse_score
    score=parse_score(answer)
    tempo=re.findall(r'\b([0-9]{2,3})\s*BPM\b',original,re.I)
    if tempo and any(int(v)!=score['bpm'] for v in tempo):raise ValueError('Design changed requested BPM')
    count=re.findall(r'\b([0-9]{1,2})[- ]note\s+(?:MIDI\s+)?(?:melody|sequence|score)\b',original,re.I)
    if count and any(int(v)!=len(score['notes']) for v in count):raise ValueError('Design changed requested note count')
    if re.search(r'\bpitch-duration pairs\b',original,re.I):
        pairs=[[int(p),int(d)] for p,d in re.findall(r'\[\s*(\d{1,3})\s*,\s*(\d{1,4})\s*\]',original)]
        if pairs and pairs!=score['notes']:raise ValueError('Design changed explicit pitch-duration pairs')
    return score


def echoes_assignment(answer,assignment,original):
    """Reject exact normalized instruction echoes, not a verdict on quality."""
    def words(value):return ' '.join(re.findall(r'\w+',value.casefold()))
    result=words(answer)
    return bool(result and result in (words(assignment),words(original)))


def parse_design(answer):
    from .structured_source import strict_json
    if not isinstance(answer,str) or len(answer)>2400:raise ValueError('Invalid design envelope')
    value=strict_json(answer.strip())
    if (not isinstance(value,dict) or set(value)!={'advice'} or not isinstance(value['advice'],str)
            or not value['advice'].strip() or len(value['advice'])>400):
        raise ValueError('Design result must contain 1–400 characters of complete advice')
    return value['advice']


def parse_plan(answer,original):
    if not is_team_request(original) or not isinstance(answer,str) or len(answer)>6000:
        raise ValueError('Invalid team request or plan')
    def pairs(items):
        result={}
        for k,v in items:
            if k in result:raise ValueError('Duplicate plan key')
            result[k]=v
        return result
    plan=json.loads(answer,object_pairs_hook=pairs)
    if not isinstance(plan,dict) or set(plan)!={'tasks'} or not isinstance(plan['tasks'],list) or not 1<=len(plan['tasks'])<=MAX_TASKS:
        raise ValueError('Expected 1–4 typed tasks')
    seen=set()
    mode=team_mode(original)
    midi_requested=mode in ('midi','dependent_midi')
    midi_count=0
    for t in plan['tasks']:
        if not isinstance(t,dict) or set(t)!={'id','kind','brief','depends_on'}:
            raise ValueError('Unexpected task fields')
        ident=t['id'];kind=t['kind'];brief=t['brief'];deps=t['depends_on']
        if not isinstance(ident,str) or not re.fullmatch(r'[a-z][a-z0-9_]{0,15}',ident) or ident in seen:
            raise ValueError('Invalid task identifier')
        if not isinstance(kind,str) or kind not in KINDS or not isinstance(brief,str) or not brief.strip() or len(brief)>240:
            raise ValueError('Unsupported task kind or brief')
        if not isinstance(deps,list) or any(not isinstance(d,str) or d not in seen for d in deps) or len(set(deps))!=len(deps):
            raise ValueError('Unknown, duplicate or cyclic dependency')
        if kind=='midi':
            midi_count+=1
            if not midi_requested or midi_count>1:
                raise ValueError('Only one explicitly requested staged MIDI is authorized')
            if mode=='dependent_midi' and not deps:
                raise ValueError('Requested MIDI must depend on a completed design')
        seen.add(ident)
    if midi_requested and midi_count!=1:
        raise ValueError('Requested MIDI adapter omitted')
    if mode=='dependent_midi':
        if len(plan['tasks'])!=2 or plan['tasks'][0]['kind']!='design' or plan['tasks'][1]['kind']!='midi' or plan['tasks'][1]['depends_on']!=[plan['tasks'][0]['id']]:
            raise ValueError('Dependent MIDI requires one exact score design and one dependent composer')
    return plan

def plan_prompt(original):
    mode=team_mode(original)
    if mode is None:raise ValueError('Invalid team request')
    allowed=('Only read-only design advice tasks (kind design) are authorized. Create a task for each genuinely requested design step.' if mode=='design' else
             'Read-only design and one short private staged MIDI are authorized (kinds design and midi). If MIDI must follow a design, declare that earlier design task as a dependency.')
    if mode=='dependent_midi':allowed+=' Use exactly two nodes: one score design and then one MIDI node depending on that design.'
    return (PLAN_PREFIX+'Planning model: propose a dependency graph for this explicit staged team request. '+allowed+' '
            'No project edits, commands, installs or publication. Use 1–4 nodes, unique lowercase IDs of at most 16 characters, briefs <=240 chars, and dependency IDs only on earlier nodes. '
            'Declare a dependency only if its result is actually required. Preserve exact requested details in the task briefs. '
            'Return only one JSON object with tasks list; every task has id, kind, brief and depends_on. EXACT USER REQUEST:\n'+original)


def task_name(ident):
    return 'task:'+ident

def contract(original,scope,plan,node,dependencies):
    return {'schema':'triad-team-task-v1','scope':scope,'original_sha256':canonical_sha(original),
            'plan_sha256':canonical_sha(plan),'id':node['id'],'kind':node['kind'],
            'role':KINDS[node['kind']],'brief':node['brief'],'dependencies':dependencies,
            'publication_authorized':False}

def team_review_schema():
    return json.dumps({'type':'object','properties':{'accepted':{'type':'boolean'},
        'reason':{'type':'string','minLength':1,'maxLength':240}},
        'required':['accepted','reason'],'additionalProperties':False},separators=(',',':'))


def score_comparison_packet(original,evidence):
    """Render actual owner/design/artifact values side-by-side for local review.

    Do not decide the reviewer's verdict, and do not replace independent MIDI
    decode. The same packet exposes a real wrong-pitch negative control.
    """
    from itertools import zip_longest
    design=[r['design_score'] for r in evidence if isinstance(r,dict) and 'design_score' in r]
    decoded=[r['decoded_score'] for r in evidence if isinstance(r,dict) and 'decoded_score' in r]
    if len(design)!=1 or len(decoded)!=1:return 'Exact design or decoded score missing.'
    original_pairs=[[int(p),int(d)] for p,d in re.findall(r'\[\s*(\d{1,3})\s*,\s*(\d{1,4})\s*\]',original)] if re.search(r'\bpitch-duration pairs\b',original,re.I) else []
    tempo=re.findall(r'\b([0-9]{2,3})\s*BPM\b',original,re.I)
    a,b=design[0],decoded[0]
    if not isinstance(a,dict) or not isinstance(b,dict) or not isinstance(a.get('notes'),list) or not isinstance(b.get('notes'),list):
        return 'Exact design or decoded score invalid.'
    def field(value,index):return str(value[index]) if isinstance(value,list) and len(value)==2 else 'missing'
    rows=[f'BPM: requested {tempo[0] if tempo else "not specified"} | designed {a.get("bpm")} | decoded {b.get("bpm")}']
    compact=max(len(original_pairs),len(a['notes']),len(b['notes']))>12
    if compact:rows.append('Columns in each field: requested | designed | decoded. DURATION is in ticks.')
    for i,(wanted,planned,actual) in enumerate(zip_longest(original_pairs,a['notes'],b['notes']),1):
        if compact:
            values=['|'.join((field(wanted,j) if original_pairs else '-',field(planned,j),field(actual,j))) for j in (0,1)]
            rows.append(f'N{i} PITCH {values[0]}; DURATION {values[1]}')
        else:
            for index,label in enumerate(('PITCH','DURATION ticks')):
                rows.append(f'Note {i} {label}: requested {field(wanted,index) if original_pairs else "not specified"} | designed {field(planned,index)} | decoded {field(actual,index)}')
    return '\n'.join(rows)

def score_review_prompt(original,evidence,stage):
    if stage=='plan':
        criteria=('Check whether there is an exact score-design task and one native MIDI render which depends on it. '
                  'The host has already validated task IDs, kinds and dependency order; the host appends independent result review and delivery after the proposed nodes. '
                  'Do not require extra test or publication nodes. Reject only a concrete omitted requirement, wrong dependency, or unsupported scope.')
    elif stage=='result':
        criteria=('Read the actual side-by-side comparison below. Compare the requested, designed and independently decoded numbers in every row. '
                  'If all specified BPM and pitch-duration pairs agree and the artifact exists, accept structural correctness; do not invent mismatches. '
                  'If any row differs, reject and identify the exact PITCH or DURATION field, note number and both differing numbers. Reject unsupported publication or missing result. '
                  'Structural equivalence does not establish musical quality.')
    else:raise ValueError('Unknown score review stage')
    return (TEAM_REVIEW_PREFIX+'Review the private staged MIDI '+stage+' against the exact owner request. '+criteria+
            ' Return one JSON object: accepted (boolean), reason (brief concrete observation). No Markdown.\nEXACT REQUEST:\n'+original+
            ('\nSIDE-BY-SIDE ACTUAL SCORE VALUES:\n'+score_comparison_packet(original,evidence) if stage=='result' else '')+
            '\nEVIDENCE:\n'+json.dumps(evidence))


def parse_review(answer):
    from .structured_source import strict_json
    value=strict_json(answer.strip())
    if (not isinstance(value,dict) or set(value)!={'accepted','reason'} or type(value['accepted']) is not bool
            or not isinstance(value['reason'],str) or not 1<=len(value['reason'].strip())<=240):
        raise ValueError('Invalid independent score review response')
    return value


def acceptance(text):
    return isinstance(text,str) and text.strip()=='ACCEPT'
