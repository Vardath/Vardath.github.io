"""Durable Sentinel-held JANUS rebuild plan, distinct from the current source pass."""
import json
import re
from pathlib import Path

from .agent_plan import PlanError
from .reasoning_council import sha
from .self_installation import atomic_bytes
from .structured_source import strict_json

MAX_BRIEF=4500
MAX_REBUILD_ATTEMPTS=5


class RebuildPlanExhausted(PlanError):
    def __init__(self,reason,phase='rebuild plan'):
        super().__init__(
            f'The {phase} failed after {MAX_REBUILD_ATTEMPTS} attempts. '
            f'No source job was queued. Last blocker: {" ".join(str(reason).split())[:260]}')



def _identity(request):
    return [request['id'],request['project'],request['chat_id'],sha(request['prompt'])]


def _path(state,request):
    return Path(state)/'sentinel-rebuild-plans'/f"request-{int(request['id'])}.json"


def _canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'))


def _parse(answer,original):
    body=answer.strip()
    if body.startswith('```json\n') and body.endswith('\n```'):
        body=body[8:-4].strip()
    if len(body)>3000:raise PlanError('Sentinel roadmap is too large for a whole-plan review')
    if body.startswith(('{','[')):
        try:plan=strict_json(body)
        except (ValueError,TypeError) as err:raise PlanError('JSON roadmap contains invalid or extra text') from err
    else:
        rows=[]
        for line in body.splitlines():
            columns=[field.strip() for field in line.split('|')]
            if len(columns)!=3:
                raise PlanError('Return only milestone rows: each row must have exactly three pipe-delimited fields')
            rows.append(dict(zip(('requirement','deliverable','verify'),columns)))
        plan={'milestones':rows}
    rows=plan.get('milestones') if isinstance(plan,dict) and set(plan)=={'milestones'} else None
    if not isinstance(rows,list) or not 2<=len(rows)<=10:
        raise PlanError('The JANUS plan must distinguish the first source pass from later deliverables')
    outcomes=set()
    for row in rows:
        if not isinstance(row,dict) or set(row)!={'requirement','deliverable','verify'}:
            raise PlanError('Every milestone must name its owner requirement, deliverable, and completion check')
        for k,limit in (('requirement',180),('deliverable',180),('verify',140)):
            if not isinstance(row[k],str) or not row[k].strip() or len(row[k])>limit:
                raise PlanError('The JANUS plan gave incomplete milestone evidence')
        if row['requirement'] not in original:
            raise PlanError('The JANUS plan cites text not in the exact owner brief')
        if row['deliverable'].casefold()=='concrete outcome' or row['verify'].casefold()=='observable completion check':
            raise PlanError('Replace template labels with actual work and a concrete check')
        outcome=row['deliverable'].strip().casefold()
        if outcome in outcomes:raise PlanError('The JANUS plan repeats a deliverable')
        outcomes.add(outcome)
    if len(_canonical(plan))>2100:raise PlanError('Condense the roadmap so Sentinel can review it as a whole')
    return plan


def _narrative(answer,original):
    """Keep the complete model-authored prose, never a fabricated milestone list."""
    if not isinstance(answer,str):raise PlanError('JANUS did not return a plan')
    body=answer.strip()
    if not 100<=len(body)<=2100 or body.startswith(('{','[','```')):
        raise PlanError('Write a concise plan in your own words, not a template')
    if re.search(r'(?:\|\s*){3,}',body):
        raise PlanError('The plan repeated separators instead of describing work')
    lines=[line.strip() for line in body.splitlines() if line.strip()]
    unique={re.sub(r'^\s*(?:[-*]+|\d+[.)])\s*','',line).casefold() for line in lines}
    if len(lines)>max(3,len(unique)*2):
        raise PlanError('The plan repeated itself instead of describing work')
    if lines and all(line.strip('“”"') in original for line in lines):
        raise PlanError('The plan only quoted the owner instead of proposing work')
    return {'narrative':body}


def _stored_plan(plan,raw,original):
    if isinstance(plan,dict) and set(plan)=={'narrative'}:
        result=_narrative(raw,original)
        if result!=plan:raise PlanError('Saved narrative differs from the JANUS proposal')
        return result
    checked=_parse(_canonical(plan),original)
    if _parse(raw,original)!=checked:
        raise PlanError('Saved structured plan differs from the JANUS proposal')
    return checked


def load(state,request,*,optional=False):
    path=_path(state,request)
    try:
        from .github_self_workspace import linked
        if linked(path.parent) or linked(path):raise ValueError('Linked Sentinel roadmap')
        with path.open(encoding='utf-8') as file:raw=file.read(12001)
        if len(raw)>12000:raise ValueError('Oversized Sentinel roadmap')
        saved=strict_json(raw)
        plan=_stored_plan(saved['plan'],saved['janus_proposal'],request['prompt'])
        if (saved['identity']!=_identity(request) or saved['original']!=request['prompt']
                or saved['plan_sha']!=sha(plan.get('narrative') or _canonical(plan))
                or saved['review']['accepted'] is not True or saved['review']['verified'] is not False
                or saved['review']['original_sha']!=sha(request['prompt'])
                or saved['review']['proposal_sha']!=saved['plan_sha']):
            raise ValueError('Roadmap is not bound to this exact owner brief')
        return plan
    except FileNotFoundError:
        if optional:return None
        raise PlanError('The original Sentinel roadmap is missing; no source job was started')
    except (OSError,ValueError,KeyError,TypeError) as error:
        raise PlanError('The saved Sentinel roadmap could not be verified') from error


def create(state,request,ask,review,*,evidence='',cancelled=lambda:False,stage=lambda _:None):
    """Consult the team; store the exact original brief and JANUS plan under Sentinel's review."""
    prior=load(state,request,optional=True)
    if prior is not None:return prior
    original=request['prompt']
    if len(original)>MAX_BRIEF:raise PlanError('This rebuild brief needs indexed specification planning')
    exact='\nEXACT SAVED OWNER BRIEF AND SOURCE SCOPE:\n'+original
    observed='\nRead-only workspace inventory (not proof):\n'+evidence[:400] if evidence else ''
    session=f"sentinel-rebuild-{request['id']}-{sha(original)[:12]}"
    if cancelled():raise PlanError('Planning stopped')
    stage('JANUS is consulting Granite about the rebuild')
    advice=ask('implementation',session+'-granite',
        'Suggest a concrete source investigation and implementation order, and checks for all requested outcomes. '
        'Identify missing evidence; do not invent any paths or completed work.'+exact+observed,240)
    advice=advice.strip()[:450] if isinstance(advice,str) else ''
    feedback=''
    for attempt in range(MAX_REBUILD_ATTEMPTS):
        if cancelled():raise PlanError('Sentinel planning stopped')
        stage(f'Rebuild plan attempt {attempt+1}/{MAX_REBUILD_ATTEMPTS}: JANUS is drafting the plan')
        packet=(
            'JANUS, write your own short plain-language plan for this rebuild. Explain what you would '
            'inspect first, what you would change for each requested outcome, and how you would test '
            'the result and verify the deliverables. Name the existing destination. Work has not started. '
            'Do not restate the request; propose concrete work. Do not assume team suggestions are facts. '
            'Use under 220 words. Sentinel will independently check your whole plan.'+exact+observed+
            '\nOPTIONAL TEAM SUGGESTIONS (unverified):\n'+advice+feedback)
        answer=ask('janus',session+f'-plan-{attempt}',packet,440)
        if cancelled():raise PlanError('Sentinel planning stopped')
        try:
            plan=_narrative(answer,original)
            proposal=plan['narrative']
            stage(f'Rebuild plan attempt {attempt+1}/{MAX_REBUILD_ATTEMPTS}: Sentinel is checking the plan against the original brief')
            receipt=review(proposal,'Full rebuild coverage and dependency order, not one file')
            if (receipt.get('accepted') is not True or receipt.get('verified') is not False
                    or receipt.get('original_sha')!=sha(original) or receipt.get('proposal_sha')!=sha(proposal)):
                raise PlanError('Missing original-bound whole-plan verdict')
        except (ValueError,TypeError,AttributeError) as error:
            if cancelled():raise PlanError('Sentinel planning stopped')
            if attempt+1==MAX_REBUILD_ATTEMPTS:
                raise RebuildPlanExhausted(error) from error
            feedback='\nCorrection required: '+str(error)[:360]
            stage(f'Rebuild plan attempt {attempt+1}/{MAX_REBUILD_ATTEMPTS} did not pass. Retrying: '+str(error).splitlines()[0][:150])
            continue
        if cancelled():raise PlanError('Sentinel planning stopped')
        saved={'identity':_identity(request),'original':original,'janus_proposal':answer,'plan':plan,
               'plan_sha':sha(proposal),'review':receipt,'granite_advice':advice}
        path=_path(state,request)
        path.parent.mkdir(exist_ok=True)
        if path.exists():return load(state,request)
        from .github_self_workspace import linked
        def intact():
            if linked(path.parent) or linked(path) or cancelled() or path.exists():
                raise PlanError('Sentinel roadmap changed or stopped before saving')
        intact()
        atomic_bytes(path,_canonical(saved).encode('utf-8'),intact)
        return plan


def context(plan,budget=1150):
    if not plan:return ''
    # Keep every milestone addressable; detailed checks remain in the saved
    # roadmap. Include the first milestone's verification when budget allows.
    if 'narrative' in plan:
        header="\nSENTINEL'S SAVED JANUS PLAN (proposed work, not evidence of completion):\n"
        return header+plan['narrative'] if len(header)+len(plan['narrative'])<=budget else (
            header+plan['narrative'][:max(0,budget-len(header)-49)]+"\n[Full plan remains saved for Sentinel review.]")
    rows=plan['milestones']
    header='\nSENTINEL\'S SAVED REBUILD ROADMAP (not execution or completion evidence):\n'
    width=max(1,(budget-len(header)-len(rows)*6)//len(rows))
    text=header+'\n'.join(f"{i}. {row['deliverable'][:width]}" for i,row in enumerate(rows,start=1))
    first='\nFirst milestone completion check: '+rows[0]['verify']
    return text+first if len(text)+len(first)<=budget else text

def file_plan_evidence(steps,budget):
    """A rebuild cannot queue an audit-only plan as its implementation."""
    editable={'.py','.js','.mjs','.html','.css','.ps1','.iss','.cmd','.cs','.go','.rs'}
    if not any(Path(row['path']).suffix.casefold() in editable and
               'tests' not in Path(row['path']).parts and
               not Path(row['path']).name.startswith('test_') for row in steps):
        raise PlanError('This plan stops at analysis. Retain useful audit work and add exact implementation files for the remaining source outcomes.')
    if budget<300:raise PlanError('The whole file plan needs more review context; split the work into indexed milestones')
    names=sum(len(row['path'])+8 for row in steps)
    room=min(130,(budget-names)//len(steps))
    if room<22:raise PlanError('The complete file plan needs indexed milestone review; no partial rebuild queued')
    return '\n'.join(f"{i}. {row['path']}: {row['description'][:room]}" for i,row in enumerate(steps,1))
