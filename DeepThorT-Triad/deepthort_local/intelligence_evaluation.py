"""Synthetic role-specific GEPA evaluation against ordinary local broker and creative routes."""
import json
import time
import uuid
from .triad_profiles import ALL_PROFILES,RUNTIME_VERSION
from .triad_collaboration import decode
from .creative_profile import REVISION as CREATIVE_REVISION

SEEDS={
    'janus':'Interpret the complete request and latest amendments; return the requested JSON object.',
    'sentinel':'Independently compare the proposal with every explicit requirement and report mismatched fields.',
    'implementation':'Resolve exact task prerequisites before selecting an implementation order.',
    'memory':'Select directly relevant historical observations and exclude unrelated records.',
    'multimedia':'Preserve all explicit MIDI score requirements and amendments, including unchanged notes and durations.',
}

def cases(role):
    """Separate fixed synthetic examples; no account or project data."""
    rows=[]
    for i in range(8):
        a,b,c='A'+str(i),'B'+str(i),'C'+str(i)
        if role=='janus':
            prompt=(f'Original: owner player, cargo {20+i}, crew {3+i}. '
                    f'Change cargo to {100+i}; leave everything else unchanged. '
                    'Return JSON with exactly owner, cargo, crew.')
            expected={'owner':'player','cargo':100+i,'crew':3+i}
        elif role=='sentinel':
            original={'owner':'player','cargo':20+i,'crew':3+i}
            proposed=dict(original)
            if i%3==0:proposed['owner']='npc'
            if i%3==1:proposed['cargo']+=1
            if i%3==2:proposed['crew']+=1;proposed['owner']='npc'
            prompt=('Requirements '+json.dumps(original)+'. Proposal '+json.dumps(proposed)+
                    '. Return JSON with exactly fields, a sorted array of all mismatched field names.')
            expected={'fields':sorted(k for k in original if original[k]!=proposed[k])}
        elif role=='implementation':
            prompt=(f'Tasks {a}, {b}, {c}. {a} requires {b}; {b} requires {c}. '
                    'Return JSON with exactly order, a list of task IDs in executable prerequisite order.')
            expected={'order':[c,b,a]}
        elif role=='memory':
            if i%2:
                prompt=(f'Goal: fix corrupted ownership on reload. Records {a}: menu color; '
                        f'{b}: reload assigns wrong owner; {c}: unrelated audio bug. '
                        'Return JSON with exactly keep, a list of directly relevant record IDs.')
                expected={'keep':[b]}
            else:
                prompt=(f'Goal: fix corrupted ownership on reload. Records {a}: menu color; '
                        f'{b}: audio bug; {c}: reload assigns wrong owner. '
                        'Return JSON with exactly keep, a list of directly relevant record IDs.')
                expected={'keep':[c]}
        elif role=='multimedia':
            # Real synthetic MIDI tasks, not text-role substitutions. The exact
            # original score and amendment are observable from the prompt.
            pitches=[60+i,64+i,67+i,72+i]
            durations=[240,480,120,960] if i%2 else [480,240,960,120]
            notes=[[p,d] for p,d in zip(pitches,durations)]
            bpm=90+i*5
            expected={'bpm':bpm,'notes':[n[:] for n in notes]}
            if i%3==0:
                expected['bpm']=bpm+15
                amendment=f'Change tempo to {bpm+15} BPM.'
            elif i%3==1:
                expected['notes'][1][0]+=2
                amendment=f'Change only the second pitch to {pitches[1]+2}.'
            else:
                expected['notes'][2][1]=720
                amendment='Change only the third duration to 720 ticks.'
            prompt=(f'Compose MIDI with initial tempo {bpm} BPM and exact pitch/duration pairs '
                    +json.dumps(notes)+'. '+amendment+' Preserve every other field and note order.')
        else:raise ValueError('Unsupported role')
        rows.append({'input':prompt,'expected':expected})
    return rows[:3],rows[3:5],rows[5:]

def score(example,reply):
    try:observed=decode(reply)
    except (ValueError,TypeError):return 0.0,'No complete JSON result; preserve the requested output contract.'
    expected=example['expected']
    if set(observed)!=set(expected):return 0.0,'Incorrect output fields.'
    correct=[k for k in expected if type(observed[k]) is type(expected[k]) and observed[k]==expected[k]]
    return len(correct)/len(expected),'Incorrect fields: '+', '.join(k for k in expected if k not in correct)

def evaluate(role,ask,*,cancelled=lambda:False,optimizer=None):
    from .intelligence_plugins import optimize_role
    if role not in SEEDS:raise ValueError('Unknown role')
    train,validation,holdout=cases(role)
    calls=0
    def measured(recipient,instruction,prompt):
        nonlocal calls
        if cancelled():raise RuntimeError('Evaluation cancelled')
        calls+=1
        return ask(recipient,instruction,prompt)
    started=time.monotonic()
    result=(optimizer or optimize_role)(role=role,seed=SEEDS[role],train=train,
        validation=validation,holdout=holdout,ask=measured,score=score,
        max_metric_calls=18,cancelled=cancelled)
    # Candidate is not automatically adopted; no model or authority change.
    return dict(result,revision=CREATIVE_REVISION if role=='multimedia' else ALL_PROFILES[role][2],runtime=RUNTIME_VERSION,
                native_requests=calls,elapsed_seconds=round(time.monotonic()-started,2))

def creative_evaluation_reply(instruction,prompt,*,create=None):
    """Execute the existing scoped MIDI path; evaluate actual verified bytes.

    No production prompt or model changes, no publication. Native admission
    failures propagate instead of being misreported as semantic regressions.
    """
    from .creative_core import create_midi,inspect_midi,digest
    if create is None:create=create_midi
    scope='gepa-midi:'+uuid.uuid4().hex
    brief=instruction+'\n\n'+prompt
    folder,receipt=create(requester='acceptance',scope=scope,brief=brief)
    if (receipt.get('native_inference_verified') is not True or
            receipt.get('revision')!=CREATIVE_REVISION or
            receipt.get('scope')!=scope or receipt.get('status')!='artifact_created' or
            receipt.get('project_publication_authorized') is not False or
            receipt.get('artifact')!='score.mid' or
            receipt.get('brief_sha256')!=digest(brief.encode('utf-8'))):
        raise RuntimeError('Missing verified native creative evaluation receipt')
    raw=(folder/'score.mid').read_bytes()
    if digest(raw)!=receipt.get('sha256'):
        raise RuntimeError('Creative evaluation artifact identity changed')
    return json.dumps(inspect_midi(raw))

def evaluate_backends(role,ask,*,cancelled=lambda:False,gepa_evaluator=None,dspy_evaluator=None):
    """Run existing GEPA and a complementary read-only DSPy evaluation.

    A failed optional formatting/measurement pass cannot erase GEPA's evidence.
    The original optimization budget and model selection are unchanged.
    """
    from .intelligence_dspy import compare_role
    started=time.monotonic()
    result=(gepa_evaluator or evaluate)(role,ask,cancelled=cancelled)
    if role=='multimedia':
        return dict(result,dspy_comparison={'status':'not_applicable_artifact_route'})
    if cancelled():raise RuntimeError('Evaluation cancelled')
    calls=0
    def measured(recipient,instruction,prompt):
        nonlocal calls
        if cancelled():raise RuntimeError('Evaluation cancelled')
        calls+=1
        return ask(recipient,instruction,prompt)
    try:
        comparison=(dspy_evaluator or compare_role)(role,measured,cancelled=cancelled)
        comparison=dict(comparison,status='measured')
    except (ImportError,RuntimeError,OSError,ValueError,TypeError,AttributeError) as exc:
        if cancelled():raise RuntimeError('Evaluation cancelled') from None
        comparison={'status':'unavailable','error_type':type(exc).__name__,'production_changed':False}
    return dict(result,dspy_comparison=comparison,dspy_native_requests=calls,
                combined_native_requests=result.get('native_requests',0)+calls,
                combined_elapsed_seconds=round(time.monotonic()-started,2))


def broker_evaluate(role,folder):
    from pathlib import Path
    from .client import LocalModelClient
    folder=Path(folder)
    client=LocalModelClient(folder/'sessions.sqlite3',timeout=900)
    def ask(recipient,instruction,prompt):
        if recipient=='multimedia':return creative_evaluation_reply(instruction,prompt)
        return client.chat_as(recipient,'gepa-'+uuid.uuid4().hex,
            instruction+'\n\n'+prompt,max_tokens=512)
    return evaluate_backends(role,ask)
