"""Independent memory duties and a scoped, durable advisory exchange.

Discovery runs on the Memory worker's thread. The existing approved job and
conversation stores remain authoritative; reports are observations, never
new jobs, permissions, or automatic proof of current source behaviour.
"""
from contextlib import closing
from pathlib import Path
import json
import sqlite3
import time
from .memory_governor import canonical,evidence_eligible
from .reasoning_council import sha

STATES=('queued','running','waiting_verification','waiting_repair')
# A blocked approved job can still benefit from independent memory research.
# Keep the original live_scope default for unrelated callers.
DUTY_STATES=(*STATES,'needs_input')
SCAN_JOBS=4
LOOKAHEAD=2
MAX_BACKLOG=128
OFFER_DUTIES=8
REPORT_TTL=600
MAX_REPORTS=256

def reader(path,*,timeout=.4):
    db=sqlite3.connect(Path(path).resolve(strict=True).as_uri()+'?mode=ro',uri=True,timeout=timeout)
    db.row_factory=sqlite3.Row
    return db

REPORT_PAGE=64

def _report_pages(path,where,params=(),*,timeout=.05):
    """Keyset page immutable duty receipts, newest first, with no history cutoff.

    Release each read connection before revalidating other databases. Newer
    concurrent receipts are considered on the next advisory checkpoint.
    The caller still verifies live scope and each exact receipt.
    """
    last=None
    while True:
        clause=where
        args=tuple(params)
        if last is not None:
            clause+=' AND (completed<? OR (completed=? AND work_id>?))'
            args+= (last[0],last[0],last[1])
        with closing(reader(path,timeout=timeout)) as db:
            rows=db.execute('SELECT * FROM memory_duties_v47 WHERE '+clause+
                            ' ORDER BY completed DESC,work_id ASC LIMIT ?',(*args,REPORT_PAGE)).fetchall()
        if not rows:return
        last=(rows[-1]['completed'],rows[-1]['work_id'])
        yield from rows
        if len(rows)<REPORT_PAGE:return


def live_scope(job_db,job_id,request_id,*,states=STATES,timeout=.4):
    """Check the exact approved job/request pair independently of GUI selection."""
    with closing(reader(job_db,timeout=timeout)) as db:
        row=db.execute("SELECT * FROM jobs WHERE id=?",(job_id,)).fetchone()
        if not row or row['mode']!='build' or row['state'] not in states or not row['approval_key']:
            return None
        job=dict(row)
    with closing(reader(Path(job_db).parent/'conversations.sqlite3',timeout=timeout)) as db:
        req=db.execute("SELECT id,project,chat_id,prompt,state,mode FROM conversation_requests WHERE id=?",(request_id,)).fetchone()
        if not req or req['state']!='responded' or req['mode']!='draft_plan' or (req['project'],req['chat_id'])!=(job['project'],job['chat_id']):
            return None
        key=job['approval_key']
        if key.startswith('draft:'):
            draft=db.execute("SELECT request_id,queued_job_id,state,original_prompt FROM project_drafts WHERE id=?",(key[6:],)).fetchone()
            if not draft or (draft['request_id'],draft['queued_job_id'],draft['state'],draft['original_prompt'])!=(request_id,job_id,'approved',req['prompt']) or job['prompt']!=req['prompt']:
                return None
        elif key.startswith('milestone:'):
            parts=key.split(':')
            if len(parts)!=4 or parts[1]!=str(request_id) or parts[3]!=sha(req['prompt'])[:16]:return None
        else:return None
        if db.execute("""SELECT 1 FROM specification_amendments a JOIN conversation_requests c ON c.id=a.request_id
            WHERE c.chat_id=? AND c.project=? AND a.request_id>? LIMIT 1""",(job['chat_id'],job['project'],request_id)).fetchone():
            return None
    return {'job_id':job_id,'request_id':request_id,'project':job['project'],'chat_id':job['chat_id'],
            'original':req['prompt'],'spec_sha':sha(req['prompt']),'approval_key':key,
            'job_sha':sha(job['prompt'])}

def signature(scope):
    return {k:v for k,v in scope.items() if k!='original'}

class MemoryDuty:
    def __init__(self,job_db,resolve,*,clock=time.time):
        self.job_db=Path(job_db)
        self.path=self.job_db.parent/'memory-duty.sqlite3'
        self.resolve=resolve
        self.clock=clock
        self._maintenance_check_at=0
        self.cursor=0
        self.urgent=set()
        with closing(sqlite3.connect(self.path,timeout=2)) as db,db:
            db.executescript("""CREATE TABLE IF NOT EXISTS memory_duties_v47(
              work_id TEXT PRIMARY KEY,job_id INTEGER NOT NULL,request_id INTEGER NOT NULL,
              scope TEXT NOT NULL,focus TEXT NOT NULL,phase TEXT NOT NULL,
              outcome TEXT NOT NULL,findings TEXT NOT NULL,receipt_sha TEXT NOT NULL,
              completed REAL NOT NULL);
              CREATE INDEX IF NOT EXISTS memory_duty_job_v47 ON memory_duties_v47(job_id,completed);
              CREATE INDEX IF NOT EXISTS memory_duty_findings_order_u06 ON memory_duties_v47(outcome,completed DESC,work_id);
              CREATE INDEX IF NOT EXISTS memory_duty_job_findings_order_u06 ON memory_duties_v47(job_id,outcome,completed DESC,work_id);
              CREATE TABLE IF NOT EXISTS memory_pending_v54(
                work_id TEXT PRIMARY KEY,job_id INTEGER NOT NULL,request_id INTEGER NOT NULL,
                scope TEXT NOT NULL,step TEXT NOT NULL,watermark INTEGER NOT NULL,
                created REAL NOT NULL,last_offer INTEGER NOT NULL);
              CREATE INDEX IF NOT EXISTS memory_pending_offer_v54
                ON memory_pending_v54(last_offer,created);""")

    def _current(self,job):
        # Resolver calls master_for_job, including exact hierarchical scope
        # reconciliation. Read-only cross-process checks add amendment guard.
        req_id,original=self.resolve(job)
        current=live_scope(self.job_db,job['id'],req_id,states=DUTY_STATES)
        if not current or current['original']!=original or current['job_sha']!=sha(job['prompt']):
            return None
        return current

    def _still_current(self,bound):
        try:
            current=live_scope(self.job_db,bound['job_id'],bound['request_id'],states=DUTY_STATES)
            return bool(current and signature(current)==signature(bound))
        except (OSError,ValueError,sqlite3.Error):return False

    def _lookahead(self,job,bound,all_steps):
        """Prioritize observed production and dependency readiness, not authority."""
        planned=[s for s in all_steps if s['state'] in ('planned','proposed')]
        if not planned:return []
        path=self.job_db.parent/'task-graph.sqlite3'
        if not path.is_file():return planned[:LOOKAHEAD]
        from .task_graph import TaskGraphStore
        from .workflow_attention import _active_assignment
        # Reuse existing graph validation/ranking without constructing a store
        # (its constructor performs schema writes). A read-only connection
        # also prevents any future accidental mutation through this path.
        graph=object.__new__(TaskGraphStore)
        graph.path=path
        try:
            with closing(reader(path,timeout=.15)) as db:
                db.row_factory=None
                if not db.execute('SELECT 1 FROM graphs WHERE job_id=?',(job['id'],)).fetchone():
                    return planned[:LOOKAHEAD]
                active=_active_assignment(self.job_db,bound,all_steps) if job['state']=='running' else None
                held=set()
                with closing(reader(self.job_db,timeout=.15)) as source:
                    if source.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='branch_holds_v61'").fetchone():
                        held={r[0] for r in source.execute('SELECT step_id FROM branch_holds_v61 WHERE job_id=?',(job['id'],))}
                ready=graph._ready_candidates(db,job,all_steps,exclude=held)
            ordered=[]
            if active:ordered.extend(s for s in planned if s['id']==active['step_id'])
            ordered.extend(s for s in ready if s['id'] not in {x['id'] for x in ordered})
            # Remaining approved stages are anticipatory research only,
            # including blocked dependencies. Never call them executable.
            ordered.extend(s for s in planned if s['id'] not in {x['id'] for x in ordered})
            return ordered[:LOOKAHEAD]
        except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
            # A changed/unreadable graph is not a basis for inferred ordering.
            # Preserve existing approved research duties, not execution claims.
            return planned[:LOOKAHEAD]

    def _discover(self):
        """Read bounded upcoming work from the existing approved job store."""
        self.urgent=set()
        with closing(reader(self.job_db)) as db:
            marks=','.join('?' for _ in DUTY_STATES)
            rows=[dict(r) for r in db.execute(
                f"SELECT * FROM jobs WHERE id>? AND mode='build' AND approval_key IS NOT NULL AND state IN ({marks}) ORDER BY id LIMIT ?",
                (self.cursor,*DUTY_STATES,SCAN_JOBS))]
            if not rows:
                self.cursor=0
                rows=[dict(r) for r in db.execute(
                    f"SELECT * FROM jobs WHERE mode='build' AND approval_key IS NOT NULL AND state IN ({marks}) ORDER BY id LIMIT ?",
                    (*DUTY_STATES,SCAN_JOBS))]
            if rows:self.cursor=rows[-1]['id']
            result=[]
            for job in rows:
                try:bound=self._current(job)
                except (OSError,ValueError,KeyError,TypeError,sqlite3.Error):continue
                if not bound:continue
                all_steps=[dict(r) for r in db.execute("""SELECT * FROM job_steps
                    WHERE job_id=? ORDER BY sequence""",(job['id'],))]
                steps=[{k:s[k] for k in ('id','path','description','state')}
                       for s in self._lookahead(job,bound,all_steps)]
                if not steps and job['state'] in ('waiting_verification','waiting_repair','needs_input'):
                    steps=[{'id':0,'path':'verification','description':'Check required tests and diagnose observed failures','state':job['state']}]
                watermark=db.execute("""SELECT COALESCE(MAX(n.id),0) FROM task_memory_notes n JOIN jobs j ON j.id=n.job_id
                    WHERE j.project=? AND j.chat_id=? AND n.spec_sha=?""",
                    (bound['project'],bound['chat_id'],bound['spec_sha'])).fetchone()[0]
                for rank,step in enumerate(steps):
                    scope=signature(bound)
                    work_id=sha(canonical([scope,step,watermark]))
                    result.append((work_id,bound['job_id'],bound['request_id'],canonical(scope),canonical(step),watermark))
                    if rank==0 and job['state'] in ('running','waiting_repair','waiting_verification','needs_input'):
                        self.urgent.add(work_id)
        return result

    def _admit(self,discovered):
        """Persist admitted work before offering it to the bounded observer queue."""
        with closing(sqlite3.connect(self.path,timeout=2)) as db,db:
            db.execute('BEGIN IMMEDIATE')
            db.execute("""DELETE FROM memory_pending_v54 WHERE work_id IN
                (SELECT work_id FROM memory_duties_v47)""")
            count,tail=db.execute("SELECT COUNT(*),COALESCE(MAX(last_offer),0) FROM memory_pending_v54").fetchone()
            for work in discovered:
                if db.execute("SELECT 1 FROM memory_duties_v47 WHERE work_id=?",(work[0],)).fetchone():continue
                # New work queues behind previously offered work; no silent eviction.
                count+=db.execute("INSERT OR IGNORE INTO memory_pending_v54 VALUES(?,?,?,?,?,?,?,?)",
                                  (*work,self.clock(),tail)).rowcount

    def _packet(self,row):
        """Return (packet,stale). A paused job keeps its admitted work."""
        scope=json.loads(row['scope']);step=json.loads(row['step'])
        if (scope['job_id']!=row['job_id'] or scope['request_id']!=row['request_id']
            or sha(canonical([scope,step,row['watermark']]))!=row['work_id']):
            return None,True
        bound=live_scope(self.job_db,row['job_id'],row['request_id'],states=(*DUTY_STATES,'paused'))
        if not bound or signature(bound)!=scope:return None,True
        with closing(reader(self.job_db)) as db:
            job=db.execute("SELECT state FROM jobs WHERE id=?",(row['job_id'],)).fetchone()
            if not job:return None,True
            if job['state']=='paused':return None,False
            if job['state'] not in DUTY_STATES:return None,True
            if step['id']:
                actual=db.execute("SELECT path,description FROM job_steps WHERE id=? AND job_id=?",
                                  (step['id'],row['job_id'])).fetchone()
                if not actual or (actual['path'],actual['description'])!=(step['path'],step['description']):
                    return None,True
        # A stage advancing from planned to saved does not invalidate late
        # research for an otherwise unchanged active project.
        return dict(project=bound['project'],chat_id=bound['chat_id'],original=bound['original'],
                    job_id=bound['job_id'],focus=(step['path']+': '+step['description'])[:500],
                    phase='anticipatory_recall',scope='duty:'+row['work_id'],
                    cancelled=lambda b=bound:not self._still_current(b)),False

    def maintenance_tick(self):
        """One bounded maintenance batch on the existing Memory thread.

        The durable due date lives in SQLite; the local throttle only avoids
        repeated contention or unnecessary checks. A failure cannot suppress
        normal recall, and a restart checks the persisted due date again.
        """
        now=int(self.clock())
        if now<self._maintenance_check_at:return
        self._maintenance_check_at=now+300
        try:
            result=maintain_negative_recall(self.job_db,now=now)
            if result['status'] in ('not_due','complete'):
                self._maintenance_check_at=result['due']
            if result['status'] in ('batch','complete'):
                from .flight_recorder import record
                record(self.job_db.parent,'memory','negative_recall_maintenance',**result)
        except (OSError,sqlite3.Error,ValueError,TypeError,KeyError,OverflowError) as exc:
            # Keep the persisted occurrence due, and retry on a later scan.
            # Report only the exception class; no project data in diagnostics.
            try:
                from .flight_recorder import record
                record(self.job_db.parent,'memory','negative_recall_maintenance_deferred',
                       level='WARNING',error_type=type(exc).__name__)
            except (OSError,sqlite3.Error,ValueError,TypeError):pass

    def scan(self):
        """Memory-thread only: bounded discovery, durable admission, fair replay.

        Offers rotate across admitted work, even if the in-memory observer
        queue is full or a recall is deferred. No inference or foreground wait.
        """
        self._admit(self._discover())
        self.maintenance_tick()
        with closing(reader(self.path)) as db:
            # One priority slot, at least one fair slot. Single-slot scans
            # remain fair; no work is discarded to make space.
            rows=[]
            if OFFER_DUTIES>1 and self.urgent:
                marks=','.join('?' for _ in self.urgent)
                row=db.execute("SELECT * FROM memory_pending_v54 WHERE work_id IN ("+marks+
                               ") ORDER BY last_offer,created,rowid LIMIT 1",tuple(sorted(self.urgent))).fetchone()
                if row:rows.append(dict(row))
            if rows:
                rows.extend(dict(r) for r in db.execute("""SELECT * FROM memory_pending_v54
                    WHERE work_id<>? ORDER BY last_offer,created,rowid LIMIT ?""",
                    (rows[0]['work_id'],OFFER_DUTIES-1)))
            else:
                rows=[dict(r) for r in db.execute("""SELECT * FROM memory_pending_v54
                    ORDER BY last_offer,created,rowid LIMIT ?""",(OFFER_DUTIES,))]
        packets=[];stale=[]
        for row in rows:
            try:packet,obsolete=self._packet(row)
            except (ValueError,TypeError,KeyError):packet,obsolete=None,True
            except (OSError,sqlite3.Error):packet,obsolete=None,False
            if obsolete:stale.append(row['work_id'])
            elif packet:packets.append(dict(packet,priority=row['work_id'] in self.urgent))
        # Do not hold a memory write transaction while inspecting other stores.
        # Rotate paused/transient offers too, so unrelated duties remain eligible.
        with closing(sqlite3.connect(self.path,timeout=2)) as db,db:
            db.execute('BEGIN IMMEDIATE')
            db.executemany("DELETE FROM memory_pending_v54 WHERE work_id=?",[(x,) for x in stale])
            tail=db.execute("SELECT COALESCE(MAX(last_offer),0) FROM memory_pending_v54").fetchone()[0]
            for offset,row in enumerate(rows,1):
                db.execute("UPDATE memory_pending_v54 SET last_offer=? WHERE work_id=?",
                           (tail+offset,row['work_id']))
        return packets

    def complete(self,packet,selected):
        """Persist selection/no-match, not new knowledge claims or authorizations."""
        if packet.get('phase')!='anticipatory_recall' or not packet.get('scope','').startswith('duty:'):return
        work_id=packet['scope'][5:]
        if len(work_id)!=64:return
        with closing(reader(self.path)) as db:
            pending=db.execute("SELECT * FROM memory_pending_v54 WHERE work_id=?",(work_id,)).fetchone()
        if not pending:return
        expected,stale=self._packet(dict(pending))
        if stale or not expected or any(expected[k]!=packet.get(k) for k in
                ('project','chat_id','original','job_id','focus','phase','scope')):return
        bound=live_scope(self.job_db,pending['job_id'],pending['request_id'],states=DUTY_STATES)
        if not bound or signature(bound)!=json.loads(pending['scope']):return
        if len(selected)>3 or any(not evidence_eligible(x) for x in selected):raise ValueError('Invalid memory duty evidence')
        record={'work_id':work_id,'scope':signature(bound),'focus':packet['focus'],'phase':packet['phase'],
                'outcome':'findings' if selected else 'no_relevant_evidence','findings':selected}
        with closing(sqlite3.connect(self.path,timeout=2)) as db,db:
            db.execute('BEGIN IMMEDIATE')
            if not db.execute("SELECT 1 FROM memory_pending_v54 WHERE work_id=?",(work_id,)).fetchone():return
            db.execute("""INSERT OR IGNORE INTO memory_duties_v47 VALUES(?,?,?,?,?,?,?,?,?,?)""",
                (work_id,bound['job_id'],bound['request_id'],canonical(signature(bound)),packet['focus'],
                 packet['phase'],record['outcome'],canonical(selected),sha(canonical(record)),self.clock()))
            db.execute("DELETE FROM memory_pending_v54 WHERE work_id=?",(work_id,))

    def has_reports(self,job_id):
        if not job_id:return False
        try:
            with closing(reader(self.path,timeout=.05)) as db:
                return bool(db.execute("SELECT 1 FROM memory_duties_v47 WHERE job_id=? AND outcome='findings' LIMIT 1",
                                       (job_id,)).fetchone())
        except (OSError,sqlite3.Error):return False

    def historical_records(self,job_id):
        """Bounded prior selected records; caller must revalidate scope and evidence."""
        if not job_id:return []
        result=[]
        try:
            with closing(reader(self.path,timeout=.05)) as db:
                rows=db.execute("""SELECT findings FROM memory_duties_v47 WHERE job_id=?
                    AND outcome='findings' ORDER BY completed DESC,work_id LIMIT 16""",(job_id,)).fetchall()
            for row in rows:
                try:
                    for item in json.loads(row['findings']):
                        if isinstance(item,dict) and item.get('kind')=='cross_project_test_observation' and item not in result:
                            result.append(item)
                            if len(result)>=8:return result
                except (ValueError,TypeError):continue
        except (OSError,sqlite3.Error):pass
        return result

    def advice_records(self,*,project,chat_id,original,job_id,current):
        if not job_id or not current:return []
        result=[];seen=set();scopes={}
        for row in _report_pages(self.path,"job_id=? AND outcome='findings'",(job_id,)):
            req=row['request_id']
            if req not in scopes:
                scopes[req]=live_scope(self.job_db,job_id,req,states=DUTY_STATES,timeout=.05)
            bound=scopes[req]
            if not bound or bound['original']!=original or (bound['project'],bound['chat_id'])!=(str(project),chat_id):continue
            findings=json.loads(row['findings'])
            record={'work_id':row['work_id'],'scope':signature(bound),'focus':row['focus'],'phase':row['phase'],
                    'outcome':row['outcome'],'findings':findings}
            if signature(bound)!=json.loads(row['scope']) or sha(canonical(record))!=row['receipt_sha']:continue
            for finding in findings:
                if finding['id'] not in seen and current.get(finding['id'])==finding and evidence_eligible(finding):
                    result.append(finding);seen.add(finding['id'])
                if len(result)>=3:return result
        return result

def observed_record(db,bound,item,*,job_db=None,focus=''):
    """Read-only evidence check for journal and step records. Other receipts
    remain opaque references until the existing governed advice checkpoint."""
    ident=item['id']
    if len(ident)<2 or not ident[1:].isdigit():return None
    if ident.startswith('N'):
        row=db.execute("""SELECT n.* FROM task_memory_notes n JOIN jobs j ON j.id=n.job_id
            WHERE n.id=? AND j.project=? AND j.chat_id=? AND n.spec_sha=?""",
            (int(ident[1:]),bound['project'],bound['chat_id'],bound['spec_sha'])).fetchone()
        if not row:return None
        from .memory_consolidation import recall_group
        actual=recall_group(db,row,bound['project'],bound['chat_id'],bound['spec_sha']) or {
            'id':ident,'kind':'historical_'+row['role'],'focus':row['focus'][:100],
            'observation':row['note'][:220],'evidence':row['evidence_sha'][:64]}
    elif ident.startswith('S'):
        row=db.execute("SELECT id,path,description,state,outcome FROM job_steps WHERE id=? AND job_id=? AND state IN ('saved','verified','failed')",
                       (int(ident[1:]),bound['job_id'])).fetchone()
        if not row:return None
        actual={'id':ident,'kind':'historical_queue_state','focus':row['path'][:100],
                'observation':(row['state']+': '+row['outcome'])[:220],'evidence':sha(canonical(dict(row)))}
    elif ident.startswith('V') and job_db is not None:
        from .conversation_memory import production_examples
        records=production_examples(job_db,project=bound['project'],chat_id=bound['chat_id'],
            original=bound['original'],focus=focus,job_id=bound['job_id'],expected=[item])
        if not records:return None
        actual=records[0]
    elif ident.startswith(('T','M')):
        return {'id':ident,'evidence':item['evidence'],'scope':'Historical receipt reference; recheck at scoped review'}
    else:return None
    if actual!=item or not evidence_eligible(actual):return None
    return {'id':ident,'evidence':actual['evidence'],'observation':actual['observation']}

def observe_memory_duties(job_db,*,clock=time.time,job_id=None,request_id=None):
    """Both societies independently read exact, current, advisory report receipts.

    Journal findings are read-only revalidated and presented as scoped historical
    observations. Tool references stay opaque until the existing governed advice
    checkpoint. No index maintenance or inference occurs in either society.
    """
    empty={'available':False,'reports':[]}
    try:
        path=Path(job_db).parent/'memory-duty.sqlite3'
        if job_id is not None and (type(job_id) is not int or job_id<=0):return empty
        if request_id is not None and (type(request_id) is not int or request_id<=0 or job_id is None):return empty
        where="outcome='findings'";params=[]
        if job_id is not None:where+=' AND job_id=?';params.append(job_id)
        if request_id is not None:where+=' AND request_id=?';params.append(request_id)
        result=[]
        for row in _report_pages(path,where,params):
            try:
                bound=live_scope(job_db,row['job_id'],row['request_id'],states=DUTY_STATES,timeout=.05)
                if not bound or signature(bound)!=json.loads(row['scope']):continue
                findings=json.loads(row['findings'])
                record={'work_id':row['work_id'],'scope':signature(bound),'focus':row['focus'],'phase':row['phase'],
                        'outcome':row['outcome'],'findings':findings}
                if not isinstance(findings,list) or sha(canonical(record))!=row['receipt_sha'] or not 1<=len(findings)<=3:continue
                with closing(reader(job_db,timeout=.05)) as source:
                    checked=[observed_record(source,bound,v,job_db=job_db,focus=row['focus']) for v in findings]
                if any(v is None for v in checked):continue
                result.append({'job_id':row['job_id'],'request_id':row['request_id'],
                    'scope_sha':sha(canonical(signature(bound))),'receipt_sha':row['receipt_sha'],
                    'records':checked,
                    'sender':'memory','recipients':['janus','sentinel'],'authority':False})
            except (ValueError,TypeError,KeyError,AttributeError,IndexError):continue
            if len(result)>=4:break
        return {'available':True,'reports':result}
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):return empty


def inspection_records(path,project,limit=80):
    """Bounded historical receipt metadata for the selected workspace only.

    Does not rerank, refresh the index, expose unrelated text, or claim that
    the receipt is still eligible for delivery. Relevance remains advisory.
    """
    if not project or project=='(general)':return []
    limit=max(1,min(100,int(limit)))
    result=[]
    with closing(reader(path,timeout=.15)) as db:
        rows=db.execute("""SELECT work_id,job_id,request_id,scope,focus,phase,outcome,findings,
                         receipt_sha,completed FROM memory_duties_v47
                         ORDER BY completed DESC,work_id""")
        for row in rows:
            try:
                scope=json.loads(row['scope'])
                if scope.get('project')!=str(project):continue
                findings=json.loads(row['findings'])
                record={'work_id':row['work_id'],'scope':scope,'focus':row['focus'],'phase':row['phase'],
                        'outcome':row['outcome'],'findings':findings}
                if not isinstance(findings,list) or sha(canonical(record))!=row['receipt_sha']:continue
                result.append({'work_id':row['work_id'],'job_id':row['job_id'],
                    'request_id':row['request_id'],'focus':row['focus'],'phase':row['phase'],
                    'outcome':row['outcome'],'finding_count':len(findings),'receipt_sha':row['receipt_sha'],
                    'completed':row['completed'],'findings':findings})
                if len(result)>=limit:break
            except (ValueError,TypeError,AttributeError):continue
    return result




def _expired_empty_conversation_receipts(db,due,batch):
    """Only superseded, empty derived recall selections, never user messages."""
    if not db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='conversation_memory_v66'").fetchone():
        return []
    rows=db.execute("""SELECT m.*,c.project,c.chat_id,c.prompt,c.mode
        FROM conversation_memory_v66 m
        JOIN conv_db.conversation_requests c ON c.id=m.request_id
        WHERE m.completed<=? AND m.body LIKE '%"selected":[]%'
        AND c.state='responded'
        AND EXISTS(SELECT 1 FROM conv_db.conversation_requests n
            WHERE n.project=c.project AND n.chat_id=c.chat_id AND n.id>c.id)
        AND NOT EXISTS(SELECT 1 FROM jobs_db.jobs a WHERE a.project=c.project
            AND a.state NOT IN ('complete','responded','cancelled'))
        AND NOT EXISTS(SELECT 1 FROM conv_db.conversation_requests a WHERE a.project=c.project
            AND a.state NOT IN ('responded','cancelled'))
        AND NOT EXISTS(SELECT 1 FROM conv_db.project_drafts a WHERE a.project=c.project AND a.state='draft')
        AND NOT EXISTS(SELECT 1 FROM conv_db.scheduled_conversations_v1 a
            WHERE a.project=c.project AND a.state='scheduled')
        AND NOT EXISTS(SELECT 1 FROM memory_pending_v54 a
            JOIN jobs_db.jobs j ON j.id=a.job_id WHERE j.project=c.project)
        ORDER BY m.completed,m.work_key LIMIT ?""",(due,batch)).fetchall()
    recover=[]
    for row in rows:
        item=dict(row)
        identity=dict(id=item['request_id'],project=item.pop('project'),
                      chat_id=item.pop('chat_id'),mode=item.pop('mode'),
                      prompt_sha=sha(item.pop('prompt')))
        body=json.loads(item['body'])
        if (set(body)!={'key','identity','section_sha','selected'}
            or body['key']!=item['work_key'] or body['identity']!=identity
            or body['selected']!=[] or sha(canonical(body))!=item['receipt_sha']):
            raise ValueError('Conversation recall receipt changed; maintenance deferred')
        recover.append(item)
    return recover



def _retire_negative_recovery(db,due,batch):
    """Retire only verified empty-recall recovery copies from earlier cycles.

    Called only after the current sweep has exhausted eligible records.
    Keep the current cycle's copies until a subsequent sweep reaches this
    point. Never touch the permanent archive or positive/unknown findings.
    """
    import zlib
    rows=db.execute("""SELECT digest,due,body,records FROM negative_recall_recovery_u10
        WHERE due<? ORDER BY due,digest LIMIT ?""",(due,batch)).fetchall()
    for row in rows:
        try:
            raw=zlib.decompress(row['body']).decode('utf-8')
            items=json.loads(raw)
            if (sha(raw)!=row['digest'] or not isinstance(items,list)
                or not 1<=len(items)<=64 or row['records']!=len(items)):
                raise ValueError('Invalid recovery batch identity')
            for item in items:
                if set(item)=={'work_id','job_id','request_id','scope','focus','phase',
                              'outcome','findings','receipt_sha','completed'}:
                    if item['outcome']!='no_relevant_evidence' or json.loads(item['findings'])!=[]:
                        raise ValueError('Recovery copy contains nonempty duty evidence')
                    record={'work_id':item['work_id'],'scope':json.loads(item['scope']),
                            'focus':item['focus'],'phase':item['phase'],
                            'outcome':item['outcome'],'findings':[]}
                elif set(item)=={'work_key','request_id','body','receipt_sha','completed'}:
                    record=json.loads(item['body'])
                    if (set(record)!={'key','identity','section_sha','selected'}
                        or record['key']!=item['work_key']
                        or record['identity']['id']!=item['request_id'] or record['selected']!=[]):
                        raise ValueError('Recovery copy contains nonempty conversation evidence')
                else:
                    raise ValueError('Unknown recovery record')
                if sha(canonical(record))!=item['receipt_sha'] or item['completed']>row['due']:
                    raise ValueError('Recovery receipt mismatch')
        except (zlib.error,UnicodeError,ValueError,TypeError,KeyError,AttributeError) as exc:
            raise ValueError('Recovery copy retirement deferred: integrity or classification failed') from exc
    # Verify the entire bounded batch first; enclosing transaction rolls back
    # on failure. Only SQLite free-page reuse is implied, not physical shrink.
    for row in rows:
        if db.execute('DELETE FROM negative_recall_recovery_u10 WHERE digest=? AND due=?',
                      (row['digest'],row['due'])).rowcount!=1:
            raise ValueError('Recovery copy changed during retirement')
    return len(rows)


def _maintenance_pages(db):
    """Measure SQLite database pages, not filesystem capacity or WAL length."""
    size=db.execute('PRAGMA main.page_size').fetchone()[0]
    pages=db.execute('PRAGMA main.page_count').fetchone()[0]
    free=db.execute('PRAGMA main.freelist_count').fetchone()[0]
    if type(size) is not int or size<=0 or not 0<=free<=pages:
        raise ValueError('Invalid SQLite maintenance page accounting')
    return {'allocated_bytes':pages*size,'reusable_bytes':free*size}

def _maintenance_result(db,before,result):
    after=_maintenance_pages(db)
    return dict(result,**after,
                reusable_bytes_delta=after['reusable_bytes']-before['reusable_bytes'],
                allocated_bytes_delta=after['allocated_bytes']-before['allocated_bytes'])

def _maintenance_retained(db):
    # Report remaining records, not an inferred count of valuable memories.
    # At sweep completion, remaining negatives were protected or ineligible
    # for this occurrence. Positive findings and pending duties are untouched.
    duty,negative,positive=db.execute("""SELECT COUNT(*),
        COUNT(CASE WHEN outcome='no_relevant_evidence' AND findings='[]' THEN 1 END),
        COUNT(CASE WHEN outcome='findings' THEN 1 END) FROM memory_duties_v47""").fetchone()
    conversation=0
    if db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='conversation_memory_v66'").fetchone():
        conversation=db.execute('SELECT COUNT(*) FROM conversation_memory_v66').fetchone()[0]
    pending=db.execute('SELECT COUNT(*) FROM memory_pending_v54').fetchone()[0]
    recovery=db.execute('SELECT COUNT(*) FROM negative_recall_recovery_u10').fetchone()[0]
    return {'retained_duty_records':duty,'retained_negative_duty_records':negative,
            'retained_positive_duty_records':positive,'retained_conversation_records':conversation,
            'protected_pending_duties':pending,'retained_recovery_batches':recovery}

def maintain_negative_recall(job_db, *, now, batch=64):
    """Six-calendar-month maintenance of negative derived recall receipts.

    Keep findings, original notes, all project history, pending duties, and
    anything in an active or potentially resumable project. One transaction
    owns both removal and its verified compressed recovery copy. No physical
    disk-space claim is made: SQLite can reuse freed pages. The caller must
    defer on contention and must not invoke this from the foreground.
    """
    import zlib
    from .intelligence_calendar import expected
    if type(now) is not int or now < 0 or type(batch) is not int or not 1 <= batch <= 64:
        raise ValueError('Invalid memory maintenance clock or batch')
    job_db=Path(job_db).resolve(strict=True)
    duty=job_db.parent/'memory-duty.sqlite3'
    conv=job_db.parent/'conversations.sqlite3'
    # Missing databases are not permission to classify anything as inactive.
    if not duty.is_file() or not conv.is_file():
        return {'status':'deferred','removed':0}
    with closing(sqlite3.connect(duty.as_uri()+'?mode=rw',uri=True,timeout=.05)) as db,db:
        db.row_factory=sqlite3.Row
        db.execute('ATTACH DATABASE ? AS jobs_db',(job_db.as_uri()+'?mode=rw',))
        db.execute('ATTACH DATABASE ? AS conv_db',(conv.as_uri()+'?mode=rw',))
        # Only the duty database is written. Reserve the attached databases
        # too, so a project cannot change state between selection and removal.
        db.execute('BEGIN IMMEDIATE')
        db.execute("""CREATE TABLE IF NOT EXISTS negative_recall_maintenance_u10(
            singleton INTEGER PRIMARY KEY CHECK(singleton=1),
            anchor INTEGER NOT NULL,due INTEGER NOT NULL)""")
        db.execute("""CREATE TABLE IF NOT EXISTS negative_recall_recovery_u10(
            digest TEXT PRIMARY KEY,due INTEGER NOT NULL,
            body BLOB NOT NULL,records INTEGER NOT NULL)""")
        db.execute('INSERT OR IGNORE INTO negative_recall_maintenance_u10 VALUES(1,?,?)',
                   (now,expected(now,now,6)))
        anchor,due=db.execute('SELECT anchor,due FROM negative_recall_maintenance_u10 WHERE singleton=1').fetchone()
        if now<due:return {'status':'not_due','due':due,'removed':0}
        # Recovery copies and SQLite journal writes need genuine free space.
        # Reuse the existing state reserve; no new cap or cleanup authority.
        from .disk_gate import require_storage
        require_storage(job_db.parent,temp=job_db.parent)
        before=_maintenance_pages(db)
        # Failed jobs and requests may be retried; unknown states are protected.
        rows=db.execute("""SELECT m.*,j.project AS owner_project,j.chat_id AS owner_chat,
            j.prompt AS job_prompt,j.approval_key AS job_approval,c.prompt AS request_prompt
            FROM memory_duties_v47 m JOIN jobs_db.jobs j ON j.id=m.job_id
            JOIN conv_db.conversation_requests c ON c.id=m.request_id
            WHERE m.completed<=? AND m.outcome='no_relevant_evidence' AND m.findings='[]'
            AND j.state IN ('complete','responded','cancelled')
            AND c.state='responded' AND c.project=j.project AND c.chat_id=j.chat_id
            AND NOT EXISTS(SELECT 1 FROM jobs_db.jobs a WHERE a.project=j.project
                AND a.state NOT IN ('complete','responded','cancelled'))
            AND NOT EXISTS(SELECT 1 FROM conv_db.conversation_requests a WHERE a.project=j.project
                AND a.state NOT IN ('responded','cancelled'))
            AND NOT EXISTS(SELECT 1 FROM conv_db.project_drafts a WHERE a.project=j.project AND a.state='draft')
            AND NOT EXISTS(SELECT 1 FROM conv_db.scheduled_conversations_v1 a
                WHERE a.project=j.project AND a.state='scheduled')
            AND NOT EXISTS(SELECT 1 FROM memory_pending_v54 a WHERE a.job_id=j.id)
            ORDER BY m.completed,m.work_id LIMIT ?""",(due,batch)).fetchall()
        recover=[]
        for row in rows:
            item=dict(row)
            project=item.pop('owner_project');chat=item.pop('owner_chat')
            job_prompt=item.pop('job_prompt');approval=item.pop('job_approval')
            request_prompt=item.pop('request_prompt')
            scope=json.loads(item['scope'])
            if scope!={'project':project,'chat_id':chat,'job_id':item['job_id'],
                       'request_id':item['request_id'],'spec_sha':sha(request_prompt),
                       'approval_key':approval,'job_sha':sha(job_prompt)} or not approval:
                raise ValueError('Negative recall scope changed; maintenance deferred')
            record={'work_id':item['work_id'],'scope':scope,'focus':item['focus'],
                    'phase':item['phase'],'outcome':item['outcome'],'findings':[]}
            if item['receipt_sha']!=sha(canonical(record)):
                raise ValueError('Negative recall receipt changed; maintenance deferred')
            recover.append(item)
        table='memory_duties_v47'
        if not recover:
            recover=_expired_empty_conversation_receipts(db,due,batch)
            table='conversation_memory_v66'
        if not recover:
            retired=_retire_negative_recovery(db,due,batch)
            if retired:
                return _maintenance_result(db,before,{'status':'batch','due':due,'removed':0,'recovery_copies_retired':retired})
            # Advance from the completed occurrence, not the wall clock.
            # An offline interval may span multiple scheduled sweeps. Each
            # remains due until processed, including records created after
            # the earlier cutoff. The existing worker performs one batch at
            # a time; no catch-up loop or foreground wait is introduced.
            next_due=expected(anchor,due,6)
            db.execute('UPDATE negative_recall_maintenance_u10 SET due=? WHERE singleton=1',(next_due,))
            return _maintenance_result(db,before,dict(status='complete',due=next_due,removed=0,**_maintenance_retained(db)))
        encoded=canonical(recover);digest=sha(encoded)
        compressed=zlib.compress(encoded.encode('utf-8'))
        db.execute('INSERT OR IGNORE INTO negative_recall_recovery_u10 VALUES(?,?,?,?)',
                   (digest,due,compressed,len(recover)))
        saved=db.execute('SELECT body,records FROM negative_recall_recovery_u10 WHERE digest=?',(digest,)).fetchone()
        if saved['records']!=len(recover) or zlib.decompress(saved['body']).decode('utf-8')!=encoded:
            raise ValueError('Negative recall recovery copy failed integrity check')
        for item in recover:
            if db.execute('DELETE FROM '+table+' WHERE '+('work_id' if table=='memory_duties_v47' else 'work_key')+'=? AND receipt_sha=?',
                          (item['work_id' if table=='memory_duties_v47' else 'work_key'],item['receipt_sha'])).rowcount!=1:
                raise ValueError('Negative recall changed during maintenance')
        return _maintenance_result(db,before,{'status':'batch','due':due,'removed':len(recover),
                'recovery_sha':digest,'logical_bytes_removed':len(encoded.encode('utf-8')),
                'recovery_bytes':len(compressed)})
