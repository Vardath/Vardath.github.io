"""Synthetic role-specific GEPA evaluation against the ordinary local broker."""
import json
import time
import uuid
from .triad_profiles import ALL_PROFILES,RUNTIME_VERSION
from .triad_collaboration import decode

SEEDS={
    'janus':'Interpret the complete request and latest amendments; return the requested JSON object.',
    'sentinel':'Independently compare the proposal with every explicit requirement and report mismatched fields.',
    'implementation':'Resolve exact task prerequisites before selecting an implementation order.',
    'memory':'Select directly relevant historical observations and exclude unrelated records.',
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
        else:raise ValueError('Unsupported text role')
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
    if role not in SEEDS:raise ValueError('Unknown text role')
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
    return dict(result,revision=ALL_PROFILES[role][2],runtime=RUNTIME_VERSION,
                native_requests=calls,elapsed_seconds=round(time.monotonic()-started,2))

def broker_evaluate(role,folder):
    from pathlib import Path
    from .client import LocalModelClient
    folder=Path(folder)
    client=LocalModelClient(folder/'sessions.sqlite3',timeout=900)
    def ask(recipient,instruction,prompt):
        return client.chat_as(recipient,'gepa-'+uuid.uuid4().hex,
            instruction+'\n\n'+prompt,max_tokens=512)
    return evaluate(role,ask)
