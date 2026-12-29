"""Let the resident producer choose useful work from exact host-ready options."""
import json
from .agent_contract import canonical_sha
from .reasoning_council import sha
from .structured_source import strict_json

MAX_OPTIONS=6

def choose(client,job,original,amendments,candidates,*,stopped):
    """One bounded role-native decision; no new task, grant or dependency.

    No inference for a singleton. A malformed preference uses the existing
    deterministic ready rank; cancellation NEVER becomes a fallback.
    The caller must revalidate the exact selected node before assignment.
    """
    options=candidates[:MAX_OPTIONS]
    if not options or stopped():return None
    if len(options)==1:return {'step_id':options[0]['id'],'reason':'Only eligible ready stage','origin':'host_ready'}
    allowed={s['id'] for s in options}
    scope=canonical_sha([job['id'],job['approval_key'],sha(original),amendments,
                          [{k:s[k] for k in ('id','path','description','state')} for s in options]])
    # Exact original excerpts are context, not a replacement of the full
    # master, which the normal production and independent review still bind.
    prompt=('Choose YOUR next useful software assignment from these already approved dependency-ready stages. '
            'Consider actual integration, what other workers may need and avoiding wasted work. '
            'All listed stages are equally authorized. Never invent a task, alter requirements, or claim completion. '
            'Return ONLY JSON {"step_id":integer,"reason":"specific reason, max 160 characters"}. '
            'The host rechecks readiness and Sentinel still reviews actual work.\n'
            'Original specification SHA: '+sha(original)+'\nOriginal beginning (verbatim): '+original[:1200]+
            '\nCurrent approved job scope: '+str(job['prompt'])[:900]+
            '\nAmendment history SHA: '+canonical_sha(amendments)+
            '\nReady stages in host dependency-impact order: '+json.dumps(
                [{'step_id':s['id'],'path':s['path'],'description':s['description'][:300]} for s in options],ensure_ascii=False))
    advice=options[0].get('graph_plan')
    if (isinstance(advice,dict) and advice.get('authority') is False
            and isinstance(advice.get('order'),list)
            and all(type(i) is int for i in advice['order'])
            and advice['order'] and advice['order'][0] in allowed):
        prompt+='\nIndependently replayed conditional dependency plan (stage IDs, not execution or completion): '+json.dumps(advice['order'])+'. Use as advisory ordering only.'
    if amendments:prompt+='\nLatest recorded amendment (excerpt): '+json.dumps(amendments[-1],ensure_ascii=False)[:600]
    decision=None
    try:
        raw=client.chat_as('implementation','ready-selection-'+scope[:48],prompt,max_tokens=160)
        if isinstance(raw,str) and len(raw)<=500:
            data=strict_json(raw.strip())
            if (isinstance(data,dict) and set(data)=={'step_id','reason'} and type(data['step_id']) is int
                    and data['step_id'] in allowed and isinstance(data['reason'],str) and 1<=len(data['reason'].strip())<=160
                    and all(ord(c)>=32 for c in data['reason'])):
                decision={'step_id':data['step_id'],'reason':data['reason'].strip(),'origin':'implementation'}
    except (ValueError,TypeError,RuntimeError,OSError):pass
    if stopped():return None
    return decision or {'step_id':options[0]['id'],'reason':'No valid model preference; existing ready rank','origin':'host_ready'}


def selection_receipt(attempt,contract,choice):
    """A preference bound to an admitted assignment, not execution authority."""
    if (not isinstance(choice,dict) or set(choice)!={'step_id','reason','origin'}
        or type(choice['step_id']) is not int or choice['step_id']!=contract['step_id']
        or choice['origin'] not in ('implementation','host_ready')
        or not isinstance(choice['reason'],str) or not 1<=len(choice['reason'].strip())<=160
        or any(ord(c)<32 for c in choice['reason'])):
        raise ValueError('Invalid worker selection for admitted stage')
    return {'attempt':attempt,'contract_sha':canonical_sha(contract),'choice':dict(choice),
            'authority':False,'verified':False}


def history(job_db,bound,steps):
    """Read only the actual admitted assignment history for this exact task."""
    from pathlib import Path
    from contextlib import closing
    from .memory_duty import reader
    from .task_graph import same_workspace
    path=Path(job_db).parent/'task-graph.sqlite3'
    if not path.is_file():return []
    with closing(reader(path,timeout=.15)) as db:
        db.execute('BEGIN')
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='worker_selection_v62'").fetchone():
            return []
        rows=db.execute("""SELECT w.*,a.contract,a.contract_sha AS assignment_sha,
            a.job_id,a.step_id,a.state AS assignment_state
            FROM worker_selection_v62 w JOIN project_assignments_v43 a ON a.attempt=w.attempt
            WHERE a.job_id=? ORDER BY w.rowid DESC""",(bound['job_id'],)).fetchall()
        result=[]
        for row in rows:
            contract=json.loads(row['contract']);receipt=json.loads(row['receipt'])
            step=next((s for s in steps if s['id']==row['step_id']),None)
            if (canonical_sha(contract)!=row['assignment_sha']
                or canonical_sha(receipt)!=row['receipt_sha']
                or receipt!=selection_receipt(row['attempt'],contract,receipt['choice'])
                or contract['job_id']!=bound['job_id'] or contract['step_id']!=row['step_id']
                or contract['approval_key']!=bound['approval_key'] or contract['chat_id']!=bound['chat_id']
                or contract['original_sha256']!=bound['spec_sha']
                or not same_workspace(contract['project'],bound['project'])
                or not step or contract['path']!=step['path']
                or contract['description_sha256']!=sha(step['description'])):
                raise ValueError('Worker selection history does not match approved task')
            result.append({**receipt,'path':step['path'],'assignment_state':row['assignment_state'],
                           'observed_step_state':step['state']})
        return result


def history_context(decisions,budget=600):
    if not decisions:return ''
    result='\nAdmitted worker task choices (preferences, not proof of success):\n'
    for item in decisions:
        c=item['choice']
        line=(item['path']+' | '+c['origin']+' | '+item['assignment_state']+
              ' | observed step '+item['observed_step_state']+' | reason: '+c['reason']+'\n')
        if len(result)+len(line)>budget:break
        result+=line
    return result
