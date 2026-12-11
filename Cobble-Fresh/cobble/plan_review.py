"""Independent checks for a direct model’s bounded project plan, with repair feedback."""
import json

from .formula_build import unique_mapping


def read_commission(raw,parse_plan):
    envelope=json.loads(raw,object_pairs_hook=unique_mapping)
    if type(envelope) is not dict or set(envelope)!={'bundle','approved_tasks','required','draft'}:
        raise ValueError('A commissioning file needs bundle, approved_tasks, required, and draft')
    normalized={'bundle':envelope['bundle'],'tasks':envelope['approved_tasks']}
    bundle,tasks=parse_plan(json.dumps(normalized).encode())
    required=envelope['required']
    draft=envelope['draft']
    if (type(required) is not list or not required or any(type(t) is not str or t not in tasks for t in required) or
            len(set(required))!=len(required)):
        raise ValueError('Required tasks must be distinct approved tasks')
    if type(draft) is not list or any(type(t) is not str for t in draft) or len(draft)>24:
        raise ValueError('A draft must be a bounded list of task IDs')
    return bundle,tasks,tuple(required),tuple(draft)


def missing(draft,tasks,required):
    defects=[]
    if len(set(draft))!=len(draft):
        defects.append('The draft repeats a task')
    surplus=sorted(set(draft)-tasks.keys())
    if surplus:
        defects.append('Task is not approved: '+', '.join(surplus))
    absent=sorted(set(required)-set(draft))
    if absent:
        defects.append('Required task missing: '+', '.join(absent))
    for label in draft:
        if label in tasks:
            unmet=sorted(set(tasks[label][2])-set(draft))
            if unmet:
                defects.append('Dependency of '+label+' missing: '+', '.join(unmet))
    return '; '.join(defects)


def verify_or_revise(tasks,required,draft,model=None,*,progress=lambda _:None,inference_lock=None):
    attempted=set()
    cause=''
    for attempt in range(1,6):
        error=missing(draft,tasks,required)
        if not error:
            progress(f'Plan {attempt} checked: all required tasks and dependencies are present.')
            return {label:tasks[label] for label in draft}
        if not cause:
            cause=error
        progress(f'Plan {attempt} rejected: {error}')
        if model is None:
            raise ValueError(error+'; no local planning model is configured to revise the draft')
        if attempt==5:
            raise ValueError('Five plan checks failed. First: '+cause+'. Last: '+error)
        old=json.dumps(list(draft))
        choices={label:{'kind':entry[0],'after':entry[2]} for label,entry in tasks.items()}
        instruction=('Repair this project plan. The host, not the model, decides which proposal is valid. '
            'Output only a JSON list of known IDs. Include every required ID and every dependency they need. '
            'No paths, commands, prose, or invented IDs. '
            'Approved IDs and dependencies: '+json.dumps(choices)+'; required IDs: '+json.dumps(required)+
            '; rejected draft: '+old+'; concrete rejection: '+error)
        if inference_lock is None:
            raw=model.answer((),instruction,system='Return only the inclusive list of verified task IDs.',max_tokens=150)
        else:
            with inference_lock:
                raw=model.answer((),instruction,system='Return only the inclusive list of verified task IDs.',max_tokens=150)
        try:
            offered=json.loads(raw)
            if type(offered) is not list or len(offered)>24 or any(type(x) is not str or len(x)>40 for x in offered):
                raise ValueError('Invalid draft')
            candidate=tuple(offered)
        except (TypeError,ValueError,RecursionError):
            candidate=()
        if candidate in attempted:
            progress('The model repeated a rejected candidate; no work was dispatched.')
        attempted.add(candidate)
        draft=candidate
    raise AssertionError('Plan verification did not terminate')
