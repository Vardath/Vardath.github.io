"""Evidence-driven, inert self-development beyond the fixed V70 detector.

Repeated application faults are hypotheses, not confirmed defects. The
existing self-development ledger holds independent Memory, JANUS, Granite
and Sentinel work. Generated logic is never imported or executed here.
"""
import ast
from collections import Counter
from contextlib import closing
import hashlib
import json
from pathlib import Path
import sqlite3
import time
from urllib.error import HTTPError,URLError
from .triad_errors import WorkerFailure,http_failure
from .agent_contract import canonical_sha
from .structured_source import strict_json
from .workspace import safe_target
from .memory_governor import parse_selection
from .self_development import _ensure,_load,_save

# Host-owned observation mapping: no log/model-supplied filesystem paths.
EVENTS={
    'technical_preparation_deferred':'deepthort_local/technical_preparation.py',
    'gemma_preparation_deferred':'deepthort_local/gemma_preparation.py',
    'memory_conversation_failed':'deepthort_local/conversation_memory.py',
}
ERRORS=frozenset(('ValueError','TypeError','KeyError','AttributeError','IndexError'))
MAX_LOG=256000
MAX_SOURCE=32000
MAX_FUNCTION=3500
PLAN_PREFIX='COBBLE_SELF_INVESTIGATION_PLAN\n'
REVIEW_PREFIX='COBBLE_SELF_INVESTIGATION_REVIEW\n'
CANDIDATE_PREFIX='COBBLE_SELF_INVESTIGATION_CANDIDATE\n'
MAX_FIXED_REPAIR_ATTEMPTS=5

def same_failed_logic(history):
    if len(history)<2:return False
    latest=history[-1].get('logic_sha',history[-1].get('sha'))
    return any(h.get('status','failed') in ('failed','unsupported') and h.get('logic_sha',h.get('sha'))==latest for h in history[:-1])


def failed_witnesses(prior,outcome):
    failed=list(prior.get('fixed_repair_failed_cases',[]))
    for witness in outcome.get('failed_cases',[]):
        if witness not in failed:failed.append(witness)
    return failed[-32:]

def plan_schema():
    return json.dumps({'type':'object','properties':{'action':{'enum':['investigate','none']},
                       'function':{'type':'string','maxLength':100},'reason':{'type':'string','maxLength':300},
                       'test':{'type':'string','maxLength':300}},'required':['action','function','reason','test'],
                       'additionalProperties':False},separators=(',',':'))

def candidate_schema():
    return json.dumps({'type':'object','properties':{'function_source':{'type':'string','minLength':1,'maxLength':MAX_FUNCTION}},
                       'required':['function_source'],'additionalProperties':False},separators=(',',':'))


def review_schema():
    return json.dumps({'type':'object','properties':{'accepted':{'type':'boolean'},'candidate_sha':{'type':'string'},
                       'reason':{'type':'string','minLength':1,'maxLength':300}},
                       'required':['accepted','candidate_sha','reason'],'additionalProperties':False},separators=(',',':'))


def sha(text):return hashlib.sha256(text.encode('utf-8')).hexdigest()

def _source(root,target):
    path=safe_target(root,target,must_exist=True)
    if path.stat().st_size>MAX_SOURCE:raise ValueError('Self-development source exceeds bound')
    return path.read_bytes().decode('utf-8')

def _functions(source):
    return {node.name:node for node in ast.parse(source).body
            if isinstance(node,ast.FunctionDef) and not node.decorator_list
            and len(ast.get_source_segment(source,node) or '')<=MAX_FUNCTION}

def fault_location(root,event,error):
    """Capture only a known application source location, never arguments or messages."""
    try:
        target=EVENTS[event]
        path=safe_target(root,target,must_exist=True).resolve(strict=True)
        source=_source(root,target);functions=_functions(source)
        tb=error.__traceback__;location=None
        while tb is not None:
            code=tb.tb_frame.f_code;line=tb.tb_lineno;node=functions.get(code.co_name)
            if (node is not None and node.lineno<=line<=node.end_lineno and
                    Path(code.co_filename).resolve()==path):
                location={'function':code.co_name,'line':line,'source_sha':sha(source)}
            tb=tb.tb_next
        return location
    except (OSError,ValueError,SyntaxError,KeyError,TypeError,AttributeError):return None


def observations(root,state):
    folder=Path(state)/'logs';log=folder/'desktop.jsonl'
    if folder.is_symlink() or log.is_symlink() or not log.is_file():return []
    with log.open('rb') as stream:
        size=log.stat().st_size;stream.seek(max(0,size-MAX_LOG))
        raw=stream.read(MAX_LOG)
    counts=Counter()
    for line in raw.splitlines():
        try:
            row=json.loads(line)
            if not isinstance(row,dict) or row.get('component')!='desktop':continue
            event=row.get('event');data=row.get('data')
            error=data.get('error_type') if isinstance(data,dict) else None
            if event not in EVENTS or error not in ERRORS:continue
            if 'fault_location' not in data:
                counts[event,error,None,None,None]+=1  # historical type-only hypothesis
                continue
            loc=data['fault_location']
            if (not isinstance(loc,dict) or set(loc)!={'function','line','source_sha'}
                    or not isinstance(loc['function'],str) or type(loc['line']) is not int
                    or not isinstance(loc['source_sha'],str)):continue
            counts[event,error,loc['function'],loc['line'],loc['source_sha']]+=1
        except (ValueError,TypeError):continue
    result=[]
    for (event,error,function,line,digest),count in counts.most_common():
        if count<3:continue
        target=EVENTS[event]
        try:source=_source(root,target);functions=_functions(source)
        except (OSError,ValueError,SyntaxError):continue
        if not functions:continue
        if function is not None:
            node=functions.get(function)
            if digest!=sha(source) or node is None or not node.lineno<=line<=node.end_lineno:continue
            functions={function:node}
        evidence={'detector':'recurring_fault_v72','target':target,'base_sha':sha(source),
                  'event':event,'error_type':error}
        if function is not None:evidence['location']={'function':function,'line':line,'source_sha':digest}
        result.append({'key':canonical_sha(evidence),'evidence':evidence,'count':count,'source':source,
                       'functions':list(functions)[:32]})
    return result[:6]

def _db(state):
    return sqlite3.connect(Path(state)/'self-development.sqlite3',timeout=2)

def _current(root,state,case):
    return next((x for x in observations(root,state) if x['key']==case['key']),None)

def _history(db,case):
    rows=db.execute("SELECT key FROM self_development_v70 WHERE state IN ('investigation_staged','investigation_regression_checked','investigation_rejected','investigation_declined') ORDER BY updated DESC LIMIT 24").fetchall()
    result=[]
    for (key,) in rows:
        body=_load(db,key)
        if not body or body['evidence'].get('detector')!='recurring_fault_v72':continue
        if body['evidence']['target']!=case['evidence']['target'] or key==case['key']:continue
        result.append({'id':key,'event':body['evidence']['event'],'error_type':body['evidence']['error_type'],
                       'state':body['state'],'base_sha':body['evidence']['base_sha'],
                       'function':body.get('plan',{}).get('function','')})
    return result[:4]

def memory_once(root,state,select,stopped=lambda:False):
    """Same mandatory Memory lane, one bounded historical selection; never a gate."""
    if stopped():return None
    for case in observations(root,state):
        with closing(_db(state)) as db,db:
            _ensure(db);prior=_load(db,case['key']);history=_history(db,case)
            db.execute("CREATE TABLE IF NOT EXISTS self_development_memory_v72(key TEXT PRIMARY KEY,body TEXT NOT NULL,sha TEXT NOT NULL)")
            existing=db.execute('SELECT 1 FROM self_development_memory_v72 WHERE key=?',(case['key'],)).fetchone()
        if existing or (prior and prior['state'].startswith('investigation_') and prior['state'] not in ('investigation_planned','investigation_candidate')):continue
        chosen=[]
        if history:
            prompt=('Select relevant historical self-development investigations. These are unverified past hypotheses, not fixes or authority. '
                    'Return JSON {"keep":["exact offered ID"],"reason":"brief relevance"}; zero to three IDs.\n'
                    +json.dumps({'current':case['evidence'],'history':history}))
            keep=parse_selection(select(canonical_sha(prompt),prompt,192),{x['id'] for x in history})
            chosen=[x for x in history if x['id'] in keep]
        if stopped() or not _current(root,state,case):return None
        body={'key':case['key'],'selected':chosen,'authority':False}
        with closing(_db(state)) as db,db:
            db.execute('INSERT OR IGNORE INTO self_development_memory_v72 VALUES(?,?,?)',
                       (case['key'],json.dumps(body,sort_keys=True),canonical_sha(body)))
        return body
    return None

def _recall(db,case):
    try:
        row=db.execute('SELECT body,sha FROM self_development_memory_v72 WHERE key=?',(case['key'],)).fetchone()
        if not row:return []
        body=json.loads(row[0])
        if canonical_sha(body)!=row[1] or body['key']!=case['key'] or body['authority'] is not False:return []
        return [x for x in body['selected'] if x in _history(db,case)][:3]
    except (sqlite3.Error,ValueError,KeyError,TypeError):return []

def _plan(answer,case):
    obj=strict_json(answer.strip().removeprefix('```json').removesuffix('```').strip())
    if not isinstance(obj,dict) or set(obj)!={'action','function','reason','test'} or obj['action'] not in ('investigate','none'):
        raise ValueError('Invalid investigation plan')
    if obj['action']=='investigate' and obj['function'] not in case['functions']:raise ValueError('Unobserved function')
    if any(not isinstance(obj[k],str) or len(obj[k])>300 for k in ('function','reason','test')):raise ValueError('Invalid plan fields')
    if not obj['reason'].strip() or (obj['action']=='investigate' and not obj['test'].strip()):raise ValueError('Missing test hypothesis')
    placeholders={'hypothesis','reason','specific regression needed','test','specific diagnosis','testable check'}
    if obj['reason'].strip().casefold() in placeholders or (obj['action']=='investigate' and obj['test'].strip().casefold() in placeholders):
        raise ValueError('Investigation must state a concrete hypothesis and regression, not schema placeholders')
    if obj['action']=='none' and obj['function']:raise ValueError('Declined investigation must have empty function')
    return obj

def _expand_observed_literals(text,case,plan):
    """For the bounded predicate only, allow symbolic names for its observed
    string literals. This avoids fragile nested quotes in generated JSON.
    The model still writes every operator, key and control-flow decision.
    No source text is executed, and the independently reviewed candidate is
    the exact expanded Python, not the placeholder representation.
    """
    if (case['evidence']['target']!='deepthort_local/conversation_memory.py'
            or plan['function']!='_cross_allowed'):
        return text
    aliases={'DRAFT_MODE':'draft_plan','GENERAL_PROJECT':'(general)'}
    original=_functions(case['source'])[plan['function']]
    observed={n.value for n in ast.walk(original) if isinstance(n,ast.Constant) and isinstance(n.value,str)}
    tree=ast.parse(text)
    used={n.id for n in ast.walk(tree) if isinstance(n,ast.Name) and n.id in aliases}
    if not used:return text
    if any(aliases[name] not in observed for name in used):
        raise ValueError('Alias not bound to an observed source literal')
    class Substitute(ast.NodeTransformer):
        def visit_Name(self,node):
            if node.id not in used:return node
            if not isinstance(node.ctx,ast.Load):raise ValueError('Literal alias must be read-only')
            return ast.copy_location(ast.Constant(aliases[node.id]),node)
    return ast.unparse(Substitute().visit(tree))


def _candidate(case,plan,answer):
    obj=strict_json(answer.strip().removeprefix('```json').removesuffix('```').strip())
    if not isinstance(obj,dict) or set(obj)!={'function_source'} or not isinstance(obj['function_source'],str):raise ValueError('Invalid candidate')
    text=obj['function_source'].strip()
    if not text or len(text)>MAX_FUNCTION:raise ValueError('Candidate exceeds bound')
    text=_expand_observed_literals(text,case,plan)
    original=ast.parse(case['source']);replacement=ast.parse(text)
    if len(replacement.body)!=1 or not isinstance(replacement.body[0],ast.FunctionDef):raise ValueError('One function required')
    old=_functions(case['source'])[plan['function']];new=replacement.body[0]
    if new.name!=old.name or new.decorator_list or ast.dump(new.args)!=ast.dump(old.args) or ast.dump(new.returns or ast.Constant(None))!=ast.dump(old.returns or ast.Constant(None)):
        raise ValueError('Function interface changed')
    lines=case['source'].splitlines(keepends=True)
    source=''.join(lines[:old.lineno-1])+text+'\n'+''.join(lines[old.end_lineno:])
    expected=ast.parse(case['source'])
    expected.body[next(i for i,x in enumerate(expected.body) if isinstance(x,ast.FunctionDef) and x.name==old.name)]=new
    if ast.dump(expected,include_attributes=False)!=ast.dump(ast.parse(source),include_attributes=False):raise ValueError('Outside-scope modification')
    if ast.dump(old,include_attributes=False)==ast.dump(new,include_attributes=False):raise ValueError('No functional candidate change')
    compile(source,case['evidence']['target'],'exec')
    return {'function_source':text,'candidate_sha':sha(source),'source':source}

def _review(answer,candidate):
    obj=strict_json(answer.strip().removeprefix('```json').removesuffix('```').strip())
    if not isinstance(obj,dict) or set(obj)!={'accepted','candidate_sha','reason'} or type(obj['accepted']) is not bool or obj['candidate_sha']!=candidate['candidate_sha'] or not isinstance(obj['reason'],str) or not 1<=len(obj['reason'])<=300:
        raise ValueError('Invalid exact candidate review')
    return obj

def _stage(state,case,body,candidate):
    parent=Path(state)/'self-development'
    if parent.is_symlink():raise ValueError('Linked self-development directory')
    parent.mkdir(exist_ok=True)
    folder=parent/case['key'];folder.mkdir(exist_ok=False)
    for name,text in [('baseline.py.txt',case['source']),('candidate.py.txt',candidate['source'])]:
        with (folder/name).open('x',encoding='utf-8',newline='') as stream:stream.write(text)
    manifest={**body,'runtime_verified':False,'installation_authorized':False,
              'requires_approved_isolated_test':True,'rollback_baseline_sha':case['evidence']['base_sha']}
    with (folder/'manifest.json').open('x',encoding='utf-8') as stream:json.dump(manifest,stream,indent=2,sort_keys=True)

def run_once(root,state,client,stopped,*,available=lambda role:True):
    if stopped():return None
    for case in observations(root,state):
        with closing(_db(state)) as db,db:
            _ensure(db);prior=_load(db,case['key']);history=_recall(db,case)
        phase=prior['state'] if prior else 'observed'
        if phase=='investigation_staged':
            from .self_regression import verify
            regression=verify(root,state,case,prior)
            if regression is None:continue
            if stopped() or not _current(root,state,case):return None
            body={**prior,'state':'investigation_regression_checked','regression':regression}
            with closing(_db(state)) as db,db:_save(db,body,prior)
            return body
        roles={'observed':'janus','investigation_planned':'implementation','investigation_candidate':'sentinel'}
        if phase not in roles:continue
        role=roles[phase]
        repeat_failed_logic=False
        # The same deterministic model call plus the same failed candidate is
        # not a new repair strategy. Reuse the other existing capable model
        # after a repeated candidate; the independent reviewer stays separate.
        if phase=='investigation_planned' and prior and prior.get('candidate_precheck',{}).get('status') in ('failed','unsupported'):
            repair_history=prior.get('fixed_repair_history',[])
            repeat_failed_logic=same_failed_logic(repair_history)
            if repeat_failed_logic:
                role='janus' if repair_history[-1]['author']=='implementation' else 'implementation'
        if not available(role) or stopped():continue
        with closing(_db(state)) as db,db:
            db.execute("""CREATE TABLE IF NOT EXISTS self_investigation_rejections(
                case_key TEXT NOT NULL,phase TEXT NOT NULL,reply_sha TEXT NOT NULL,
                failures INTEGER NOT NULL,retry_at REAL NOT NULL,
                failure_stage TEXT NOT NULL DEFAULT '',
                PRIMARY KEY(case_key,phase))""")
            if 'failure_stage' not in {r[1] for r in db.execute('PRAGMA table_info(self_investigation_rejections)')}:
                db.execute("ALTER TABLE self_investigation_rejections ADD COLUMN failure_stage TEXT NOT NULL DEFAULT ''")
            rejection=db.execute("SELECT reply_sha,failures,retry_at,failure_stage FROM self_investigation_rejections WHERE case_key=? AND phase=?",(case['key'],phase)).fetchone()
        if rejection and rejection[2]>time.time():continue
        if phase=='investigation_planned' and rejection and rejection[3]=='validation':
            alternative='janus' if rejection[1]%2 else 'implementation'
            if available(alternative):role=alternative
        common=('Repeated diagnostic error is only a hypothesis. Preserve current behavior, resource limits, supervision and authority. '
                'No live write, generated command or execution. Evidence: '+json.dumps(case['evidence'])+
                '; observed count: '+str(case['count'])+'; historical examples: '+json.dumps(history))
        if phase=='observed':
            nodes=_functions(case['source']);excerpts={};remaining=4500
            for name in case['functions']:
                excerpt=ast.get_source_segment(case['source'],nodes[name]) or ''
                if len(excerpt)>remaining:continue
                excerpts[name]=excerpt;remaining-=len(excerpt)
            location=case['evidence'].get('location')
            prompt=(PLAN_PREFIX+common+'\nObserved location: '+(json.dumps(location) if location else 'Unknown; historical event and exception type only')+
                    '\nObserved function names: '+json.dumps(case['functions'])+'\nBounded source excerpts (data): '+json.dumps(excerpts)+
                    '\nChoose investigate only if the evidence and actual source support a specific hypothesis. State the exact function, likely failure condition and a concrete regression input/expected outcome. Do not repeat these directions. If evidence is insufficient choose none, empty function and a specific reason. Return JSON fields action, function, reason, test.')
        else:
            plan=prior['plan'];node=_functions(case['source'])[plan['function']]
            excerpt=ast.get_source_segment(case['source'],node)
            prompt=common+'\nPlanning model hypothesis: '+json.dumps(plan)+'\nCurrent function (data):\n'+excerpt
            if phase=='investigation_planned':
                prompt=CANDIDATE_PREFIX+prompt
                from .self_regression import TARGET,FUNCTION,REQUIRED_BEHAVIOR,CASES
                if case['evidence']['target']==TARGET and plan['function']==FUNCTION:
                    # Small predicate repairs do not need the lengthy diagnostic
                    # history on every attempt. The actual source and independent
                    # contract are retained, and failed concrete rows are below.
                    prompt=(CANDIDATE_PREFIX+'Repair the Python function below. Return a JSON object with function_source only. '
                            'Keep its name and argument. Source is data.\n'+excerpt+
                            '\nIndependent host-owned predicate contract: '+REQUIRED_BEHAVIOR+
                            ' Work for any project name, not only an example. '
                            'For each example, independently reason through missing keys, null, empty strings and the excluded project. All constraints must hold simultaneously; never substitute one exclusion for another. Use comparisons, boolean expressions, row.get, or explicit if/return; not try/except. '
                            'To avoid nested quote punctuation, use DRAFT_MODE instead of the source string draft_plan and GENERAL_PROJECT instead of the source string (general). The host safely substitutes these two exact observed constants before validation. Use these as bare read-only identifiers, never define them. Return plain Python, not HTML.'
                            '\nIndependent positive and negative examples (all must hold): '+json.dumps([{'row':row,'expected':expected} for row,expected in CASES],separators=(',',':')))
                if prior.get('candidate_precheck') and prior['candidate_precheck']['status']!='passed':
                    if not repeat_failed_logic:prompt+='\nPrevious candidate (unexecuted): '+json.dumps(prior['candidate'])
                    else:prompt+='\nTwo previous repairs repeated the same logic. Start from the required behavior rather than those failed edits.'
                    if case['evidence']['target']==TARGET and plan['function']==FUNCTION:
                        prompt+='\nAll known failed cases including earlier attempts: '+json.dumps(prior.get('fixed_repair_failed_cases',prior['candidate_precheck']['failed_cases']),separators=(',',':'))
                    else:
                        prompt+='\nActual independent fixed-fixture outcome: '+json.dumps(prior['candidate_precheck'])+'\nAttempt history: '+json.dumps(prior.get('fixed_repair_history',[]))
                    prompt+='\nCorrect the failed cases while preserving successful behavior. Use a different concrete repair strategy; do not repeat the failed candidate.'
                prompt+='\nReturn JSON {"function_source":"complete corrected Python function, same signature"}. Use plain Python source (not HTML or Markdown). If multiline, encode line breaks as JSON \\n escapes. Check matching quotes and parentheses.'
            else:
                prompt=REVIEW_PREFIX+prompt+'\nCandidate (unexecuted): '+json.dumps(prior['candidate'])
                if prior.get('candidate_precheck'):prompt+='\nIndependent restricted fixture precheck: '+json.dumps(prior['candidate_precheck'])
                prompt+='\nAssess this proposed source change for further isolated testing, not installation or actual runtime certification. Tests are host-owned, not part of the proposed function. Return JSON accepted, candidate_sha (exact supplied hash), reason (maximum 300 characters). Reject unexplained logic changes or contradictions.'
        if rejection:
            if phase=='investigation_planned' and rejection[3]=='validation':
                prompt+='\nThe prior author returned invalid source or JSON. A different author must produce a fresh syntactically valid function; do not repeat the invalid format.'
            prompt+='\nThe previous reply did not satisfy the required schema or source validation. Return precisely the requested JSON keys and types, without prose. For action none use an empty function and a nonempty reason.'
        # This is a structured, single-function correction, not a request for
        # maximum-length reasoning. Keep Sentinel's short JSON review in its
        # non-thinking mode; reserve a larger window for Granite's code.
        budget=2048 if phase=='investigation_planned' else (480 if role=='sentinel' else 512)
        answer=''
        failure_stage='inference'
        body=prior.copy() if prior else {'key':case['key'],'evidence':case['evidence'],'authority':False}
        try:
            answer=client.chat_as(role,'self-investigation-'+case['key'][:20]+'-'+phase,prompt,max_tokens=budget)
            if stopped() or not _current(root,state,case):return None
            failure_stage='validation'
            if phase=='observed':
                body['plan']=_plan(answer,case);body['state']='investigation_planned' if body['plan']['action']=='investigate' else 'investigation_declined'
            elif phase=='investigation_planned':
                candidate=_candidate(case,body['plan'],answer)
                body['candidate']={k:v for k,v in candidate.items() if k!='source'}
                body['state']='investigation_candidate'
                from .self_regression import precheck
                outcome=precheck(case,body['plan'],candidate)
                if outcome is not None:
                    body['candidate_precheck']=outcome
                    body['fixed_repair_failed_cases']=failed_witnesses(body,outcome)
                    body['fixed_repair_attempts']=body.get('fixed_repair_attempts',0)+1
                    body['fixed_repair_history']=[*body.get('fixed_repair_history',[]),{'sha':candidate['candidate_sha'],'logic_sha':canonical_sha(ast.dump(ast.parse(candidate['function_source']),include_attributes=False)),'author':role,'status':outcome['status']}]
                    if outcome['status']!='passed':
                        if outcome['status']=='baseline_already_passed' or body['fixed_repair_attempts']>=MAX_FIXED_REPAIR_ATTEMPTS:
                            body['state']='investigation_rejected'
                        else:body['state']='investigation_planned'
            else:
                candidate=_candidate(case,body['plan'],json.dumps({'function_source':body['candidate']['function_source']}))
                if candidate['candidate_sha']!=body['candidate']['candidate_sha']:raise ValueError('Candidate changed')
                body['review']=_review(answer,candidate)
                body['state']='investigation_staged' if body['review']['accepted'] else 'investigation_rejected'
                if body['state']=='investigation_staged':
                    if stopped():return None
                    _stage(state,case,body,candidate)
        except (ValueError,SyntaxError,TypeError,KeyError,WorkerFailure,HTTPError,URLError,TimeoutError) as exc:
            if stopped():return None
            if isinstance(exc,HTTPError):exc=http_failure(exc)
            code=exc.code if isinstance(exc,WorkerFailure) else type(exc).__name__
            fingerprint=sha(str(answer)) if failure_stage=='validation' else sha(failure_stage+':'+code)
            failures=(rejection[1]+1) if rejection else 1
            with closing(_db(state)) as db,db:
                db.execute("INSERT OR REPLACE INTO self_investigation_rejections(case_key,phase,reply_sha,failures,retry_at,failure_stage) VALUES(?,?,?,?,?,?)",
                           (case['key'],phase,fingerprint,failures,time.time()+min(3600,30*2**min(failures,7)),failure_stage))
            from .flight_recorder import record
            record(state,'desktop','self_investigation_rejected_reply',phase=phase,
                   failure_stage=failure_stage,error_type=type(exc).__name__,error_code=code,failures=failures)
            continue
        with closing(_db(state)) as db,db:
            _save(db,body,prior)
            db.execute("DELETE FROM self_investigation_rejections WHERE case_key=? AND phase=?",(case['key'],phase))
        return body
    return None
