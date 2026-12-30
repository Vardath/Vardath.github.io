"""Durable role tasks attached to the authoritative conversation database.

Only the currently supported, explicitly requested staged MIDI adapter is
registered. No model can issue arbitrary commands or publish project files.
The host claims dependency-ready stages transactionally. A lost lease is
interrupted, never automatically replayed. This shares the existing conversation
DB so cancellation and final handoff cannot race a separate state store.
"""
import hashlib
import json
import sqlite3
import uuid
from contextlib import contextmanager
from pathlib import Path
from .agent_contract import canonical_sha,validate_creative_assignment
from .creative_core import is_midi_request,request_packet,inspect_midi
from .team_plan import is_team_request,TEAM_STAGES

MAX_PENDING=32
STAGES=(('compose','multimedia',()),('verify','host',('compose',)))
def eligible(row):
    if not row or ('discussion_chat' in row.keys() and row['discussion_chat']) or row['mode']!='chat' or not (is_midi_request(row['prompt']) or is_team_request(row['prompt'])):
        return False
    try:
        from .book_translation import inline_request
        return len(row['prompt'])<=1400 and json.loads(row['attachments'])==[] and inline_request(row['prompt']) is None
    except (ValueError,TypeError,KeyError):return False

def binding(row):
    return canonical_sha({k:row[k] for k in ('id','project','chat_id','mode','prompt','attachments')})

def scope(row,attempt):
    return 'conversation:'+str(row['id'])+':attempt:'+str(attempt)+':'+binding(row)

class DelegationError(ValueError):pass

def run_midi_turn(store, ident, compose, cancelled, notify):
    """Run one already-claimed ordinary-chat MIDI turn through the real stores."""
    task=store.claim(ident,'multimedia')
    if not task or cancelled():
        raise RuntimeError('Creative assignment interrupted before inference')
    folder,receipt=compose(requester='user',scope=task['scope'],brief=task['brief'],
                           cancelled=cancelled,notify=notify)
    if cancelled():
        raise RuntimeError('Creative assignment interrupted before handoff')
    store.composed(task,folder,receipt)
    check=store.claim(ident,'host')
    if not check or cancelled():
        raise RuntimeError('Creative verification interrupted')
    return folder,receipt,store.verify_and_deliver(check)


class DelegationStore:
    def __init__(self,path,artifact_root):
        self.path=Path(path)
        self.artifact_root=Path(artifact_root).resolve()
        with self.db() as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS agent_batches_v39(
                    request_id INTEGER PRIMARY KEY,binding TEXT NOT NULL,
                    attempt INTEGER NOT NULL,state TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS agent_stages_v39(
                    request_id INTEGER NOT NULL,attempt INTEGER NOT NULL,
                    stage TEXT NOT NULL,role TEXT NOT NULL,state TEXT NOT NULL,
                    lease TEXT,receipt TEXT,PRIMARY KEY(request_id,attempt,stage));
                CREATE TABLE IF NOT EXISTS agent_edges_v39(
                    request_id INTEGER NOT NULL,attempt INTEGER NOT NULL,
                    stage TEXT NOT NULL,dependency TEXT NOT NULL,
                    PRIMARY KEY(request_id,attempt,stage,dependency));
                CREATE TABLE IF NOT EXISTS agent_events_v39(
                    id INTEGER PRIMARY KEY AUTOINCREMENT,request_id INTEGER NOT NULL,
                    attempt INTEGER NOT NULL,stage TEXT NOT NULL,event TEXT NOT NULL,
                    stamp TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
            """)
    @contextmanager
    def db(self):
        db=sqlite3.connect(self.path,timeout=3)
        db.row_factory=sqlite3.Row
        try:
            with db:yield db
        finally:db.close()
    @staticmethod
    def _request(db,ident):
        return db.execute('SELECT * FROM conversation_requests WHERE id=?',(ident,)).fetchone()
    @staticmethod
    def _superseded(db,row):
        return bool(db.execute("""SELECT 1 FROM specification_amendments a
            JOIN conversation_requests c ON c.id=a.request_id
            WHERE c.chat_id=? AND c.project=? AND a.request_id>? LIMIT 1""",
            (row['chat_id'],row['project'],row['id'])).fetchone())
    @staticmethod
    def _event(db,ident,attempt,stage,event):
        db.execute('INSERT INTO agent_events_v39(request_id,attempt,stage,event) VALUES(?,?,?,?)',
                   (ident,attempt,stage,event))
    def recover(self):
        """After application restart, never replay a possibly completed native action."""
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            rows=db.execute("SELECT * FROM agent_batches_v39 WHERE state='running'").fetchall()
            for b in rows:
                ident,attempt=b['request_id'],b['attempt']
                db.execute("UPDATE agent_batches_v39 SET state='interrupted' WHERE request_id=?",(ident,))
                db.execute("""UPDATE agent_stages_v39 SET state='interrupted'
                    WHERE request_id=? AND attempt=? AND state IN ('queued','running')""",(ident,attempt))
                db.execute("""UPDATE conversation_requests SET state='failed',
                    detail='Creative task interrupted; inspect staged artifacts before explicit Retry'
                    WHERE id=? AND state IN ('pending','running','waiting_restart')""",(ident,))
                self._event(db,ident,attempt,'batch','interrupted')
            return len(rows)
    def next_candidate(self,*,exclude_chat=None,priority=None):
        with self.db() as db:
            # Respect chat ordering; do not overtake a preceding unresolved
            # conversation in the same thread. Other threads are independent.
            rows=db.execute("""SELECT c.*,EXISTS(SELECT 1 FROM discussion_chat_requests d
                WHERE d.request_id=c.id) AS discussion_chat FROM conversation_requests c
                WHERE c.state='pending' AND NOT EXISTS(
                    SELECT 1 FROM conversation_requests old
                    WHERE old.chat_id=c.chat_id AND old.project=c.project
                    AND old.id<c.id AND old.state IN ('pending','running','waiting_sources'))
                ORDER BY c.id LIMIT ?""",(512 if priority is not None else MAX_PENDING,)).fetchall()
            if priority is not None:rows=sorted((dict(r) for r in rows if priority.allowed(dict(r))),key=priority.key)
            for row in rows:
                if row['chat_id']!=exclude_chat and eligible(row):return dict(row)
            return None
    @staticmethod
    def translation_turn(row):
        """Only explicit local document/book translations; not discussion or analysis."""
        from .book_translation import requested,inline_request
        from .book_library import intent
        if row['mode']!='chat' or not requested(row['prompt']):
            return False
        attachments=json.loads(row.get('attachments') or '[]')
        if not attachments and inline_request(row['prompt']):
            return True
        return not row.get('discussion_chat') and intent(row['prompt'],attachments)

    def next_translation(self,*,priority=None):
        """Dedicated translation work may run beside independent project jobs."""
        with self.db() as db:
            rows=db.execute("""SELECT c.*,EXISTS(SELECT 1 FROM discussion_chat_requests d
                WHERE d.request_id=c.id) AS discussion_chat FROM conversation_requests c
                WHERE c.state='pending' AND c.mode='chat'
                AND c.resource_retry_at<=CAST(strftime('%s','now') AS INTEGER)
                AND NOT EXISTS(SELECT 1 FROM semantic_owner_requests owner WHERE owner.request_id=c.id)
                AND NOT EXISTS(SELECT 1 FROM conversation_requests old
                    WHERE old.chat_id=c.chat_id AND old.project=c.project
                    AND old.id<c.id AND old.state IN ('pending','running','waiting_sources'))
                ORDER BY c.id LIMIT 512""").fetchall()
        rows=[dict(r) for r in rows]
        if priority is not None:
            rows=sorted((r for r in rows if priority.allowed(r)),key=priority.key)
        return next((r for r in rows if self.translation_turn(r)),None)

    def next_foreground(self,*,priority=None):
        """First noncreative thread head, except dedicated subject review."""
        from .subject_recall import intent as subject_intent,evidence_intent
        with self.db() as db:
            rows=db.execute("""SELECT c.*,EXISTS(SELECT 1 FROM discussion_chat_requests d
                WHERE d.request_id=c.id) AS discussion_chat FROM conversation_requests c
                WHERE c.state='pending' AND c.resource_retry_at<=CAST(strftime('%s','now') AS INTEGER) AND NOT EXISTS(
                    SELECT 1 FROM conversation_requests old
                    WHERE old.chat_id=c.chat_id AND old.project=c.project
                    AND old.id<c.id AND old.state IN ('pending','running','waiting_sources'))
                ORDER BY c.id LIMIT ?""",(512 if priority is not None else MAX_PENDING,)).fetchall()
            if priority is not None:rows=sorted((dict(r) for r in rows if priority.allowed(dict(r))),key=priority.key)
            for row in rows:
                # A busy receptionist must never cause explicit recall to
                # fall through to the Planner's ordinary shallow chat route.
                if row['mode']=='chat' and (subject_intent(row['prompt']) or evidence_intent(row['prompt'])):continue
                if not eligible(row) and not self.translation_turn(dict(row)):return dict(row)
            return None

    def next_subject(self,*,priority):
        """Read-only local subject turns survive selecting another desktop chat."""
        from .subject_recall import intent as subject_intent,evidence_intent
        with self.db() as db:
            mobile_table=db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='mobile_request_receipts'").fetchone()
            local_only=" AND NOT EXISTS(SELECT 1 FROM mobile_request_receipts m WHERE m.request_id=c.id)" if mobile_table else ""
            rows=db.execute("""SELECT c.*,EXISTS(SELECT 1 FROM discussion_chat_requests d
                WHERE d.request_id=c.id) AS discussion_chat FROM conversation_requests c
                WHERE c.state='pending' AND c.mode='chat' AND c.attachments='[]'
                AND length(c.prompt)<=3200
                AND c.resource_retry_at<=CAST(strftime('%s','now') AS INTEGER)
                AND NOT EXISTS(SELECT 1 FROM semantic_owner_requests owner WHERE owner.request_id=c.id)
                """+local_only+" ORDER BY c.id").fetchall()
            for raw in rows:
                row=dict(raw)
                if callable(getattr(priority,'is_removed',None)) and priority.is_removed(row['project']):continue
                if subject_intent(row['prompt']) or evidence_intent(row['prompt']):return row
        return None

    def next_interactive(self,project,chat_id,*,priority,dedicated=False,mobile_only=False):
        """Find a read-only foreground turn without consuming queued work."""
        from .interactive_chat import ordinary_advice,team_handoff
        from .chat_capabilities import bounded_interactive_attachment
        if dedicated and callable(getattr(priority,'is_removed',None)) and priority.is_removed(project):
            return None
        with self.db() as db:
            mobile_filter=(" AND EXISTS(SELECT 1 FROM mobile_request_receipts m WHERE m.request_id=c.id)" if mobile_only else "")
            rows=db.execute("""SELECT c.*,EXISTS(SELECT 1 FROM discussion_chat_requests d
                WHERE d.request_id=c.id) AS discussion_chat FROM conversation_requests c
                WHERE c.state='pending' AND c.mode='chat' AND c.project=? AND c.chat_id=?
                AND length(c.prompt)<=3200
                AND c.resource_retry_at<=CAST(strftime('%s','now') AS INTEGER)
                AND NOT EXISTS(SELECT 1 FROM semantic_owner_requests owner WHERE owner.request_id=c.id)
                """+mobile_filter+" ORDER BY c.id",(project,chat_id))
            for row in rows:
                row=dict(row)
                if not dedicated and not priority.allowed(row):return None
                if self.translation_turn(row):continue
                attachments=json.loads(row['attachments'])
                if attachments:
                    if dedicated and bounded_interactive_attachment(row['prompt'],attachments):return row
                    continue
                if row['discussion_chat']:return row
                if eligible(row) or team_handoff(row['prompt']) or not ordinary_advice(row['prompt']):
                    continue
                return row
        return None

    def start(self,ident):
        """Claim an explicit user request, not a model-authored permission."""
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            row=self._request(db,ident)
            if not row or row['state']!='pending' or not eligible(row):return False
            if self._superseded(db,row):
                db.execute("UPDATE conversation_requests SET state='failed',detail='Superseded creative request' WHERE id=?",(ident,))
                return False
            if db.execute("SELECT 1 FROM agent_batches_v39 WHERE state='running' LIMIT 1").fetchone():return False
            if db.execute("""SELECT 1 FROM conversation_requests WHERE chat_id=? AND project=? AND id<?
                AND state IN ('pending','running','waiting_sources') LIMIT 1""",
                (row['chat_id'],row['project'],ident)).fetchone():return False
            digest=binding(row)
            prior=db.execute('SELECT * FROM agent_batches_v39 WHERE request_id=?',(ident,)).fetchone()
            if prior:
                if prior['binding']!=digest:raise DelegationError('Creative request identity changed')
                # Existing Retry action is the only supported re-run of a lost
                # or failed attempt. New requests use fresh conversation IDs.
                if prior['state'] not in ('failed','interrupted') or row['detail']!='Retry requested by user':
                    db.execute("UPDATE conversation_requests SET state='failed',detail='Prior creative attempt exists; explicit Retry required' WHERE id=?",(ident,))
                    return False
                attempt=prior['attempt']+1
                db.execute("UPDATE agent_batches_v39 SET attempt=?,state='running' WHERE request_id=?",(attempt,ident))
            else:
                attempt=1
                db.execute("INSERT INTO agent_batches_v39 VALUES(?,?,?,'running')",(ident,digest,attempt))
            for stage,role,deps in (TEAM_STAGES if is_team_request(row['prompt']) else STAGES):
                db.execute("INSERT INTO agent_stages_v39 VALUES(?,?,?,?,'queued',NULL,NULL)",(ident,attempt,stage,role))
                db.executemany('INSERT INTO agent_edges_v39 VALUES(?,?,?,?)',[(ident,attempt,stage,d) for d in deps])
            db.execute("UPDATE conversation_requests SET state='running',detail='Independent creative assignment queued',updated_at=CURRENT_TIMESTAMP WHERE id=?",(ident,))
            self._event(db,ident,attempt,'batch','started')
            return True
    def _live(self,db,ident):
        row=self._request(db,ident)
        batch=db.execute('SELECT * FROM agent_batches_v39 WHERE request_id=?',(ident,)).fetchone()
        if not row or not batch or batch['state']!='running' or row['state']!='running' or binding(row)!=batch['binding'] or self._superseded(db,row):
            raise DelegationError('Assignment cancelled, superseded or no longer current')
        return row,batch
    def current(self,ident):
        try:
            with self.db() as db:self._live(db,ident)
            return True
        except (DelegationError,sqlite3.Error):return False
    def claim(self,ident,role):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            row,b=self._live(db,ident);attempt=b['attempt']
            if db.execute("SELECT 1 FROM agent_stages_v39 WHERE role=? AND state='running' LIMIT 1",(role,)).fetchone():return None
            stage=db.execute("""SELECT s.* FROM agent_stages_v39 s
                WHERE s.request_id=? AND s.attempt=? AND s.role=? AND s.state='queued'
                AND NOT EXISTS(SELECT 1 FROM agent_edges_v39 e
                    LEFT JOIN agent_stages_v39 d ON d.request_id=e.request_id
                    AND d.attempt=e.attempt AND d.stage=e.dependency
                    WHERE e.request_id=s.request_id AND e.attempt=s.attempt AND e.stage=s.stage
                    AND (d.state IS NULL OR d.state!='complete'))
                ORDER BY s.stage LIMIT 1""",(ident,attempt,role)).fetchone()
            if not stage:return None
            lease=uuid.uuid4().hex
            db.execute("UPDATE agent_stages_v39 SET state='running',lease=? WHERE request_id=? AND attempt=? AND stage=?",
                       (lease,ident,attempt,stage['stage']))
            self._event(db,ident,attempt,stage['stage'],'claimed')
            return {'request_id':ident,'attempt':attempt,'stage':stage['stage'],'role':role,'lease':lease,
                    'scope':scope(row,attempt),'brief':row['prompt']}
    def _leased(self,db,task):
        row,b=self._live(db,task['request_id'])
        s=db.execute("""SELECT * FROM agent_stages_v39 WHERE request_id=? AND attempt=?
            AND stage=? AND role=? AND lease=? AND state='running'""",
            (task['request_id'],task['attempt'],task['stage'],task['role'],task['lease'])).fetchone()
        if not s or task['attempt']!=b['attempt'] or task['scope']!=scope(row,b['attempt']) or task['brief']!=row['prompt']:
            raise DelegationError('Missing or stale exact task lease')
        return row,b,s
    def _artifact(self,folder,receipt,task):
        folder=Path(folder)
        if (folder.is_symlink() or folder.resolve().parent!=self.artifact_root
                or folder.parent.resolve()!=self.artifact_root):raise DelegationError('Artifact outside private staging')
        for name in ('score.mid','receipt.json','request.json'):
            p=folder/name
            if p.is_symlink() or not p.is_file() or p.stat().st_size>65536:raise DelegationError('Invalid staged artifact file')
        packet=json.loads((folder/'request.json').read_text('utf-8'))
        requester=task.get('requester','user')
        expected=request_packet(requester,task['scope'],task['brief'])
        if canonical_sha(packet)!=canonical_sha(expected):raise DelegationError('Artifact assignment mismatch')
        stored=json.loads((folder/'receipt.json').read_text('utf-8'))
        if canonical_sha(stored)!=canonical_sha(receipt):raise DelegationError('Stored artifact receipt mismatch')
        raw=(folder/'score.mid').read_bytes()
        if (receipt.get('status')!='artifact_created' or receipt.get('artifact')!='score.mid'
                or receipt.get('assigned_role')!='multimedia' or receipt.get('requester')!=requester
                or receipt.get('scope')!=task['scope'] or receipt.get('project_publication_authorized') is not False
                or receipt.get('native_inference_verified') is not True
                or receipt.get('assignment_sha256')!=validate_creative_assignment(expected)
                or hashlib.sha256(raw).hexdigest()!=receipt.get('sha256') or not raw.startswith(b'MThd')):
            raise DelegationError('Staged artifact or native receipt invalid')
        # A matching digest and MThd prefix do not establish a valid score.
        try:score=inspect_midi(raw)
        except ValueError as error:raise DelegationError('Staged MIDI bytes failed independent decoding') from error
        if (type(receipt.get('bpm')) is not int or receipt['bpm']!=score['bpm'] or
                type(receipt.get('notes')) is not int or receipt['notes']!=len(score['notes'])):
            raise DelegationError('Staged MIDI receipt differs from decoded score')
        return {'folder':str(folder.resolve()),'receipt':receipt,'decoded_score':score}
    def composed(self,task,folder,receipt):
        if task['stage']!='compose' or task['role']!='multimedia':raise DelegationError('Wrong stage')
        data=self._artifact(folder,receipt,task)
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            self._leased(db,task)
            db.execute("UPDATE agent_stages_v39 SET state='complete',receipt=? WHERE request_id=? AND attempt=? AND stage='compose'",
                       (json.dumps(data),task['request_id'],task['attempt']))
            self._event(db,task['request_id'],task['attempt'],'compose','complete')
    def verify_and_deliver(self,task):
        if task['stage']!='verify' or task['role']!='host':raise DelegationError('Wrong stage')
        with self.db() as db:
            self._leased(db,task)
            data=json.loads(db.execute("""SELECT receipt FROM agent_stages_v39
                WHERE request_id=? AND attempt=? AND stage='compose' AND state='complete'""",
                (task['request_id'],task['attempt'])).fetchone()[0])
        verified=self._artifact(data['folder'],data['receipt'],task)
        receipt=verified['receipt']
        answer=(f"Fourth intelligent AI created a MIDI draft: {Path(verified['folder'])/'score.mid'}\n"
                f"{receipt['notes']} notes, {receipt['bpm']} BPM.\n"
                "Native generation and structural checks passed; musical quality and project publication remain unapproved.")
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            self._leased(db,task)
            db.execute("UPDATE agent_stages_v39 SET state='complete',receipt=? WHERE request_id=? AND attempt=? AND stage='verify'",
                       (json.dumps({'artifact_sha256':receipt['sha256']}),task['request_id'],task['attempt']))
            db.execute("UPDATE agent_batches_v39 SET state='complete' WHERE request_id=?",(task['request_id'],))
            db.execute("""UPDATE conversation_requests SET state='responded',response=?,detail='Independent creative task completed',
                updated_at=CURRENT_TIMESTAMP WHERE id=? AND state='running'""",(answer,task['request_id']))
            self._event(db,task['request_id'],task['attempt'],'verify','delivered')
        return answer
    def fail(self,ident,reason,*,interrupted=False):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            b=db.execute("SELECT * FROM agent_batches_v39 WHERE request_id=? AND state='running'",(ident,)).fetchone()
            if not b:return False
            state='interrupted' if interrupted else 'failed'
            db.execute('UPDATE agent_batches_v39 SET state=? WHERE request_id=?',(state,ident))
            db.execute("UPDATE agent_stages_v39 SET state=? WHERE request_id=? AND attempt=? AND state IN ('queued','running')",
                       (state,ident,b['attempt']))
            db.execute("UPDATE conversation_requests SET state='failed',detail=?,updated_at=CURRENT_TIMESTAMP WHERE id=? AND state='running'",
                       (str(reason)[:400],ident))
            self._event(db,ident,b['attempt'],'batch',state)
            return True
    def active_summary(self,project,chat_id):
        """Read only current creative leases in this conversation; no claims."""
        with self.db() as db:
            db.execute('BEGIN')
            row=db.execute("""SELECT c.id,b.attempt FROM conversation_requests c
                JOIN agent_batches_v39 b ON b.request_id=c.id
                WHERE c.project=? AND c.chat_id=? AND c.state='running'
                AND b.state='running' ORDER BY c.id LIMIT 1""",(project,chat_id)).fetchone()
            if not row:return None
            # Both queries share one snapshot, including cancellation and lease state.
            stages=[dict(r) for r in db.execute("""SELECT stage,role,state
                FROM agent_stages_v39 WHERE request_id=? AND attempt=?
                ORDER BY stage""",(row['id'],row['attempt']))]
            return {'request_id':row['id'],'attempt':row['attempt'],'stages':stages}

    def summary(self,ident):
        with self.db() as db:
            b=db.execute('SELECT * FROM agent_batches_v39 WHERE request_id=?',(ident,)).fetchone()
            if not b:return None
            return {'state':b['state'],'attempt':b['attempt'],'stages':[dict(r) for r in db.execute(
                'SELECT stage,role,state FROM agent_stages_v39 WHERE request_id=? AND attempt=? ORDER BY stage',(ident,b['attempt']))]}
