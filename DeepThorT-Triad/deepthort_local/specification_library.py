"""Durable, exact-content index for specifications exceeding the model context.

The original is owned by ConversationStore. This index stores offsets, hashes
and scoped model proposals, not a silently truncated substitute for user text.
A long specification is NEVER approved until every indexed section has been
processed and the accumulated model-authored proposal passes validation.
"""
from __future__ import annotations
from contextlib import closing
import hashlib
import json
import re
import sqlite3
from pathlib import Path, PurePosixPath
from contextlib import contextmanager
from .agent_plan import (PlanError, VanillaSourceCollision, parse_build_plan, validate_project_plan,
                         incompatible_x4_path, project_kind, remaining_plan_gaps, desktop_rebuild_brief)
from .x4_variant import VariantSource

# A practical local storage ceiling, not an inference-context limit. Millions
# of ordinary-language words fit, subject to available memory and disk space.
MAX_STORED_REQUEST_CHARS = 120_000_000
SECTION_CHARS = 3_200


DEPENDENCY_RECOVERY_DOMAIN='desktop-source-dependency-v1'


class IndexedSectionExhausted(PlanError):
    """A bounded section exhausted its proposals; no build authority exists."""


def dependency_section(text):
    """Specialise sections that actually ask for dependency integration."""
    value=text.casefold()
    return ('dependency lock' in value and bool(re.search(r'\b(?:libraries|packages|dependencies)\b',value)))


def dependency_source_contract(section):
    """Offer checked reference pins, not a model-invented download or version."""
    from .triad_profiles import ROOT
    hints=[]
    if re.search(r'\bgoogle[ -]api[ -]python[ -]client\b',section,re.I):
        try:
            lock=ROOT/'requirements-intelligence.txt'
            if not lock.is_symlink() and lock.stat().st_size<=1024*1024:
                match=re.search(r'^google-api-python-client==([0-9]+(?:\.[0-9]+)+) --hash=sha256:[a-f0-9]{64}$',
                                lock.read_text(encoding='utf-8'),re.M)
                if match:hints.append('Observed reference pin: google-api-python-client=='+match[1]+'.')
        except (OSError,UnicodeError):
            pass
    return ('DEPENDENCY INTEGRATION IS SOURCE WORK. Never propose a wheel, archive, executable, '
            'vendored package, or downloaded README as a generated file. Use an editable lock/manifest '
            'or capability adapter/readiness test owned by the project. Read verified pins from '
            'requirements-intelligence.txt; never invent a version, download, or install anything. '
            'Each files entry has only path and description. '+
            ' '.join(hints)+'\n')


def sha(text: str) -> str:
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


def sections(text: str, limit: int = SECTION_CHARS) -> list[tuple[int,int]]:
    """Deterministic, complete non-overlapping UTF-8-safe character ranges."""
    if not isinstance(text, str) or not text.strip():
        raise ValueError('Specification must contain text')
    if not 256 <= limit <= 7000:
        raise ValueError('Invalid section size')
    spans=[]
    start=0
    while start<len(text):
        end=min(start+limit,len(text))
        if end<len(text):
            # Prefer paragraph / line boundaries near the end, without leaving
            # fragments behind or dropping even a single character.
            split=text.rfind('\n',start+limit//2,end)
            if split>start:
                end=split+1
        spans.append((start,end))
        start=end
    assert spans[0][0]==0 and spans[-1][1]==len(text)
    return spans


class SpecificationIndex:
    def __init__(self, path: str | Path):
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with self._db() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS specification_index (
                  request_id INTEGER PRIMARY KEY, source_sha256 TEXT NOT NULL,
                  character_count INTEGER NOT NULL, section_count INTEGER NOT NULL);
                CREATE TABLE IF NOT EXISTS ordinary_plan_handoffs (
                  request_id INTEGER PRIMARY KEY, source_sha256 TEXT NOT NULL,
                  project TEXT NOT NULL, chat_id TEXT NOT NULL,
                  evidence_sha256 TEXT NOT NULL, candidates_json TEXT NOT NULL,
                  candidates_sha256 TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS specification_review_domains (
                  request_id INTEGER PRIMARY KEY, domain TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS specification_sections (
                  request_id INTEGER NOT NULL, ordinal INTEGER NOT NULL,
                  start_char INTEGER NOT NULL, end_char INTEGER NOT NULL,
                  section_sha256 TEXT NOT NULL, attempts INTEGER NOT NULL DEFAULT 0,
                  steps_json TEXT NOT NULL DEFAULT '',
                  PRIMARY KEY(request_id,ordinal));
                CREATE TABLE IF NOT EXISTS specification_section_recovery (
                  request_id INTEGER NOT NULL, ordinal INTEGER NOT NULL,
                  section_sha256 TEXT NOT NULL, evidence_sha256 TEXT NOT NULL,
                  failures INTEGER NOT NULL, last_reason TEXT NOT NULL,
                  reply_sha256 TEXT NOT NULL, repeats INTEGER NOT NULL,
                  PRIMARY KEY(request_id,ordinal,section_sha256,evidence_sha256));
                CREATE TABLE IF NOT EXISTS specification_revision_attempts (
                  request_id INTEGER NOT NULL, serial INTEGER NOT NULL,
                  section_ordinal INTEGER NOT NULL, source_sha256 TEXT NOT NULL,
                  prompt_sha256 TEXT NOT NULL,
                  PRIMARY KEY(request_id,serial));
                CREATE TABLE IF NOT EXISTS specification_revision_outcomes (
                  request_id INTEGER NOT NULL, serial INTEGER NOT NULL,
                  source_sha256 TEXT NOT NULL, before_gaps INTEGER NOT NULL,
                  after_gaps INTEGER NOT NULL, checks_closed INTEGER NOT NULL,
                  checks_opened INTEGER NOT NULL, total_files INTEGER NOT NULL,
                  accepted INTEGER NOT NULL, made_progress INTEGER NOT NULL,
                  PRIMARY KEY(request_id,serial));
                CREATE TABLE IF NOT EXISTS retired_section_proposals (
                  request_id INTEGER NOT NULL, ordinal INTEGER NOT NULL,
                  section_sha256 TEXT NOT NULL, steps_json TEXT NOT NULL,
                  PRIMARY KEY(request_id,ordinal,section_sha256,steps_json));
                CREATE TABLE IF NOT EXISTS variant_collisions (
                  request_id INTEGER NOT NULL, ordinal INTEGER NOT NULL,
                  source_path TEXT NOT NULL, source_digest TEXT NOT NULL,
                  failed_attempt INTEGER NOT NULL, PRIMARY KEY(request_id,ordinal));
                CREATE TABLE IF NOT EXISTS mesh_drafts (
                  project TEXT NOT NULL, request_id INTEGER NOT NULL, fingerprint TEXT NOT NULL,
                  note TEXT NOT NULL, digest TEXT NOT NULL, name TEXT NOT NULL, mesh BLOB NOT NULL,
                  PRIMARY KEY(project,request_id,fingerprint));
                CREATE TABLE IF NOT EXISTS attachment_attempts (
                  project TEXT NOT NULL, request_id INTEGER NOT NULL, fingerprint TEXT NOT NULL,
                  attempts INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(project,request_id,fingerprint));
                CREATE TABLE IF NOT EXISTS attachment_drafts (
                  project TEXT NOT NULL, request_id INTEGER NOT NULL, fingerprint TEXT NOT NULL,
                  note TEXT NOT NULL,digest TEXT NOT NULL,bundle BLOB NOT NULL,
                  PRIMARY KEY(project,request_id,fingerprint));
                CREATE TABLE IF NOT EXISTS roadmap_variant_recovery (
                  request_id INTEGER PRIMARY KEY, ordinal INTEGER NOT NULL,
                  source_path TEXT NOT NULL, source_digest TEXT NOT NULL,
                  attempts INTEGER NOT NULL DEFAULT 0);
                CREATE TABLE IF NOT EXISTS variant_bindings (
                  project TEXT NOT NULL, package TEXT NOT NULL, source_path TEXT NOT NULL,
                  source_digest TEXT NOT NULL, macro_name TEXT NOT NULL,
                  PRIMARY KEY(project,package,source_path,source_digest,macro_name));
            ''')

    @contextmanager
    def _db(self):
        con=sqlite3.connect(self.path,timeout=30)
        try:
            with con:
                yield con
        finally:
            con.close()

    def index(self, request_id: int, original: str) -> dict:
        if not isinstance(request_id,int) or request_id<=0:
            raise ValueError('Valid durable conversation request ID required')
        if len(original)>MAX_STORED_REQUEST_CHARS:
            raise ValueError(f'Specification exceeds practical local storage ceiling of {MAX_STORED_REQUEST_CHARS:,} characters')
        fingerprint=sha(original)
        with self._db() as db:
            existing=db.execute('SELECT source_sha256,section_count FROM specification_index WHERE request_id=?', (request_id,)).fetchone()
            if existing:
                if existing[0]!=fingerprint:
                    raise ValueError('Source specification changed: never reuse indexed progress against different instructions')
                return self.status(request_id, original)
            spans=sections(original)
            db.execute('INSERT INTO specification_index VALUES (?,?,?,?)',
                       (request_id,fingerprint,len(original),len(spans)))
            db.executemany('''INSERT INTO specification_sections
              (request_id,ordinal,start_char,end_char,section_sha256)
              VALUES (?,?,?,?,?)''',[(request_id,i,start,end,sha(original[start:end]))
                                    for i,(start,end) in enumerate(spans)])
        return self.status(request_id,original)

    def ensure_review_domain(self, request_id, original):
        """Retire (do not delete) legacy proposals potentially generated under
        the old X4-only classification. Keep exact original and source hashes.
        """
        domain=project_kind(original)
        with self._db() as db:
            old=db.execute('SELECT domain FROM specification_review_domains WHERE request_id=?',
                           (request_id,)).fetchone()
            ambiguous_legacy=(old is None and domain == 'game' and
                re.search(r'\b(?:x4|egosoft|xenon\s+pe)\b',original,re.I))
            if ambiguous_legacy or (old and old[0]!=domain):
                db.execute("INSERT OR IGNORE INTO retired_section_proposals "
                           "SELECT request_id,ordinal,section_sha256,steps_json FROM specification_sections "
                           "WHERE request_id=? AND steps_json<>''",(request_id,))
                db.execute("UPDATE specification_sections SET steps_json='' WHERE request_id=?",(request_id,))
            db.execute('INSERT OR REPLACE INTO specification_review_domains VALUES (?,?)',(request_id,domain))

    def inherit_exact_progress(self, request_id: int, original: str,
                               project: str | Path, chat_id: str) -> int:
        """Recover old indexed sections only from the exact original workspace.

        A diagnostic ZIP deliberately omits user instructions and model outputs,
        so it cannot be used for reconstruction. This uses the existing local
        SQLite state, with source-section hashes and current path validation.
        No approval or executable action is inherited.
        """
        conversations_path = self.path.parent / 'conversations.sqlite3'
        if not chat_id or not conversations_path.is_file():
            return 0
        self.index(request_id, original)
        with closing(sqlite3.connect(conversations_path, timeout=20)) as db, db:
            candidates = [int(ident) for ident, saved_project in db.execute(
                'SELECT id,project FROM conversation_requests '
                'WHERE id<>? AND chat_id=? AND mode=? AND prompt=? AND attachments=? '
                'ORDER BY id DESC',
                (request_id,chat_id,'draft_plan',original,'[]'))
                if str(Path(saved_project).resolve()).casefold() ==
                   str(Path(project).resolve()).casefold()]
        if not candidates:
            return 0
        dest = self._verified_rows(request_id, original)
        if any(row[5] for row in dest):
            return 0
        for old_id in candidates:
            if project_kind(original) == 'game' and re.search(r'\b(?:x4|egosoft|xenon\s+pe)\b',original,re.I):
                with self._db() as db:
                    domain=db.execute('SELECT domain FROM specification_review_domains WHERE request_id=?',(old_id,)).fetchone()
                if not domain or domain[0]!=project_kind(original):continue
            try:
                source = self._verified_rows(old_id, original)
            except ValueError:
                continue
            if len(source) != len(dest):
                continue
            valid = []
            for row in source:
                if not row[5]:
                    continue
                try:
                    steps = json.loads(row[5])
                    checked = parse_build_plan(json.dumps({'files':steps}),project,fragment=True)
                    if checked != steps:
                        continue
                    if project_kind(original) == 'x4':
                        checked = [step for step in checked if not incompatible_x4_path(step['path'],original)]
                        if not checked:
                            continue
                except (ValueError,PlanError):
                    continue
                if row[0] != dest[row[0]][0] or row[3] != dest[row[0]][3]:
                    continue
                valid.append((json.dumps(checked, ensure_ascii=False),request_id,row[0]))
            if valid:
                with self._db() as db:
                    db.executemany('UPDATE specification_sections SET steps_json=? '
                                   'WHERE request_id=? AND ordinal=? AND steps_json=\'\'', valid)
                return len(valid)
        return 0

    def _verified_rows(self, request_id: int, original: str):
        with self._db() as db:
            meta=db.execute('SELECT source_sha256,character_count,section_count FROM specification_index WHERE request_id=?',(request_id,)).fetchone()
            if not meta or meta[0]!=sha(original) or meta[1]!=len(original):
                raise ValueError('Specification index unavailable or source content changed')
            rows=db.execute('''SELECT ordinal,start_char,end_char,section_sha256,attempts,steps_json
               FROM specification_sections WHERE request_id=? ORDER BY ordinal''',(request_id,)).fetchall()
        if len(rows)!=meta[2]:
            raise ValueError('Specification index is incomplete')
        if any(sha(original[a:b])!=digest for _,a,b,digest,_,_ in rows):
            raise ValueError('Indexed specification section differs from stored original')
        return rows

    def handoff_candidates(self,request_id,original,project,chat_id,evidence='',*,steps=()):
        """Retain every candidate, bound to the original request and workspace.

        A handoff is not an indexed section review or an approval.
        """
        from .workspace import materialization_budget
        project=str(Path(project).resolve())
        identity=(sha(original),project,chat_id,sha(evidence))
        if not chat_id:raise PlanError('Ordinary-plan handoff requires a durable chat identity')
        self._verified_rows(request_id,original)
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT source_sha256,project,chat_id,evidence_sha256,candidates_json,candidates_sha256 '
                           'FROM ordinary_plan_handoffs WHERE request_id=?',(request_id,)).fetchone()
            if row:
                if tuple(row[:4])!=identity or sha(row[4])!=row[5]:
                    raise PlanError('Saved ordinary-plan handoff identity changed; candidates retained')
                if steps and json.dumps(list(steps),ensure_ascii=False,separators=(',',':'))!=row[4]:
                    raise PlanError('Saved ordinary-plan handoff candidates changed; reconcile before replacing')
                payload=row[4]
            elif steps:
                payload=json.dumps(list(steps),ensure_ascii=False,separators=(',',':'))
                if len(payload.encode('utf-8'))>materialization_budget():
                    raise PlanError('Ordinary-plan handoff exceeds current materialization budget')
                checked=parse_build_plan(json.dumps({'files':list(steps)},ensure_ascii=False),
                    project,request=original,fragment=True,inspected_evidence=evidence)
                if checked!=list(steps):raise PlanError('Ordinary-plan handoff differs from validated paths')
                db.execute('INSERT INTO ordinary_plan_handoffs VALUES (?,?,?,?,?,?,?)',
                           (request_id,*identity,payload,sha(payload)))
            else:return []
        if len(payload.encode('utf-8'))>materialization_budget():
            raise PlanError('Saved ordinary-plan handoff exceeds current materialization budget')
        candidates=json.loads(payload)
        checked=parse_build_plan(json.dumps({'files':candidates},ensure_ascii=False),
            project,request=original,fragment=True,inspected_evidence=evidence)
        if checked!=candidates:raise PlanError('Saved ordinary-plan handoff paths changed')
        return checked

    def has_handoff(self,request_id):
        with self._db() as db:
            return db.execute('SELECT 1 FROM ordinary_plan_handoffs WHERE request_id=?',(request_id,)).fetchone() is not None

    def status(self, request_id: int, original: str) -> dict:
        rows=self._verified_rows(request_id,original)
        done=sum(bool(row[5]) for row in rows)
        return {'sections':len(rows),'reviewed':done,'pending':len(rows)-done,
                'characters':len(original),'sha256':sha(original),
                'model_attempts':sum(row[4] for row in rows)}

    def reserve_revision_attempt(self, request_id: int, original: str,
                                 ordinal: int, prompt: str) -> int:
        """Number a scoped model call durably; invalid answers are not replayed forever."""
        rows = self._verified_rows(request_id, original)
        if not 0 <= ordinal < len(rows) or not rows[ordinal][5]:
            raise ValueError('Only fully indexed, already reviewed sections can be revised')
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            serial = db.execute('SELECT COALESCE(MAX(serial),0)+1 FROM '
                'specification_revision_attempts WHERE request_id=?',(request_id,)).fetchone()[0]
            db.execute('INSERT INTO specification_revision_attempts VALUES (?,?,?,?,?)',
                (request_id,serial,ordinal,sha(original),sha(prompt)))
        return serial

    def record_revision_outcome(self, request_id: int, original: str, serial: int,
                                before: list[str], after: list[str], *,
                                file_count: int, accepted: bool) -> dict:
        """Persist objective validator progress, not merely model activity.

        A changed description or extra proposed file does not count as
        acceptance progress until an actual previously unmet check closes.
        Review history is retained across a manual retry or application restart.
        """
        self._verified_rows(request_id, original)
        before_set, after_set = set(before), set(after)
        closed, opened = before_set-after_set, after_set-before_set
        with self._db() as db:
            attempt = db.execute('SELECT source_sha256 FROM specification_revision_attempts '
                                 'WHERE request_id=? AND serial=?',
                                 (request_id,serial)).fetchone()
            if not attempt or attempt[0] != sha(original):
                raise ValueError('Revision attempt is not part of this exact specification')
            db.execute("""INSERT INTO specification_revision_outcomes
                (request_id,serial,source_sha256,before_gaps,after_gaps,
                 checks_closed,checks_opened,total_files,accepted,made_progress)
                VALUES (?,?,?,?,?,?,?,?,?,?)""",
                (request_id,serial,sha(original),len(before_set),len(after_set),
                 len(closed),len(opened),file_count,int(accepted),
                 int(bool(closed) and not opened)))
        return self.roadmap_stall_status(request_id, original)

    def roadmap_stall_status(self, request_id: int, original: str) -> dict:
        self._verified_rows(request_id,original)
        with self._db() as db:
            history = db.execute("""SELECT serial,made_progress,checks_closed,
                checks_opened,after_gaps,total_files FROM specification_revision_outcomes
                WHERE request_id=? AND source_sha256=? ORDER BY serial DESC""",
                (request_id,sha(original))).fetchall()
        consecutive=0
        for _,progress,*_ in history:
            if progress: break
            consecutive+=1
        return {'recorded_attempts':len(history),
                'unproductive_in_a_row':consecutive,
                'last_gap_count':history[0][4] if history else None,
                'last_file_count':history[0][5] if history else None,
                'checks_closed_total':sum(row[2] for row in history if row[1])}

    def revision_cursor(self, request_id, original):
        """Count reserved attempts, including interrupted ones, for retry rotation."""
        self._verified_rows(request_id, original)
        with self._db() as db:
            return db.execute('SELECT COUNT(*) FROM specification_revision_attempts '
                              'WHERE request_id=? AND source_sha256=?',
                              (request_id, sha(original))).fetchone()[0]

    def remember_roadmap_collision(self, request_id, original, ordinal, source):
        self._verified_rows(request_id, original)
        with self._db() as db:
            db.execute('INSERT OR IGNORE INTO roadmap_variant_recovery VALUES (?,?,?,?,0)',
                       (request_id, ordinal, str(source.path), source.digest))

    def pending_roadmap_variant(self, request_id, original, evidence):
        self._verified_rows(request_id, original)
        with self._db() as db:
            row = db.execute('SELECT ordinal,source_path,source_digest,attempts '
                             'FROM roadmap_variant_recovery WHERE request_id=?',
                             (request_id,)).fetchone()
        if row and row[3] < 2:
            source = VariantSource.inspected(original, evidence, row[1])
            if source and source.digest == row[2]:
                return row[0], source
        return None

    def reserve_variant_recovery(self, request_id):
        """Consume the bounded retry before starting inference, not after it."""
        with self._db() as db:
            return db.execute('UPDATE roadmap_variant_recovery SET attempts=attempts+1 '
                              'WHERE request_id=? AND attempts<2',
                              (request_id,)).rowcount == 1

    def merge_model_revision(self, request_id: int, original: str, ordinal: int,
                             answer: str, *, project: str | Path, inspected_evidence: str='', variant=None, reviewer=None) -> bool:
        """Persist ONLY a structurally valid model correction to one exact section.

        The original section text and its digest never change. Existing model
        proposals survive unless the model explicitly revises the same path,
        and a rewrite cannot erase coverage already present. No authorization.
        """
        rows = self._verified_rows(request_id, original)
        if not rows or any(not row[5] for row in rows) or not 0 <= ordinal < len(rows):
            raise ValueError('Every section must be indexed before correcting the roadmap')
        if variant is not None:
            answer = variant.proposal(answer, inspected_evidence)
        proposal = parse_build_plan(answer, project, request=original, fragment=True, inspected_evidence=inspected_evidence)
        own = {item['path'].casefold(): item for item in json.loads(rows[ordinal][5])}
        others = {}
        for row in rows:
            if row[0]==ordinal:continue
            for item in json.loads(row[5]):
                others.setdefault(item['path'].casefold(),item)
        new = dict(own)
        for step in proposal:
            key=step['path'].casefold()
            if key in others:
                if others[key] != step:
                    raise PlanError('Corrected file conflicts with a proposal in another reviewed section: '+step['path'])
                # Do not attach one file to multiple 3,200-character scopes
                # merely because the model repeats a previously accepted step.
                continue
            new[key]=step
        if new==own:return False
        if reviewer:reviewer(proposal,original[rows[ordinal][1]:rows[ordinal][2]])
        def combined(own_steps):
            merged={}
            for row in rows:
                for item in (own_steps if row[0]==ordinal else json.loads(row[5])):
                    merged[item['path'].casefold()]=item
            return list(merged.values())
        before = set(remaining_plan_gaps(combined(own.values()),original))
        after = set(remaining_plan_gaps(combined(new.values()),original))
        new_paths = set(new)-set(own)
        if after-before:
            # New paths must not be used to excuse replacing already accepted
            # descriptions with regressions. This guards against oscillating
            # coverage during many hours of low-resource ONNX revisions. A
            # newly required index must be proposed in the SAME correction as
            # the asset that introduced it.
            raise PlanError('Correction would introduce unmet X4 requirements: '+
                            '; '.join(sorted(after-before)))
        with self._db() as db:
            cursor=db.execute('UPDATE specification_sections SET steps_json=? '
                'WHERE request_id=? AND ordinal=? AND steps_json=?',
                (json.dumps(list(new.values()),ensure_ascii=False),request_id,
                 ordinal,rows[ordinal][5]))
            if cursor.rowcount!=1:
                raise ValueError('Section changed during model correction; retry with current state')
            if variant is not None:
                db.execute('INSERT OR IGNORE INTO variant_bindings VALUES (?,?,?,?,?)',
                           (str(Path(project).resolve()), variant.package, str(variant.path),
                            variant.digest, PurePosixPath(proposal[0]['path']).stem))
                db.execute('UPDATE roadmap_variant_recovery SET attempts=2 WHERE request_id=?',
                           (request_id,))
        return True

    def section_recovery(self, request_id, original, row, evidence):
        """Read only recovery associated with the exact current unreviewed section."""
        current=self.next_section(request_id,original)
        if not current or (current['ordinal'],current['sha256'])!=(row['ordinal'],row['sha256']):
            raise ValueError('Section changed during recovery')
        with self._db() as db:
            saved=db.execute('SELECT failures,last_reason,reply_sha256,repeats FROM specification_section_recovery '
                'WHERE request_id=? AND ordinal=? AND section_sha256=? AND evidence_sha256=?',
                (request_id,row['ordinal'],row['sha256'],evidence)).fetchone()
        return saved or (0,'','',0)

    def reject_section(self, request_id, original, row, evidence, reason, response):
        # Keep model output in the existing exchange history, not a second
        # copy in this ledger. Fingerprints are only stagnation evidence.
        old=self.section_recovery(request_id,original,row,evidence)
        digest=sha(response.strip())
        repeats=old[3]+1 if old[2]==digest else 1
        with self._db() as db:
            db.execute('INSERT OR REPLACE INTO specification_section_recovery VALUES (?,?,?,?,?,?,?,?)',
                (request_id,row['ordinal'],row['sha256'],evidence,old[0]+1,str(reason)[:240],digest,repeats))
        return old[0]+1,repeats

    def next_section(self, request_id: int, original: str):
        rows=self._verified_rows(request_id,original)
        for ordinal,start,end,digest,attempts,steps in rows:
            if not steps:
                return {'ordinal':ordinal,'start':start,'end':end,'sha256':digest,
                        'attempts':attempts,'total':len(rows),'text':original[start:end]}
        return None

    def x4_draft_probe(self, project: str) -> dict:
        """Inspect the latest indexed draft in the selected workspace without changing its state."""
        conversations = self.path.parent/'conversations.sqlite3'
        if conversations.is_file():
            with closing(sqlite3.connect(self.path.resolve().as_uri()+'?mode=ro', uri=True)) as db:
                db.execute('ATTACH DATABASE ? AS history', (conversations.resolve().as_uri()+'?mode=ro',))
                # Windows may store a workspace with short-name or junction
                # spelling while resolve() returns its canonical long path.
                # Compare canonical workspace identities, not SQL text aliases.
                import os
                selected=os.path.normcase(str(Path(project).resolve()))
                def workspace_identity(value):
                    try:
                        return os.path.normcase(str(Path(value).resolve())) if value else ''
                    except (OSError,ValueError,RuntimeError):
                        return ''
                db.create_function('workspace_identity',1,workspace_identity)
                row = db.execute("SELECT c.id,c.prompt FROM history.conversation_requests c "
                                 "JOIN specification_index s ON s.request_id=c.id "
                                 "WHERE c.mode='draft_plan' AND workspace_identity(c.project)=? "
                                 "ORDER BY c.id DESC LIMIT 1", (selected,)).fetchone()
        else:
            row = None
        if not row or project_kind(row[1]) != 'x4':
            return {'status':'inconclusive','detail':'No current indexed X4 draft in this workspace.'}
        ident, original = row
        status = self.status(ident, original)
        steps = self.merged_steps(ident, original)
        foreign = sum(incompatible_x4_path(step['path'],original) for step in steps)
        gaps = remaining_plan_gaps(steps, original)
        with self._db() as db:
            bindings = db.execute('SELECT package,source_path,source_digest,macro_name FROM variant_bindings '
                                  'WHERE project=?', (str(Path(project).resolve()),)).fetchall()
        pairs = sum(all(step in steps for step in VariantSource(package,PurePosixPath(path),digest).steps(name))
                    for package,path,digest,name in bindings)
        return {'status':'blocked' if foreign or gaps or status['pending'] else 'passed',
                'detail':f"Draft #{ident}: {status['reviewed']}/{status['sections']} sections reviewed, "
                         f"{foreign} incompatible paths, {len(gaps)} open planning checks, {pairs} source-backed ship/index pairs planned. "
                         + ("Measured visual mesh saved. " if self.latest_mesh(project) else "")
                         + "Build and playtest require separate evidence."}

    def recover_x4_draft(self, request_id: int, original: str) -> int:
        """Retain each prior draft verbatim before removing foreign paths from active planning."""
        self._verified_rows(request_id, original)
        retired = 0
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            rows = db.execute('SELECT ordinal,section_sha256,steps_json FROM specification_sections '
                              "WHERE request_id=? AND steps_json!=''", (request_id,)).fetchall()
            for ordinal, digest, raw in rows:
                steps = json.loads(raw)
                kept = [step for step in steps if not incompatible_x4_path(step['path'],original)]
                if len(kept) == len(steps):
                    continue
                db.execute('INSERT OR IGNORE INTO retired_section_proposals VALUES (?,?,?,?)',
                           (request_id, ordinal, digest, raw))
                db.execute('UPDATE specification_sections SET steps_json=? WHERE request_id=? AND ordinal=?',
                           (json.dumps(kept, ensure_ascii=False) if kept else '', request_id, ordinal))
                retired += len(steps) - len(kept)
        return retired

    def model_prompt(self, request_id: int, original: str, *, max_chars: int=7500,
                     inspected_evidence: str='', stable_focus: bool=False) -> str:
        row=self.next_section(request_id,original)
        if row is None:
            raise ValueError('Every section is already reviewed')
        context=(f'PROJECT SPECIFICATION INCREMENTAL REVIEW; section {row["ordinal"]+1}/{row["total"]}. '
          f'Original {len(original):,} characters stored exactly as supplied, SHA-256 {sha(original)[:20]}. '
          'This section is NOT the entire project. All sections must be reviewed before approval. '
          'Propose 1 or 2 concrete source files relevant to ONLY the supplied section. '
          'Return ONE JSON object, with both files in the SAME array if needed: '
          '{"files":[{"path":"relative/path.ext","description":"what this file implements"}]}. '
          'Every path is relative to the destination project. Do not include a drive letter, '
          'a leading slash, the source or destination folder, or parent traversal. '
          'If a file has a SPECIFIED, exact dependency on another source file, you may append '
          '"; depends-on: relative/other.ext" to its description; never invent dependencies. '
          'For a genuinely independent file use "; depends-on: none". Omit if unknown. A complete exact declaration map permits dependency-ready execution rather than file-list order. '
          'When a user requirement is explicitly labelled REQ-N and you propose a genuine test file, '
          'append "; verifies: REQ-N"; for Python API files use "; provides: Symbol" or '
          '"; uses: path/to/provider.py::Symbol" only when this is a real intended contract. '
          'These declarations require source inspection later and never prove acceptance. '
          'No markdown, no invented game IDs, no claims of execution. Do not modify the original specification.\n'
          f'UNMODIFIED SPECIFICATION SECTION {row["ordinal"]+1} (chars {row["start"]}:{row["end"]}):\n')
        if desktop_rebuild_brief(original):
            if dependency_section(row['text']):
                context=dependency_source_contract(row['text'])+context
            context=('EXISTING DESKTOP APP REBUILD. The old app directory is read-only reference. '
                     'Plan concrete source files in the new project only. Game-related requirements '
                     'describe things the tool may support; this project itself is not a game.\n')+context
        if project_kind(original) in ('game','android_game'):
            context='ORIGINAL STANDALONE GAME. References to other games are inspiration only; do not propose their mod or extension files.\n'+context
        prompt=context+row['text']+'\nEND OF SPECIFICATION SECTION.\n'
        if project_kind(original) == 'x4':
            from .indexed_roadmap_repair import x4_section_prompt
            proposals = self.merged_steps(request_id, original)
            # A retry rotates the actual target, but recovery identity must
            # remain stable for the same original section and saved evidence.
            if stable_focus:
                row=dict(row,attempts=0)
            prompt = x4_section_prompt(row, inspected_evidence, max_chars,
                                       [step['path'] for step in proposals],
                                       remaining_plan_gaps(proposals, original))
        if len(prompt)>max_chars:
            raise ValueError('Section and instructions exceed inference limit; source preserved')
        return prompt

    def pending_variant(self, request_id, row, original, evidence):
        with self._db() as db:
            record = db.execute('SELECT source_path,source_digest,failed_attempt FROM variant_collisions '
                                'WHERE request_id=? AND ordinal=?', (request_id,row['ordinal'])).fetchone()
        if record and 0 <= row['attempts'] - record[2] < 2:
            source = VariantSource.inspected(original, evidence, record[0])
            if source and source.digest == record[1]:
                return source
        return None

    def latest_mesh(self,project,request_id=None):
        with self._db() as db:
            sql = ("SELECT request_id,name,note,digest,mesh FROM mesh_drafts "
                   "WHERE project=? AND name<>''")
            args = [str(Path(project).resolve())]
            if request_id is not None:
                sql += ' AND request_id=?'
                args.append(request_id)
            row=db.execute(sql+' ORDER BY request_id DESC,rowid DESC LIMIT 1',args).fetchone()
        if row and hashlib.sha256(row[4]).hexdigest()!=row[3]:
            raise PlanError('Saved mesh failed its checksum')
        return row

    def latest_attachment(self,project,request_id):
        with self._db() as db:
            row=db.execute('SELECT digest,bundle FROM attachment_drafts WHERE project=? AND request_id=? '
                           'ORDER BY rowid DESC LIMIT 1',(str(Path(project).resolve()),request_id)).fetchone()
        if row and hashlib.sha256(row[1]).hexdigest()!=row[0]:raise PlanError('Draft bundle checksum mismatch')
        return row[1] if row else None

    def save_response(self, request_id: int, original: str, ordinal: int, response: str,
                      *, project: str | Path, inspected_evidence: str='', variant=None, reviewer=None) -> list[dict]:
        # Model-authored data only. Invalid format increments attempts but does
        # not mark the section reviewed, and can be retried safely.
        row=self.next_section(request_id,original)
        if row is None or row['ordinal']!=ordinal:
            raise ValueError('Only next unreviewed section may be completed')
        parsed=None
        collision=None
        try:
            if variant is not None:
                response = variant.proposal(response, inspected_evidence)
            parsed=parse_build_plan(response,project,request=original,fragment=True,inspected_evidence=inspected_evidence)
            if reviewer:reviewer(parsed,row['text'])
        except VanillaSourceCollision as exc:
            collision=VariantSource.inspected(original, inspected_evidence, exc.path)
            raise
        finally:
            with self._db() as db:
                db.execute('UPDATE specification_sections SET attempts=attempts+1 WHERE request_id=? AND ordinal=?',
                           (request_id,ordinal))
                if collision:
                    db.execute('INSERT OR REPLACE INTO variant_collisions SELECT request_id,ordinal,?,?,attempts '
                               'FROM specification_sections WHERE request_id=? AND ordinal=? AND steps_json=?',
                               (str(collision.path),collision.digest,request_id,ordinal,''))
        if parsed is not None:
            with self._db() as db:
                db.execute('BEGIN IMMEDIATE')
                if project_kind(original) == 'x4':
                    siblings = db.execute("SELECT steps_json FROM specification_sections WHERE request_id=? "
                                          "AND ordinal<>? AND steps_json<>''", (request_id,ordinal))
                    assigned = {step['path'].casefold(): step for (raw,) in siblings for step in json.loads(raw)}
                    for step in parsed:
                        other = assigned.get(step['path'].casefold())
                        if other is not None and other != step:
                            raise PlanError('Another section already owns a different proposal for '+step['path'])
                changed = db.execute('UPDATE specification_sections SET steps_json=? WHERE request_id=? AND ordinal=? AND steps_json=?',
                                     (json.dumps(parsed),request_id,ordinal,'')).rowcount
                if not changed:
                    raise PlanError('Another reviewer already completed this section')
                if variant:
                    db.execute('INSERT OR IGNORE INTO variant_bindings VALUES (?,?,?,?,?)',
                               (str(Path(project).resolve()),variant.package,str(variant.path),variant.digest,
                                PurePosixPath(parsed[0]['path']).stem))
        return parsed

    def render_planned_variant(self, project, relative, steps, reference_dir):
        """Supply a new file to the normal Build approval path only for the exact recorded pair."""
        if not reference_dir or not (relative=='index/macros.xml' or '/macros/' in relative):
            return None
        approved = {step['path']:step['description'] for step in steps}
        with self._db() as db:
            bindings = db.execute('SELECT package,source_path,source_digest,macro_name FROM variant_bindings '
                                  'WHERE project=?', (str(Path(project).resolve()),)).fetchall()
        for package, source, digest, name in bindings:
            variant = VariantSource(package,PurePosixPath(source),digest)
            pair = variant.steps(name)
            if relative not in (pair[0]['path'], pair[1]['path']):
                continue
            if any(approved.get(step['path'])!=step['description'] for step in pair):
                continue
            if relative=='index/macros.xml' and any('/macros/' in p and p!=pair[0]['path'] for p in approved):
                continue
            return variant.render(name,relative,reference_dir)
        return None

    def merged_steps(self, request_id: int, original: str) -> list[dict]:
        rows=self._verified_rows(request_id,original)
        merged={}
        for row in rows:
            if row[5]:
                for step in json.loads(row[5]):
                    key=step['path'].casefold()
                    if key in merged and merged[key]!=step:
                        # Conflicts need model reconciliation before approval;
                        # do not overwrite earlier user-scoped intentions.
                        raise PlanError('Conflicting definitions for '+step['path']+' in separate specification sections')
                    merged[key]=step
        return list(merged.values())


def generate_indexed_plan(client, index: SpecificationIndex, request_id: int, session: str,
                          original: str, project: str | Path, *, max_rounds: int=40,
                          stage=None, cancelled=None, hierarchy=None, chat_id: str = '',
                          continuous: bool = False, section_attempt_limit: int | None = None,
                          neural_council: bool = False, inspected_evidence: str = '',
                          guidance_getter=None, checkpoint=None, council_provider=None, geometry_report=None, reviewer=None, prior_steps=(), amendments=(), memory_provider=None, operation_memory=None, handoff_steps=()) -> tuple[str,list[dict]]:
    """Consume exact sections; never substitute partial coverage for full approval.

    Each invocation remains bounded; successful sections resume from SQLite on
    retry. The project-level plan stays unapproved until all sections reviewed.
    """
    if not 1<=max_rounds<=40:
        raise ValueError('Planning attempts must be 1..40')
    if section_attempt_limit is not None and not 1<=section_attempt_limit<=40:
        raise ValueError('Section attempt limit must be 1..40')
    index.index(request_id,original)
    index.ensure_review_domain(request_id,original)
    if chat_id and not handoff_steps and not index.has_handoff(request_id):
        inherited=index.inherit_exact_progress(request_id,original,project,chat_id)
        if inherited and stage:
            stage(f'Recovered {inherited} already reviewed large-document sections '
                  'from exact matching local historical state; not a build approval')
    transferred=[]
    if handoff_steps or index.has_handoff(request_id):
        if hierarchy is None or not reviewer:
            raise PlanError('Ordinary-plan handoff requires indexed milestones and independent exact-section review')
        transferred=index.handoff_candidates(request_id,original,project,chat_id,
                                            inspected_evidence,steps=handoff_steps)
        if index.status(request_id,original)['sections']==1:
            row=index.next_section(request_id,original)
            if row:
                # The entire original specification is one exact section.
                # Review each preserved candidate against that section, then
                # atomically attach it to the index. No inferred provenance.
                if cancelled and cancelled():raise PlanError('Planning stopped; handoff remains saved')
                def review_handoff(steps,section):
                    for item in steps:
                        if cancelled and cancelled():raise PlanError('Planning stopped; handoff remains saved')
                        reviewer([item],section)
                    if cancelled and cancelled():raise PlanError('Planning stopped; handoff remains saved')
                index.save_response(request_id,original,row['ordinal'],
                    json.dumps({'files':transferred},ensure_ascii=False),project=project,
                    inspected_evidence=inspected_evidence,reviewer=review_handoff)
                if stage:stage(f'Indexed all {len(transferred)} ordinary candidates against the exact original section')
        else:
            # Multi-section handoffs retain their candidates durably; each
            # section must independently assign model-authored provenance.
            prior_steps=[*prior_steps,*transferred]
    x4 = project_kind(original) == 'x4'
    desktop_rebuild=desktop_rebuild_brief(original)
    if x4 and (hierarchy is None or not hierarchy.has_roadmap(request_id)):
        retired = index.recover_x4_draft(request_id, original)
        if retired and stage:
            stage(f'Retained {retired} incompatible old file proposals in draft history; resuming X4 review')
    section_calls=0
    section_batch=0
    reviewed_this_batch=0
    while True:
        if cancelled and cancelled():
            raise PlanError('Planning stopped by user; indexed specification remains saved')
        row=index.next_section(request_id,original)
        if row is None:
            break
        if section_calls >= (section_batch+1)*max_rounds:
            if not continuous or not reviewed_this_batch:
                break
            section_batch += 1
            reviewed_this_batch = 0
            if stage:
                stage(f'Indexed source checkpoint saved after {section_calls} model calls; '
                      'starting another 40-call batch because reviewed sections advanced')
        if stage:
            stage(f'Large-document review: section {row["ordinal"]+1}/{row["total"]}; '
                  f'model call {(section_calls % max_rounds)+1}/{max_rounds} in batch '
                  f'{section_batch+1} (not a file count or total-project limit)')
        dependency_contract=desktop_rebuild and dependency_section(row['text'])
        variant = index.pending_variant(request_id,row,original,inspected_evidence) if x4 else None
        if variant:
            prompt = variant.prompt()
        elif x4:
            prompt = index.model_prompt(request_id,original,inspected_evidence=inspected_evidence)
        else:
            prompt = index.model_prompt(request_id,original)
        if amendments and not variant:
            from .amendment_context import attach_revision_context
            prompt=attach_revision_context(prompt,original,amendments,row['text'],max_chars=7500)
        if prior_steps and not variant:
            from .amendment_context import attach_history
            prompt=attach_history(prompt,project,prior_steps,row['text'],max_chars=7500)
        # Bind recovery to the unmodified section, current workspace, and
        # current inspected/attached planning evidence. Resume the correction
        # strategy across restarts instead of returning to the first prompt.
        identity_prompt=prompt
        if x4 and not variant:
            # The attempt-dependent X4 target is a recovery strategy, not
            # new source evidence. Reconstruct the same packet at focus zero
            # while retaining actual amendments and prior proposals.
            identity_prompt=index.model_prompt(request_id,original,
                inspected_evidence=inspected_evidence,stable_focus=True)
            if amendments:
                identity_prompt=attach_revision_context(identity_prompt,original,amendments,row['text'],max_chars=7500)
            if prior_steps:
                identity_prompt=attach_history(identity_prompt,project,prior_steps,row['text'],max_chars=7500)
        evidence=sha(str(Path(project).resolve())+'\n'+sha(inspected_evidence)+'\n'+sha(identity_prompt))
        if dependency_contract:
            # The corrected contract grants one new bounded review budget
            # for this exact section/workspace, not a reset on each Retry.
            evidence=sha(str(Path(project).resolve())+'\n'+DEPENDENCY_RECOVERY_DOMAIN)
        consecutive_invalid,last_rejection,_,repeats=index.section_recovery(request_id,original,row,evidence)
        if desktop_rebuild and not dependency_contract and row['attempts']>consecutive_invalid:
            # Same immutable conversation revision and section: a prompt or
            # release change does not grant five extra retries.
            consecutive_invalid=row['attempts']
            last_rejection=last_rejection or 'An earlier proposal was rejected; use the destination-relative JSON contract'
        if section_attempt_limit is not None and consecutive_invalid>=section_attempt_limit:
            raise IndexedSectionExhausted(f'Section {row["ordinal"]+1}/{row["total"]} failed after {section_attempt_limit} proposals. '
                            f'Last rejection: {last_rejection}. No build was approved.')
        alternate=(not variant and
                   ((dependency_contract and consecutive_invalid in (0,1,3)) or
                    (desktop_rebuild and not dependency_contract and consecutive_invalid in (1,2,4)) or
                    (not desktop_rebuild and consecutive_invalid>=2 and consecutive_invalid%4 in (2,3)))
                   and callable(getattr(type(client),'chat_as',None)))
        if consecutive_invalid and not variant:
            recovery=('Use one JSON object and one files array. Never return drive-letter paths; use only destination-relative filenames.',
                      'Identify one concrete relative source file and the exact behavior it implements. Close every bracket.',
                      'Reconsider the proposed implementation from the original section; avoid the rejected approach.',
                      'Check the proposed path, description, and required JSON keys before responding.')
            note='\nPrevious proposal rejected: '+last_rejection+'\n'+recovery[(consecutive_invalid-1)%4]
            if len(prompt+note)<=7500:prompt+=note
            elif len(prompt)+len(recovery[(consecutive_invalid-1)%4])+1<=7500:
                prompt+='\n'+recovery[(consecutive_invalid-1)%4]
            if stage:stage(f'Section recovery attempt {consecutive_invalid+1}: '+('Granite alternative proposal' if alternate else 'JANUS revised proposal'))
        # A new user message may arrive while the first ONNX inference runs.
        # JANUS/Sentinel advice joins ONLY this NEW planning pass. Never
        # mutate the indexed original or the approved build-stage contract.
        if guidance_getter and len(prompt)<5800:
            advice=guidance_getter()
            if advice and len(prompt)+len(advice)+2<=7900:
                prompt+='\n\n'+advice
        exchange=f'{session}-spec-{row["ordinal"]}-{row["attempts"]}'
        if dependency_contract:exchange+='-dep1'
        if consecutive_invalid:exchange+=f'-r{consecutive_invalid}-'+('granite' if alternate else 'janus')
        if checkpoint:
            prompt, instruction = checkpoint.attach(prompt, 7500)
        if memory_provider:
            # Exact section and newest user instructions take precedence.
            # Recall runs even with no remaining room, recording deferral.
            from .memory_governor import fit
            budget=min(600,max(0,7500-len(prompt)))
            recalled=memory_provider(row,budget)
            if cancelled and cancelled():
                raise PlanError('Planning stopped during memory review; indexed specification remains saved')
            prompt+=fit(recalled,budget)
        lookup=getattr(client,'completed_exchange',None)
        response=lookup(exchange,prompt) if callable(lookup) else None
        # No tiny 224-token X4 or 640-token general planning ceiling.
        # Request progressively more room; the native tokenizer limits only
        # what can actually fit in its context. The exact source is preserved.
        from .context_compaction import MAX_REQUEST_OUTPUT_TOKENS
        budget=min(MAX_REQUEST_OUTPUT_TOKENS,1024*(2**min(consecutive_invalid,5)))
        if desktop_rebuild:
            # A 1–2-file packet needs a short response. Increasing the
            # budget rewarded the observed runaway absolute-path JSON stream.
            budget=448
        if response is None:
            if alternate:
                response=client.chat_as('implementation',exchange,prompt,max_tokens=budget)
            else:
                response=client.chat(exchange,prompt,max_tokens=budget)
        if checkpoint:
            checkpoint.received(instruction, exchange, prompt, response)
        section_calls+=1
        if cancelled and cancelled():
            raise PlanError('Planning stopped by user; no additional sections marked complete')
        try:
            options = {'variant':variant} if variant else {}
            if reviewer:options['reviewer']=reviewer
            index.save_response(request_id,original,row['ordinal'],response,project=project,
                                inspected_evidence=inspected_evidence,**options)
            reviewed_this_batch+=1
        except PlanError as exc:
            failures,repeats=index.reject_section(request_id,original,row,evidence,exc,response)
            if stage:stage(f'Large specification section {row["ordinal"]+1} rejected: {exc}')
            # A repeated answer is not progress. Preserve the 40-call batch
            # and allow different roles/strategies to work before the existing
            # no-progress boundary. No result bypasses the original reviewer.
            from .flight_recorder import record
            record(index.path.parent,'planning','indexed_section_rejected',
                   request_id=request_id,ordinal=row['ordinal'],failures=failures,
                   identical_replies=repeats,role='implementation' if alternate else 'janus',
                   output_token_budget=budget)
            attempts=max(failures,row['attempts']+1) if desktop_rebuild and not dependency_contract else failures
            if section_attempt_limit is not None and attempts>=section_attempt_limit:
                raise IndexedSectionExhausted(f'Section {row["ordinal"]+1}/{row["total"]} failed after {section_attempt_limit} proposals. '
                                f'Last rejection: {str(exc)[:240]}. No build was approved.') from exc
    progress=index.status(request_id,original)
    if progress['pending']:
        raise PlanError(f'Large specification stored without truncation: {progress["reviewed"]}/{progress["sections"]} '
                        f'sections reviewed; {progress["pending"]} still require model inspection. '
                        'No complete plan or executable work approved. Retry to continue saved progress.')
    if transferred:
        mapped={step['path'].casefold():step for step in index.merged_steps(request_id,original)}
        missing=[step['path'] for step in transferred if mapped.get(step['path'].casefold())!=step]
        if missing:
            raise PlanError(f'Indexed handoff retains {len(missing)} unresolved ordinary candidate(s); '
                            'exact section reconciliation is required before milestone approval. '
                            'No candidate was silently discarded.')
    # The indexed source is now a master specification, not a file-stage plan.
    # A hierarchy must be explicitly reviewed and approved one milestone at a
    # time; never bypass the old 24-stage queue by submitting one giant job.
    if hierarchy is not None:
        if not chat_id:
            raise ValueError('Hierarchical planning requires a durable chat identifier')
        try:
            summary=hierarchy.prepare(index,request_id,original,project,chat_id=chat_id)
        except PlanError as exc:
            # A v46 indexed X4 plan could have all sections "reviewed" but none
            # of the required extension files. Retrying immediately raised the
            # SAME error without calling the model. Correct the saved plan
            # using additional scoped, model-authored revisions instead.
            if (project_kind(original)!='x4' or
                    not str(exc).startswith('Plan does not cover the X4 specification: ')):
                raise
            from .indexed_roadmap_repair import repair_indexed_roadmap
            if (geometry_report and geometry_report.get('pe_component_verified') and
                    'ship_xen_m_corvette_02_a_macro' in original.lower() and
                    'scaled asteroid mesh and ship geometry under assets/' in remaining_plan_gaps(index.merged_steps(request_id,original),original)
                    and (continuous or section_calls<max_rounds)):
                from .x4_geometry import stage_geometry
                try:
                    note,used=stage_geometry(client,index,request_id,session,original,project,
                                             geometry_report,cancelled,stage,operation_memory=operation_memory)
                except (OSError,ValueError) as error:
                    note='Geometry inspection unavailable: '+str(error)[:180]
                    used=1
                    if stage:stage(note)
                if note.startswith('Native visual mesh:') and (continuous or section_calls+used<max_rounds):
                    from .x4_attachment import stage_attachment
                    try:
                        attachment,extra=stage_attachment(client,index,request_id,session,original,project,
                                                         geometry_report,cancelled,stage,operation_memory=operation_memory)
                    except (OSError,ValueError) as error:
                        attachment='Attachment needs inspection: '+str(error)[:180]
                        extra=1
                        if stage:stage(attachment)
                    note+=' '+attachment
                    used+=extra
                if cancelled and cancelled():raise PlanError('Planning cancelled')
                inspected_evidence=note+'\n'+inspected_evidence
                section_calls+=used
                if not continuous and section_calls>=max_rounds:
                    raise PlanError(note+' Full roadmap remains pending.')
            def after_variant():
                if (not geometry_report or not geometry_report.get('pe_component_verified')
                        or 'ship_xen_m_corvette_02_a_macro' not in original.lower()
                        or not index.latest_mesh(project,request_id)):
                    return '',0
                from .x4_attachment import stage_attachment
                try:
                    return stage_attachment(client,index,request_id,session,original,project,
                                            geometry_report,cancelled,stage,operation_memory=operation_memory)
                except (OSError,ValueError) as error:
                    return 'Attachment needs inspection: '+str(error)[:180],1

            summary=repair_indexed_roadmap(
                client,index,hierarchy,request_id,session,original,project,
                chat_id=chat_id,
                max_rounds=(max_rounds if continuous else max_rounds-section_calls),
                stage=stage,cancelled=cancelled,continuous=continuous,
                neural_council=neural_council,inspected_evidence=inspected_evidence,
                guidance_getter=guidance_getter, checkpoint=checkpoint, council_provider=council_provider,
                after_variant=after_variant, reviewer=reviewer,operation_memory=operation_memory)
        return json.dumps({'hierarchy_ready':summary},ensure_ascii=False), []
    steps=index.merged_steps(request_id,original)
    if len(steps)>24:
        raise PlanError(f'All {progress["sections"]} specification sections reviewed, but the model proposed '
                        f'{len(steps)} file stages and the current single-plan executor accepts 24. '
                        'A hierarchical milestone planner is required before execution; source preserved.')
    validated=validate_project_plan(steps,original)
    return json.dumps({'files':validated},ensure_ascii=False),validated
