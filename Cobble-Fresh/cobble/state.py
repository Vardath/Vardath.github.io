"""Durable state for the new Cobble; no model can mutate this directly."""
from contextlib import contextmanager
from contextvars import ContextVar
from calendar import monthrange
from datetime import datetime, timezone
from hashlib import sha256
from heapq import nlargest
from pathlib import Path
import sqlite3
import json
import re
import time
from uuid import uuid4


def memory_terms(text):
    return set(re.findall(r'[a-z0-9_]{4,}',text.casefold()))-{
        'what','which','remember','during','when','have','that','about','please','with','this','there'
    }



def bundle_destination(manifest):
    # ProjectBundle has already validated normal manifests; tolerate old
    # diagnostic/incomplete records without treating them as path ownership.
    if manifest is None:
        return None
    try:
        value=json.loads(manifest)
    except (TypeError,ValueError,UnicodeError):
        return None
    name=value.get('bundle') if type(value) is dict else None
    return name if isinstance(name,str) and re.fullmatch(r'[a-z][a-z0-9_-]{0,39}\.zip',name) else None


class State:
    def __init__(self, filename: Path):
        self.filename = Path(filename)
        self._submission = ContextVar("cobble_work_submission",default=None)
        self.filename.parent.mkdir(parents=True, exist_ok=True)
        with self.db() as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.executescript("""
                CREATE TABLE IF NOT EXISTS named_projects (
                    home_project TEXT NOT NULL, home_chat TEXT NOT NULL, target_path TEXT NOT NULL,
                    device_id TEXT NOT NULL, directory_id TEXT NOT NULL,
                    PRIMARY KEY(home_project,home_chat,target_path)
                );
                CREATE TABLE IF NOT EXISTS chats (
                    id INTEGER PRIMARY KEY, project TEXT NOT NULL, chat TEXT NOT NULL,
                    request TEXT NOT NULL, response TEXT, state TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS work (
                    id INTEGER PRIMARY KEY, project TEXT NOT NULL, chat TEXT NOT NULL,
                    original TEXT NOT NULL, state TEXT NOT NULL, detail TEXT NOT NULL,
                    planned INTEGER NOT NULL, saved INTEGER NOT NULL,
                    CHECK (saved >= 0 AND saved <= planned)
                );
                CREATE TABLE IF NOT EXISTS work_originating_turn (
                    work_id INTEGER PRIMARY KEY REFERENCES work(id),
                    chat_turn INTEGER NOT NULL REFERENCES chats(id)
                );
                CREATE TABLE IF NOT EXISTS commission_work (
                    work_id INTEGER PRIMARY KEY REFERENCES work(id), brief_index BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS commission_milestones (
                    work_id INTEGER PRIMARY KEY REFERENCES work(id),
                    brief_id INTEGER NOT NULL REFERENCES commission_work(work_id),
                    section INTEGER NOT NULL, section_sha256 TEXT NOT NULL, plan_sha256 TEXT NOT NULL);
                CREATE INDEX IF NOT EXISTS commission_milestone_section ON commission_milestones(brief_id,section);
                CREATE TABLE IF NOT EXISTS commission_dispatch (
                    brief_id INTEGER NOT NULL REFERENCES commission_work(work_id),
                    section INTEGER NOT NULL, section_sha256 TEXT NOT NULL, plan_sha256 TEXT NOT NULL,
                    plan BLOB NOT NULL, child_id INTEGER UNIQUE REFERENCES commission_milestones(work_id),
                    PRIMARY KEY(brief_id,section)
                );
                CREATE TABLE IF NOT EXISTS commission_installer_plans (
                    work_id INTEGER PRIMARY KEY REFERENCES commission_milestones(work_id), plan BLOB NOT NULL
                );
                CREATE TABLE IF NOT EXISTS bundle_admission_holds (
                    project TEXT NOT NULL, chat TEXT NOT NULL, PRIMARY KEY(project,chat)
                );
                CREATE TABLE IF NOT EXISTS bundle_queue_priority (
                    work_id INTEGER PRIMARY KEY REFERENCES work(id),
                    priority INTEGER NOT NULL
                );
                CREATE TABLE IF NOT EXISTS work_installers (
                    work_id INTEGER PRIMARY KEY REFERENCES work(id),
                    relative_path TEXT NOT NULL, sha256 TEXT, size_bytes INTEGER);
                CREATE TABLE IF NOT EXISTS authored_installer_plans (
                    work_id INTEGER PRIMARY KEY REFERENCES work_installers(work_id), plan BLOB NOT NULL
                );
                CREATE TABLE IF NOT EXISTS native_outputs (
                    work_id INTEGER PRIMARY KEY REFERENCES work(id),
                    relative_path TEXT NOT NULL, sha256 TEXT NOT NULL, format TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS amendments (
                    work_id INTEGER NOT NULL REFERENCES work(id), sequence INTEGER NOT NULL,
                    body TEXT NOT NULL, PRIMARY KEY(work_id, sequence)
                );
                CREATE TABLE IF NOT EXISTS memories (
                    id INTEGER PRIMARY KEY, project TEXT NOT NULL, chat TEXT NOT NULL,
                    lane TEXT NOT NULL CHECK(lane IN ('active','long_term')),
                    body TEXT NOT NULL, origin INTEGER NOT NULL REFERENCES chats(id),
                    UNIQUE(project,chat,lane,body)
                );
                CREATE INDEX IF NOT EXISTS memory_scope ON memories(project,chat,lane,id);
                CREATE TABLE IF NOT EXISTS memory_recalls (
                    memory INTEGER NOT NULL REFERENCES memories(id),
                    answer INTEGER NOT NULL REFERENCES chats(id), recalled REAL NOT NULL,
                    PRIMARY KEY(memory,answer));
                CREATE INDEX IF NOT EXISTS memory_recall_age ON memory_recalls(recalled,memory);
                CREATE TABLE IF NOT EXISTS work_memory_uses (
                    work_id INTEGER NOT NULL REFERENCES work(id),
                    memory INTEGER NOT NULL REFERENCES memories(id),
                    artifact TEXT NOT NULL, sha256 TEXT NOT NULL,
                    PRIMARY KEY(work_id,memory));
                CREATE TABLE IF NOT EXISTS useful_memories (
                    memory INTEGER PRIMARY KEY REFERENCES memories(id),
                    endorsed_by INTEGER NOT NULL REFERENCES chats(id),
                    source_answer INTEGER NOT NULL REFERENCES chats(id));

                CREATE TABLE IF NOT EXISTS book_review (
                    work_id INTEGER PRIMARY KEY REFERENCES work(id),
                    source_name TEXT NOT NULL,
                    destination TEXT NOT NULL,
                    source_sha256 TEXT,
                    passage_count INTEGER,
                    final_sha256 TEXT
                );
                CREATE TABLE IF NOT EXISTS book_review_passages (
                    work_id INTEGER NOT NULL REFERENCES book_review(work_id),
                    part INTEGER NOT NULL,
                    heading TEXT NOT NULL,
                    note TEXT NOT NULL,
                    quote TEXT NOT NULL,
                    PRIMARY KEY(work_id,part)
                );
                CREATE TABLE IF NOT EXISTS workbook_work (
                    work_id INTEGER PRIMARY KEY REFERENCES work(id),
                    source_name TEXT NOT NULL, source_sha256 TEXT NOT NULL,
                    destination TEXT NOT NULL, totals_column TEXT
                );
                CREATE TABLE IF NOT EXISTS self_repair_work (
                    work_id INTEGER PRIMARY KEY REFERENCES work(id),
                    destination TEXT NOT NULL, version TEXT NOT NULL,
                    baseline_sha256 TEXT NOT NULL, qualify INTEGER NOT NULL,
                    candidate_sha256 TEXT, completion_detail TEXT
                );
                CREATE TABLE IF NOT EXISTS document_work (
                    work_id INTEGER PRIMARY KEY REFERENCES work(id), filename TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS formula_work (
                    work_id INTEGER PRIMARY KEY REFERENCES work(id), input_bytes BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS report_work (
                    work_id INTEGER PRIMARY KEY REFERENCES work(id),
                    source_name TEXT NOT NULL, source_sha256 TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS media_work (
                    work_id INTEGER PRIMARY KEY REFERENCES work(id), plan BLOB NOT NULL,
                    voice_sha256 TEXT, voice_seconds REAL);
                CREATE TABLE IF NOT EXISTS bundle_work (
                    work_id INTEGER PRIMARY KEY REFERENCES work(id), manifest BLOB NOT NULL);
                CREATE TABLE IF NOT EXISTS bundle_plan_revisions (
                    work_id INTEGER NOT NULL REFERENCES bundle_work(work_id), sequence INTEGER NOT NULL,
                    manifest BLOB NOT NULL, PRIMARY KEY(work_id,sequence));
                CREATE TABLE IF NOT EXISTS bundle_frozen_inputs (
                    work_id INTEGER PRIMARY KEY REFERENCES bundle_work(work_id), input_hashes TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS bundle_children (
                    work_id INTEGER NOT NULL REFERENCES bundle_work(work_id),
                    task TEXT NOT NULL, child INTEGER NOT NULL UNIQUE REFERENCES work(id),
                    PRIMARY KEY(work_id,task));
                CREATE TABLE IF NOT EXISTS bundle_superseded_children (
                    work_id INTEGER NOT NULL REFERENCES bundle_work(work_id),
                    task TEXT NOT NULL, child INTEGER NOT NULL UNIQUE REFERENCES work(id),
                    PRIMARY KEY(work_id,task,child));
                CREATE TABLE IF NOT EXISTS work_publications (
                    work_id INTEGER PRIMARY KEY REFERENCES work(id));
                CREATE TABLE IF NOT EXISTS bundle_checked_outputs (
                    work_id INTEGER NOT NULL REFERENCES bundle_work(work_id),
                    task TEXT NOT NULL, file_hashes TEXT NOT NULL, PRIMARY KEY(work_id,task));
                CREATE TABLE IF NOT EXISTS work_leases (
                    work_id INTEGER PRIMARY KEY REFERENCES work(id), token TEXT NOT NULL,
                    expires REAL NOT NULL
                );
                CREATE INDEX IF NOT EXISTS chats_scope ON chats(project, chat, id);
                CREATE INDEX IF NOT EXISTS work_scope ON work(project, chat, id);
                CREATE TABLE IF NOT EXISTS events (
                    id INTEGER PRIMARY KEY,
                    time_utc TEXT NOT NULL DEFAULT (strftime('%Y-%m-%dT%H:%M:%fZ','now')),
                    project TEXT NOT NULL, chat TEXT NOT NULL, kind TEXT NOT NULL,
                    record_id INTEGER NOT NULL, old_state TEXT, new_state TEXT NOT NULL,
                    detail TEXT NOT NULL
                );
                CREATE INDEX IF NOT EXISTS events_scope ON events(project,chat,id);
                CREATE TRIGGER IF NOT EXISTS chat_created AFTER INSERT ON chats BEGIN
                    INSERT INTO events(project,chat,kind,record_id,new_state,detail)
                    VALUES (NEW.project,NEW.chat,'chat_received',NEW.id,NEW.state,'User turn saved');
                END;
                CREATE TRIGGER IF NOT EXISTS chat_updated AFTER UPDATE ON chats BEGIN
                    INSERT INTO events(project,chat,kind,record_id,old_state,new_state,detail)
                    VALUES (NEW.project,NEW.chat,'chat_result',NEW.id,OLD.state,NEW.state,'Reply stored');
                END;
                CREATE TRIGGER IF NOT EXISTS work_created AFTER INSERT ON work BEGIN
                    INSERT INTO events(project,chat,kind,record_id,new_state,detail)
                    VALUES (NEW.project,NEW.chat,'work_created',NEW.id,NEW.state,NEW.detail);
                END;
                CREATE TRIGGER IF NOT EXISTS work_updated AFTER UPDATE ON work BEGIN
                    INSERT INTO events(project,chat,kind,record_id,old_state,new_state,detail)
                    VALUES (NEW.project,NEW.chat,'work_progress',NEW.id,OLD.state,NEW.state,NEW.detail);
                END;

            """)

    @contextmanager
    def db(self):
        db = sqlite3.connect(self.filename, timeout=5)
        db.row_factory = sqlite3.Row
        try:
            with db:
                db.execute('PRAGMA foreign_keys=ON')
                yield db
        finally:
            db.close()

    def remember(self, project, chat, origin, body, *, lane):
        if lane not in ('active','long_term') or not 2<=len(body.strip())<=1200:
            raise ValueError('Invalid scoped memory')
        with self.db() as db:
            row=db.execute('SELECT request FROM chats WHERE project=? AND chat=? AND id=?',
                           (project,chat,origin)).fetchone()
            if not row or body not in row['request']:
                raise ValueError('Owner-provided verbatim text in this conversation is required')
            db.execute('INSERT OR IGNORE INTO memories(project,chat,lane,body,origin) VALUES (?,?,?,?,?)',
                       (project,chat,lane,body,origin))

    def recalled(self, project, chat, question, *, lane, maximum=4):
        if lane not in ('active','long_term'):
            raise ValueError('Unknown memory lane')
        query=memory_terms(question)
        if not query:
            return ()
        with self.db() as db:
            rows=db.execute(
                'SELECT m.body,m.origin,m.id,u.memory IS NOT NULL AS useful '
                'FROM memories m LEFT JOIN useful_memories u ON u.memory=m.id '
                'WHERE m.project=? AND m.chat=? AND m.lane=?',(project,chat,lane))
            def scored():
                for row in rows:
                    matches=len(query & memory_terms(row['body']))
                    if matches:
                        yield (bool(row['useful']),matches,row['id'],row)
            preferred=nlargest(maximum,scored(),key=lambda x:x[:3])
        return tuple(r for _,_,_,r in preferred)

    def record_memory_recall(self, project, chat, answer, ids, *, clock=time.time):
        # This records supplied context, not a claim that the model used it well.
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            verified=db.execute("SELECT 1 FROM chats WHERE id=? AND project=? AND chat=? AND state='answered'",
                                (answer,project,chat)).fetchone()
            if verified is None:
                return
            db.executemany(
                'INSERT OR IGNORE INTO memory_recalls(memory,answer,recalled) '
                'SELECT id,?,? FROM memories WHERE id=? AND project=? AND chat=?',
                ((answer,clock(),ident,project,chat) for ident in sorted(set(ids))))

    def record_recall_lane(self,project,chat,answer,lane,model_order):
        if lane not in ('active','long_term') or type(model_order) is not bool:
            raise ValueError('Invalid recall lane evidence')
        with self.db() as db:
            db.execute(
                'INSERT INTO events(project,chat,kind,record_id,new_state,detail) '
                "SELECT project,chat,'recall_lane',id,?,? FROM chats WHERE id=? AND project=? AND chat=?",
                ('model_order_verified' if model_order else 'scoped_retrieval',lane,answer,project,chat))

    def last_memories_recalled(self,project,chat):
        with self.db() as db:
            return tuple(db.execute(
                'SELECT m.id,m.body,u.memory IS NOT NULL AS useful FROM memory_recalls r '
                'JOIN memories m ON m.id=r.memory LEFT JOIN useful_memories u ON u.memory=m.id '
                'WHERE m.project=? AND m.chat=? AND r.answer=(SELECT MAX(r2.answer) '
                'FROM memory_recalls r2 JOIN memories m2 ON m2.id=r2.memory WHERE m2.project=? AND m2.chat=?) '
                'ORDER BY useful DESC,m.id',(project,chat,project,chat)))

    def endorse_memory(self,project,chat,command,ident,*,work_id=None):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            actual=db.execute('SELECT request FROM chats WHERE project=? AND chat=? AND id=?',
                              (project,chat,command)).fetchone()
            explicit=(re.fullmatch(r'(?:please )?mark memory #?([0-9]{1,15}) as useful'
                                   r'(?: for job #?([0-9]{1,15}))?[.!]?',
                                   actual['request'].strip(),re.I) if actual else None)
            if (explicit is None or int(explicit[1])!=ident or
                    (int(explicit[2]) if explicit[2] is not None else None)!=work_id):
                return False
            if work_id is not None:
                # Use permanent, completed-work evidence, not a possibly
                # expired trace saying the note was merely retrieved.
                verified=db.execute(
                    "SELECT c.id FROM work_memory_uses e JOIN work w ON w.id=e.work_id "
                    "JOIN work_originating_turn o ON o.work_id=w.id JOIN chats c ON c.id=o.chat_turn "
                    "WHERE w.id=? AND w.project=? AND w.chat=? AND w.state='complete' AND e.memory=? "
                    "AND c.project=w.project AND c.chat=w.chat AND c.state='answered' AND c.id<?",
                    (work_id,project,chat,ident,command)).fetchone()
                recall=verified[0] if verified is not None else None
            else:
                recall=db.execute(
                    'SELECT MAX(r.answer) FROM memory_recalls r JOIN memories m ON m.id=r.memory '
                    'WHERE r.memory=? AND m.project=? AND m.chat=? AND r.answer<?',
                    (ident,project,chat,command)).fetchone()[0]
            if recall is None:
                return False
            db.execute('INSERT OR IGNORE INTO useful_memories VALUES (?,?,?)',(ident,command,recall))
            return True

    def prune_memory_traces(self,project,chat,*,clock=time.time):
        # Six calendar months. Only derived recall traces may be removed.
        now=datetime.fromtimestamp(clock(),timezone.utc)
        year,month=divmod(now.year*12+now.month-1-6,12)
        cutoff=now.replace(year=year,month=month+1,
                           day=min(now.day,monthrange(year,month+1)[1])).timestamp()
        with self.db() as db:
            return db.execute(
                'DELETE FROM memory_recalls WHERE recalled<? AND memory IN '
                '(SELECT m.id FROM memories m LEFT JOIN useful_memories u ON u.memory=m.id '
                'WHERE m.project=? AND m.chat=? AND u.memory IS NULL)',(cutoff,project,chat)).rowcount

    def export_diagnostics(self, project, chat, destination, *, include_conversation=False):
        """Explicit local export for only the current scope; never overwrite a destination."""
        from .diagnostics import export
        with self.db() as db:
            return export(db,project,chat,destination,include_conversation)

    def conversation_index(self,project,limit=100):
        if type(limit) is not int or not 1<=limit<=200:
            raise ValueError('Invalid saved conversation index size')
        with self.db() as db:
            return tuple(db.execute(
                'SELECT chat,MAX(id) AS latest,COUNT(*) AS turns FROM chats WHERE project=? '
                'GROUP BY chat ORDER BY latest DESC LIMIT ?',(project,limit)))

    def register_named_project(self,home_project,home_chat,target,identity):
        with self.db() as db:
            db.execute('INSERT OR IGNORE INTO named_projects VALUES (?,?,?,?,?)',
                       (home_project,home_chat,target,*identity))
            stored=db.execute('SELECT device_id,directory_id FROM named_projects '
                              'WHERE home_project=? AND home_chat=? AND target_path=?',
                              (home_project,home_chat,target)).fetchone()
            return stored is not None and tuple(stored)==identity

    def named_projects(self,home_project,home_chat):
        with self.db() as db:
            return tuple(db.execute('SELECT target_path,device_id,directory_id FROM named_projects '
                                    'WHERE home_project=? AND home_chat=? ORDER BY target_path',
                                    (home_project,home_chat)).fetchall())

    def add_chat(self, project, chat, request):
        with self.db() as db:
            return db.execute(
                "INSERT INTO chats(project,chat,request,state) VALUES (?,?,?,'answering')",
                (project, chat, request),
            ).lastrowid

    def finish_chat(self, token, text, state='answered'):
        with self.db() as db:
            result = db.execute(
                "UPDATE chats SET response=?, state=? WHERE id=? AND state='answering'",
                (text, state, token),
            )
            if result.rowcount != 1:
                raise RuntimeError('Chat turn already resolved or missing')

    def history(self, project, chat, limit=12, before=None):
        with self.db() as db:
            condition = '' if before is None else ' AND id < ?'
            params = (project, chat) if before is None else (project, chat, before)
            rows = db.execute(
                'SELECT request,response,state FROM chats WHERE project=? AND chat=?'
                + condition + ' ORDER BY id DESC LIMIT ?', (*params, limit)
            ).fetchall()
            return tuple(reversed(rows))

    def latest_work(self, project, chat, work_id=None, *, past_only=False, top_level=False, installer_only=False, active_first=False):
        with self.db() as db:
            clause = '' if work_id is None else ' AND id=?'
            if past_only:
                clause += " AND state IN ('complete','failed','cancelled')"
            if top_level and work_id is None:
                clause += " AND NOT EXISTS(SELECT 1 FROM bundle_children c WHERE c.child=work.id)"
                if not installer_only:
                    clause += " AND NOT EXISTS(SELECT 1 FROM commission_milestones m WHERE m.work_id=work.id)"
            if installer_only:
                clause += " AND EXISTS(SELECT 1 FROM work_installers x WHERE x.work_id=work.id)"
            args = (project, chat) if work_id is None else (project, chat, work_id)
            priority=("CASE state WHEN 'running' THEN 0 WHEN 'queued' THEN 1 WHEN 'waiting_verification' THEN 2 WHEN 'interrupted' THEN 3 ELSE 4 END, "
                      if active_first and work_id is None and not past_only and not installer_only else '')
            return db.execute(
                'SELECT id,state,detail,planned,saved FROM work WHERE project=? AND chat=?'
                + clause + ' ORDER BY '+priority+'id DESC LIMIT 1', args
            ).fetchone()

    def active_top_level_work(self, project, chat, limit=5):
        with self.db() as db:
            db.execute('BEGIN')
            query = (" FROM work w WHERE w.project=? AND w.chat=? "
                     "AND w.state IN ('running','queued','waiting_verification','interrupted') "
                     "AND NOT EXISTS(SELECT 1 FROM bundle_children c WHERE c.child=w.id) "
                     "AND NOT EXISTS(SELECT 1 FROM commission_milestones m WHERE m.work_id=w.id)")
            params=(project,chat)
            total=db.execute('SELECT COUNT(*)'+query,params).fetchone()[0]
            rows=db.execute('SELECT w.id,w.state,w.detail,w.planned,w.saved'+query+
                            " ORDER BY CASE w.state WHEN 'running' THEN 0 WHEN 'queued' THEN 1 "
                            "WHEN 'waiting_verification' THEN 2 ELSE 3 END,w.id DESC LIMIT ?",
                            (*params,limit)).fetchall()
            return total,tuple(rows)

    def claim_native_test(self, project, chat, token):
        """A same-job runtime check may only use recorded source-compiler output."""
        now=time.time()
        lease=uuid4().hex
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            output=db.execute(
                'SELECT a.relative_path,a.sha256,a.format FROM native_outputs a JOIN work w ON w.id=a.work_id '
                "WHERE w.project=? AND w.chat=? AND w.id=? AND w.saved=1 AND w.state IN ('waiting_verification','interrupted') "
                'AND NOT EXISTS(SELECT 1 FROM work_leases l WHERE l.work_id=w.id)',(project,chat,token)).fetchone()
            if output is None:
                return None
            db.execute("UPDATE work SET state='running',detail=? WHERE id=?",
                       ('Running the explicitly requested check of the saved executable.',token))
            db.execute('INSERT INTO work_leases VALUES(?,?,?)',(token,lease,now+120))
            return lease,dict(output)

    def installer_for(self, project, chat, token):
        with self.db() as db:
            return db.execute(
                'SELECT x.relative_path,x.sha256,x.size_bytes FROM work_installers x '
                'JOIN work w ON w.id=x.work_id WHERE w.project=? AND w.chat=? AND w.id=? '
                "AND w.state='complete' AND x.sha256 IS NOT NULL",(project,chat,token)
            ).fetchone()

    def list_work(self, project, chat, limit=100):
        with self.db() as db:
            return tuple(db.execute(
                'SELECT id,state,detail,planned,saved FROM work WHERE project=? AND chat=? '
                'ORDER BY id DESC LIMIT ?', (project, chat, limit)
            ).fetchall())

    @contextmanager
    def work_submission(self,project,chat,turn):
        # Scope only synchronous registration. Child workers keep their own
        # instructions and parent-stage links; they are not direct user turns.
        current=self._submission.set((project,chat,turn))
        try:
            yield
        finally:
            self._submission.reset(current)

    def work_owner_instruction(self,project,chat,token):
        with self.db() as db:
            row=db.execute(
                'SELECT c.request FROM work w JOIN work_originating_turn o ON o.work_id=w.id '
                'JOIN chats c ON c.id=o.chat_turn AND c.project=w.project AND c.chat=w.chat '
                'WHERE w.project=? AND w.chat=? AND w.id=?',(project,chat,token)).fetchone()
            return row['request'] if row is not None else None

    def register_work(self, project, chat, original, planned, amendments=(), *, document_name=None,
                      formula_input=None, bundle_manifest=None, bundle_parent=None, installer_path=None, media_input=None, report_input=None, commission_index=None, commission_link=None, frozen_bundle_inputs=None, commission_lease=None, commission_installer_plan=None, book_review=None, workbook=None, self_repair=None, authored_installer_plan=None):
        if not original.strip() or planned < 0:
            raise ValueError('Work needs an exact original request and valid plan size')
        if installer_path is not None and (not isinstance(installer_path,str) or
                not re.fullmatch(r'[A-Za-z0-9_-]{1,64}/[A-Za-z0-9_-]{1,75}\.exe',installer_path)):
            raise ValueError('Installer delivery must be inside the local project')
        if formula_input is not None and (document_name is not None or
                                          type(formula_input) is not bytes or not 0<len(formula_input)<=65536):
            raise ValueError('Invalid durable formula input')
        if workbook is not None and (
                type(workbook) is not tuple or len(workbook)!=4 or
                any(type(x) is not str for x in workbook[:3]) or
                not re.fullmatch(r'[a-zA-Z0-9][a-zA-Z0-9_. -]{0,90}\.csv',workbook[0],re.I) or
                not re.fullmatch(r'[0-9a-f]{64}',workbook[1]) or
                not re.fullmatch(r'[a-zA-Z][a-zA-Z0-9_-]{0,60}\.xlsx',workbook[2],re.I) or
                workbook[3] is not None and type(workbook[3]) is not str):
            raise ValueError('Invalid scoped workbook inputs')
        if self_repair is not None:
            from .release_deploy import VERSION
            if (type(self_repair) is not tuple or len(self_repair)!=4 or
                any(type(value) is not str for value in self_repair[:3]) or
                not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,39}\.zip',self_repair[0],re.I) or
                not VERSION.fullmatch(self_repair[1]) or not re.fullmatch(r'[0-9a-f]{64}',self_repair[2]) or
                type(self_repair[3]) is not bool or planned!=1 or
                any(value is not None for value in (document_name,formula_input,bundle_manifest,
                    bundle_parent,installer_path,media_input,report_input,commission_index,
                    commission_link,book_review,workbook))):
                raise ValueError('Invalid isolated self-repair job')
        if book_review is not None and (
                type(book_review) is not tuple or len(book_review)!=2 or
                any(type(value) is not str for value in book_review) or
                not 1<=len(book_review[0])<=180 or
                not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,70}\.md',book_review[1],re.I) or
                any(value is not None for value in (document_name,formula_input,bundle_manifest,
                      bundle_parent,installer_path,media_input,report_input,commission_index,commission_link))):
            raise ValueError('Invalid independent book-reading work scope')
        if commission_index is not None and (type(commission_index) is not bytes or not 0<len(commission_index)<=2097152):
            raise ValueError('Invalid durable build brief index')
        if report_input is not None:
            source_name,identity=report_input
            if (not isinstance(source_name,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_. -]{0,100}\.csv',source_name,re.I)
                or not isinstance(identity,str) or not re.fullmatch(r'[0-9a-f]{64}',identity)):
                raise ValueError('Invalid durable report input')
        if media_input is not None and (type(media_input) is not bytes or not 0<len(media_input)<=2097152):
            raise ValueError('Invalid durable media plan')
        if frozen_bundle_inputs is not None and (bundle_manifest is None or type(frozen_bundle_inputs) is not dict
                or any(not isinstance(k,str) or not re.fullmatch(r'[a-z][a-z0-9_-]{0,39}',k)
                       or not isinstance(v,str) or not re.fullmatch(r'[0-9a-f]{64}',v)
                       for k,v in frozen_bundle_inputs.items())):
            raise ValueError('Invalid checked source fingerprints')
        if bundle_manifest is not None and (type(bundle_manifest) is not bytes or
                                            not 0<len(bundle_manifest)<=65536):
            raise ValueError('Invalid durable bundle plan')
        if commission_installer_plan is not None and (bundle_manifest is not None or installer_path is None
                or commission_link is None or type(commission_installer_plan) is not bytes
                or not 0<len(commission_installer_plan)<=65536):
            raise ValueError('A linked installer needs its own checked plan and destination')
        if authored_installer_plan is not None and (
                installer_path is None or planned!=1 or type(authored_installer_plan) is not bytes or
                not 0<len(authored_installer_plan)<=65536 or any(v is not None for v in
                    (bundle_parent,bundle_manifest,commission_link,commission_installer_plan,document_name,
                     formula_input,media_input,report_input,book_review,workbook,self_repair,commission_index))):
            raise ValueError('A direct generated installer needs an independent checked build order')
        with self.db() as db:
            if commission_lease is not None and commission_link is None:
                raise ValueError('A brief worker lease requires a linked milestone')
            if commission_link is not None:
                brief,section,identity=commission_link
                if (bundle_manifest is None and commission_installer_plan is None) or type(section) is not int or section<1:
                    raise ValueError('A milestone needs a stored project plan and a numbered brief section')
                db.execute('BEGIN IMMEDIATE')
                if commission_lease is not None:
                    active_brief=db.execute(
                        "SELECT 1 FROM work w JOIN work_leases l ON l.work_id=w.id "
                        "WHERE w.id=? AND w.project=? AND w.chat=? AND w.state='running' AND l.token=? AND l.expires>?",
                        (brief,project,chat,commission_lease,time.time())).fetchone()
                    if active_brief is None:
                        raise ValueError('The brief stopped before this work was queued')
                inherited=db.execute('SELECT c.brief_index,w.state FROM commission_work c JOIN work w ON c.work_id=w.id '
                                     'WHERE w.id=? AND w.project=? AND w.chat=?', (brief,project,chat)).fetchone()
                if inherited is None:
                    raise ValueError('No build brief with that job number belongs to this conversation')
                if inherited['state']=='cancelled':
                    raise ValueError('The saved brief was cancelled; start a fresh brief to queue new work')
                sections=[x for x in json.loads(inherited['brief_index'])['index'] if x['kind']=='section']
                if section>len(sections) or sections[section-1]['sha256']!=identity:
                    raise ValueError('The selected source section was not found or has changed')
                plan_body=bundle_manifest if bundle_manifest is not None else commission_installer_plan
                plan_sha=sha256(plan_body).hexdigest()
                saved_dispatch=db.execute(
                    'SELECT section_sha256,plan_sha256,plan,child_id FROM commission_dispatch '
                    'WHERE brief_id=? AND section=?',(brief,section)).fetchone()
                if commission_lease is not None:
                    if saved_dispatch is not None:
                        packet=json.loads(saved_dispatch['plan'])
                        kind='bundle' if bundle_manifest is not None else 'installer'
                        if ((saved_dispatch['section_sha256'],saved_dispatch['plan_sha256'])!=(identity,plan_sha)
                                or saved_dispatch['child_id'] is not None or
                                packet!={'kind':kind,'raw':plan_body.decode('utf-8'),'frozen':frozen_bundle_inputs}):
                            raise ValueError('The saved dispatch no longer authorizes this child plan')
                    elif db.execute('SELECT 1 FROM commission_dispatch WHERE brief_id=?',(brief,)).fetchone():
                        raise ValueError('The saved dispatch does not include this section')
                elif (saved_dispatch is not None and saved_dispatch['child_id'] is None and
                      inherited['state'] in ('queued','running','interrupted')):
                    raise ValueError('Continue or cancel the original brief before changing this saved section')
                active=db.execute("SELECT w.id,w.state FROM commission_milestones m JOIN work w ON w.id=m.work_id "
                                  "WHERE m.brief_id=? AND m.section=? "
                                  "AND w.state IN ('queued','running','waiting_verification','interrupted') "
                                  "ORDER BY w.id DESC LIMIT 1",(brief,section)).fetchone()
                if active is not None:
                    raise ValueError(f'Section {section} already has job #{active["id"]} ({active["state"]}); '
                                     'finish or cancel it before starting a different plan')
                previous=db.execute('SELECT w.id,w.state FROM commission_milestones m JOIN work w ON w.id=m.work_id '
                                    "WHERE m.brief_id=? AND m.section=? AND m.plan_sha256=? AND w.state NOT IN ('failed','cancelled') "
                                    'ORDER BY w.id DESC LIMIT 1',(brief,section,plan_sha)).fetchone()
                if previous is not None:
                    raise ValueError(f'That exact milestone plan already has job #{previous["id"]} ({previous["state"]})')
            if bundle_parent is not None:
                parent,stage,lease=bundle_parent
                db.execute('BEGIN IMMEDIATE')
                owner=db.execute(
                    "SELECT w.id FROM bundle_work b JOIN work w ON w.id=b.work_id "
                    "JOIN work_leases l ON l.work_id=w.id WHERE w.id=? AND w.project=? AND w.chat=? "
                    "AND w.state='running' AND l.token=? AND l.expires>?",
                    (parent,project,chat,lease,time.time())).fetchone()
                if owner is None or not re.fullmatch(r'[a-z][a-z0-9_-]{0,39}',stage):
                    raise RuntimeError('The parent workflow does not own this stage')
            if installer_path is not None:
                if not db.in_transaction:
                    db.execute('BEGIN IMMEDIATE')
                directory=installer_path.partition('/')[0]
                reserved=db.execute(
                    "SELECT 1 FROM work_installers i JOIN work w ON w.id=i.work_id "
                    "WHERE w.project=? AND substr(i.relative_path,1,instr(i.relative_path,'/')-1)=? COLLATE NOCASE "
                    "AND w.state IN ('queued','running','waiting_verification','interrupted') LIMIT 1",
                    (project,directory)).fetchone()
                if reserved is not None:
                    raise ValueError('An active installer job already reserves that output folder')
            if destination:=bundle_destination(bundle_manifest):
                if not db.in_transaction:
                    db.execute('BEGIN IMMEDIATE')
                active_bundles=db.execute(
                    "SELECT b.manifest FROM bundle_work b JOIN work w ON w.id=b.work_id "
                    "WHERE w.project=? AND w.state IN ('queued','running','waiting_verification','interrupted')",
                    (project,))
                if any(bundle_destination(row['manifest'])==destination for row in active_bundles):
                    raise ValueError('This destination already has an unfinished bundle. Finish or cancel it first')
            if report_input is not None:
                if not db.in_transaction:
                    db.execute('BEGIN IMMEDIATE')
                # An ASCII case-insensitive CSV basename maps to precisely one
                # HTML pathname inside this project, across persisted chats.
                active_report=db.execute(
                    "SELECT 1 FROM report_work r JOIN work w ON w.id=r.work_id "
                    "WHERE w.project=? AND r.source_name=? COLLATE NOCASE "
                    "AND w.state IN ('queued','running','waiting_verification','interrupted') LIMIT 1",
                    (project,report_input[0])).fetchone()
                if active_report is not None:
                    raise ValueError('This destination already has an unfinished report. Finish or cancel it first')
            if book_review is not None:
                if not db.in_transaction:
                    db.execute('BEGIN IMMEDIATE')
                if db.execute(
                    "SELECT 1 FROM book_review r JOIN work w ON w.id=r.work_id WHERE w.project=? "
                    "AND r.destination=? COLLATE NOCASE "
                    "AND w.state IN ('queued','running','waiting_verification','interrupted') LIMIT 1",
                    (project,book_review[1])).fetchone():
                    raise ValueError('Another unfinished reading job already reserves that outline')
            if workbook is not None:
                if not db.in_transaction:
                    db.execute('BEGIN IMMEDIATE')
                reserved=db.execute(
                    "SELECT 1 FROM workbook_work b JOIN work w ON b.work_id=w.id WHERE w.project=? "
                    "AND b.destination=? COLLATE NOCASE AND w.state IN "
                    "('queued','running','waiting_verification','interrupted') LIMIT 1",
                    (project,workbook[2])).fetchone()
                if reserved is not None:
                    raise ValueError('An unfinished workbook already reserves that filename')
            if media_input is not None:
                def media_destinations(raw):
                    try:
                        plan=json.loads(raw)
                        if type(plan) is not dict:
                            return set(),False
                        return ({plan[k].casefold() for k in ('voice','video') if type(plan.get(k)) is str},
                                'inline_narration' in plan)
                    except (ValueError,TypeError):
                        return set(),False
                proposed,inline=media_destinations(media_input)
                if proposed:
                    if not db.in_transaction:
                        db.execute('BEGIN IMMEDIATE')
                    for row in db.execute(
                            "SELECT m.plan FROM media_work m JOIN work w ON w.id=m.work_id WHERE w.project=? "
                            "AND w.state IN ('queued','running','waiting_verification','interrupted')",(project,)):
                        reserved,other_inline=media_destinations(row['plan'])
                        if (inline or other_inline) and proposed & reserved:
                            raise ValueError('An unfinished video or narration already reserves that output')
            if self_repair is not None:
                if not db.in_transaction:
                    db.execute('BEGIN IMMEDIATE')
                if db.execute(
                        "SELECT 1 FROM self_repair_work r JOIN work w ON w.id=r.work_id "
                        "WHERE w.project=? AND r.destination=? COLLATE NOCASE AND w.state IN "
                        "('queued','running','waiting_verification','interrupted')",
                        (project,self_repair[0])).fetchone():
                    raise ValueError('An unfinished Cobble trial already reserves that filename')
            token = db.execute(
                "INSERT INTO work(project,chat,original,state,detail,planned,saved) "
                "VALUES (?,?,?,'queued','Waiting to start',?,0)",
                (project, chat, original, planned)
            ).lastrowid
            submission=self._submission.get()
            if bundle_parent is None and submission is not None:
                expected_project,expected_chat,turn=submission
                if (expected_project,expected_chat)!=(project,chat):
                    raise ValueError('Work cannot inherit an owner request from another project or conversation')
                registered=db.execute(
                    'INSERT INTO work_originating_turn(work_id,chat_turn) '
                    'SELECT ?,id FROM chats WHERE id=? AND project=? AND chat=?',
                    (token,turn,project,chat)).rowcount
                if registered!=1:
                    raise ValueError('The originating owner request was not found')
            if self_repair is not None:
                db.execute('INSERT INTO self_repair_work(work_id,destination,version,baseline_sha256,qualify) '
                           'VALUES (?,?,?,?,?)',(token,*self_repair))
            if workbook is not None:
                db.execute('INSERT INTO workbook_work VALUES (?,?,?,?,?)',(token,*workbook))
            if book_review is not None:
                db.execute('INSERT INTO book_review(work_id,source_name,destination) VALUES (?,?,?)',(token,*book_review))
            if report_input is not None:
                db.execute('INSERT INTO report_work VALUES (?,?,?)',(token,*report_input))
            if commission_index is not None:
                db.execute('INSERT INTO commission_work VALUES (?,?)',(token,commission_index))
            if media_input is not None:
                db.execute('INSERT INTO media_work(work_id,plan) VALUES(?,?)',(token,media_input))
            if installer_path is not None:
                db.execute('INSERT INTO work_installers(work_id,relative_path) VALUES(?,?)',(token,installer_path))
                if authored_installer_plan is not None:
                    db.execute('INSERT INTO authored_installer_plans VALUES(?,?)',(token,authored_installer_plan))
            if document_name is not None:
                db.execute('INSERT INTO document_work VALUES (?,?)',(token,document_name))
            if formula_input is not None:
                db.execute('INSERT INTO formula_work VALUES (?,?)',(token,formula_input))
            if bundle_manifest is not None:
                db.execute('INSERT INTO bundle_work VALUES (?,?)',(token,bundle_manifest))
            if frozen_bundle_inputs is not None:
                db.execute('INSERT INTO bundle_frozen_inputs VALUES (?,?)',(token,json.dumps(frozen_bundle_inputs,sort_keys=True)))
            if commission_link is not None:
                db.execute('INSERT INTO commission_milestones VALUES (?,?,?,?,?)',(token,*commission_link,plan_sha))
                if commission_lease is not None and saved_dispatch is not None:
                    db.execute('UPDATE commission_dispatch SET child_id=? WHERE brief_id=? AND section=?',
                               (token,brief,section))
                if commission_installer_plan is not None:
                    db.execute('INSERT INTO commission_installer_plans VALUES (?,?)',(token,commission_installer_plan))
            if bundle_parent is not None:
                db.execute('INSERT INTO bundle_children VALUES (?,?,?)',(parent,stage,token))
            db.executemany(
                'INSERT INTO amendments VALUES(?,?,?)',
                ((token, index, value) for index, value in enumerate(amendments, 1))
            )
            return token

    def commission_dispatch(self,project,chat,token,lease,plans=None):
        """Read or persist the complete, once-only automatic dispatch list."""
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            owner=db.execute(
                "SELECT c.brief_index FROM commission_work c JOIN work w ON w.id=c.work_id "
                "JOIN work_leases l ON l.work_id=w.id WHERE w.project=? AND w.chat=? AND w.id=? "
                "AND w.state='running' AND l.token=? AND l.expires>?",(project,chat,token,lease,time.time())).fetchone()
            if owner is None:
                raise RuntimeError('The brief stopped before its dispatch could be read')
            old=db.execute(
                'SELECT d.section,d.section_sha256,d.plan_sha256,d.plan,d.child_id,w.state '
                'FROM commission_dispatch d LEFT JOIN work w ON w.id=d.child_id '
                'WHERE d.brief_id=? ORDER BY d.section',(token,)).fetchall()
            if plans is not None:
                if old or not 1<=len(plans)<=12:
                    raise ValueError('Cannot replace a saved brief dispatch')
                sections=[x['sha256'] for x in json.loads(owner['brief_index'])['index'] if x['kind']=='section']
                seen=set()
                for section,identity,digest,plan in plans:
                    if (not 1<=section<=len(sections) or identity!=sections[section-1] or section in seen or
                            not re.fullmatch(r'[0-9a-f]{64}',digest) or not 0<len(plan)<=262144):
                        raise ValueError('Invalid saved brief section dispatch')
                    seen.add(section)
                db.executemany('INSERT INTO commission_dispatch VALUES (?,?,?,?,?,NULL)',
                               ((token,*row) for row in plans))
            return old

    def commission_order(self,project,chat,token):
        with self.db() as db:
            return db.execute('SELECT w.state,w.original,c.brief_index FROM work w '
                              'JOIN commission_work c ON c.work_id=w.id '
                              'WHERE w.id=? AND w.project=? AND w.chat=?',(token,project,chat)).fetchone()

    def commission_milestone(self,project,chat,token):
        with self.db() as db:
            row=db.execute('SELECT m.brief_id,m.section,m.section_sha256,c.brief_index FROM commission_milestones m '
                           'JOIN commission_work c ON c.work_id=m.brief_id JOIN work w ON w.id=m.work_id '
                           'WHERE m.work_id=? AND w.project=? AND w.chat=?',(token,project,chat)).fetchone()
            if row is None:
                return None
            return {'brief_job':row['brief_id'],'section':row['section'],
                    'section_sha256':row['section_sha256'],'brief_sha256':json.loads(row['brief_index'])['brief_sha256']}

    def pending_commission_installer(self,project,chat,token):
        """Only unpublished work with an exact original-section binding can resume."""
        with self.db() as db:
            return db.execute(
                "SELECT p.plan,m.plan_sha256,m.section,m.section_sha256,m.brief_id,i.relative_path,w.state "
                "FROM commission_installer_plans p JOIN commission_milestones m ON m.work_id=p.work_id "
                "JOIN work w ON w.id=p.work_id JOIN work_installers i ON i.work_id=w.id "
                "WHERE w.id=? AND w.project=? AND w.chat=? AND w.state IN ('queued','interrupted') AND w.saved=0 "
                "AND i.sha256 IS NULL AND NOT EXISTS(SELECT 1 FROM work_publications x WHERE x.work_id=w.id)",
                (token,project,chat)).fetchone()

    def pending_authored_installer(self,project,chat,token):
        with self.db() as db:
            return db.execute(
                "SELECT p.plan,i.relative_path,w.original,w.state FROM authored_installer_plans p "
                "JOIN work_installers i ON i.work_id=p.work_id JOIN work w ON w.id=p.work_id "
                "WHERE w.id=? AND w.project=? AND w.chat=? AND w.state IN ('queued','interrupted') "
                "AND w.saved=0 AND i.sha256 IS NULL "
                "AND NOT EXISTS(SELECT 1 FROM work_publications x WHERE x.work_id=w.id)",
                (token,project,chat)).fetchone()

    def commission_status(self,project,chat,token):
        """One read snapshot of the original scope and latest attempt per section."""
        with self.db() as db:
            db.execute('BEGIN')
            brief=db.execute('SELECT c.brief_index FROM commission_work c JOIN work w ON w.id=c.work_id '
                             'WHERE w.id=? AND w.project=? AND w.chat=?',(token,project,chat)).fetchone()
            if brief is None:
                return None
            index=json.loads(brief['brief_index'])['index']
            sections=[row for row in index if row['kind']=='section']
            rows=db.execute(
                'WITH attempts AS (SELECT m.section,m.section_sha256,w.id,w.state,w.detail,w.saved,w.planned, '
                '(EXISTS(SELECT 1 FROM bundle_checked_outputs x WHERE x.work_id=w.id) OR '
                'EXISTS(SELECT 1 FROM work_installers i WHERE i.work_id=w.id AND i.sha256 IS NOT NULL '
                'AND i.size_bytes>0)) AS checked_output, ROW_NUMBER() OVER(PARTITION BY m.section ORDER BY w.id DESC) AS seq '
                'FROM commission_milestones m JOIN work w ON w.id=m.work_id '
                'WHERE m.brief_id=? AND w.project=? AND w.chat=?) '
                'SELECT * FROM attempts WHERE seq=1 ORDER BY section',(token,project,chat))
            attempts={row['section']:dict(row) for row in rows}
            return (tuple((section['heading'], attempt if attempt is not None and
                           attempt['section_sha256']==section['sha256'] else None)
                          for number,section in enumerate(sections,1)
                          for attempt in [attempts.get(number)]),
                    sum(row['kind']=='scenario' for row in index))

    def report_order(self,project,chat,token):
        with self.db() as db:
            return db.execute('SELECT w.state,w.saved,r.source_name,r.source_sha256 '
                              'FROM work w JOIN report_work r ON w.id=r.work_id '
                              'WHERE w.id=? AND w.project=? AND w.chat=?',(token,project,chat)).fetchone()

    def fail_unclaimed_report(self,project,chat,token,detail):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            changed=db.execute("UPDATE work SET state='failed',detail=? WHERE id=? AND project=? AND chat=? "
                               "AND state='queued' AND EXISTS(SELECT 1 FROM report_work r WHERE r.work_id=work.id) "
                               "AND NOT EXISTS(SELECT 1 FROM work_leases l WHERE l.work_id=work.id)",
                               (detail,token,project,chat)).rowcount
            if changed:
                db.execute('INSERT INTO events(project,chat,kind,record_id,old_state,new_state,detail) '
                           'VALUES(?,?,?,?,?,?,?)',(project,chat,'work_progress',token,'queued','failed',detail))
            return bool(changed)

    def media_order(self,project,chat,token):
        with self.db() as db:
            return db.execute('SELECT w.state,w.saved,m.plan,m.voice_sha256,m.voice_seconds '
                              'FROM work w JOIN media_work m ON w.id=m.work_id '
                              'WHERE w.id=? AND w.project=? AND w.chat=?',(token,project,chat)).fetchone()

    def bundles_held(self,project,chat):
        with self.db() as db:
            return db.execute('SELECT 1 FROM bundle_admission_holds WHERE project=? AND chat=?',
                              (project,chat)).fetchone() is not None

    def set_bundle_hold(self,project,chat,held):
        """Hold only new parent bundle admissions; a running lease is not revoked."""
        if type(held) is not bool:
            raise ValueError('Choose an explicit bundle admission state')
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            if held:
                db.execute('INSERT OR IGNORE INTO bundle_admission_holds VALUES(?,?)',(project,chat))
            else:
                db.execute('DELETE FROM bundle_admission_holds WHERE project=? AND chat=?',(project,chat))
            return self._queued_bundle_ids(db,project,chat)

    @staticmethod
    def _queued_bundle_ids(db,project,chat):
        return tuple(row['id'] for row in db.execute(
            "SELECT w.id FROM work w JOIN bundle_work b ON b.work_id=w.id "
            "LEFT JOIN bundle_queue_priority p ON p.work_id=w.id "
            "WHERE w.project=? AND w.chat=? AND w.state='queued' "
            "ORDER BY COALESCE(p.priority,0) DESC,w.id",
            (project,chat)))

    def queued_bundle_ids(self,project,chat):
        with self.db() as db:
            return self._queued_bundle_ids(db,project,chat)

    def prioritize_held_bundle(self,project,chat,token):
        """Move a single queued bundle ahead of others without starting it."""
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM bundle_admission_holds WHERE project=? AND chat=?',
                          (project,chat)).fetchone() is None:
                return 'not_held'
            ordered=self._queued_bundle_ids(db,project,chat)
            if token not in ordered:
                return 'not_queued'
            if ordered[0]==token:
                return 'already_first'
            highest=db.execute('SELECT COALESCE(MAX(priority),0) FROM bundle_queue_priority').fetchone()[0]
            db.execute('INSERT INTO bundle_queue_priority VALUES (?,?) '
                       'ON CONFLICT(work_id) DO UPDATE SET priority=excluded.priority',(token,highest+1))
            db.execute('INSERT INTO events(project,chat,kind,record_id,old_state,new_state,detail) '
                       'VALUES(?,?,?,?,?,?,?)',(project,chat,'bundle_reordered',token,'queued','queued',
                                                'Owner moved this held bundle to the front'))
            return 'moved'

    def bundle_order(self,project,chat,token):
        with self.db() as db:
            return db.execute(
                'SELECT w.state,w.saved,b.manifest AS original_manifest,'
                'COALESCE((SELECT r.manifest FROM bundle_plan_revisions r WHERE r.work_id=b.work_id '
                'ORDER BY r.sequence DESC LIMIT 1),b.manifest) AS manifest '
                'FROM bundle_work b JOIN work w ON w.id=b.work_id '
                'WHERE w.project=? AND w.chat=? AND w.id=?',(project,chat,token)).fetchone()

    def record_verified_bundle_plan(self,token,lease,manifest):
        if type(manifest) is not bytes or not 0<len(manifest)<=65536:
            raise ValueError('Invalid checked plan bytes')
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            ready=db.execute(
                "SELECT w.id FROM work w JOIN work_leases l ON l.work_id=w.id "
                "JOIN bundle_work b ON b.work_id=w.id WHERE w.id=? AND w.state='running' "
                "AND l.token=? AND l.expires>? AND NOT EXISTS "
                "(SELECT 1 FROM bundle_children c WHERE c.work_id=w.id)",(token,lease,time.time())).fetchone()
            if ready is None:
                raise RuntimeError('The verified plan no longer owns the workspace stage')
            db.execute('INSERT INTO bundle_plan_revisions SELECT ?,COALESCE(MAX(sequence),0)+1,? '
                       'FROM bundle_plan_revisions WHERE work_id=?',(token,manifest,token))

    def amend_bundle(self,project,chat,token,new_manifest,directive,review,*,allow_failed_repair=False):
        if type(new_manifest) is not bytes or not 0<len(new_manifest)<=65536 or not directive.strip():
            raise ValueError('Invalid amended project manifest')
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            current=db.execute(
                'SELECT COALESCE((SELECT r.manifest FROM bundle_plan_revisions r WHERE r.work_id=b.work_id '
                'ORDER BY r.sequence DESC LIMIT 1),b.manifest) AS manifest,w.state '
                'FROM bundle_work b JOIN work w ON w.id=b.work_id '
                "WHERE w.id=? AND w.project=? AND w.chat=? AND "
                "(w.state IN ('running','queued','interrupted') OR (? AND w.state='failed')) "
                'AND w.saved=0',(token,project,chat,allow_failed_repair)).fetchone()
            if current is None:
                return None
            repairing=current['state']=='failed'
            assigned={row['task']:row for row in db.execute(
                'SELECT c.task,c.child,w.state,w.saved,p.work_id IS NOT NULL AS published, '
                'o.work_id IS NOT NULL AS checked FROM bundle_children c JOIN work w ON w.id=c.child '
                'LEFT JOIN work_publications p ON p.work_id=c.child '
                'LEFT JOIN bundle_checked_outputs o ON o.work_id=c.work_id AND o.task=c.task '
                'WHERE c.work_id=?',(token,))}
            retained,replaced=review(current['manifest'],set(assigned),repairing)
            if repairing:
                terminal_failures={k for k,row in assigned.items() if row['state']=='failed'}
                if not replaced or set(replaced)!=terminal_failures:
                    raise ValueError('Change the source CSV for each unpublished failed report, and no other stage')
                if any(row['state'] not in ('failed','complete') for row in assigned.values()):
                    raise ValueError('Some workers are still active or interrupted; no failed stage was replaced')
            if not set(replaced)<=assigned.keys() or set(retained)&set(replaced):
                raise ValueError('Invalid revision scope')
            for task in sorted(replaced):
                child=assigned[task]
                if (child['state'] not in (('failed',) if repairing else ('running','queued'))
                        or child['saved'] or child['published'] or child['checked']):
                    raise ValueError(f'Task {task} has published or finished work, or is interrupted; it was kept')
            for task in sorted(replaced):
                child=assigned[task]['child']
                if not repairing:
                    detail='Owner revised this task before publication. Obsolete output is not allowed to publish.'
                    db.execute('UPDATE work SET state=?,detail=? WHERE id=?',('cancelled',detail,child))
                    db.execute('DELETE FROM work_leases WHERE work_id=?',(child,))
                db.execute('DELETE FROM bundle_children WHERE work_id=? AND task=?',(token,task))
                db.execute('INSERT INTO bundle_superseded_children VALUES (?,?,?)',(token,task,child))
                if not repairing:
                    db.execute('INSERT INTO events(project,chat,kind,record_id,old_state,new_state,detail) '
                               'VALUES(?,?,?,?,?,?,?)',(project,chat,'work_progress',child,assigned[task]['state'],'cancelled',detail))
            db.execute('INSERT INTO bundle_plan_revisions SELECT ?,COALESCE(MAX(sequence),0)+1,? '
                       'FROM bundle_plan_revisions WHERE work_id=?',(token,new_manifest,token))
            db.execute('INSERT INTO amendments SELECT ?,COALESCE(MAX(sequence),0)+1,? '
                       'FROM amendments WHERE work_id=?',(token,directive,token))
            old=db.execute('SELECT input_hashes FROM bundle_frozen_inputs WHERE work_id=?',(token,)).fetchone()
            if old is not None:
                preserved={key:value for key,value in json.loads(old['input_hashes']).items() if key in retained}
                db.execute('UPDATE bundle_frozen_inputs SET input_hashes=? WHERE work_id=?',
                           (json.dumps(preserved,sort_keys=True),token))
            db.execute('DELETE FROM work_leases WHERE work_id=?',(token,))
            detail=('Owner revised the plan; outdated unpublished work was stopped' if replaced else
                    'Owner approved a revised plan for unstarted stages')
            if repairing:
                detail='Owner supplied a revised CSV for failed reports; verified work and original failure records were kept'
            db.execute("UPDATE work SET state='queued',detail=? WHERE id=?",(detail,token))
            return 'repaired' if repairing else 'amended'

    def commit_bundle(self,token,lease,detail,publish):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            current=db.execute(
                "SELECT w.id FROM work w JOIN work_leases l ON l.work_id=w.id "
                "JOIN bundle_work b ON b.work_id=w.id WHERE w.id=? AND w.state='running' "
                "AND w.saved=0 AND w.planned=1 AND l.token=? AND l.expires>?",
                (token,lease,time.time())).fetchone()
            if current is None:
                return False
            publish()
            db.execute("UPDATE work SET state='complete',detail=?,saved=1 WHERE id=?",(detail,token))
            db.execute('DELETE FROM work_leases WHERE work_id=? AND token=?',(token,lease))
            return True

    def bundle_parent_for_child(self,project,chat,token):
        with self.db() as db:
            return db.execute(
                'SELECT p.id,p.state FROM bundle_children c JOIN work p ON p.id=c.work_id '
                'JOIN work w ON w.id=c.child WHERE c.child=? AND p.project=? AND p.chat=? '
                'AND w.project=p.project AND w.chat=p.chat',
                (token,project,chat)).fetchone()

    def bundle_children(self,project,chat,token):
        with self.db() as db:
            return {r['task']:r['child'] for r in db.execute(
                'SELECT c.task,c.child FROM bundle_children c JOIN work w ON w.id=c.work_id '
                'WHERE w.project=? AND w.chat=? AND w.id=?',(project,chat,token))}

    def pin_bundle_sources(self,token,lease,by_task):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            active=db.execute(
                "SELECT w.id FROM work w JOIN work_leases l ON l.work_id=w.id "
                "JOIN bundle_work b ON b.work_id=w.id WHERE w.id=? AND w.state='running' "
                "AND l.token=? AND l.expires>?",(token,lease,time.time())).fetchone()
            if active is None:
                raise RuntimeError('A live workflow lease is required to pin its inputs')
            stored=db.execute('SELECT input_hashes FROM bundle_frozen_inputs WHERE work_id=?',(token,)).fetchone()
            if stored is not None:
                values=json.loads(stored['input_hashes'])
                changed=False
                for name,digest in by_task.items():
                    if name not in values:
                        values[name]=digest
                        changed=True
                if changed:
                    db.execute('UPDATE bundle_frozen_inputs SET input_hashes=? WHERE work_id=?',
                               (json.dumps(values,sort_keys=True),token))
                return values
            db.execute('INSERT INTO bundle_frozen_inputs VALUES (?,?)',(token,json.dumps(by_task,sort_keys=True)))
            return by_task

    def bundle_verified_outputs(self,project,chat,token):
        with self.db() as db:
            return {r['task']:json.loads(r['file_hashes']) for r in db.execute(
                'SELECT c.task,c.file_hashes FROM bundle_checked_outputs c JOIN work w ON w.id=c.work_id '
                'WHERE w.project=? AND w.chat=? AND w.id=?',(project,chat,token))}

    def pause_bundle_for_interrupted_child(self,token,lease,child,detail):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            owner=db.execute('SELECT w.project,w.chat FROM work w JOIN work_leases l ON l.work_id=w.id '
                             'JOIN bundle_children b ON b.work_id=w.id JOIN work c ON c.id=b.child '
                             "WHERE w.id=? AND w.state='running' AND l.token=? AND l.expires>? "
                             "AND c.id=? AND c.state='interrupted'",(token,lease,time.time(),child)).fetchone()
            if owner is None:
                return False
            db.execute("UPDATE work SET state='interrupted',detail=? WHERE id=?",(detail,token))
            db.execute('DELETE FROM work_leases WHERE work_id=?',(token,))
            db.execute('INSERT INTO events(project,chat,kind,record_id,old_state,new_state,detail) '
                       'VALUES(?,?,?,?,?,?,?)',(owner['project'],owner['chat'],'work_progress',token,'running','interrupted',detail))
            return True

    def verify_bundle_child(self,token,lease,task,files):
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            valid=db.execute(
                "SELECT w.id FROM work w JOIN work_leases l ON l.work_id=w.id "
                "JOIN bundle_children c ON c.work_id=w.id JOIN work child ON child.id=c.child "
                "WHERE w.id=? AND w.state='running' AND l.token=? AND l.expires>? "
                "AND c.task=? AND child.state='complete'",(token,lease,time.time(),task)).fetchone()
            if valid is None:
                raise RuntimeError('A complete scoped child and a live parent lease are required')
            db.execute('INSERT INTO bundle_checked_outputs VALUES (?,?,?)',
                       (token,task,json.dumps(files,sort_keys=True)))

    def formula_order(self,project,chat,token):
        with self.db() as db:
            return db.execute(
                'SELECT w.original,w.state,w.saved,f.input_bytes FROM formula_work f '
                'JOIN work w ON w.id=f.work_id WHERE w.project=? AND w.chat=? AND w.id=?',
                (project,chat,token)).fetchone()

    def document_order(self, project, chat, token):
        with self.db() as db:
            return db.execute(
                'SELECT w.state,w.original,d.filename FROM work w '
                'JOIN document_work d ON d.work_id=w.id WHERE w.project=? AND w.chat=? AND w.id=?',
                (project,chat,token)
            ).fetchone()

    def amend_unwritten_document(self, project, chat, token, amendment):
        if not amendment.strip():
            raise ValueError('Add a specific amendment')
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute(
                "SELECT w.original,d.filename FROM work w JOIN document_work d on w.id=d.work_id "
                "WHERE w.project=? AND w.chat=? AND w.id=? AND w.state IN ('queued','running','interrupted') AND w.saved=0",
                (project,chat,token)).fetchone()
            if row is None:
                return None
            db.execute('INSERT INTO amendments '
                       'SELECT ?,COALESCE(MAX(sequence),0)+1,? FROM amendments WHERE work_id=?',
                       (token,amendment,token))
            db.execute('DELETE FROM work_leases WHERE work_id=?',(token,))
            db.execute("UPDATE work SET state='queued',detail='Owner amended the original request; prior draft invalidated' WHERE id=?",
                       (token,))
            return row

    def document_amendments(self, token):
        with self.db() as db:
            return tuple(row['body'] for row in db.execute(
                'SELECT body FROM amendments WHERE work_id=? ORDER BY sequence',(token,)))

    def commit_document(self, token, lease, detail, writer, *, clock=time.time):
        """Fence an output write against an amendment or competing lease claim."""
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            admitted=db.execute(
                "SELECT w.id FROM work w JOIN work_leases l on w.id=l.work_id "
                "JOIN document_work d ON w.id=d.work_id "
                "WHERE w.id=? AND w.state='running' AND w.saved=0 AND w.planned=1 "
                "AND l.token=? AND l.expires>?",(token,lease,clock())
            ).fetchone()
            if admitted is None:
                return False
            writer()
            db.execute("UPDATE work SET state='complete',detail=?,saved=1 WHERE id=?",(detail,token))
            db.execute("DELETE FROM work_leases WHERE work_id=? AND token=?",(token,lease))
            return True

    def claim_work(self, token, ttl=120, *, clock=time.time):
        """One lease holder at a time; expiry never launches a replacement."""
        lease = uuid4().hex
        now = clock()
        if ttl <= 0:
            raise ValueError('Lease must have positive duration')
        with self.db() as db:
            cursor = db.execute(
                "UPDATE work SET state='running',detail='Worker claimed the queued job' "
                "WHERE id=? AND state='queued' AND NOT EXISTS "
                "(SELECT 1 FROM work_leases WHERE work_id=?) "
                "AND NOT EXISTS(SELECT 1 FROM bundle_work b JOIN bundle_admission_holds h "
                "ON h.project=work.project AND h.chat=work.chat WHERE b.work_id=work.id)", (token, token)
            )
            if cursor.rowcount != 1:
                return None
            db.execute('INSERT INTO work_leases VALUES(?,?,?)',(token,lease,now+ttl))
        return lease

    def heartbeat(self, token, lease, ttl=120, *, clock=time.time):
        if ttl <= 0:
            raise ValueError('Lease must have positive duration')
        now = clock()
        with self.db() as db:
            cursor=db.execute(
                "UPDATE work_leases SET expires=? WHERE work_id=? AND token=? AND expires>? "
                "AND EXISTS(SELECT 1 FROM work WHERE id=? AND state='running')",
                (now+ttl, token, lease, now, token)
            )
            return cursor.rowcount == 1

    def media_lease_is_live(self,token,lease,*,clock=time.time):
        with self.db() as db:
            return db.execute(
                "SELECT 1 FROM work w JOIN work_leases l ON w.id=l.work_id "
                "WHERE w.id=? AND w.state='running' AND l.token=? AND l.expires>?",
                (token,lease,clock())).fetchone() is not None

    def detect_expired(self, project, chat, *, clock=time.time):
        """Put only expired local worker jobs on hold without deleting progress."""
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            stale=db.execute(
                "SELECT w.id FROM work w JOIN work_leases l ON l.work_id=w.id "
                "WHERE w.project=? AND w.chat=? AND w.state='running' AND l.expires<=?",
                (project, chat, clock())
            ).fetchall()
            ids=tuple(row['id'] for row in stale)
            db.executemany(
                "UPDATE work SET state='interrupted',detail='Worker heartbeat expired. Choose Continue or Cancel.' WHERE id=?",
                ((token,) for token in ids)
            )
            db.executemany('DELETE FROM work_leases WHERE work_id=?',((token,) for token in ids))
            return ids

    def cancel_work(self,project,chat,token=None,*,all_jobs=False):
        active=('queued','running','waiting_verification','interrupted')
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            if token is not None:
                found=db.execute('SELECT id FROM work WHERE project=? AND chat=? AND id=? AND state IN (?,?,?,?)',
                                 (project,chat,token,*active)).fetchall()
            else:
                query=('SELECT w.id FROM work w WHERE w.project=? AND w.chat=? AND w.state IN (?,?,?,?) '
                       'AND NOT EXISTS(SELECT 1 FROM bundle_children c JOIN work p ON p.id=c.work_id '
                       'WHERE c.child=w.id AND p.state IN (?,?,?,?)) '
                       'AND NOT EXISTS(SELECT 1 FROM commission_milestones m JOIN work p ON p.id=m.brief_id '
                       'WHERE m.work_id=w.id AND p.state IN (?,?,?,?)) '
                       "ORDER BY CASE w.state WHEN 'running' THEN 0 WHEN 'waiting_verification' THEN 1 WHEN 'queued' THEN 2 ELSE 3 END,w.id DESC")
                found=db.execute(query if all_jobs else query+' LIMIT 1',(project,chat,*active,*active,*active)).fetchall()
            requested=tuple(row['id'] for row in found)
            for ident in requested:
                targets=db.execute(
                    'WITH RECURSIVE family(id) AS (VALUES(?) UNION SELECT c.child FROM bundle_children c '
                    'JOIN family f ON c.work_id=f.id UNION SELECT m.work_id FROM commission_milestones m '
                    'JOIN family f ON m.brief_id=f.id) SELECT w.id FROM work w JOIN family f ON w.id=f.id '
                    'WHERE w.project=? AND w.chat=? AND w.state IN (?,?,?,?)',
                    (ident,project,chat,*active)).fetchall()
                for row in targets:
                    item=row['id']
                    db.execute("UPDATE work SET state='cancelled',detail=? WHERE id=?",
                               ('Owner cancelled the job. Existing verified files were kept.',item))
                    db.execute('DELETE FROM work_leases WHERE work_id=?',(item,))
            return requested

    def publish_work(self,token,lease,write,*,clock=time.time):
        """Fence a short final filesystem publication against cancel, expiry, and revision."""
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            current=db.execute("SELECT 1 FROM work w JOIN work_leases l ON w.id=l.work_id "
                               "WHERE w.id=? AND w.state='running' AND l.token=? AND l.expires>?",
                               (token,lease,clock())).fetchone()
            if current is None:
                return False
            write()
            db.execute('INSERT OR IGNORE INTO work_publications VALUES (?)',(token,))
            return True

    def self_repair_order(self,project,chat,token):
        with self.db() as db:
            return db.execute('SELECT r.*,w.state FROM self_repair_work r JOIN work w ON w.id=r.work_id '
                              'WHERE w.project=? AND w.chat=? AND w.id=?',(project,chat,token)).fetchone()

    def pin_self_repair_candidate(self,token,lease,digest,detail,*,clock=time.time):
        if not re.fullmatch(r'[0-9a-f]{64}',digest) or not 1<=len(detail)<=600:
            raise ValueError('A repair candidate needs bounded verification evidence')
        with self.db() as db:
            changed=db.execute(
                "UPDATE self_repair_work SET candidate_sha256=?,completion_detail=? WHERE work_id=? AND "
                "EXISTS(SELECT 1 FROM work w JOIN work_leases l ON w.id=l.work_id "
                "WHERE w.id=? AND w.state='running' AND l.token=? AND l.expires>?)",
                (digest,detail,token,token,lease,clock())).rowcount
            return changed==1

    def finish_self_repair(self,token,lease,digest,write,*,clock=time.time):
        # The already qualified digest is durable before any write. If the
        # process dies after linking but before SQLite commits, the same job
        # can reopen only those exact bytes instead of replacing the file.
        with self.db() as db:
            db.execute('BEGIN IMMEDIATE')
            order=db.execute("SELECT r.completion_detail FROM self_repair_work r JOIN work w ON w.id=r.work_id "
                             "JOIN work_leases l ON w.id=l.work_id WHERE r.work_id=? AND w.state='running' "
                             "AND w.planned=1 AND l.token=? AND l.expires>? AND r.candidate_sha256=?",
                             (token,lease,clock(),digest)).fetchone()
            if order is None:
                return False
            write()
            db.execute("UPDATE work SET state='complete',detail=?,saved=1 WHERE id=?",
                       (order['completion_detail'],token))
            db.execute('INSERT OR IGNORE INTO work_publications VALUES (?)',(token,))
            db.execute('DELETE FROM work_leases WHERE work_id=?',(token,))
            return True

    def resolve_interruption(self, project, chat, token, *, proceed):
        if type(proceed) is not bool:
            raise TypeError('An explicit Continue or Cancel choice is required')
        new = 'queued' if proceed else 'cancelled'
        detail = 'Owner continued the same job' if proceed else 'Owner cancelled the interrupted job'
        with self.db() as db:
            result=db.execute(
                "UPDATE work SET state=?, detail=? WHERE project=? AND chat=? AND id=? AND state='interrupted'",
                (new,detail,project,chat,token)
            )
            return result.rowcount == 1

    def progress(self, token, expected, new, detail, saved, *, lease=None, clock=time.time, installer_receipt=None, memory_use=None, narration_checkpoint=None, native_receipt=None, native_verification=None):
        permitted = {
            'queued': {'running', 'cancelled'},
            'running': {'running', 'waiting_verification', 'failed', 'cancelled'},
            'waiting_verification': {'complete', 'failed', 'cancelled'},
        }
        native_finish=(native_verification is not None and expected=='running' and new=='complete' and saved==1 and lease is not None)
        if new not in permitted.get(expected, set()) and not native_finish:
            raise ValueError('Disallowed work state change')
        if new in {'complete', 'waiting_verification'}:
            extra = ' AND ?=planned'
            params = (new, detail, saved, token, expected, saved, saved)
        else:
            extra, params = '', (new, detail, saved, token, expected, saved)
        with self.db() as db:
            if lease is None:
                condition = ' AND NOT EXISTS(SELECT 1 FROM work_leases WHERE work_id=?)'
                params += (token,)
            else:
                condition = ' AND EXISTS(SELECT 1 FROM work_leases WHERE work_id=? AND token=? AND expires>?)'
                params += (token,lease,clock())
            result = db.execute(
                'UPDATE work SET state=?,detail=?,saved=? WHERE id=? AND state=? AND saved<=?'
                + extra + condition, params
            )
            if result.rowcount != 1:
                raise RuntimeError('Stale status or insufficient work evidence')
            if native_receipt is not None:
                filename,identity,kind=native_receipt
                if (new!='waiting_verification' or saved!=1 or
                        not re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{0,38}(?:\.exe)?',filename) or
                        not re.fullmatch(r'[0-9a-f]{64}',identity) or kind not in ('Linux ELF','Windows x64 PE')):
                    raise ValueError('Invalid executable evidence')
                db.execute('INSERT INTO native_outputs VALUES(?,?,?,?)',(token,filename,identity,kind))
            if native_finish:
                digest=db.execute('SELECT sha256 FROM native_outputs WHERE work_id=?',(token,)).fetchone()
                if digest is None or digest['sha256']!=native_verification:
                    raise RuntimeError('The verified executable does not match the saved job artifact')
            if installer_receipt is not None:
                digest,size=installer_receipt
                if (new!='complete' or not isinstance(digest,str) or not re.fullmatch(r'[0-9a-f]{64}',digest)
                        or type(size) is not int or not 0<size<=134217728):
                    raise ValueError('Invalid installer evidence')
                registered=db.execute('UPDATE work_installers SET sha256=?,size_bytes=? WHERE work_id=?',
                                      (digest,size,token))
                if registered.rowcount!=1:
                    raise RuntimeError('No installer was registered for this job')
            if narration_checkpoint is not None:
                digest,seconds=narration_checkpoint
                if (new!='running' or saved!=1 or not re.fullmatch(r'[0-9a-f]{64}',digest)
                        or not 0<float(seconds)<100000000):
                    raise ValueError('Invalid narration evidence')
                checkpoint=db.execute('UPDATE media_work SET voice_sha256=?,voice_seconds=? WHERE work_id=? '
                                      'AND voice_sha256 IS NULL',(digest,seconds,token))
                if checkpoint.rowcount!=1:
                    raise RuntimeError('Narration checkpoint was not available for this job')
            if memory_use is not None:
                memory,artifact,digest=memory_use
                if (new!='complete' or type(memory) is not int or
                        not re.fullmatch(r'[A-Za-z0-9_-]{1,53}\.png',artifact,re.I) or
                        not re.fullmatch(r'[0-9a-f]{64}',digest)):
                    raise ValueError('Invalid observed memory use')
                recorded=db.execute(
                    'INSERT INTO work_memory_uses(work_id,memory,artifact,sha256) '
                    'SELECT w.id,m.id,?,? FROM work w JOIN memories m ON '
                    'm.project=w.project AND m.chat=w.chat WHERE w.id=? AND m.id=?',
                    (artifact,digest,token,memory))
                if recorded.rowcount!=1:
                    raise RuntimeError('Used memory was not present in the work scope')
            if new != 'running' and lease is not None:
                db.execute('DELETE FROM work_leases WHERE work_id=? AND token=?',(token,lease))
