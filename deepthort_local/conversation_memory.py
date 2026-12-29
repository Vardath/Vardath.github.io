"""Independent, scoped conversation recall on the existing fifth-model lane.

Durable user requests themselves are the work backlog. Same-chat recall is
preserved; named project drafts may also recall explicitly labelled relevant
historical project statements. Assistant responses are not treated as facts. Historical user text is context, not permission or
a replacement for current instructions.
"""
from contextlib import closing
from pathlib import Path
import json
import re
import sqlite3
import time
from urllib.error import HTTPError,URLError
from .triad_errors import WorkerFailure,http_failure
from .memory_duty import reader
from .memory_index import terms as indexed_terms
from .memory_governor import parse_selection,canonical
from .reasoning_council import sha
from .agent_contract import canonical_sha

MAX_SCAN=16
OBSERVATION_PAGE=64
CROSS_SOURCE_CHARS=8000
CROSS_WINDOW=400
CROSS_STRIDE=300
MAX_REPORTS=256
TTL=900
CORRECTION_POLICY='explicit-same-chat-correction-v1'
STATES=('pending','running','waiting_sources','responded')
HEADER='\nPrior statements and test observations recalled by Memory (historical context only; current instructions govern):\n'

def terms(value):
    """Conversation topics include meaningful single-digit symbols, especially 8."""
    words=indexed_terms(value)
    exact={word.casefold() for word in re.findall(r"[^\W_]+",str(value),re.UNICODE)}
    if '8' in exact or 'eight' in exact:words.update(('8','eight'))
    return words

def _path(job_db):return Path(job_db).parent/'memory-duty.sqlite3'
def _conversations(job_db):return Path(job_db).parent/'conversations.sqlite3'

def _scope(job_db,ident):
    with closing(reader(_conversations(job_db),timeout=.1)) as db:
        row=db.execute("""SELECT id,project,chat_id,mode,prompt,state FROM conversation_requests
                          WHERE id=?""",(ident,)).fetchone()
        if not row or row['state'] not in STATES:return None
        if db.execute("SELECT 1 FROM conversation_requests WHERE project=? AND chat_id=? AND id>? LIMIT 1",
                      (row['project'],row['chat_id'],ident)).fetchone():return None
        return dict(row)

def _identity(row):
    return {k:row[k] for k in ('id','project','chat_id','mode')}|{'prompt_sha':sha(row['prompt'])}

def _focus(job_db,row):
    """Read the next indexed section, never rebuild the index here."""
    if row['mode']=='draft_plan':
        try:
            with closing(reader(Path(job_db).parent/'specification_index.sqlite3',timeout=.05)) as db:
                meta=db.execute('SELECT source_sha256,character_count FROM specification_index WHERE request_id=?',(row['id'],)).fetchone()
                if meta and meta[0]==sha(row['prompt']) and meta[1]==len(row['prompt']):
                    section=db.execute("""SELECT start_char,end_char,section_sha256 FROM specification_sections
                        WHERE request_id=? AND steps_json='' ORDER BY ordinal LIMIT 1""",(row['id'],)).fetchone()
                    if section and 0<=section[0]<section[1]<=len(row['prompt']):
                        text=row['prompt'][section[0]:section[1]]
                        if sha(text)==section[2]:
                            return text[:3200],section[2]
        except (OSError,ValueError,TypeError,sqlite3.Error):
            pass
    return row['prompt'][:2000],None

def _cross_allowed(row):
    # Both sqlite3.Row and dict are used by the live and retained-receipt
    # paths. Missing, empty, general or malformed project scope fails closed.
    try:
        mode,project=row['mode'],row['project']
    except (KeyError,IndexError,TypeError):
        return False
    return mode=='draft_plan' and isinstance(project,str) and bool(project.strip()) and project.strip()!='(general)'

def _cross_excerpt(text,words,minimum=2):
    """Select a strongest exact window over the complete historical statement."""
    if not isinstance(text,str) or not text.strip() or not words&terms(text):return None
    best=None
    for offset in range(0,len(text),CROSS_STRIDE):
        excerpt=text[offset:offset+CROSS_WINDOW]
        overlap=len(words&terms(excerpt))
        if overlap>=minimum:
            candidate=(-overlap,offset,excerpt)
            if best is None or candidate<best:best=candidate
    if best is None:return None
    overlap,offset,excerpt=best
    return -overlap,offset,excerpt


def _verified_example(job_db,job_id,target,*,words=None,expected=None):
    """One bounded historical test receipt, not foreign instructions or source code.

    Discovery validates the completed source snapshot against actual files.
    Delivery rechecks the same immutable completion/trace records by exact ID,
    not the foreign source tree. The claim is historical, never current proof.
    """
    if not _cross_allowed(target):return None
    from .test_execution_trace import fingerprint,live_observation
    from .diagnostic_evidence import read_snapshot
    from .memory_duty import live_scope
    from .task_graph import independent_workspaces
    try:
        with closing(reader(job_db,timeout=.05)) as db:
            job=db.execute("""SELECT id,project,prompt,approval_key,result FROM jobs
                WHERE id=? AND mode='build' AND state='complete' AND project<>?
                AND trim(project)<>'(general)' AND trim(project)<>''""",(job_id,target['project'])).fetchone()
        if not job or not independent_workspaces(job['project'],target['project']):return None
        key=job['approval_key'] or ''
        if not key.startswith('draft:') or not key[6:].isdigit():return None
        with closing(reader(_conversations(job_db),timeout=.05)) as db:
            req=db.execute("SELECT request_id FROM project_drafts WHERE id=?",(int(key[6:]),)).fetchone()
        if not req or req[0]>=target['id']:return None
        scope=live_scope(job_db,job_id,req[0],states=('complete',),timeout=.05)
        if not scope:return None
        result=json.loads(job['result'])
        verification=result['verification'];proof=verification['named_tests']
        trace=read_snapshot(Path(job_db).parent/'test-execution-traces'/f'job-{job_id}.json')
        if (not trace or verification['assurance']!='python_tests_passed'
            or result['snapshot_schema']!='deepthort-approved-verification-v1'
            or proof['trace_sha256']!=fingerprint(trace) or trace['job_id']!=job_id
            or trace['schema']!='deepthort-test-execution-v1'
            or trace['project']!=str(Path(job['project']).resolve(strict=True))
            or trace['spec_sha256']!=scope['spec_sha'] or proof['spec_sha256']!=scope['spec_sha']
            or trace['source_hashes']!=proof['source_hashes'] or trace['counts']!=proof['counts']
            or trace['requirement_counts']!=proof['requirement_counts']
            or trace['exit_code']!=0 or trace['complete_named_run'] is not True
            or set(trace['counts'])!={'passed'} or trace['counts']['passed']<1):return None
        if expected is None:
            observed=live_observation(job_db,scope)
            if not observed or observed['status']!='observed' or observed['project_test']!='accepted':return None
        entries=[]
        for file in trace['files']:
            for case in file['tests']:
                name=case['test']
                if case['status']!='passed' or not isinstance(name,str) or len(name)>160:continue
                # Test identifiers are technical observations; do not export
                # another project's original requirements or absolute paths.
                observation='Historical named unittest passed: '+name
                # Tokenize underscores as separators as well as normal terms.
                overlap=len((words or set())&terms(name.replace('_',' ')))
                item={'id':'V'+str(job_id),'kind':'cross_project_test_observation',
                      'source_project_sha':sha(job['project']),'observation':observation,
                      'evidence':canonical_sha([scope['spec_sha'],result,proof['trace_sha256'],name])}
                if expected is not None:
                    if item==expected:return item
                elif overlap>=2:entries.append((-overlap,name,item))
        return min(entries,key=lambda e:(e[0],e[1]))[2] if entries else None
    except (OSError,ValueError,TypeError,KeyError,AttributeError,sqlite3.Error):return None

def _verified_candidates(job_db,row,words):
    if not _cross_allowed(row):return []
    try:
        with closing(reader(job_db,timeout=.05)) as db:
            ids=[r[0] for r in db.execute("""SELECT id FROM jobs WHERE mode='build'
                AND state='complete' AND project<>? AND trim(project)<>'(general)' AND trim(project)<>''
                AND approval_key LIKE 'draft:%' ORDER BY id DESC LIMIT 16""",(row['project'],))]
        result=[]
        for ident in ids:
            item=_verified_example(job_db,ident,row,words=words)
            if item:result.append(item)
            if len(result)>=2:break
        return result
    except (OSError,ValueError,sqlite3.Error):return []

def production_examples(job_db, *, project, chat_id, original, focus, job_id, expected=None):
    """Reuse the named-test verifier for an exact approved production scope.

    Discovery is independent Memory work. Foreground callers supply only
    previously selected records; they never search foreign source trees.
    """
    from .memory_duty import live_scope,DUTY_STATES
    if not job_id:return []
    try:
        with closing(reader(job_db,timeout=.05)) as db:
            job=db.execute("SELECT approval_key FROM jobs WHERE id=?",(job_id,)).fetchone()
        key=job['approval_key'] if job else None
        if not key:return []
        if key.startswith('draft:') and key[6:].isdigit():
            with closing(reader(_conversations(job_db),timeout=.05)) as db:
                row=db.execute("SELECT request_id FROM project_drafts WHERE id=?",(int(key[6:]),)).fetchone()
            request=row[0] if row else None
        elif key.startswith('milestone:') and len(key.split(':'))==4 and key.split(':')[1].isdigit():
            request=int(key.split(':')[1])
        else:return []
        if request is None:return []
        bound=live_scope(job_db,job_id,request,states=DUTY_STATES,timeout=.05)
        if not bound or (bound['project'],bound['chat_id'],bound['original'])!=(str(project),chat_id,original):return []
        target={'id':request,'project':str(project),'mode':'draft_plan'}
        if not _cross_allowed(target):return []
        words=terms(str(focus)[:500])
        def format_record(item):
            return dict(item,focus='Historical named test (not current proof)')
        if expected is None:
            return [format_record(item) for item in _verified_candidates(job_db,target,words)]
        result=[]
        for item in expected:
            if not isinstance(item,dict) or item.get('kind')!='cross_project_test_observation':continue
            ident=item.get('id','')
            if not isinstance(ident,str) or not ident.startswith('V') or not ident[1:].isdigit():continue
            if len(words&terms(str(item.get('observation','')).replace('_',' ')))<2:continue
            raw={k:v for k,v in item.items() if k!='focus'}
            checked=_verified_example(job_db,int(ident[1:]),target,expected=raw)
            if checked and format_record(checked)==item and item not in result:
                result.append(item)
        return result
    except (OSError,ValueError,KeyError,TypeError,AttributeError,sqlite3.Error):return []


HISTORY_ID_PAGE=64

def _history_sources(job_db,where,params,before,words=None):
    """Page historical IDs and read one prompt at a time.

    The SQLite read lock must not cover Python tokenization of a potentially
    very long specification. Each prompt is materialized separately, not
    an entire page of large prompts. Preserve exact scope and descending ID
    order, with no cutoff other than the current request's own identity.
    """
    last=before
    path=_conversations(job_db)
    while True:
        with closing(reader(path,timeout=.15)) as db:
            from .conversation_recall_index import filter_clause
            try:
                extra,args=filter_clause(db,words)
                ids=[r[0] for r in db.execute(
                    'SELECT id FROM conversation_requests WHERE '+where+
                    ' AND id<?'+extra+' ORDER BY id DESC LIMIT ?',(*params,last,*args,HISTORY_ID_PAGE))]
            except sqlite3.Error:
                # No derived index is required to retrieve correct older history.
                ids=[r[0] for r in db.execute(
                    'SELECT id FROM conversation_requests WHERE '+where+
                    ' AND id<? ORDER BY id DESC LIMIT ?',(*params,last,HISTORY_ID_PAGE))]
        if not ids:return
        for ident in ids:
            with closing(reader(path,timeout=.15)) as db:
                source=db.execute('SELECT id,project,prompt FROM conversation_requests WHERE '+
                    where+' AND id=?',(*params,ident)).fetchone()
            if source is not None:yield source
        last=ids[-1]
        if len(ids)<HISTORY_ID_PAGE:return


# Narrow explicit owner statements. Do not infer that two unrelated or
# additive preferences conflict just because they share keywords.
_VALUE=r"[\w][\w -]{0,59}?"
_SUBJECT=r"[\w][\w -]{0,99}?"
_CORRECT=re.compile(r'^\s*correction:\s*use\s+('+_VALUE+r')\s+(?:as|for)\s+(?:the\s+)?('+_SUBJECT+r'),\s*not\s+('+_VALUE+r')\.?\s*$',re.I)
_DIRECT=re.compile(r'^\s*use\s+('+_VALUE+r')\s+(?:as|for)\s+(?:the\s+)?('+_SUBJECT+r')\.?\s*$',re.I)
_HISTORICAL_QUERY=re.compile(r'\b(?:before (?:the|that|my) correction|originally|original (?:value|preference|instruction)|old (?:value|preference|instruction))\b',re.I)


def _explicit_preference(text):
    def normalized(v):return ' '.join(v.casefold().split())
    if not isinstance(text,str) or len(text)>240 or '\n' in text or '\r' in text:return None
    match=_CORRECT.fullmatch(text)
    if match:
        value,subject,old=map(normalized,match.groups())
        if value!=old:return subject,value,old
    match=_DIRECT.fullmatch(text)
    if match:
        value,subject=map(normalized,match.groups())
        return subject,value,None
    return None


class ConversationCandidates(list):
    def __init__(self,rows,preferred=()):
        super().__init__(rows)
        self.preferred_ids=frozenset(preferred)

def _candidates(job_db,row,focus=None):
    words=terms(focus if focus is not None else row['prompt'][:2000])
    if not words:return []
    # Scan the durable history rather than a fixed recent prefix. Retain only
    # the best candidates for the current model packet, not whole transcripts.
    ranked=[]
    retained=[]
    cross=[]
    superseded=set()
    from .permanent_memory import preferred_conversation_refs
    useful=preferred_conversation_refs(job_db,row['project'],row['chat_id'],row['id'],words)
    apply_corrections=not _HISTORICAL_QUERY.search(focus if focus is not None else row['prompt'][:2000])
    def offer(ranking,entry):
        ranking.append(entry)
        ranking.sort(key=lambda x:(x[0],x[1]))
        del ranking[6:]
    for source in _history_sources(job_db,"project=? AND chat_id=? AND state='responded'",
                                   (row['project'],row['chat_id']),row['id'],words):
        from .subject_recall import intent as subject_intent
        if subject_intent(source['prompt']):continue
        preference=_explicit_preference(source['prompt']) if apply_corrections else None
        if preference:
            subject,value,old=preference
            # Sources are read newest first in the exact same chat/project.
            # A correction can only override the earlier explicitly named
            # value for the exact normalized subject. Preserve every source.
            obsolete=(subject,value) in superseded
            if old is not None and terms(subject)&words:superseded.add((subject,old))
            if obsolete:continue
        hit=_cross_excerpt(source['prompt'],words,minimum=1)
        if not hit:continue
        overlap,offset,excerpt=hit
        item={'id':'C'+str(source['id']),'kind':'historical_user_statement',
              'source_offset':offset,'observation':excerpt,'evidence':sha(excerpt)}
        priority=useful.get(source['id'])==sha(source['prompt'])
        offer(retained if priority else ranked,(-overlap,-source['id'],item))
    # Cross-project recall remains contextual, not a grant of authority.
    if _cross_allowed(row):
        for source in _history_sources(job_db,
                "project<>? AND trim(project)<>'(general)' AND trim(project)<>'' AND state='responded' AND mode='draft_plan'",
                (row['project'],),row['id'],words):
            hit=_cross_excerpt(source['prompt'],words)
            if not hit:continue
            overlap,offset,excerpt=hit
            item={'id':'X'+str(source['id']),'kind':'cross_project_user_statement',
                  'source_project_sha':sha(source['project']),'source_offset':offset,
                  'observation':excerpt,'evidence':sha(excerpt)}
            offer(cross,(-overlap,-source['id'],item))
    result=[]
    verified=_verified_candidates(job_db,row,words)
    # Useful first, while reserving an older/general scoped candidate when available.
    best=sorted(retained)[:2]+sorted(ranked)[:max(1,3-len(retained[:2]))]
    ordered=[v[2] for v in best]+verified+[v[2] for v in sorted(cross)[:2]+sorted(retained)[2:]+sorted(ranked)[max(1,3-len(retained[:2])):]]
    for item in ordered:
        if len(canonical(result+[item]))<=2600:result.append(item)
        if len(result)>=6:break
    return ConversationCandidates(result, {v[2]['id'] for v in retained})

def _packet(job_db,ident):
    row=_scope(job_db,ident)
    if not row:return None
    identity=_identity(row)
    focus,section_sha=_focus(job_db,row)
    candidates=_candidates(job_db,row,focus)
    binding=[CORRECTION_POLICY,identity,candidates,section_sha]
    preferred=getattr(candidates,'preferred_ids',())
    if preferred:binding.append({'useful_ids':sorted(preferred)})
    key=canonical_sha(binding)
    return {'identity':identity,'key':key,'original':row['prompt'],'focus':focus,'section_sha':section_sha,'candidates':candidates}

def _ensure(db):
    db.execute("""CREATE TABLE IF NOT EXISTS conversation_memory_v66(
        work_key TEXT PRIMARY KEY,request_id INTEGER NOT NULL,body TEXT NOT NULL,
        receipt_sha TEXT NOT NULL,completed REAL NOT NULL)""")
    db.execute("""CREATE INDEX IF NOT EXISTS conversation_memory_request_u06
        ON conversation_memory_v66(request_id,completed DESC,work_key DESC)""")
    db.execute("""CREATE INDEX IF NOT EXISTS conversation_memory_order_u06
        ON conversation_memory_v66(completed DESC,work_key DESC)""")
    db.execute("""CREATE TABLE IF NOT EXISTS conversation_memory_cursor_v66(
        singleton INTEGER PRIMARY KEY CHECK(singleton=1),last_id INTEGER NOT NULL)""")
    db.execute("INSERT OR IGNORE INTO conversation_memory_cursor_v66 VALUES(1,0)")
    db.execute("""CREATE TABLE IF NOT EXISTS conversation_memory_rejections(
        work_key TEXT PRIMARY KEY, reply_sha TEXT NOT NULL, reason TEXT NOT NULL,
        failures INTEGER NOT NULL, retry_at REAL NOT NULL)""")

def _stored(job_db,packet,*,fresh=False):
    try:
        with closing(reader(_path(job_db),timeout=.05)) as db:
            row=db.execute("SELECT body,receipt_sha,completed FROM conversation_memory_v66 WHERE work_key=?",
                           (packet['key'],)).fetchone()
        if not row or (fresh and not time.time()-TTL<=row['completed']<=time.time()):return None
        body=json.loads(row['body'])
        if (canonical_sha(body)!=row['receipt_sha'] or body['identity']!=packet['identity'] or body['key']!=packet['key']
                or body.get('correction_policy')!=CORRECTION_POLICY):return None
        selected=body['selected']
        if not isinstance(selected,list) or len(selected)>3 or any(item not in packet['candidates'] for item in selected):return None
        return {'body':body,'receipt_sha':row['receipt_sha']}
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):return None

def _next(job_db):
    # Read a rotating bounded window; the durable conversation table is
    # authoritative backlog, not another volatile queue.
    with closing(sqlite3.connect(_path(job_db),timeout=2)) as db,db:
        _ensure(db)
        cursor=db.execute("SELECT last_id FROM conversation_memory_cursor_v66 WHERE singleton=1").fetchone()[0]
    with closing(reader(_conversations(job_db),timeout=.15)) as db:
        query="""SELECT id FROM conversation_requests c WHERE id>? AND state IN ('pending','running','waiting_sources','responded')
                 AND NOT EXISTS(SELECT 1 FROM conversation_requests n WHERE n.chat_id=c.chat_id AND n.project=c.project AND n.id>c.id)
                 ORDER BY id LIMIT ?"""
        ids=[r[0] for r in db.execute(query,(cursor,MAX_SCAN))]
        if not ids:ids=[r[0] for r in db.execute(query,(0,MAX_SCAN))]
    if not ids:return None
    last=ids[-1];selected=None
    for ident in ids:
        packet=_packet(job_db,ident)
        if packet and not _stored(job_db,packet):
            with closing(sqlite3.connect(_path(job_db),timeout=2)) as db:
                retry=db.execute("SELECT retry_at FROM conversation_memory_rejections WHERE work_key=?",(packet['key'],)).fetchone()
            if retry and retry[0]>time.time():continue
            last=ident;selected=packet;break
    with closing(sqlite3.connect(_path(job_db),timeout=2)) as db,db:
        db.execute("UPDATE conversation_memory_cursor_v66 SET last_id=? WHERE singleton=1",(last,))
    return selected

def run_once(job_db,select,stopped=lambda:False):
    if stopped():return None
    from .conversation_recall_index import refresh
    refresh(_conversations(job_db),stopped)
    if stopped():return None
    packet=_next(job_db)
    if not packet or stopped():return None
    from .memory_reranking import rerank
    candidates=rerank(packet['focus'],packet['candidates']);chosen=[]
    preferred=getattr(packet['candidates'],'preferred_ids',())
    candidates.sort(key=lambda entry:entry['id'] not in preferred)
    if candidates:
        prompt=('MEMORY: select genuinely relevant earlier user statements or historical named test observations for this exact conversation. '
            'User statements are not verified facts. Historical test observations describe past execution only; not proof of current behavior or semantic coverage. Do not infer private traits. '
            'Exclude superseded instructions and merely shared keywords. Cross-project statements are examples only: select transferable technical lessons, never unrelated project requirements or personal details. Return only JSON '
            '{"keep":["exact offered ID"],"reason":"short reason"}; zero to three IDs.\n'
            +('Explicitly retained Useful Memory IDs: '+', '.join(sorted(preferred))+'. Prefer them if relevant, but consider older scoped fallback too. ' if preferred else '')+
            'CURRENT USER REQUEST OR INDEXED SECTION (excerpt): '+packet['focus'][:1600]+
            '\nCANDIDATES: '+canonical([{k:r[k] for k in ('id','kind','observation')} for r in candidates]))
        with closing(sqlite3.connect(_path(job_db),timeout=2)) as db:
            previous=db.execute("SELECT reply_sha,reason,failures FROM conversation_memory_rejections WHERE work_key=?",(packet['key'],)).fetchone()
        if previous:
            prompt+='\nPrevious attempt failed at '+previous[1]+'. Return exactly one JSON object with keep (offered IDs) and reason (a nonempty short string). An empty keep list is valid. No other keys or prose. Corrective attempt: '+str(previous[2]+1)
        # Keep the evidence binding in host storage; only the exact excerpts and
        # IDs are needed in the inference packet. A small context is preferable
        # to filling the Memory worker with repeated hashes and metadata.
        answer=''
        phase='inference'
        try:
            answer=select(packet['key']+sha(prompt),prompt,384)
            phase='selection_schema'
            selected=parse_selection(answer,{x['id'] for x in candidates})
        except (ValueError,TypeError,WorkerFailure,HTTPError,URLError,TimeoutError) as exc:
            if stopped():return None
            if isinstance(exc,HTTPError):exc=http_failure(exc)
            code=exc.code if isinstance(exc,WorkerFailure) else type(exc).__name__
            reason=phase+':'+code
            fingerprint=sha(str(answer)) if phase=='selection_schema' else sha(reason)
            failures=(previous[2]+1) if previous else 1
            # Escalate across different invalid replies to the same exact work
            # key. Evidence changes create a new key; success clears the row.
            delay=min(3600,15*2**min(failures,8))
            with closing(sqlite3.connect(_path(job_db),timeout=2)) as db,db:
                db.execute("""INSERT OR REPLACE INTO conversation_memory_rejections VALUES(?,?,?,?,?)""",
                    (packet['key'],fingerprint,reason,failures,time.time()+delay))
            from .flight_recorder import record
            record(Path(job_db).parent,'desktop','memory_selection_recovery',
                   phase=phase,error_code=code,failures=failures,retry_delay_seconds=delay)
            return None
        chosen=[x for x in candidates if x['id'] in selected]
    if stopped():return None
    fresh=_packet(job_db,packet['identity']['id'])
    if not fresh or fresh['key']!=packet['key']:return None
    body={'key':packet['key'],'identity':packet['identity'],'section_sha':packet['section_sha'],'selected':chosen,'correction_policy':CORRECTION_POLICY}
    with closing(sqlite3.connect(_path(job_db),timeout=2)) as db,db:
        _ensure(db)
        db.execute("INSERT OR IGNORE INTO conversation_memory_v66 VALUES(?,?,?,?,?)",
                   (packet['key'],packet['identity']['id'],canonical(body),canonical_sha(body),time.time()))
        db.execute("DELETE FROM conversation_memory_rejections WHERE work_key=?",(packet['key'],))
    return body

def _checked_saved(job_db,request,*,section_sha=None):
    """Bounded read of already selected excerpts only; no candidate scan."""
    identity=_identity(request)
    with closing(reader(_path(job_db),timeout=.025)) as db:
        rows=db.execute("""SELECT body,receipt_sha,completed FROM conversation_memory_v66
            WHERE request_id=? ORDER BY completed DESC,rowid DESC LIMIT 4""",(request['id'],)).fetchall()
    if not rows:return None
    with closing(reader(_conversations(job_db),timeout=.025)) as db:
        row=db.execute("""SELECT id,project,chat_id,mode,state FROM conversation_requests WHERE id=?""",
                       (request['id'],)).fetchone()
        if not row or row['state'] not in STATES or any(row[k]!=identity[k] for k in ('id','project','chat_id','mode')):return None
        if db.execute("SELECT 1 FROM conversation_requests WHERE project=? AND chat_id=? AND id>? LIMIT 1",
                      (row['project'],row['chat_id'],request['id'])).fetchone():return None
        # Current user text in the existing request is exact; compare actual
        # stored prompt as a SQL predicate without another full-text copy.
        if not db.execute("SELECT 1 FROM conversation_requests WHERE id=? AND prompt=?",
                          (request['id'],request['prompt'])).fetchone():return None
        for saved in rows:
            body=json.loads(saved['body'])
            if (canonical_sha(body)!=saved['receipt_sha'] or body['identity']!=identity
                    or body.get('correction_policy')!=CORRECTION_POLICY):continue
            if section_sha is not None and body.get('section_sha') not in (None,section_sha):continue
            selected=body['selected']
            if not isinstance(selected,list) or len(selected)>3:return None
            for item in selected:
                ident=item['id']
                if not isinstance(ident,str) or ident[:1] not in ('C','X','V') or not ident[1:].isdigit():return None
                if ident.startswith('V'):
                    if not _cross_allowed(row) or _verified_example(job_db,int(ident[1:]),row,expected=item)!=item:return None
                    continue
                if ident.startswith('C'):
                    offset=item.get('source_offset',0)
                    if type(offset) is not int or offset<0 or offset%CROSS_STRIDE:return None
                    source=db.execute("""SELECT substr(prompt,?,?) FROM conversation_requests
                        WHERE id=? AND id<? AND project=? AND chat_id=? AND state='responded'""",
                        (offset+1,CROSS_WINDOW,int(ident[1:]),request['id'],row['project'],row['chat_id'])).fetchone()
                    if not source or item['kind']!='historical_user_statement':return None
                else:
                    if not _cross_allowed(row) or item['kind']!='cross_project_user_statement':return None
                    # Old V69 receipts used the initial 400 characters only.
                    offset=item.get('source_offset',0)
                    if type(offset) is not int or offset<0 or offset%CROSS_STRIDE:return None
                    size=CROSS_WINDOW
                    source=db.execute("""SELECT substr(prompt,?,?),project FROM conversation_requests
                        WHERE id=? AND id<? AND project<>? AND trim(project)<>'(general)' AND trim(project)<>'' AND mode='draft_plan' AND state='responded'""",
                        (offset+1,size,int(ident[1:]),request['id'],row['project'])).fetchone()
                    if not source or sha(source[1])!=item.get('source_project_sha'):return None
                if source[0]!=item['observation'] or sha(source[0])!=item['evidence']:return None
            return body
    return None

def advice(job_db,request,*,budget=600):
    """Read existing selected records only; no inference or index scan."""
    if budget<=len(HEADER):return ''
    try:
        body=_checked_saved(job_db,request)
        if not body:return ''
        out=HEADER
        for item in body['selected']:
            line=_line(item)
            if len(out)+len(line)<=budget:out+=line
        return out if out!=HEADER else ''
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):return ''

def _line(item):
    label={'cross_project_user_statement':'cross_project_example_not_requirement',
           'cross_project_test_observation':'historical_test_observation_not_current_proof'}.get(item['kind'],'prior_user_statement')
    return canonical({'id':item['id'],label:item['observation']})+'\n'

def indexed_advice(job_db,request,section,scoped='',*,budget=600):
    """Merge already selected relevant records with existing scoped recall.
    Neither a new inference nor a candidate scan happens in the foreground.
    """
    from .memory_governor import INDEXED_HEADER,fit
    from .memory_observer import ADVISORY_HEADER
    from .memory_governor import HEADER as GOVERNED_HEADER
    if not section or section not in request['prompt'] or budget<=len(INDEXED_HEADER):return ''
    out=INDEXED_HEADER
    if scoped:
        for header in (ADVISORY_HEADER,GOVERNED_HEADER,INDEXED_HEADER):
            if scoped.startswith(header):
                for line in scoped[len(header):].splitlines():
                    if line and len(out)+len(line)+1<=budget:out+=line+'\n'
                break
    try:
        body=_checked_saved(job_db,request,section_sha=sha(section))
        words=terms(section)
        for item in body['selected'] if body else []:
            if not words&terms(item['observation'].replace('_',' ')):continue
            line=_line(item)
            if len(out)+len(line)<=budget:out+=line
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
        pass
    return fit(out,budget) if out!=INDEXED_HEADER else ''

def _observation_requests(job_db):
    """Page distinct receipt owners without materializing the full history.

    The newest receipt per request determines order only. Actual eligibility
    is still resolved by the current packet and exact saved receipt checks.
    Read transactions end before the caller opens other stores.
    """
    last=None
    while True:
        tail=''
        args=()
        if last is not None:
            tail=' AND (r.completed<? OR (r.completed=? AND r.work_key<?))'
            args=(last[0],last[0],last[1])
        with closing(reader(_path(job_db),timeout=.05)) as db:
            rows=db.execute("""SELECT r.request_id,r.completed,r.work_key
                FROM conversation_memory_v66 r WHERE NOT EXISTS(
                    SELECT 1 FROM conversation_memory_v66 n
                    WHERE n.request_id=r.request_id AND
                    (n.completed>r.completed OR
                     (n.completed=r.completed AND n.work_key>r.work_key)))"""+
                tail+' ORDER BY r.completed DESC,r.work_key DESC LIMIT ?',
                (*args,OBSERVATION_PAGE)).fetchall()
        if not rows:return
        last=(rows[-1]['completed'],rows[-1]['work_key'])
        for row in rows:yield row['request_id']
        if len(rows)<OBSERVATION_PAGE:return


def observations(job_db):
    """Both societies see scoped recall availability, not unrelated chat text."""
    try:
        result=[]
        for ident in _observation_requests(job_db):
            packet=_packet(job_db,ident)
            if not packet:continue
            stored=_stored(job_db,packet)
            if not stored or not stored['body']['selected']:continue
            result.append({'request_id':ident,'scope_sha':canonical_sha(packet['identity']),
                'receipt_sha':stored['receipt_sha'],'count':len(stored['body']['selected']),
                'sender':'memory','recipients':['janus','sentinel'],'authority':False})
            if len(result)>=4:break
        return result
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):return []
