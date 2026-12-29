"""Independent checks for a direct model’s bounded project plan, with repair feedback."""
import json
import re

from .formula_build import unique_mapping

TASK_LABEL=re.compile(r'[a-z][a-z0-9_-]{0,39}\Z')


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
    if draft == 'model':
        return bundle,tasks,tuple(required),None
    if type(draft) is not list or any(type(t) is not str or not TASK_LABEL.fullmatch(t) for t in draft) or len(draft)>24:
        raise ValueError('A draft must be “model” or a bounded list of task IDs')
    return bundle,tasks,tuple(required),tuple(draft)


def missing(draft,tasks,required):
    defects=[]
    if len(set(draft))!=len(draft):
        defects.append('The draft repeats a task')
    surplus=sorted(set(draft)-tasks.keys())
    if surplus:
        defects.append('Task is not approved: '+', '.join(surplus))
    closed=set(required_order(tasks,required))
    unrequested=sorted((set(draft)&tasks.keys())-closed)
    if unrequested:
        defects.append('Task is not needed for the requested result: '+', '.join(unrequested))
    absent=sorted(set(required)-set(draft))
    if absent:
        defects.append('Required task missing: '+', '.join(absent))
    for label in draft:
        if label in tasks:
            unmet=sorted(set(tasks[label][2])-set(draft))
            if unmet:
                defects.append('Dependency of '+label+' missing: '+', '.join(unmet))
    return '; '.join(defects)


def required_order(tasks,required):
    output=[]
    seen=set()
    active=set()
    def visit(name):
        if name in seen:
            return
        if name in active:
            raise ValueError('The approved tasks have a cyclic dependency')
        active.add(name)
        for parent in tasks[name][2]:
            visit(parent)
        active.remove(name)
        seen.add(name)
        output.append(name)
    for entry in required:
        visit(entry)
    return tuple(output)


def model_candidate(model,instruction,inference_lock):
    options={'system':'Return only the list of local task IDs.','max_tokens':150}
    if inference_lock is None:
        raw=model.answer((),instruction,**options)
    else:
        with inference_lock:
            raw=model.answer((),instruction,**options)
    try:
        if not isinstance(raw,str) or len(raw)>2400:
            raise ValueError('Invalid model response')
        fence=re.fullmatch(r'```(?:json)?\s*(\[.*?\])\s*```',raw.strip(),re.I|re.S)
        offered=json.loads(fence[1] if fence else raw)
        if type(offered) is not list or len(offered)>24 or any(
                type(x) is not str or not TASK_LABEL.fullmatch(x) for x in offered):
            raise ValueError('Invalid draft')
        return tuple(offered),''
    except (TypeError,ValueError,RecursionError):
        return (), 'The planning model did not return a valid JSON task list'


def verify_or_revise(tasks,required,draft,model=None,*,progress=lambda _:None,inference_lock=None):
    baseline=required_order(tasks,required)
    cause=''
    parse_error=''
    if draft is None:
        if model is None:
            raise ValueError('An initial model draft was requested but no local planning model is configured')
        # The model sees typed operation names and dependencies, not absolute
        # paths, credentials or file contents. Its output never authorizes work.
        offered={label:{'kind':entry[0],'after':entry[2]} for label,entry in tasks.items()}
        progress('Drafting the initial local plan; no child has been queued.')
        draft,parse_error=model_candidate(model,
            'Draft a local plan as one JSON array of task IDs. Include the requested targets and every '
            'transitive prerequisite, but nothing else. Requested targets: '+json.dumps(required)+
            '. Available task metadata: '+json.dumps(offered)+'.',inference_lock)
    attempted={tuple(draft)}
    for attempt in range(1,6):
        error='; '.join(x for x in (parse_error,missing(draft,tasks,required)) if x)
        if not error:
            progress(f'Plan {attempt} checked: all required tasks and dependencies are present.')
            # Canonical dependency order, not the model's proposed execution order.
            return {label:tasks[label] for label in baseline}
        if not cause:
            cause=error
        progress(f'Plan {attempt} rejected: {error}')
        if model is None:
            raise ValueError(error+'; no local planning model is configured to revise the draft')
        if attempt==5:
            raise ValueError('Five plan checks failed. First: '+cause+'. Last: '+error)
        choices={label:{'kind':tasks[label][0],'after':tasks[label][2]} for label in baseline}
        instruction=('Repair the project plan. The verified dependency calculation requires these IDs in this order: '
            +json.dumps(baseline)+'. Include exactly those IDs in the array. '
            'Return one JSON array, without prose or paths. The host checks every requirement separately. '
            'Approved tasks: '+json.dumps(choices)+'. Concrete rejection of the prior attempt: '+error+'. '
            'Now return the repaired JSON array.')
        if attempt>1:
            # Make the model look at a new representation rather than ask the same question again.
            repair_steps=(
                'Reconstruct the minimum plan from the required dependency order. Do not edit the rejected list.',
                'Start with its missing prerequisites, then put each required dependent directly after them.',
                'Use the verified minimum array as the proposed plan. Do not add optional tasks this time.',
            )
            instruction=(repair_steps[attempt-2]+' Keep to a single JSON array. Check number '
                         +str(attempt+1)+' of five. The checked minimum is '+json.dumps(baseline)
                         +'. Last verified rejection: '+error+'. Approved task metadata: '+json.dumps(choices)+'.')
            progress(f'Preparing plan {attempt+1} using a different repair approach.')
        candidate,parse_error=model_candidate(model,instruction,inference_lock)
        if candidate in attempted:
            progress('The model repeated a rejected candidate; no work was dispatched.')
        attempted.add(candidate)
        draft=candidate
    raise AssertionError('Plan verification did not terminate')
