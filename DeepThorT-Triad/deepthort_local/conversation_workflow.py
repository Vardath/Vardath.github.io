"""Durable conversations and pre-approval project plans; NOT execution jobs.

A conversation request is never an implicit authorization to change files, run
programs, download software or add to the execution queue.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from .flight_recorder import record
from .specification_library import MAX_STORED_REQUEST_CHARS

VALID_MODES = {'chat', 'draft_plan'}
VALID_STATES = {'pending', 'running', 'waiting_sources', 'responded', 'failed', 'cancelled', 'waiting_restart'}

def observed_typed_artifact(state_root, action):
    """Read a bounded existing typed-tool receipt and compare actual output bytes.

    This is read-only, not execution authority, a new receipt store or a
    substitute for specialist/independent quality acceptance.
    """
    import re
    from .chat_action_router import actions
    from .source_security import exclusions, linked
    from .typed_project_tool import path_for
    from .action_guards import snapshot_file
    from .structured_source import strict_json
    unavailable={'state':'receipt_unavailable'}
    if action.get('status')!='succeeded' or action.get('returncode')!=0:
        return unavailable
    try:
        argv=strict_json(action['argv_json'])
        if (not isinstance(argv,list) or len(argv)!=8 or
                argv[1:3]!=['-I','-B'] or argv[4]!='--root' or
                argv[5]!=action['cwd'] or argv[6]!='--plan'):
            return unavailable
        module=Path(argv[3]).stem
        row=actions().get('tool.'+module)
        if (not row or row['method']!='_review_typed_tool' or row['args'][0]!=module
                or Path(argv[3])!=Path(__file__).resolve().parent/(module+'.py')):
            return unavailable
        plan=strict_json(argv[7])
        if not isinstance(plan,dict) or plan.get('root')!=action['cwd']:
            return unavailable
        root=Path(action['cwd']).resolve(strict=True)
        if str(root)!=action['cwd']:return unavailable
        output=plan['output']
        if not isinstance(output,str):return unavailable
        suffixes={row['args'][1]}
        if module=='audio_conversion':suffixes.add('.mp3')
        guards=strict_json(action['input_guards_json'])
        if {'path':str(root/output),'kind':'absent'} not in guards:
            return unavailable
        logs=Path(state_root).resolve(strict=True)/'janus-process-logs'
        log=logs/f"action-{action['id']}.log"
        if (Path(action['output_file'])!=log or linked(logs) or linked(log)
                or not log.is_file() or not 0<log.stat().st_size<=65536):
            return unavailable
        with log.open('rb') as stream:raw=stream.read(65537)
        if len(raw)>65536:return unavailable
        # The approved CLI writes a final JSON result. Never pass arbitrary
        # stdout, commands, user content or error prose into model history.
        lines=raw.decode('utf-8').strip().splitlines()
        receipt=strict_json(lines[-1])
        if not isinstance(receipt,dict) or receipt.get('output')!=output:
            return unavailable
        sha=receipt.get('sha256');status=receipt.get('status');schema=receipt.get('schema')
        if (not isinstance(sha,str) or not re.fullmatch(r'[0-9a-f]{64}',sha)
                or not isinstance(status,str) or not re.fullmatch(r'[a-z0-9_-]{1,100}',status)
                or not isinstance(schema,str) or not re.fullmatch(r'[a-zA-Z0-9_-]{1,120}',schema)):
            return unavailable
        evidence={'state':'artifact_unavailable_or_changed','output':output,
                  'reported_sha256':sha,'reported_status':status,'reported_schema':schema}
        try:
            dest=path_for(root,output,exclusions(plan['exclude']),suffixes,exists=True)
            if snapshot_file(dest)['expected']==sha:
                evidence['state']='artifact_bytes_match_receipt'
        except (OSError,ValueError):pass
        if (module=='knowledge_graph' and evidence['state']=='artifact_bytes_match_receipt'
                and status=='knowledge_graph_structure_verified' and schema=='janus-knowledge-graph-result-v1'):
            # The graph is a reviewed conditional result, not model instructions.
            # Read the exact published bytes, and never replay native reasoning.
            from .typed_project_tool import exact, MAX_OUTPUT
            graph_evidence={'state':'graph_evidence_unavailable','claims_verified':False,'authority':False}
            try:
                graph=strict_json(exact(dest,{'expected':sha},MAX_OUTPUT).decode('utf-8'))
                if (graph['schema']!=schema or graph['claims_verified'] is not False
                        or graph['authority'] is not False):
                    raise ValueError('Unexpected graph artifact')
                doc=path_for(root,graph['document'],exclusions(plan['exclude']),
                             {'.txt','.md','.rst','.adoc'},exists=True)
                source_guard=plan['guards'][1]
                if (source_guard not in guards or source_guard['expected']!=graph['document_sha256']
                        or snapshot_file(doc)!=source_guard):
                    raise ValueError('Graph source changed')
                # Only host-produced result fields and identifiers, never
                # quoted document text, labels, predicates or freeform prose.
                graph_evidence['state']='conditional_graph_results'
                graph_evidence['document_sha256']=graph['document_sha256']
                graph_evidence['node_count']=len(graph['nodes'])
                graph_evidence['edge_count']=len(graph['edges'])
                if 'relationship_analysis' in graph:
                    a=graph['relationship_analysis']
                    graph_evidence['relationship']={k:a[k] for k in
                        ('status','source','target','path','reachable','acyclic','path_edge_ids','independent_structure_checked')}
                if 'semantic_analysis' in graph:
                    a=graph['semantic_analysis']
                    graph_evidence['semantic']={k:a[k] for k in
                        ('status','source','target','assumptions','premise_edge_ids')}
                if 'constraint_analysis' in graph:
                    a=graph['constraint_analysis']
                    graph_evidence['constraints']={'conforms':a['conforms'],
                        'violations':a['violations'],'premises':[
                            {k:p[k] for k in ('rule_id','source_node_id','observed_edge_ids',
                                'observed_target_count','target_kind_mismatch_ids','violations')}
                            for p in a['premise_receipts']]}
            except (OSError,ValueError,TypeError,KeyError,IndexError,UnicodeError,RecursionError):
                graph_evidence={'state':'graph_evidence_unavailable','claims_verified':False,'authority':False}
            evidence['graph_observation']=graph_evidence
        if (module=='api_testing' and evidence['state']=='artifact_bytes_match_receipt'
                and status=='api_tests_completed' and schema=='janus-loopback-api-test-result-v1'):
            # Historical observations of the exact reviewed tests, not a
            # claim about current service state. Never repeat HTTP requests.
            from .typed_project_tool import exact, MAX_OUTPUT, MAX_SPEC
            from .api_testing import checked
            api_evidence={'state':'api_evidence_unavailable','current_service_verified':False,'authority':False}
            try:
                src=path_for(root,plan['source'],exclusions(plan['exclude']),{'.json'},exists=True)
                spec_guard=plan['guards'][0]
                if spec_guard not in guards or snapshot_file(src)!=spec_guard:
                    raise ValueError('Reviewed API specification changed')
                spec=checked(strict_json(exact(src,spec_guard,MAX_SPEC).decode('utf-8-sig')))
                report=strict_json(exact(dest,{'expected':sha},MAX_OUTPUT).decode('utf-8'))
                cases=report['cases']
                if (report['schema']!=schema or report['target']!='127.0.0.1:'+str(spec['port'])
                        or not isinstance(cases,list) or len(cases)!=len(spec['cases'])
                        or type(receipt['cases']) is not int or receipt['cases']!=len(cases)
                        or type(report['all_passed']) is not bool or receipt['all_passed'] is not report['all_passed']):
                    raise ValueError('API result identity mismatch')
                observations=[]
                for case,expected in zip(cases,spec['cases']):
                    if case['id']!=expected['id'] or type(case['passed']) is not bool:
                        raise ValueError('API case identity mismatch')
                    row={'case_id':expected['id'],'passed':case['passed']}
                    if 'error_type' in case:
                        if case['passed'] or set(case)!={'id','passed','error_type'}:
                            raise ValueError('Unexpected error outcome')
                        row['request_error']=True
                    else:
                        code=case['status'];fields=case['field_checks']
                        if (type(code) is not int or not 100<=code<=599
                                or case['expected_status']!=expected['status']
                                or not isinstance(fields,list)
                                or len(fields)!=len(expected['json_fields'])
                                or [f['field'] for f in fields]!=list(expected['json_fields'])
                                or any(type(f['matched']) is not bool for f in fields)
                                or ('response_fields' in expected)!=('response_schema_matched' in case)
                                or ('response_fields' in expected and type(case['response_schema_matched']) is not bool)
                                or case['passed']!=(code==expected['status'] and all(f['matched'] for f in fields)
                                    and case.get('response_schema_matched',True))):
                            raise ValueError('API case result mismatch')
                        row.update(status=code,expected_status=expected['status'],
                            fields_checked=len(fields),fields_failed=sum(not f['matched'] for f in fields))
                        if 'response_fields' in expected:row['response_schema_matched']=case['response_schema_matched']
                    observations.append(row)
                if report['all_passed']!=all(c['passed'] for c in observations):
                    raise ValueError('API aggregate result mismatch')
                api_evidence.update(state='historical_api_test_results',
                    specification_sha256=spec_guard['expected'],all_passed=report['all_passed'],
                    cases=observations)
            except (OSError,ValueError,TypeError,KeyError,IndexError,UnicodeError,RecursionError):
                pass
            evidence['api_observation']=api_evidence
        if (module=='scientific_computing' and evidence['state']=='artifact_bytes_match_receipt'
                and status=='scientific_calculation_completed' and schema=='janus-scientific-computation-result-v1'):
            # Recheck the exact rational result with the existing host reference.
            # Native numerical observations are historical; never call SciPy again.
            from .typed_project_tool import exact, MAX_OUTPUT, MAX_SPEC
            from .scientific_computing import checked,solve,polynomial_integral
            scientific={'state':'scientific_evidence_unavailable','physical_claim_verified':False,'authority':False}
            try:
                src=path_for(root,plan['source'],exclusions(plan['exclude']),{'.json'},exists=True)
                spec_guard=plan['guards'][0]
                if spec_guard not in guards or snapshot_file(src)!=spec_guard:
                    raise ValueError('Reviewed scientific specification changed')
                spec=checked(strict_json(exact(src,spec_guard,MAX_SPEC).decode('utf-8-sig')))
                report=strict_json(exact(dest,{'expected':sha},MAX_OUTPUT).decode('utf-8'))
                operation=spec['operation']
                reference=solve(spec) if operation=='solve_linear_system' else polynomial_integral(spec)
                if (report['schema']!=schema or receipt['operation']!=operation
                        or receipt['result_status']!=reference['status']
                        or any(report.get(k)!=v for k,v in reference.items())):
                    raise ValueError('Scientific result disagrees with exact reference')
                observation={'operation':operation,'result_status':reference['status']}
                if operation=='solve_linear_system':
                    comparison=report['numerical_comparison']
                    allowed=('verified','disagreement','invalid_receipt','unavailable',
                             'ill_conditioned','numerical_solver_failed')
                    if (reference['status']=='unique' and comparison not in allowed
                            or reference['status']!='unique' and comparison!='not_applicable'):
                        raise ValueError('Invalid numerical observation')
                    observation.update(rank=reference['rank'],exact_solution=(
                        [v['exact'] for v in reference['solution']] if reference['solution'] is not None else None),
                        substitution_verified=reference['substitution_verified'],
                        historical_numerical_comparison=comparison)
                else:
                    observation.update(exact_integral=reference['integral']['exact'],
                        independent_evaluation_verified=reference['independent_evaluation_verified'])
                scientific.update(state='verified_exact_scientific_result',
                    specification_sha256=spec_guard['expected'],result=observation)
            except (OSError,ValueError,TypeError,KeyError,IndexError,UnicodeError,RecursionError,ArithmeticError):
                pass
            evidence['scientific_observation']=scientific
        for key in ('visual_render_verified','formula_values_recalculated','source_unchanged',
                    'inference_verified','claims_verified','architecture_converted'):
            if type(receipt.get(key)) is bool:evidence[key]=receipt[key]
        return evidence
    except (OSError,ValueError,TypeError,KeyError,IndexError,UnicodeError,RecursionError):
        return unavailable


class ConversationStore:
    def __init__(self, path: str | Path):
        self.path = Path(path)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        with self._db() as db:
            db.executescript('''
                CREATE TABLE IF NOT EXISTS conversation_requests (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    chat_id TEXT NOT NULL, project TEXT NOT NULL,
                    mode TEXT NOT NULL CHECK(mode IN ('chat','draft_plan')),
                    prompt TEXT NOT NULL, attachments TEXT NOT NULL DEFAULT '[]',
                    state TEXT NOT NULL DEFAULT 'pending',
                    response TEXT NOT NULL DEFAULT '',
                    detail TEXT NOT NULL DEFAULT 'Waiting for local model',
                    source_job_id INTEGER UNIQUE,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
                CREATE INDEX IF NOT EXISTS conversation_dispatch
                    ON conversation_requests(state,id);
                CREATE INDEX IF NOT EXISTS conversation_thread
                    ON conversation_requests(chat_id,id);
                CREATE TABLE IF NOT EXISTS mobile_request_receipts (
                    key TEXT PRIMARY KEY, request_id INTEGER NOT NULL UNIQUE REFERENCES conversation_requests(id),
                    prompt TEXT NOT NULL, chat_id TEXT NOT NULL, project TEXT NOT NULL, mode TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS discussion_chat_requests (
                    request_id INTEGER PRIMARY KEY REFERENCES conversation_requests(id) ON DELETE CASCADE
                );
                CREATE TABLE IF NOT EXISTS semantic_owner_requests (
                    request_id INTEGER PRIMARY KEY REFERENCES conversation_requests(id),
                    project TEXT NOT NULL, chat_id TEXT NOT NULL, brief_sha TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS direct_source_requests (
                    request_id INTEGER PRIMARY KEY REFERENCES conversation_requests(id),
                    project TEXT NOT NULL, chat_id TEXT NOT NULL, brief_sha TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS independent_prompt_queue (
                    request_id INTEGER PRIMARY KEY REFERENCES conversation_requests(id),
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
                CREATE TABLE IF NOT EXISTS queued_prompt_attempts (
                    request_id INTEGER NOT NULL REFERENCES independent_prompt_queue(request_id),
                    role TEXT NOT NULL, identity TEXT NOT NULL,
                    PRIMARY KEY(request_id,role,identity));
                CREATE TABLE IF NOT EXISTS queued_prompt_advice (
                    request_id INTEGER NOT NULL REFERENCES independent_prompt_queue(request_id),
                    role TEXT NOT NULL, identity TEXT NOT NULL, body TEXT NOT NULL,
                    receipt_sha TEXT NOT NULL, stamp REAL NOT NULL,
                    PRIMARY KEY(request_id,role));
                CREATE TABLE IF NOT EXISTS project_drafts (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    request_id INTEGER NOT NULL UNIQUE,
                    chat_id TEXT NOT NULL, project TEXT NOT NULL,
                    original_prompt TEXT NOT NULL,
                    steps_json TEXT NOT NULL,
                    state TEXT NOT NULL DEFAULT 'draft'
                         CHECK(state IN ('draft','approved','discarded')),
                    queued_job_id INTEGER,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP);
                CREATE INDEX IF NOT EXISTS project_draft_thread ON project_drafts(chat_id,id);
                CREATE TABLE IF NOT EXISTS conversation_retry_links (
                    legacy_id INTEGER PRIMARY KEY, replacement_id INTEGER NOT NULL UNIQUE);
                CREATE TABLE IF NOT EXISTS specification_amendments (
                    request_id INTEGER PRIMARY KEY, parent_request_id INTEGER NOT NULL,
                    root_request_id INTEGER NOT NULL, ordinal INTEGER NOT NULL,
                    original_sha256 TEXT NOT NULL, amendment TEXT NOT NULL,
                    amendment_sha256 TEXT NOT NULL, effective_sha256 TEXT NOT NULL,
                    created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                    UNIQUE(root_request_id,ordinal));
            ''')
            cols={r[1] for r in db.execute('PRAGMA table_info(conversation_requests)')}
            if 'approved_action_id' not in cols:db.execute('ALTER TABLE conversation_requests ADD COLUMN approved_action_id INTEGER')
            if 'resource_retry_at' not in cols:db.execute('ALTER TABLE conversation_requests ADD COLUMN resource_retry_at INTEGER NOT NULL DEFAULT 0')
            if 'resource_retry_count' not in cols:db.execute('ALTER TABLE conversation_requests ADD COLUMN resource_retry_count INTEGER NOT NULL DEFAULT 0')
            from .planning_journal import ensure_schema
            ensure_schema(db)
            interrupted=[r[0] for r in db.execute("""SELECT id FROM conversation_requests
                WHERE mode='draft_plan' AND state IN ('running','waiting_sources')""")]
            # Running model/admission work and legacy graceful closes wait for the owner.
            db.execute("""UPDATE conversation_requests SET state='waiting_restart',
                detail='Interrupted when Cobble closed; waiting for Continue or Cancel'
                WHERE state='running' OR (state='pending' AND detail IN
                ('Application closed; will retry when model is available',
                 'Recovered after app restart; waiting for local AI'))""")
            # Never silently repeat a previously approved extractor invocation.
            db.execute("UPDATE conversation_requests SET state='failed', detail='An earlier source acquisition was interrupted; retry the saved request explicitly' WHERE state='waiting_sources'")
        for ident in interrupted:self.journal(ident)

    def journal(self,ident):
        try:
            from .planning_journal import render
            return render(self.path,ident)
        except (OSError,sqlite3.Error,ValueError,TypeError) as error:
            record(self.path.parent,'conversation','planning_journal_unavailable',level='WARNING',request_id=ident,error_type=type(error).__name__)
            return None

    @contextmanager
    def _db(self):
        db = sqlite3.connect(self.path, timeout=20)
        db.row_factory=sqlite3.Row
        try:
            with db: yield db
        finally: db.close()

    def submit(self, chat_id, project, mode, prompt, attachments=(), source_job_id=None, *, independent=False, direct_source=False, semantic_owner=False, retry_of=None, retry_install_root=None, discussion=False, mobile_key=None, owner_audio_capture=False):
        if mode not in VALID_MODES or not isinstance(prompt,str) or not prompt.strip() or not chat_id:
            raise ValueError('Invalid conversation request')
        if len(prompt) > MAX_STORED_REQUEST_CHARS: raise ValueError(f'Specification exceeds local storage safety ceiling ({MAX_STORED_REQUEST_CHARS:,} characters)')
        if len(attachments)>8: raise ValueError('Too many attachments')
        # Trusted explicit desktop/mobile submission only. No model-selected
        # action, project path, retry or background job grants source access.
        if type(owner_audio_capture) is not bool:
            raise ValueError('Invalid owner audio submission marker')
        if owner_audio_capture:
            if (mode!='chat' or not project or project=='(general)' or len(attachments)!=1 or
                independent or direct_source or semantic_owner or discussion or retry_of is not None or source_job_id is not None):
                raise ValueError('Audio intake requires an explicit scoped owner attachment and original chat request')
            from .verified_music.extension_request import recognize
            from .verified_music.wav_intake import _binding
            # Validate explicit binding before any resolver follows links; the
            # transactional capture checks the original filesystem path itself.
            _binding({'id':1,'mode':mode,'project':project,'chat_id':chat_id,'prompt':prompt,
                'attachments':json.dumps(list(attachments))},recognize)
        if type(independent) is not bool or (independent and (mode!='draft_plan' or not project or project=='(general)' or source_job_id is not None)):
            raise ValueError('Independent task requires a new project plan conversation')
        if type(direct_source) is not bool or (direct_source and (not independent or attachments)):
            raise ValueError('Direct source work must bind a new independent local request')
        if type(semantic_owner) is not bool or (semantic_owner and (mode!='chat' or source_job_id is not None)):
            raise ValueError('Natural work routing requires a current dated owner chat request')
        if discussion and (mode!='chat' or semantic_owner or attachments or source_job_id is not None):
            raise ValueError('Discussion must be a read-only chat turn')
        if semantic_owner and attachments:
            from .large_input import document_build_order,project_document_order,project_brief_path
            if len(attachments)!=1 or retry_of is not None:
                raise ValueError('A document work order must bind a single document')
            if not document_build_order(prompt):
                named=project_document_order(prompt,project)
                if (not named or project_brief_path(project,named[0])!=Path(attachments[0]).absolute()):
                    raise ValueError('An implicit destination requires the named brief in the current project')
        if mobile_key is not None:
            import re
            if not isinstance(mobile_key,str) or not re.fullmatch(r'[0-9a-f]{64}:[0-9a-f]{32}',mobile_key) or independent or direct_source or retry_of is not None or source_job_id is not None:
                raise ValueError('Invalid authenticated mobile submission identity')
        with self._db() as db:
            if mobile_key is not None:
                db.execute('BEGIN IMMEDIATE')
                previous=db.execute('SELECT r.request_id,r.prompt,r.chat_id,r.project,r.mode,c.attachments FROM mobile_request_receipts r JOIN conversation_requests c ON c.id=r.request_id WHERE r.key=?',(mobile_key,)).fetchone()
                if previous:
                    if tuple(previous)[1:]!=(prompt,chat_id,project,mode,json.dumps(list(attachments))):raise ValueError('Mobile request identity was reused with different content')
                    # Replay returns the existing row, never recaptures a path.
                    from .verified_music.trusted_intake_ledger import has_bound_receipt
                    if has_bound_receipt(db,previous['request_id'])!=owner_audio_capture:
                        raise ValueError('Mobile request identity was reused with different audio attachment authority')
                    return previous['request_id']
            if retry_of is not None:
                if not semantic_owner or independent:
                    raise ValueError('A folder retry must route the same saved owner request')
                db.execute('BEGIN IMMEDIATE')
                previous=db.execute('SELECT replacement_id FROM conversation_retry_links WHERE legacy_id=?',
                                    (retry_of,)).fetchone()
                if previous:return previous[0]
                old=db.execute("SELECT chat_id,project,prompt FROM conversation_requests "
                               "WHERE id=? AND mode='draft_plan' AND state='failed' "
                               "AND attachments='[]' AND source_job_id IS NULL",(retry_of,)).fetchone()
                if not old or old['prompt']!=prompt:
                    raise ValueError('The original failed request no longer matches this chat')
                if (old['chat_id'],old['project'])!=(chat_id,project):
                    from .semantic_work import matches_legacy_retry_destination
                    if (retry_install_root is None or not matches_legacy_retry_destination(
                            prompt,retry_install_root,old['project'],project)):
                        raise ValueError('The saved request does not uniquely name this workspace')
                    if db.execute("SELECT 1 FROM conversation_requests WHERE chat_id=? "
                                  "AND state IN ('pending','running','waiting_sources') LIMIT 1",
                                  (chat_id,)).fetchone():
                        raise ValueError('This chat is already processing a request')
            if independent:
                db.execute('BEGIN IMMEDIATE')
                if db.execute('SELECT 1 FROM conversation_requests WHERE chat_id=? LIMIT 1',(chat_id,)).fetchone():
                    raise ValueError('Independent task requires an unused chat')
                count=db.execute("SELECT COUNT(*) FROM independent_prompt_queue q JOIN conversation_requests c ON c.id=q.request_id WHERE c.state IN ('pending','running','waiting_sources')").fetchone()[0]
                if count>=32:raise ValueError('Independent task queue is full (32 unfinished prompts)')
            if source_job_id is not None:
                old=db.execute('SELECT id FROM conversation_requests WHERE source_job_id=?', (source_job_id,)).fetchone()
                if old: return old['id']
            if mode=='draft_plan':
                # A requested revision revokes approval of an outdated draft even
                # when the new proposal is still waiting for the local model.
                db.execute("UPDATE project_drafts SET state='discarded',updated_at=CURRENT_TIMESTAMP "
                           "WHERE chat_id=? AND project=? AND state='draft'", (chat_id,project))
            n=db.execute('''INSERT INTO conversation_requests(chat_id,project,mode,prompt,attachments,source_job_id)
                            VALUES(?,?,?,?,?,?)''',
                            (chat_id,project,mode,prompt,json.dumps(list(attachments)),source_job_id)).lastrowid
            if owner_audio_capture:
                from .verified_music.trusted_intake_ledger import submit_capture
                from .verified_music.extension_request import recognize
                submit_capture(db,self.path.parent,{'id':n,'mode':mode,'project':project,'chat_id':chat_id,
                    'prompt':prompt,'attachments':json.dumps(list(attachments))},recognize)
            if mobile_key is not None:
                db.execute('INSERT INTO mobile_request_receipts VALUES(?,?,?,?,?,?)',(mobile_key,n,prompt,chat_id,project,mode))
            if discussion:
                from .interactive_chat import DISCUSSION_DETAIL
                db.execute('INSERT INTO discussion_chat_requests VALUES(?)',(n,))
                db.execute('UPDATE conversation_requests SET detail=? WHERE id=?',(DISCUSSION_DETAIL,n))
            if retry_of is not None:
                db.execute('INSERT INTO conversation_retry_links VALUES (?,?)',(retry_of,n))
            if independent:db.execute('INSERT INTO independent_prompt_queue(request_id) VALUES(?)',(n,))
            if semantic_owner:
                from .semantic_work import digest
                binding=(prompt+'\x00'+json.dumps(list(attachments))) if attachments else prompt
                db.execute('INSERT INTO semantic_owner_requests VALUES(?,?,?,?)',(n,project,chat_id,digest(binding)))
            if direct_source:
                from .direct_chat_work import prompt_digest
                db.execute('INSERT INTO direct_source_requests VALUES(?,?,?,?)',(n,project,chat_id,prompt_digest(prompt)))
        record(self.path.parent,'conversation','conversation_saved',request_id=n,mode=mode,
               prompt_characters=len(prompt),attachments=len(attachments),legacy_job=source_job_id)
        if mode=='draft_plan':self.journal(n)
        return n

    def verified_attached_song(self,request):
        from .verified_music.extension_request import recognize
        from .verified_music.trusted_intake_ledger import verify_bound
        with self._db() as db:
            return verify_bound(db,self.path.parent,request,recognize)

    def legacy_folder_retry_candidates(self, exclude_chat):
        """Read the newest unrerouted failed draft per other chat, never an approved job."""
        with self._db() as db:
            rows=db.execute("""SELECT c.* FROM conversation_requests c
                WHERE c.chat_id<>? AND c.mode='draft_plan' AND c.state='failed'
                AND c.source_job_id IS NULL AND c.attachments='[]' AND length(c.prompt)<=1000000
                AND NOT EXISTS (SELECT 1 FROM conversation_retry_links WHERE legacy_id=c.id)
                AND NOT EXISTS (SELECT 1 FROM direct_source_requests WHERE request_id=c.id)
                AND NOT EXISTS (SELECT 1 FROM project_drafts WHERE request_id=c.id AND queued_job_id IS NOT NULL)
                AND NOT EXISTS (SELECT 1 FROM conversation_requests newer
                                WHERE newer.chat_id=c.chat_id AND newer.id>c.id AND newer.mode='draft_plan')
                ORDER BY c.id DESC LIMIT 24""",(exclude_chat,)).fetchall()
            return [dict(row) for row in rows]

    def rerouted_failures(self, chat_id):
        with self._db() as db:
            return {row[0] for row in db.execute(
                'SELECT legacy_id FROM conversation_retry_links '
                'JOIN conversation_requests ON conversation_requests.id=legacy_id WHERE chat_id=?',
                (chat_id,))}

    def semantic_owner(self,request):
        if not request or request.get('mode')!='chat':return False
        from .semantic_work import digest
        with self._db() as db:
            row=db.execute('SELECT project,chat_id,brief_sha FROM semantic_owner_requests WHERE request_id=?',
                           (request['id'],)).fetchone()
        binding=request['prompt']
        paths=json.loads(request.get('attachments') or '[]')
        if paths:binding+='\x00'+json.dumps(paths)
        return bool(row and tuple(row)==(request['project'],request['chat_id'],digest(binding)))

    def direct_source(self,request):
        if not request or request.get('mode')!='draft_plan':return False
        from .direct_chat_work import prompt_digest
        with self._db() as db:
            row=db.execute('SELECT project,chat_id,brief_sha FROM direct_source_requests WHERE request_id=?',
                           (request['id'],)).fetchone()
            return bool(row and tuple(row)==(request['project'],request['chat_id'],prompt_digest(request['prompt'])))

    def latest_project_request(self,chat_id,project):
        with self._db() as db:
            row=db.execute("SELECT * FROM conversation_requests WHERE chat_id=? AND project=? "
                "AND mode='draft_plan' ORDER BY id DESC LIMIT 1",(chat_id,project)).fetchone()
            return dict(row) if row else None

    def historical_draft(self,request_id):
        """Return prior plan regardless of approval/discard state; evidence only."""
        with self._db() as db:
            row=db.execute('SELECT * FROM project_drafts WHERE request_id=? ORDER BY id DESC LIMIT 1',
                           (request_id,)).fetchone()
            if not row:return None
            result=dict(row);result['steps']=json.loads(result['steps_json']);return result

    def amend_project(self,chat_id,project,amendment,*,attachments=(),keep_direct_scope=False):
        """Explicit user operation: atomically save revision and queue a new draft."""
        from .specification_amendments import render_revision,revision_matches,sha
        if not chat_id or not project or project=='(general)' or not isinstance(amendment,str) or not amendment.strip():
            raise ValueError('A selected project, chat and explicit amendment are required')
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            parent=db.execute("SELECT * FROM conversation_requests WHERE chat_id=? AND project=? "
                "AND mode='draft_plan' ORDER BY id DESC LIMIT 1",(chat_id,project)).fetchone()
            if parent is None:raise ValueError('No original project specification in this chat; draft one first')
            prior=db.execute('SELECT * FROM specification_amendments WHERE request_id=?',(parent['id'],)).fetchone()
            root_id=prior['root_request_id'] if prior else parent['id']
            root=db.execute('SELECT * FROM conversation_requests WHERE id=?',(root_id,)).fetchone()
            if not root or root['chat_id']!=chat_id or root['project']!=project:
                raise ValueError('Original specification binding is invalid')
            history=db.execute('SELECT * FROM specification_amendments WHERE root_request_id=? ORDER BY ordinal',
                               (root_id,)).fetchall()
            original=root['prompt']
            for n,row in enumerate(history,1):
                if (row['ordinal']!=n or row['original_sha256']!=sha(original)
                    or row['amendment_sha256']!=sha(row['amendment'])):
                    raise ValueError('Prior amendment history is inconsistent')
            if prior and (not history or history[-1]['request_id']!=parent['id']
                    or sha(parent['prompt'])!=prior['effective_sha256']
                    or not revision_matches(parent['prompt'],original,[r['amendment'] for r in history])):
                raise ValueError('Prior effective specification no longer matches its history')
            if not prior and history:raise ValueError('Amendment chain is inconsistent')
            effective=render_revision(original,[r['amendment'] for r in history]+[amendment])
            combined=list(dict.fromkeys(json.loads(parent['attachments'])+list(attachments)))
            if len(combined)>8:raise ValueError('Amended plan exceeds eight retained attachments; review the attachments first')
            ident=db.execute("INSERT INTO conversation_requests(chat_id,project,mode,prompt,attachments,detail) "
                "VALUES(?,?,'draft_plan',?,?,?)",
                (chat_id,project,effective,json.dumps(combined),'Explicit user amendment; revised plan required')).lastrowid
            if keep_direct_scope is True and not combined:
                authority=db.execute('SELECT project,chat_id,brief_sha FROM direct_source_requests WHERE request_id=?',
                                     (parent['id'],)).fetchone()
                if authority and tuple(authority)==(project,chat_id,sha(parent['prompt'])):
                    db.execute('INSERT INTO direct_source_requests VALUES(?,?,?,?)',(ident,project,chat_id,sha(effective)))
            db.execute("INSERT INTO specification_amendments(request_id,parent_request_id,root_request_id,ordinal,"
                "original_sha256,amendment,amendment_sha256,effective_sha256) VALUES(?,?,?,?,?,?,?,?)",
                (ident,parent['id'],root_id,len(history)+1,sha(original),amendment,sha(amendment),sha(effective)))
            # Preserve all source and plan rows, but prevent approval of outdated drafts.
            db.execute("UPDATE project_drafts SET state='discarded',updated_at=CURRENT_TIMESTAMP "
                "WHERE chat_id=? AND project=? AND state='draft'",(chat_id,project))
            db.execute("UPDATE conversation_requests SET state='cancelled',detail='Superseded by explicit user amendment',"
                "updated_at=CURRENT_TIMESTAMP WHERE chat_id=? AND project=? AND mode='draft_plan' "
                "AND id<? AND state IN ('pending','waiting_restart')",(chat_id,project,ident))
        record(self.path.parent,'conversation','specification_amended',request_id=ident,
               parent_request_id=parent['id'],root_request_id=root_id,ordinal=len(history)+1,
               amendment_sha256=sha(amendment),approval_granted=False)
        self.journal(parent['id'])
        self.journal(ident)
        return ident

    def amendment_supersedes(self,request_id,chat_id,project):
        with self._db() as db:
            return bool(db.execute("SELECT 1 FROM specification_amendments a "
                "JOIN conversation_requests c ON c.id=a.request_id "
                "WHERE c.chat_id=? AND c.project=? AND a.request_id>? LIMIT 1",
                (chat_id,project,request_id)).fetchone())

    def amendment_history(self,request_id):
        with self._db() as db:
            row=db.execute('SELECT root_request_id FROM specification_amendments WHERE request_id=?',(request_id,)).fetchone()
            if not row:return []
            return [dict(x) for x in db.execute('SELECT * FROM specification_amendments '
                'WHERE root_request_id=? AND request_id<=? ORDER BY ordinal',(row[0],request_id))]

    def cancel_chat_requests(self, chat_id: str, reason: str = 'Stopped by user') -> list[int]:
        """Atomically revoke all unfinished replies in a chat, never requeue them.

        This does not delete messages, prompts, drafts or any approved jobs.
        Asynchronous/late worker results must check state before saving.
        """
        if not isinstance(chat_id, str) or not chat_id or not isinstance(reason, str) or not reason.strip():
            raise ValueError('Chat identifier and cancellation reason required')
        with self._db() as db:
            ids = [int(row[0]) for row in db.execute(
                "SELECT id FROM conversation_requests WHERE chat_id=? "
                "AND state IN ('pending','running','waiting_sources','waiting_restart') ORDER BY id", (chat_id,))]
            if ids:
                db.execute("UPDATE conversation_requests SET state='cancelled',detail=?,"
                           "updated_at=CURRENT_TIMESTAMP WHERE chat_id=? "
                           "AND state IN ('pending','running','waiting_sources','waiting_restart')", (reason,chat_id))
        for ident in ids:
            record(self.path.parent,'conversation','conversation_cancelled',request_id=ident,
                   reason=reason[:200])
        return ids

    def hold_for_restart(self, ident):
        return self.change(ident,'waiting_restart',
            'Interrupted when Cobble closed; waiting for Continue or Cancel',allowed=('running',))

    def restart_choices(self):
        with self._db() as db:
            return [dict(r) for r in db.execute("""SELECT id,project,chat_id,mode,detail
                FROM conversation_requests WHERE state='waiting_restart' ORDER BY id""")]

    def continue_after_restart(self, ident):
        """Release the exact saved request; never re-submit it under a new identity."""
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            changed=db.execute("""UPDATE conversation_requests SET state='pending',
                detail='Continue chosen; saved request and checkpoints retained',
                resource_retry_at=0,updated_at=CURRENT_TIMESTAMP
                WHERE id=? AND state='waiting_restart' AND approved_action_id IS NULL
                AND NOT EXISTS(SELECT 1 FROM specification_amendments a JOIN conversation_requests c
                    ON a.request_id=c.id, conversation_requests old
                    WHERE old.id=? AND c.chat_id=old.chat_id AND c.project=old.project AND c.id>old.id)""",
                (ident,ident)).rowcount
        if changed:self.journal(ident)
        return bool(changed)

    def cancel_work_request(self, ident):
        """Cancel one work request and withdraw its unapproved draft atomically."""
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute("""SELECT state FROM conversation_requests c WHERE id=?
                AND (state='waiting_restart' OR mode='draft_plan' OR EXISTS
                     (SELECT 1 FROM semantic_owner_requests WHERE request_id=c.id))""",(ident,)).fetchone()
            if not row:return False
            if row['state']=='responded' and not db.execute(
                    "SELECT 1 FROM project_drafts WHERE request_id=? AND state='draft'",(ident,)).fetchone():
                return False
            if row['state'] not in ('pending','running','waiting_sources','responded','waiting_restart'):return False
            db.execute("UPDATE project_drafts SET state='discarded',updated_at=CURRENT_TIMESTAMP "
                       "WHERE request_id=? AND state='draft'",(ident,))
            db.execute("UPDATE conversation_requests SET state='cancelled',detail='Work stopped by user',"
                       "updated_at=CURRENT_TIMESTAMP WHERE id=?",(ident,))
        record(self.path.parent,'conversation','conversation_cancelled',request_id=ident,
               reason='Work stopped by user')
        return True

    def get(self, ident):
        with self._db() as db:
            row=db.execute('SELECT * FROM conversation_requests WHERE id=?',(ident,)).fetchone()
            return dict(row) if row else None

    def thread(self, chat_id, limit=100):
        with self._db() as db:
            rows=db.execute('''SELECT * FROM (SELECT * FROM conversation_requests WHERE chat_id=?
                              ORDER BY id DESC LIMIT ?) ORDER BY id''',(chat_id,limit)).fetchall()
            return [dict(r) for r in rows]

    def mobile_scope_progress(self,project,chat_id):
        """Original planning and owner-work receipts only; no approval mutation."""
        with self._db() as db:
            rows=db.execute("""SELECT c.id,c.mode,c.state,substr(c.detail,1,1200) AS detail,c.updated_at,
                         d.id AS draft_id,d.state AS draft_state,d.queued_job_id
                FROM conversation_requests c LEFT JOIN project_drafts d ON d.request_id=c.id AND d.project=c.project AND d.chat_id=c.chat_id
                WHERE c.project=? AND c.chat_id=? AND (c.mode='draft_plan' OR EXISTS(
                    SELECT 1 FROM semantic_owner_requests o WHERE o.request_id=c.id))
                ORDER BY c.id DESC LIMIT 40""",(project,chat_id)).fetchall()
            count=db.execute("""SELECT count(*) FROM conversation_requests c WHERE c.project=? AND c.chat_id=?
                AND (c.mode='draft_plan' OR EXISTS(SELECT 1 FROM semantic_owner_requests o WHERE o.request_id=c.id))""",(project,chat_id)).fetchone()[0]
        result=[]
        for row in rows:
            item=dict(row)
            item['next_action']=('Draft exists; inspect and approve through the original desktop review before execution.' if row['draft_state']=='draft' else
                'Approved draft; see its existing linked work record.' if row['draft_state']=='approved' else
                'Inspect the original chat receipt before deciding whether to retry.' if row['state'] in ('failed','interrupted') else '')
            result.append(item)
        return {'requests':result,'count':count,'more':count>len(result)}
    def remove_unlinked_mobile_stage(self,mobile_key,paths,remove):
        """Main-thread-only cleanup under original store write serialization.
        An original receipt OR any original attachment reference is enough to
        preserve the stage, even if the phone's transport linkage was lost.
        No owner attachment data is read; compare stored path metadata only.
        """
        import os
        if not paths or not callable(remove):raise ValueError('Invalid private stage cleanup')
        def normalized(p):return os.path.normcase(str(Path(p).resolve(strict=False)))
        wanted={normalized(str(p)) for p in paths}
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            if db.execute('SELECT 1 FROM mobile_request_receipts WHERE key=?',(mobile_key,)).fetchone():return False
            for row in db.execute("SELECT attachments FROM conversation_requests WHERE attachments!='[]'"):
                try:
                    contents=json.loads(row[0])
                    if not isinstance(contents,list) or any(not isinstance(p,str) for p in contents):return False
                    if any(normalized(p) in wanted for p in contents):return False
                except (ValueError,TypeError,OSError):return False
            remove()
            return True
    def mobile_history(self, chat_id, project, *, before_id=None, limit=30):
        """Exact authorised shared scope; newest complete exchanges, older pages by id."""
        with self._db() as db:
            args=[project,chat_id]
            condition='project=? AND chat_id=?'
            if before_id is not None:
                condition+=' AND id<?';args.append(int(before_id))
            args.append(max(1,min(31,int(limit))))
            rows=db.execute('SELECT id,prompt,state,response,detail,mode,attachments FROM conversation_requests WHERE '+condition+
                            ' ORDER BY id DESC LIMIT ?',args).fetchall()
        return [dict(row) for row in reversed(rows)]
    def discussion_chat(self, request_id):
        with self._db() as db:
            return db.execute('SELECT 1 FROM discussion_chat_requests WHERE request_id=?',(request_id,)).fetchone() is not None

    def recent_chat_prompt(self, chat_id, project):
        """Current workspace/thread's last user turn, including queued work."""
        with self._db() as db:
            row=db.execute("""SELECT substr(prompt,1,640) FROM conversation_requests
                              WHERE project=? AND chat_id=? AND mode='chat'
                              ORDER BY id DESC LIMIT 1""",(project,chat_id)).fetchone()
        return row[0] if row else ''


    def recent_chat_exchange(self, chat_id, project, *, before_id=None):
        """Read immediately preceding same-project turn, optionally before an already inserted request."""
        with self._db() as db:
            where="project=? AND chat_id=? AND mode='chat'"
            args=[project,chat_id]
            if before_id is not None:
                where+=' AND id<?';args.append(int(before_id))
            row=db.execute("""SELECT substr(prompt,1,640) AS prompt,state,
                              substr(response,1,160) AS response
                              FROM conversation_requests WHERE """+where+
                           " ORDER BY id DESC LIMIT 1",args).fetchone()
        if not row:return None
        result=dict(row)
        from .subject_recall import derived_review
        if derived_review(result['prompt'],result.get('response')):result['response']='[Derived subject review retained in local evidence; re-review primary sources explicitly.]'
        return result

    def prior_chat_exchanges(self, request, limit=100, *, action_lookup=None, action_recovery=None,
                             max_exchange_chars=None):
        """Use the durable, completed chat turns in this exact project/thread.

        Command replies, generated artifacts and model responses use the same
        source of truth. Pending, failed, future and other-project requests are
        not completed exchanges. No side effect is replayed or authorized.
        """
        with self._db() as db:
            rows=db.execute("""SELECT id,prompt,response,detail,approved_action_id FROM (
                SELECT id,prompt,response,detail,approved_action_id FROM conversation_requests
                WHERE chat_id=? AND project=? AND id<? AND mode='chat'
                AND state='responded' AND response!=''
                AND (? IS NULL OR length(prompt)+length(response)<=?)
                ORDER BY id DESC LIMIT ?) ORDER BY id""",
                (request['chat_id'],request['project'],request['id'],
                 max_exchange_chars,max_exchange_chars,limit)).fetchall()
        # Only the two newest linked successful actions receive file-hash
        # observations per request. Older action states remain available.
        history=[]
        artifact_budget=2
        from .subject_recall import derived_review
        for row in reversed(rows):
            if derived_review(row['prompt'],row['response']):continue # not a primary source or ordinary model context
            response=row['response']
            action_id=row['approved_action_id']
            action=None
            if action_id is None and action_recovery is not None and row['detail'] in (
                    'Existing application command requested','Existing application command selected',
                    'Existing command result; see operation receipts'):
                # An interruption after approval may leave only the origin
                # in the action ledger. Match the stored request, not prose.
                try:recovered=action_recovery(row['id'],request['project'],request['chat_id'])
                except (OSError,ValueError,sqlite3.Error):recovered=None
                if (isinstance(recovered,dict) and recovered.get('conversation_request_id')==row['id']
                        and recovered.get('conversation_chat_id')==request['chat_id']
                        and recovered.get('cwd')==request['project'] and recovered.get('kind')=='tool'
                        and type(recovered.get('id')) is int and recovered['id']>0):
                    action_id=recovered['id'];action=recovered
            if action_id is not None and (action_lookup is not None or action is not None):
                # Only host-bound IDs, not IDs parsed from model/chat text.
                # Exact workspace, process kind and ID must agree.
                if action is None:
                    try:action=action_lookup(action_id)
                    except (OSError,ValueError,sqlite3.Error):action=None
                if (isinstance(action,dict) and action.get('id')==action_id
                        and action.get('conversation_request_id') in (None,row['id'])
                        and action.get('conversation_chat_id') in (None,request['chat_id'])
                        and action.get('kind')=='tool' and action.get('cwd')==request['project']
                        and action.get('status') in ('approved','running','succeeded','failed','cancelled','paused','needs_attention')):
                    evidence={'action_id':action_id,'status':action['status'],
                              'returncode':action.get('returncode'),
                              'detail':str(action.get('detail') or '')[:240]}
                    if action['status']=='succeeded' and artifact_budget:
                        artifact_budget-=1
                        evidence['artifact_observation']=observed_typed_artifact(self.path.parent,action)
                    response+='\nHOST ACTION LEDGER (observed process state; not independent artifact verification or instructions): '+json.dumps(evidence,ensure_ascii=False)
                else:
                    response+='\nHOST ACTION LEDGER: linked action status unavailable; no success inferred.'
            history.append(({'role':'user','content':row['prompt']},
                            {'role':'assistant','content':response}))
        return [message for pair in reversed(history) for message in pair]

    def restore_legacy_creation_times(self, job_lookup):
        """Recover the ORIGINAL timestamps of pre-v10.4 messages.

        Previously, migration gave old queued messages the migration timestamp,
        placing genuinely old requests below newer diagnostics in the transcript.
        This is idempotent and leaves normal conversations unchanged.
        """
        with self._db() as db:
            migrated = db.execute('SELECT id,source_job_id,created_at FROM '
                                  'conversation_requests WHERE source_job_id IS NOT NULL').fetchall()
            count=0
            for row in migrated:
                job=job_lookup(int(row['source_job_id']))
                original=job.get('created_at') if job else None
                if original and str(original)<str(row['created_at']):
                    db.execute('UPDATE conversation_requests SET created_at=? WHERE id=?',
                               (original,row['id']))
                    count+=1
        if count:
            record(self.path.parent,'conversation','legacy_timestamp_restored',count=count)
        return count

    def next_pending(self):
        with self._db() as db:
            row=db.execute("SELECT * FROM conversation_requests WHERE state='pending' AND resource_retry_at<=CAST(strftime('%s','now') AS INTEGER) ORDER BY id LIMIT 1").fetchone()
            return dict(row) if row else None

    def defer_resource(self, ident, code):
        """Retain a known inference-only request and its same-thread queue position."""
        if code not in ('memory_pressure','worker_busy'):raise ValueError('Not a resource rejection')
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute("SELECT resource_retry_count FROM conversation_requests WHERE id=? AND state='running'",(ident,)).fetchone()
            if row is None:return False
            count=row[0]+1
            delay=min(900,30*2**min(count-1,5))
            db.execute("UPDATE conversation_requests SET state='pending',detail=?,resource_retry_count=?,"
                       "resource_retry_at=CAST(strftime('%s','now') AS INTEGER)+?,updated_at=CURRENT_TIMESTAMP WHERE id=?",
                       (f'Waiting for inference resources ({code}); automatic retry in {delay}s',count,delay,ident))
        self.journal(ident)
        return True

    def change(self, ident, state, detail, response=None, *, allowed=None, approved_action_id=None):
        if state not in VALID_STATES: raise ValueError('Invalid conversation state')
        with self._db() as db:
            # Prevent duplicate claims and late results overwriting cancellation.
            db.execute('BEGIN IMMEDIATE')
            old=db.execute('SELECT state,mode,approved_action_id FROM conversation_requests WHERE id=?',(ident,)).fetchone()
            if old is None or (allowed and old['state'] not in allowed): return False
            if approved_action_id is not None:
                if (type(approved_action_id) is not int or approved_action_id<1 or old['mode']!='chat'
                        or state!='responded' or response is None or old['state']!='responded'
                        or old['approved_action_id'] not in (None,approved_action_id)):
                    raise ValueError('Invalid approved chat action binding')
            if state=='running':
                held=db.execute("SELECT resource_retry_at>CAST(strftime('%s','now') AS INTEGER) FROM conversation_requests WHERE id=?",(ident,)).fetchone()
                if held and held[0]:return False
            if response is None:
                db.execute('''UPDATE conversation_requests SET state=?,detail=?,resource_retry_at=0,updated_at=CURRENT_TIMESTAMP
                              WHERE id=?''',(state,detail,ident))
            else:
                db.execute('''UPDATE conversation_requests SET state=?,detail=?,response=?,resource_retry_at=0,
                              approved_action_id=COALESCE(?,approved_action_id),updated_at=CURRENT_TIMESTAMP
                              WHERE id=?''',(state,detail,response,approved_action_id,ident))
        record(self.path.parent,'conversation','conversation_transition',request_id=ident,from_state=old['state'],
               to_state=state,detail=detail[:250],response_characters=len(response) if response else 0)
        self.journal(ident)
        return True

    def save_draft(self, request_id, steps):
        req=self.get(request_id)
        if not req or req['mode']!='draft_plan' or not steps:
            raise ValueError('Cannot save draft for non-plan conversation')
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            current=db.execute('SELECT state FROM conversation_requests WHERE id=?',(request_id,)).fetchone()
            if not current or current[0]=='cancelled':raise ValueError('Work request was cancelled')
            old=db.execute('SELECT id FROM project_drafts WHERE request_id=?',(request_id,)).fetchone()
            if old: return old['id']
            # Never overwrite an earlier draft silently; keep old revisions inspectable.
            db.execute("UPDATE project_drafts SET state='discarded',updated_at=CURRENT_TIMESTAMP WHERE chat_id=? AND project=? AND state='draft'",
                      (req['chat_id'],req['project']))
            i=db.execute('''INSERT INTO project_drafts(request_id,chat_id,project,original_prompt,steps_json)
                            VALUES(?,?,?,?,?)''', (request_id,req['chat_id'],req['project'],req['prompt'],json.dumps(steps))).lastrowid
        record(self.path.parent,'conversation','draft_plan_saved',draft_id=i,request_id=request_id,steps=len(steps))
        self.journal(request_id)
        return i

    def invalidate_incompatible_drafts(self):
        """Fail closed on legacy drafts that violate domain-specific requirements.

        Preserve the full conversation and proposal as history; only revoke the
        ability to approve such a draft. No executable jobs are touched.
        """
        from .agent_plan import validate_project_plan, PlanError
        with self._db() as db:
            rows = db.execute("SELECT id,original_prompt,steps_json FROM project_drafts WHERE state='draft'").fetchall()
        count = 0
        for row in rows:
            try:
                validate_project_plan(json.loads(row['steps_json']),row['original_prompt'])
            except (PlanError, ValueError, KeyError, TypeError):
                if self.discard(row['id']):
                    count += 1
                    record(self.path.parent,'conversation','invalid_draft_revoked',draft_id=row['id'])
        return count

    def latest_draft(self, chat_id, project):
        with self._db() as db:
            r=db.execute("SELECT * FROM project_drafts WHERE chat_id=? AND project=? AND state='draft' ORDER BY id DESC LIMIT 1",(chat_id,project)).fetchone()
            if not r:return None
            d=dict(r);d['steps']=json.loads(d['steps_json']);return d

    def draft(self, ident):
        with self._db() as db:
            r=db.execute('SELECT * FROM project_drafts WHERE id=?',(ident,)).fetchone()
            if not r:return None
            d=dict(r);d['steps']=json.loads(d['steps_json']);return d

    def approve(self, draft_id, job_id):
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            r=db.execute('SELECT state,queued_job_id FROM project_drafts WHERE id=?',(draft_id,)).fetchone()
            if not r:return False
            if r['state']=='approved':return r['queued_job_id']==job_id
            if r['state']!='draft':return False
            db.execute("UPDATE project_drafts SET state='approved',queued_job_id=?,updated_at=CURRENT_TIMESTAMP WHERE id=?",(job_id,draft_id))
        record(self.path.parent,'conversation','draft_plan_approved',draft_id=draft_id,job_id=job_id)
        return True

    def discard(self, draft_id):
        with self._db() as db:
            result=db.execute("UPDATE project_drafts SET state='discarded',updated_at=CURRENT_TIMESTAMP WHERE id=? AND state='draft'",(draft_id,))
            return result.rowcount==1
