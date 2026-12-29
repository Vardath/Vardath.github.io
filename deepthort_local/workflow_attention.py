"""Role-owned live project attention, not a serial plan/review pipeline.

Reads the existing approved jobs, steps and independently checked Memory
findings. Each direct model role independently chooses an unfinished
attention opportunity. A stable scope/progress key and bounded receipts
prevent chatter. No result authorizes work; existing grants remain mandatory.
"""
from contextlib import closing
from pathlib import Path
import json
import sqlite3
import time
from .memory_duty import reader,live_scope,signature,DUTY_STATES,observe_memory_duties
from .agent_contract import canonical_sha
from .structured_source import strict_json

ROLES=('janus','sentinel')
TTL=900
MAX_RESULTS=256
ATTENTION_PREFIX='COBBLE_DIRECT_ROLE_ATTENTION\n'

def attention_schema():
    return json.dumps({'type':'object','properties':{'kind':{'enum':['none','advice']},
      'finding':{'type':'string','maxLength':220},'guidance':{'type':'string','maxLength':320}},
      'required':['kind','finding','guidance'],'additionalProperties':False},separators=(',',':'))


def parse(answer):
    data=strict_json(answer.strip())
    if not isinstance(data,dict) or set(data)!={'kind','finding','guidance'} or data['kind'] not in ('none','advice'):
        raise ValueError('Invalid independent attention response')
    for k,cap in (('finding',220),('guidance',320)):
        if not isinstance(data[k],str) or len(data[k])>cap or any(ord(c)<32 for c in data[k]):
            raise ValueError('Invalid attention finding')
    if data['kind']=='none':
        if data['finding'] or data['guidance']:raise ValueError('No finding must be empty')
    elif not data['finding'].strip() or not data['guidance'].strip():raise ValueError('Missing specific advice')
    return data

def _instruction_lineage(job_db,bound):
    """Recover authoritative instructions from the existing conversation ledger.

    Validate the complete revision chain, including intermediate request identities.
    Historical requests may have been superseded; their text remains immutable.
    """
    from .specification_amendments import sha,revision_matches
    with closing(reader(Path(job_db).parent/'conversations.sqlite3',timeout=.15)) as db:
        db.execute('BEGIN')
        request=db.execute("SELECT * FROM conversation_requests WHERE id=?",(bound['request_id'],)).fetchone()
        if not request or (request['project'],request['chat_id'],request['prompt'])!=(bound['project'],bound['chat_id'],bound['original']):
            raise ValueError('Current instruction binding changed')
        revision=db.execute("SELECT * FROM specification_amendments WHERE request_id=?",(request['id'],)).fetchone()
        if not revision:
            return {'root':request['prompt'],'history':[]}
        root=db.execute("SELECT * FROM conversation_requests WHERE id=?",(revision['root_request_id'],)).fetchone()
        if not root or (root['project'],root['chat_id'],root['mode'])!=(bound['project'],bound['chat_id'],'draft_plan'):
            raise ValueError('Original instruction binding changed')
        history=[dict(r) for r in db.execute("""SELECT * FROM specification_amendments
            WHERE root_request_id=? AND ordinal<=? ORDER BY ordinal""",(root['id'],revision['ordinal']))]
        parent=root['id']; amendments=[]
        for n,row in enumerate(history,1):
            effective=db.execute("SELECT * FROM conversation_requests WHERE id=?",(row['request_id'],)).fetchone()
            amendments.append(row['amendment'])
            if (not effective or (effective['project'],effective['chat_id'],effective['mode'])!=(bound['project'],bound['chat_id'],'draft_plan')
                or row['ordinal']!=n or row['parent_request_id']!=parent or row['request_id']<=parent
                or row['original_sha256']!=sha(root['prompt']) or row['amendment_sha256']!=sha(row['amendment'])
                or row['effective_sha256']!=sha(effective['prompt'])
                or not revision_matches(effective['prompt'],root['prompt'],amendments)):
                raise ValueError('Instruction amendment lineage is inconsistent')
            parent=row['request_id']
        if parent!=request['id'] or len(history)!=revision['ordinal']:
            raise ValueError('Instruction amendment lineage incomplete')
        return {'root':root['prompt'],'history':history}


def _accepted_corrections(db,job_id,job_db):
    """Read exact reviewed decisions from the existing authoritative job ledger.

    A consumed assignment records dispatch, not successful production or a
    changed user requirement. Invalid receipts are never model evidence.
    """
    from .corrective_coordination import checked_review,dispatch_outcome
    has_dispatch=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='corrective_dispatch_v63'").fetchone()
    rows=db.execute("""SELECT c.*,s.path AS step_path,s.state AS step_state,
        s.outcome AS step_outcome FROM corrective_assignments_v50 c
        JOIN job_steps s ON s.job_id=c.job_id AND s.id=c.step_id
        WHERE c.job_id=? AND c.state IN ('approved','queued','consumed')
        ORDER BY c.rowid DESC""",(job_id,)).fetchall()
    decisions=[]
    for row in rows:
        p=checked_review(row)
        v=json.loads(row['verdict'])
        outcome=None
        if row['state']=='consumed':
            dispatch=(db.execute("SELECT * FROM corrective_dispatch_v63 WHERE report_id=?",(row['report_id'],)).fetchone()
                      if has_dispatch else None)
            outcome=dispatch_outcome(job_db,row,dispatch)
        decisions.append({'report_id':p['report_id'],'contract_sha':p['contract_sha'],
            'step_id':p['step_id'],'path':row['step_path'],'proposal_sha':row['proposal_sha'],
            'verdict_sha':row['verdict_sha'],'proposal':p['decision'],'review':v['decision'],
            'state':row['state'],'observed_step_state':row['step_state'],
            'observed_outcome_sha':canonical_sha(row['step_outcome']),'retry_outcome':outcome,
            'authority':False,'verified':False})
    return decisions


def _correction_context(decisions,focus,budget=850):
    if not decisions:return ''
    header='\nReviewed implementation decisions (not user amendments or proof of success):\n'
    # Retain the newest decision first; prefer other decisions for this file.
    ranked=decisions[:1]+sorted(decisions[1:],key=lambda d:d['path'] not in focus)
    result=header
    for d in ranked:
        line=(d['path']+' | '+d['state']+' | observed step '+d['observed_step_state']+
              '\nJANUS reason: '+d['proposal']['reason']+'\nGuidance: '+d['proposal']['guidance']+
              '\nSentinel reason: '+d['review']['reason']+'\n')
        if d['retry_outcome'] is not None:
            line+='Exact retry observation: '+d['retry_outcome']['status']+'; runtime success not established.\n'
            test=d['retry_outcome'].get('project_test')
            if test:
                line+=('Historical project test of matching artifact: '+test['status']+
                       '; '+test['assurance']+'; exit '+str(test['exit_code'])+
                       '; correction-specific behavior not proven.\n')
        if len(result)+len(line)>budget:
            # The exact complete decisions remain in the ledger and are
            # bound by hash. Label any bounded context, never imply completeness.
            room=budget-len(result)-len(' [excerpt]\n')
            if room>120:result+=line[:room]+' [excerpt]\n'
            break
        result+=line
    return result if result!=header else ''


def _active_assignment(job_db,bound,steps):
    """Use the admitted producer contract, not a guessed next file."""
    from .task_graph import same_workspace
    from .reasoning_council import sha
    path=Path(job_db).parent/'task-graph.sqlite3'
    if not path.is_file():return None
    with closing(reader(path,timeout=.15)) as db:
        if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='project_assignments_v43'").fetchone():
            return None
        rows=db.execute("""SELECT a.*,g.state AS graph_state,g.plan_sha256 FROM project_assignments_v43 a
            JOIN graphs g ON g.job_id=a.job_id WHERE a.job_id=?
            AND a.state IN ('assigned','reviewed','committing')""",(bound['job_id'],)).fetchall()
    if not rows:return None
    if len(rows)!=1:raise ValueError('Ambiguous active production assignment')
    row=rows[0];contract=json.loads(row['contract'])
    step=next((s for s in steps if s['id']==row['step_id']),None)
    if (not step or row['graph_state']!='active' or canonical_sha(contract)!=row['contract_sha']
        or contract['graph_sha256']!=row['plan_sha256'] or contract['job_id']!=bound['job_id']
        or contract['step_id']!=step['id'] or contract['path']!=step['path']
        or contract['description_sha256']!=sha(step['description'])
        or contract['approval_key']!=bound['approval_key'] or contract['chat_id']!=bound['chat_id']
        or contract['original_sha256']!=bound['spec_sha'] or not same_workspace(contract['project'],bound['project'])):
        raise ValueError('Active production assignment identity changed')
    if step['state'] not in ('planned','proposed'):return None
    return {'attempt':row['attempt'],'step_id':step['id'],'contract_sha':row['contract_sha']}


def _scope(job_db,job_id):
    with closing(reader(job_db,timeout=.15)) as db:
        row=db.execute("SELECT id,approval_key,state FROM jobs WHERE id=? AND mode='build'",(job_id,)).fetchone()
        if not row or row['state'] not in DUTY_STATES:return None
        key=row['approval_key'] or '';parts=key.split(':')
        if len(parts)==4 and parts[0]=='milestone':
            request_id=int(parts[1])
        elif len(parts)==2 and parts[0]=='draft':
            with closing(reader(Path(job_db).parent/'conversations.sqlite3',timeout=.15)) as conv:
                draft=conv.execute("SELECT request_id FROM project_drafts WHERE id=?",(int(parts[1]),)).fetchone()
            if not draft:return None
            request_id=draft[0]
        else:return None
        rows=[dict(r) for r in db.execute("""SELECT id,path,description,state FROM job_steps
             WHERE job_id=? ORDER BY sequence LIMIT 25""",(job_id,))]
        corrections=_accepted_corrections(db,job_id,job_db)
    bound=live_scope(job_db,job_id,request_id,states=DUTY_STATES,timeout=.15)
    if not bound or bound['approval_key']!=key or not rows or len(rows)>24:return None
    lineage=_instruction_lineage(job_db,bound)
    from .worker_selection import history as selection_history
    selections=selection_history(job_db,bound,rows)
    from .test_execution_trace import live_observation
    named_tests=live_observation(job_db,bound)
    memory=observe_memory_duties(job_db,job_id=job_id,request_id=request_id)['reports']
    planned=[s for s in rows if s['state'] in ('planned','proposed')]
    assignment=_active_assignment(job_db,bound,rows) if row['state']=='running' else None
    if assignment:
        planned.sort(key=lambda s:s['id']!=assignment['step_id'])
    focus=(planned[0]['path']+': '+planned[0]['description'])[:500] if planned else 'Verification of approved project outputs'
    progress={'phase':'production' if row['state'] in ('queued','running') else row['state'],
              'steps':[{**s,'description':s['description'][:500]} for s in rows]}
    identity={'scope':{**signature(bound),'instruction_lineage_sha':canonical_sha(lineage),'correction_history_sha':canonical_sha(corrections),'selection_history_sha':canonical_sha(selections),'named_test_sha':canonical_sha(named_tests),'active_assignment_sha':canonical_sha(assignment),'memory_findings_sha':canonical_sha(memory)},'plan_sha':canonical_sha([{k:r[k] for k in ('id','path','description')} for r in rows]),
              'progress_sha':canonical_sha(rows),
              'phase':progress['phase'],'focus':focus}
    return {'key':canonical_sha(identity),'identity':identity,'bound':bound,'focus':focus,
            'upcoming':planned[:3],'progress':progress,'lineage':lineage,'corrections':corrections,'selections':selections,'named_tests':named_tests,'assignment':assignment,'memory_findings':memory}

def _safe_scope(job_db,job_id):
    try:return _scope(job_db,job_id)
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):return None

def _path(job_db):return Path(job_db).parent/'janus-counsel.sqlite3'

def ensure(db):
    db.execute("""CREATE TABLE IF NOT EXISTS workflow_attention_v59(
      role TEXT NOT NULL,work_key TEXT NOT NULL,job_id INTEGER NOT NULL,
      identity TEXT NOT NULL,result TEXT NOT NULL,receipt_sha TEXT NOT NULL,
      stamp REAL NOT NULL,PRIMARY KEY(role,work_key))""")

def _envelope(role,packet,result,stamp):
    return {'role':role,'key':packet['key'],'identity':packet['identity'],
            'result':result,'stamp':stamp,'authority':False,'verified':False}

def _recent(job_db,packet,clock=time.time):
    try:
        with closing(reader(_path(job_db),timeout=.05)) as db:
            rows=[dict(r) for r in db.execute("""SELECT * FROM workflow_attention_v59
              WHERE work_key=? ORDER BY stamp DESC""",(packet['key'],))]
        results=[]
        for row in rows:
            if row['role'] not in ROLES or not clock()-TTL<=row['stamp']<=clock():continue
            result=parse(row['result'])
            item=_envelope(row['role'],packet,result,row['stamp'])
            if row['job_id']!=packet['bound']['job_id'] or json.loads(row['identity'])!=packet['identity'] or canonical_sha(item)!=row['receipt_sha']:continue
            results.append(item)
        return results
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):return []

def choose(job_db,role):
    if role not in ROLES:raise ValueError('Unknown cognitive role')
    try:
        with closing(reader(job_db,timeout=.15)) as db:
            marks=','.join('?' for _ in DUTY_STATES)
            ids=[r[0] for r in db.execute(f"""SELECT id FROM jobs WHERE mode='build'
             AND approval_key IS NOT NULL AND state IN ({marks}) ORDER BY id LIMIT 32""",DUTY_STATES)]
        # One durable thought per role per stable progress state. Oldest
        # unfinished opportunity wins; no global shared turn or failure gate.
        for job_id in ids:
            packet=_safe_scope(job_db,job_id)
            if not packet:continue
            prior=_recent(job_db,packet)
            if any(r['role']==role for r in prior):continue
            return packet
    except (OSError,ValueError,sqlite3.Error):pass
    return None

def current(job_db,packet):
    fresh=_safe_scope(job_db,packet['bound']['job_id'])
    return bool(fresh and fresh['key']==packet['key'])

def evidence(job_db,packet,*,include_preparation=True):
    bound=packet['bound'];original=bound['original'];focus=packet['focus']
    lineage=packet['lineage']
    if len(original)>1400:
        from .recovery_council import select_source_section
        from .amendment_context import revision_context
        root=lineage['root']
        amendments=revision_context(original,lineage['history'],focus,max_chars=850)
        # Put authoritative corrections ahead of optional progress and memory
        # so the subsequent core revision's bounded excerpt retains them.
        if amendments:
            original=(amendments+'\nOriginal beginning (verbatim): '+root[:350]+
                      '\nRelevant original (verbatim): '+select_source_section(root,focus,400))
        else:
            original=('Original beginning (verbatim): '+root[:400]+'\nRelevant original (verbatim): '+
                      select_source_section(root,focus,900))
    memory=packet['memory_findings']
    peer=[{'role':r['role'],'result':r['result']} for r in _recent(job_db,packet) if r['result']['kind']=='advice']
    progress={'phase':packet['progress']['phase'],
              'saved':sum(s['state'] in ('saved','verified') for s in packet['progress']['steps']),
              'total':len(packet['progress']['steps']),
              'upcoming':[{**s,'description':s['description'][:300]} for s in packet['upcoming']]}
    preparation=''
    if include_preparation:
        from .technical_preparation import advice as preparation_advice
        preparation=preparation_advice(job_db,bound['job_id'],bound['original'],focus,600)
    from .worker_selection import history_context
    from .test_execution_trace import supervision_context
    return ('Original specification SHA: '+bound['spec_sha']+'\n'+original+
            supervision_context(packet.get('named_tests'),focus)+_correction_context(packet['corrections'],focus)+history_context(packet['selections'])+
            '\nObserved approved progress: '+json.dumps(progress,ensure_ascii=False)[:1300]+
            '\nRelevant historical Memory observations (not current tests): '+json.dumps(memory,ensure_ascii=False)[:650]+
            '\nIndependent peer findings (advisory): '+json.dumps(peer,ensure_ascii=False)[:500]+preparation)

def finish(job_db,role,packet,answer,*,clock=time.time):
    if role not in ROLES:raise ValueError('Unknown cognitive role')
    result=parse(answer)
    if not current(job_db,packet):return None
    item=_envelope(role,packet,result,clock())
    with closing(sqlite3.connect(_path(job_db),timeout=2)) as db,db:
        ensure(db)
        db.execute('BEGIN IMMEDIATE')
        db.execute("DELETE FROM workflow_attention_v59 WHERE stamp<?",(clock()-TTL,))
        added=db.execute("INSERT OR IGNORE INTO workflow_attention_v59 VALUES(?,?,?,?,?,?,?)",
            (role,packet['key'],packet['bound']['job_id'],json.dumps(packet['identity'],sort_keys=True),
             json.dumps(result,sort_keys=True),canonical_sha(item),item['stamp'])).rowcount
        if not added:return None
        db.execute("""DELETE FROM workflow_attention_v59 WHERE rowid IN
            (SELECT rowid FROM workflow_attention_v59 ORDER BY stamp DESC,rowid DESC LIMIT -1 OFFSET ?)""",(MAX_RESULTS,))
    return item if current(job_db,packet) else None

def pre_admission(job_db,packet):
    """Recover only the immediately preceding first-attempt preparation identity.

    The admitted target must have been the previous ordinary attention focus.
    Other history, requirements, progress and correction/test digests remain
    unchanged. A retry is not allowed to resurrect earlier preparation.
    """
    try:
        assignment=packet.get('assignment')
        if not assignment or packet['identity']['phase']!='production':return None
        planned=[s for s in packet['progress']['steps'] if s['state'] in ('planned','proposed')]
        if not planned or planned[0]['id']!=assignment['step_id']:return None
        path=Path(job_db).parent/'task-graph.sqlite3'
        with closing(reader(path,timeout=.05)) as db:
            rows=db.execute("""SELECT attempt,state,contract_sha FROM project_assignments_v43
                WHERE job_id=? AND step_id=?""",(packet['bound']['job_id'],assignment['step_id'])).fetchall()
        if (len(rows)!=1 or rows[0]['attempt']!=assignment['attempt']
            or rows[0]['contract_sha']!=assignment['contract_sha']
            or rows[0]['state'] not in ('assigned','reviewed')):return None
        # Only the selection receipt created with this admission may differ.
        selections=[s for s in packet['selections'] if s['attempt']!=assignment['attempt']]
        scope=dict(packet['identity']['scope'],active_assignment_sha=canonical_sha(None),
                   selection_history_sha=canonical_sha(selections))
        identity=dict(packet['identity'],scope=scope)
        return {**packet,'key':canonical_sha(identity),'identity':identity,
                'assignment':None,'selections':selections}
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):return None


def advice(job_db,job_id,original,focus,*,recipient='implementation',budget=640):
    """Read already produced role findings at a safe checkpoint, no inference."""
    if recipient not in ('implementation','janus','sentinel') or budget<100:return ''
    packet=_safe_scope(job_db,job_id)
    from .reasoning_council import sha
    if not packet or sha(original)!=packet['bound']['spec_sha']:return ''
    # Compare the exact full target, not an arbitrary matching truncated prefix.
    full=(packet['upcoming'][0]['path']+': '+packet['upcoming'][0]['description']
          if packet['upcoming'] else packet['focus'])
    if focus not in (packet['focus'],full):return ''
    focus=packet['focus']
    from .technical_preparation import advice as preparation_advice
    output=preparation_advice(job_db,job_id,original,focus,budget)
    items=_recent(job_db,packet)
    prior=pre_admission(job_db,packet)
    seen={item['role'] for item in items}
    if prior:
        items+=[item for item in _recent(job_db,prior) if item['role'] not in seen]
    for item in items:
        if item['role']==recipient or item['result']['kind']!='advice':continue
        label=' independent advisory finding' if item['key']==packet['key'] else ' pre-admission advisory finding'
        line='\n'+item['role'].upper()+label+' (not new authority or proof): '+item['result']['finding']+'; '+item['result']['guidance']
        if len(output)+len(line)<=budget:output+=line
    return output if current(job_db,packet) else ''

def fit_production_context(memory,supervision,peer,budget):
    """Keep independent advisory lines separate from governed memory syntax."""
    from .memory_governor import fit
    output=''
    # Reserve room for one complete eligible Memory record when possible.
    # Keep supervision ahead of peer advice in the remaining budget.
    reserved=len(fit(memory,budget,max_records=1))
    for block in (supervision,peer):
        for line in block.splitlines():
            if line and len(output)+len(line)+1<=budget-reserved:
                output+='\n'+line
    return output+fit(memory,max(0,budget-len(output)))


def refresh_production_context(observer,job_db,*,project,chat_id,original,focus,job_id,
                               budget,cancelled,recipient,include_supervision,peer):
    """Refresh read-only scoped findings at each actual production/review turn."""
    if budget<=0 or cancelled():return ''
    memory=observer.advice(project=project,chat_id=chat_id,original=original,focus=focus,
                           job_id=job_id,budget=budget,cancelled=cancelled,recipient=recipient)
    if cancelled():return ''
    supervision=advice(job_db,job_id,original,focus,recipient='sentinel',budget=min(600,budget)) if include_supervision else ''
    peer_text=peer()
    if cancelled():return ''
    return fit_production_context(memory,supervision,peer_text,budget)


def recovery_context(job_db,job_id,original,*,budget=600):
    """Deliver observed failure context and already-completed independent advice.

    The normal repair claim changes waiting_repair to running. Reconstruct
    that exact preceding attention key only if every other identity field
    (including source/test evidence, instructions and progress) still matches.
    This is a read-only advisory handoff, not a new repair authority.
    """
    from .reasoning_council import sha
    from .test_execution_trace import supervision_context
    if budget<160:return ''
    packet=_safe_scope(job_db,job_id)
    if (not packet or packet['bound']['spec_sha']!=sha(original)
        or packet['identity']['phase'] not in ('production','waiting_repair')
        or packet['upcoming']):return ''
    previous=dict(packet,identity=dict(packet['identity'],phase='waiting_repair'))
    previous['key']=canonical_sha(previous['identity'])
    items=_recent(job_db,packet)
    if previous['key']!=packet['key']:items+=_recent(job_db,previous)
    header='\nScoped recovery evidence and independent advice (not new authority or proof):\n'
    out=header
    obs=packet.get('named_tests')
    if obs:
        text=supervision_context(obs,packet['focus'],budget=min(280,budget-len(out)))
        if len(out)+len(text)<=budget:out+=text
    seen=set()
    for item in sorted(items,key=lambda x:(x['role']!='sentinel',-x['stamp'])):
        if item['role'] in seen or item['result']['kind']!='advice':continue
        line=item['role'].upper()+': '+item['result']['finding']+'; '+item['result']['guidance']+'\n'
        if len(out)+len(line)>budget:
            # Prefer the complete actionable guidance over a clipped finding.
            line=('Planner' if item['role']=='janus' else 'Reviewer')+' guidance: '+item['result']['guidance']+'\n'
        if len(out)+len(line)<=budget:
            out+=line;seen.add(item['role'])
    if len(out)==len(header) or not current(job_db,packet):return ''
    return out


def run_once(job_db,role,counsel,stopped):
    """Called only from a direct role background thread."""
    if stopped():return None
    packet=choose(job_db,role)
    if not packet or stopped():return None
    answer=counsel.request(society=role,goal=packet['focus'],
        problem=('Guard the exact original user instructions and subsequent explicit amendments; detect drift, contradictions and omissions, and identify a precise corrective action.' if role=='sentinel' else
                 'Independently anticipate the next useful action or material risk in this active approved project.'),
        evidence=evidence(job_db,packet),initiative=True)
    if not answer or stopped():return None
    try:return finish(job_db,role,packet,answer)
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):return None
