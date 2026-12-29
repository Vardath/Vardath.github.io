"""Persist local-only coding-chat messages; no external inference endpoints."""
from __future__ import annotations
from contextlib import closing
import io
import json
import os
from .triad_profiles import MODEL_ID,ALL_PROFILES as PROFILES
import re
import time
import uuid
from . import private_trace
from .flight_recorder import record
from .unattended_work import CLIENT_SECONDS,MAX_DIAGNOSTIC_TIMEOUT,local_opener
import sqlite3
from contextlib import contextmanager
import urllib.request
from urllib.error import HTTPError
from pathlib import Path
from urllib.parse import urlparse


class LocalModelClient:
    def __init__(self, state_db: str | Path, base_url: str = 'http://127.0.0.1:8765', timeout: int | None = CLIENT_SECONDS, role: str | None = None, *, diagnostic_resource_retries: int | None = None):
        url = urlparse(base_url)
        if url.scheme != 'http' or url.hostname != '127.0.0.1' or url.username or url.password or url.query or url.fragment or url.path not in ('','/') or not url.port:
            raise ValueError('Only literal http://127.0.0.1:<port> is allowed')
        if timeout is not None and not 1 <= timeout <= MAX_DIAGNOSTIC_TIMEOUT: raise ValueError('timeout out of range')
        self.base_url=base_url.rstrip('/')
        self.role=role or ('janus' if url.port==8766 else 'implementation')
        if self.role not in PROFILES:raise ValueError('Unknown Triad role')
        self.timeout=timeout
        if diagnostic_resource_retries is not None and (type(diagnostic_resource_retries) is not int or not 0<=diagnostic_resource_retries<=20):
            raise ValueError('diagnostic resource retry limit out of range')
        self.diagnostic_resource_retries=diagnostic_resource_retries
        self.db=Path(state_db)
        self.db.parent.mkdir(parents=True,exist_ok=True)
        with self._connect() as conn:
            conn.execute('''CREATE TABLE IF NOT EXISTS messages (id INTEGER PRIMARY KEY AUTOINCREMENT,session_id TEXT NOT NULL,role TEXT NOT NULL CHECK(role IN ('user','assistant')),content TEXT NOT NULL,created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP)''')
            conn.execute('CREATE INDEX IF NOT EXISTS session_messages ON messages(session_id,id)')
    @contextmanager
    def _connect(self):
        db=sqlite3.connect(self.db,timeout=30)
        try:
            db.execute('PRAGMA journal_mode=WAL')
            with db:yield db
        finally:db.close()
    def history(self,session_id:str,max_messages:int=6):
        if not isinstance(session_id,str) or not 1 <= len(session_id) <= 128: raise ValueError('invalid session')
        if not 1 <= max_messages <= 10: raise ValueError('history size too large')
        with self._connect() as conn:
            rows=conn.execute('SELECT role,content FROM (SELECT id,role,content FROM messages WHERE session_id=? ORDER BY id DESC LIMIT ?) ORDER BY id',(session_id,max_messages)).fetchall()
        return [{'role':r,'content':c} for r,c in rows]
    def display_history(self, session_id: str, max_messages: int = 250):
        # Legacy transcript with timestamps, ONLY for rendering the GUI timeline.
        if not isinstance(session_id, str) or not 1 <= len(session_id) <= 128:
            raise ValueError('invalid session')
        if not 1 <= max_messages <= 1000:
            raise ValueError('invalid display history limit')
        with self._connect() as conn:
            rows = conn.execute('SELECT id,role,content,created_at FROM '
                 '(SELECT id,role,content,created_at FROM messages WHERE session_id=? '
                 'ORDER BY id DESC LIMIT ?) ORDER BY id',
                 (session_id,max_messages)).fetchall()
        return [{'id':i,'role':role,'content':content,'created_at':stamp}
                for i,role,content,stamp in rows]

    def inference_context(self, session_id: str, max_messages: int = 6):
        # Local deterministic diagnostics belong in UI, never inside the LLM prompt.
        # Previously repeated diagnostic dumps consumed ~4K characters of prefill.
        data = self.display_history(session_id, max_messages=100)
        filtered = []
        i = 0
        while i < len(data):
            if (i + 1 < len(data) and data[i]['role'] == 'user'
                and data[i+1]['role'] == 'assistant'
                and data[i+1]['content'].startswith('LOCAL COMPUTER DIAGNOSTIC')):
                i += 2
                continue
            if (data[i]['role'] == 'assistant' and
                    data[i]['content'].startswith('LOCAL COMPUTER DIAGNOSTIC')):
                i += 1
                continue
            filtered.append({'role': data[i]['role'], 'content': data[i]['content']})
            i += 1
        return filtered[-max_messages:]

    def record_local_exchange(self, session_id: str, prompt: str, report: str) -> None:
        """Store an explicitly-labelled deterministic diagnostic as a chat interaction."""
        if not isinstance(prompt,str) or not prompt.strip() or not isinstance(report,str) or not report.startswith('LOCAL COMPUTER DIAGNOSTIC'):
            raise ValueError('only genuine, labelled local diagnostics may be stored this way')
        self.history(session_id)  # Validates thread ID; no network request.
        with self._connect() as conn:
            conn.executemany('INSERT INTO messages(session_id,role,content) VALUES(?,?,?)',
                              ((session_id,'user',prompt),(session_id,'assistant',report)))

    def record_collaborative_exchange(self, session_id: str, prompt: str, answer: str) -> None:
        """Store a completed collaborative chat result in normal conversation history.

        The caller retains the existing review and delivery checks. Unlike a
        deterministic diagnostic, this exchange is useful conversational context.
        """
        if not isinstance(prompt,str) or not prompt.strip() or not isinstance(answer,str) or not answer.strip():
            raise ValueError('completed collaborative exchange requires prompt and answer')
        if answer.startswith('LOCAL COMPUTER DIAGNOSTIC'):
            raise ValueError('collaborative output cannot be a host diagnostic')
        self.history(session_id)
        with self._connect() as conn:
            conn.executemany('INSERT INTO messages(session_id,role,content) VALUES(?,?,?)',
                              ((session_id,'user',prompt),(session_id,'assistant',answer)))

    def completed_exchange(self, session_id: str, prompt: str) -> str | None:
        """Reuse an already completed *identical* model pass after interruption.

        Draft planning uses distinct session IDs per pass, and chat() writes both
        messages in one SQLite transaction only when a complete answer arrives.
        Comparing the exact saved input prevents carrying answers into changed
        specifications, references or model correction prompts. No new inference,
        approval, or source-file writes are triggered here.
        """
        self.history(session_id)  # Validate the session identifier.
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError('prompt required')
        with self._connect() as conn:
            rows = conn.execute(
                'SELECT role,content FROM messages WHERE session_id=? '
                'ORDER BY id DESC LIMIT 2', (session_id,)).fetchall()
        if (len(rows) == 2 and rows[0][0] == 'assistant' and rows[1] == ('user', prompt)
                and isinstance(rows[0][1], str) and rows[0][1].strip()):
            return rows[0][1]
        return None

    def completed_translation_exchange(self, session_id: str, prompt: str) -> str | None:
        """Reclaim an exact completed translation pass, even after another candidate.

        Alternative specialist reviewers deliberately share a per-passage session
        and may submit several different prompts there. Looking only at the last
        exchange would discard earlier completed reviews upon resume. Keep the
        ordinary planning/chat lookup unchanged. Only reuse an adjacent complete
        user/assistant pair within this exact session and exact prompt.
        """
        self.history(session_id)
        if not isinstance(prompt, str) or not prompt.strip():
            raise ValueError('prompt required')
        with self._connect() as conn:
            row = conn.execute(
                'SELECT a.role,a.content FROM messages u JOIN messages a ON a.id=('
                'SELECT MIN(n.id) FROM messages n WHERE n.session_id=u.session_id AND n.id>u.id) '
                'WHERE u.session_id=? AND u.role=? AND u.content=? AND a.role=? '
                'ORDER BY u.id DESC LIMIT 1', (session_id,'user',prompt,'assistant')).fetchone()
        if (row and row[0]=='assistant' and isinstance(row[1],str) and row[1].strip()):
            return row[1]
        return None

    def historical_plan_exchange(self, prompt: str, *, project: str | Path,
                                 request: str, chat_id: str) -> str | None:
        """Reclaim pre-v46 answers from the owner's existing SQLite history.

        Historical logs contain no model text and are never interpreted as a
        plan. Reuse requires one saved complete prompt/answer pair plus a
        matching durable conversation (project, original user request, chat).
        An old partial JSON fragment still faces current path and plan checks.
        """
        if not all(isinstance(x, str) and x for x in (prompt, request, chat_id)):
            return None
        conversation_db = self.db.parent / 'conversations.sqlite3'
        if not conversation_db.is_file():
            return None
        project_key = str(Path(project).resolve()).casefold()
        with closing(sqlite3.connect(conversation_db, timeout=20)) as conversations, conversations:
            eligible = {
                int(row[0]) for row in conversations.execute(
                    'SELECT id, project FROM conversation_requests '
                    'WHERE mode=? AND prompt=? AND chat_id=? AND attachments=?',
                    ('draft_plan', request, chat_id, '[]'))
                if str(Path(row[1]).resolve()).casefold() == project_key
            }
        if not eligible:
            return None
        with self._connect() as conn:
            # The adjacency of the two records is essential: never use the
            # assistant reply from an unrelated prompt in the same session.
            candidates = conn.execute("""SELECT u.session_id, a.content
                FROM messages AS u JOIN messages AS a
                ON a.id = u.id+1 AND a.session_id=u.session_id
                WHERE u.role='user' AND a.role='assistant' AND u.content=?
                AND u.session_id LIKE 'plan-%' ORDER BY u.id DESC LIMIT 300""",
                (prompt,)).fetchall()
        for session, answer in candidates:
            match = re.fullmatch(r'plan-(\d+)-(.+)', session)
            if not match or int(match.group(1)) not in eligible:
                continue
            suffix = match.group(2)
            # Both original one-session v15 plans and later per-pass sessions.
            if suffix != chat_id and not (suffix.startswith(chat_id + '-') and
                    suffix[len(chat_id)+1:].isdigit()):
                continue
            if isinstance(answer, str) and answer.strip():
                record(self.db.parent, 'model_client', 'historical_plan_exchange_restored',
                       old_request_id=int(match.group(1)),
                       prompt_sha256=__import__('hashlib').sha256(prompt.encode('utf-8')).hexdigest()[:16],
                       response_characters=len(answer))
                return answer
        return None

    def memory_core_ready(self):
        from .triad_profiles import MEMORY_PROFILE
        try:
            req=urllib.request.Request(self.base_url+'/health',headers={
                'Authorization':'Bearer '+os.environ.get('DEEPTHORT_TRIAD_TOKEN','')})
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=2) as reply:
                status=json.load(reply)
            row=status.get('memory_model') or {}
            return (status.get('ready') is True and row.get('resident') is True
                    and row.get('name')==MEMORY_PROFILE[0] and row.get('revision')==MEMORY_PROFILE[2])
        except (OSError,ValueError,TypeError,AttributeError):
            return False

    def document_context_tokens(self):
        """Use JANUS's admitted resident profile, not the model-card limit."""
        from .kv_cache_policy import BASE_CONTEXT, valid_context
        try:
            req=urllib.request.Request(self.base_url+'/health',headers={
                'Authorization':'Bearer '+os.environ.get('DEEPTHORT_TRIAD_TOKEN','')})
            with urllib.request.build_opener(urllib.request.ProxyHandler({})).open(req,timeout=2) as reply:
                data=json.loads(reply.read(65536))
            if data.get('models',{}).get('janus',{}).get('resident') is True:
                context=data.get('cache_profiles',{}).get('janus',{}).get('context_tokens')
                if valid_context('janus',context):return context
        except (OSError,ValueError,TypeError,AttributeError):
            pass
        return BASE_CONTEXT

    def chat_as(self,role,session_id,prompt,max_tokens=96,*,library_request=None):
        return self.chat(session_id,prompt,max_tokens=max_tokens,triad_role=role,library_request=library_request)

    def chat(self,session_id:str,prompt:str,max_tokens:int=96,*,visible_prompt:str|None=None,triad_role:str|None=None,
             continue_output:bool=False,cancelled=lambda:False,history_rows=None,library_request=None):
        if not isinstance(prompt,str) or not prompt.strip(): raise ValueError('prompt required')
        if library_request is not None and (not isinstance(library_request,str) or not library_request.strip()):
            raise ValueError('Original library request must be non-empty text')
        if visible_prompt is not None and (not isinstance(visible_prompt,str) or not visible_prompt.strip()):
            raise ValueError('visible_prompt must be non-empty text')
        from .context_compaction import MAX_REQUEST_OUTPUT_TOKENS
        if type(max_tokens) is not int or not 1 <= max_tokens <= MAX_REQUEST_OUTPUT_TOKENS:
            raise ValueError(f'max_tokens must be 1..{MAX_REQUEST_OUTPUT_TOKENS}')
        role=triad_role or self.role
        if role not in PROFILES:raise ValueError('Unknown Triad role')
        # The native worker binds its trusted role independently of caller instructions.
        system='Perform the current scoped task in the requested output format.'
        from .context_compaction import select_history,MAX_TRANSPORT_CHARS,MAX_TRANSPORT_BYTES
        # Explicit council calls have their full evidence packet already.
        # Never carry older responses into a supposedly independent review.
        history=[] if triad_role is not None else select_history(
            self.display_history(session_id,max_messages=100) if history_rows is None else history_rows,prompt,
            min(MAX_TRANSPORT_CHARS, max(14000, len(prompt)+14000))-len(system)-len(prompt))
        messages=[{'role':'system','content':system}, *history,{'role':'user','content':prompt}]
        if len(prompt)+len(system)>MAX_TRANSPORT_CHARS:
            raise ValueError('Active prompt exceeds transport envelope; use indexed planning')
        # The council's historical evidence review has its own bounded
        # format retry. Ordinary scoped ranking has a different, already
        # tested native empty-final recovery below and must keep HTTP errors.
        historical_memory_review=(role in ('memory','sentinel') and
            session_id.startswith('memory-') and re.search(
                r'-council-(?:memory_select|sentinel_memory_select|sentinel_memory_challenge)-[0-9a-f]{18}$',
                session_id) is not None)
        def ask_once(packet,budget,*,memory_final_retry=False):
            body={'model':MODEL_ID,'triad_role':role,'messages':packet,
                  'max_tokens':budget,'stream':False}
            # Existing asynchronous observer owns long-term research; direct
            # governed recall prefers Active Memory. Both use shared stores
            # and remain eligible for fallback to the other available worker.
            if role=='memory':
                if memory_final_retry:body['memory_final_retry']=True
                if session_id.startswith('observer-'):body['memory_lane']='long_term'
                elif session_id.startswith('memory-'):body['memory_lane']='active'
            payload=json.dumps(body).encode('utf8')
            if len(payload)>MAX_TRANSPORT_BYTES:
                raise ValueError('Encoded request exceeds transport envelope; use indexed planning')
            headers={'Content-Type':'application/json','Authorization':'Bearer '+os.environ.get('DEEPTHORT_TRIAD_TOKEN','')}
            trace_id=uuid.uuid4().hex if private_trace.active(self.db.parent) else None
            if trace_id:
                headers['X-Cobble-Trace-Id']=trace_id
                private_trace.record(self.db.parent,'client_dispatch',trace_id=trace_id,session=session_id,
                                     sender='local_client',recipient=role,endpoint=self.base_url,
                                     budget=budget,messages=packet)
            req=urllib.request.Request(self.base_url+'/v1/chat/completions',data=payload,method='POST',headers=headers)
            opener=local_opener() if self.timeout is None else urllib.request.build_opener(urllib.request.ProxyHandler({}))
            started=time.monotonic()
            record(self.db.parent,'model_client','request_started',session_id=session_id[:36],
                   prompt_characters=len(packet[-1]['content']),context_characters=len(payload),max_tokens=budget)
            try:
                with opener.open(req,timeout=self.timeout) as response:
                    reply=json.load(response)
                    if reply.get('model')!=MODEL_ID or reply.get('triad_role')!=role:
                        raise ValueError('Local broker returned an unexpected model or role')
                    choice=reply['choices'][0]
                    content=choice['message']['content']
                if not isinstance(content,str) or not content.strip():
                    if historical_memory_review:
                        from .triad_errors import WorkerFailure
                        raise WorkerFailure('empty_answer','Historical memory review returned no final text')
                    raise ValueError('model produced no response')
            except Exception as exc:
                if trace_id:private_trace.record(self.db.parent,'client_failure',trace_id=trace_id,session=session_id,
                                                recipient=role,error_type=type(exc).__name__)
                record(self.db.parent,'model_client','request_failed',level='ERROR',
                       session_id=session_id[:36],seconds=round(time.monotonic()-started,2),
                       error_type=type(exc).__name__,error=str(exc)[:450])
                raise
            if trace_id:private_trace.record(self.db.parent,'client_received',trace_id=trace_id,session=session_id,
                                            sender=role,recipient='local_client',finish=choice.get('finish_reason'))
            record(self.db.parent,'model_client','request_completed',session_id=session_id[:36],
                   seconds=round(time.monotonic()-started,2),response_characters=len(content),
                   finish_reason=choice.get('finish_reason','unknown'))
            return content,choice.get('finish_reason','unknown'),reply.get('generation',{})
        def ask(packet,*,memory_final_retry=False):
            # Retry only a classified refusal or confirmed worker exit from
            # the authenticated local broker. Native cleanup and original
            # receiver drain are complete before it returns worker_exit.
            # The exact inference packet is unchanged; never replay a project
            # operation or an ambiguous client-side connection timeout/reset.
            from .triad_errors import WorkerFailure
            delays=(5,15,30)
            attempt=0
            budget=max_tokens
            recovered_front=False
            while True:
                if cancelled():
                    raise WorkerFailure('worker_busy','Local inference cancelled before retry')
                try:return ask_once(packet,budget,memory_final_retry=memory_final_retry)
                except HTTPError as error:
                    if error.code!=500 and not (self.timeout is None and error.code==503):raise
                    try:raw=error.read(4097)
                    finally:error.close()
                    try:value=json.loads(raw) if len(raw)<=4096 else None
                    except (ValueError,TypeError):value=None
                    code=value.get('code') if isinstance(value,dict) else None
                    # This is a confirmed no-final-text or native-generation outcome, not an
                    # ambiguous transport failure. Retry the read-only front
                    # desk once, with identical evidence and a short explicit
                    # answer request; do not turn it into a project action.
                    if (error.code==500 and code in ('empty_answer','native_generation_error') and role=='receptionist'
                            and packet[-1]['content'].startswith('You are Cobble’s receptionist. ')
                            and not recovered_front):
                        recovered_front=True
                        packet=[*packet[:-1],dict(packet[-1],content=packet[-1]['content']+
                            '\nGive a short direct final answer based on that observed record.')]
                        budget=min(budget,128)
                        record(self.db.parent,'model_client','receptionist_empty_retry' if code=='empty_answer' else 'receptionist_native_generation_retry',
                               session_id=session_id[:36],role=role,budget=budget,code=code)
                        continue
                    if (error.code==500 and code=='empty_answer'
                            and historical_memory_review):
                        # The bound memory-governance caller owns the single
                        # format retry. Do not retry the same native packet here.
                        raise WorkerFailure('empty_answer','Historical memory review returned no final text') from error
                    if error.code==500 and code=='reasoning_budget':
                        if role=='sentinel' and budget>=512:
                            # The broker confirmed this read-only review ended
                            # without a final answer. <512 disables Qwen's
                            # thinking template; keep the exact review packet.
                            budget=480
                            record(self.db.parent,'model_client','sentinel_direct_review_retry',
                                   session_id=session_id[:36],role=role,budget=budget)
                            continue
                        raise WorkerFailure('reasoning_budget',
                            'Sentinel could not return a verdict in either review mode; work remains unapproved.'
                            if role=='sentinel' else 'The model did not return a final answer.') from error
                    retryable=(error.code==500 and (code in ('worker_busy','memory_pressure')
                               or (self.timeout is None and code=='worker_exit')))
                    # A 503 with this exact classification is emitted only
                    # before dispatch. An old/untyped 503 is not sufficient.
                    retryable=retryable or (self.timeout is None and error.code==503 and code=='worker_busy')
                    if not retryable:
                        # Preserve other typed failures; do not replay them.
                        raise HTTPError(error.url,error.code,error.reason,error.headers,io.BytesIO(raw)) from error
                    if (self.timeout is not None and attempt>=len(delays)) or (self.diagnostic_resource_retries is not None and attempt>=self.diagnostic_resource_retries):
                        raise WorkerFailure(code,'Resource recovery exhausted; original request and completed work retained') from error
                    delay=delays[min(attempt,len(delays)-1)]
                    record(self.db.parent,'model_client','request_resource_deferred',
                           session_id=session_id[:36],role=role,code=code,attempt=attempt+1,
                           retry_delay_seconds=delay)
                    for _ in range(delay):
                        if cancelled():
                            raise WorkerFailure(code,'Local inference cancelled while awaiting worker recovery or resources') from error
                        time.sleep(1)
                    attempt+=1
        if continue_output and triad_role is not None:
            raise ValueError('Structured role responses must not use conversational continuation')
        from .role_library import (FINAL, PRECEDENCE_GUIDANCE, RECALL_GUIDANCE, REFACTORING_GUIDANCE, STRUCTURE_GUIDANCE, UNCHECKED_PRECEDENCE,
                                   UNCHECKED_RECALL, UNCHECKED_REFACTORING, UNCHECKED_STRUCTURE, checked_recall_answer,
                                   checked_recall_request, checked_refactoring_answer, checked_refactoring_request,
                                   checked_structure_request, guidance,
                                   is_request, literal_math, needs_precedence_evidence, offered,
                                   prepare_precedence_request, refactoring_comparison, refactoring_evidence_input, run_request, structural_evidence_input,
                                   recall_order, recall_selection_prompt, scoped_recall_input, scoped_recall_requested, verified_structure_format)
        from .triad_profiles import runtime_path
        from .scenario_evidence import (GUIDANCE as SCENARIO_GUIDANCE, UNCHECKED as UNCHECKED_SCENARIO,
            source_input as scenario_input, selection_prompt as scenario_prompt,
            selected_request as scenario_request, checked_summary as scenario_summary,
            requested_fields as scenario_fields, result_prompt as scenario_result_prompt,
            checked_final as scenario_checked_final, FINAL_INVALID as SCENARIO_FINAL_INVALID)
        # A generated briefing may contain names and examples from records.
        # Offer tools from what the owner actually asked, not prompt boilerplate.
        library_query=prompt if library_request is None else library_request
        enabled=self.timeout is None and runtime_path().is_file()
        options=offered(library_query) if enabled else ()
        automatic=''
        must_verify=False
        structure=structural_evidence_input(role,library_query)
        review=refactoring_evidence_input(role,library_query)
        recall=scoped_recall_input(role,library_query)
        scoped_recall=scoped_recall_requested(role,library_query)
        scenario=scenario_input(role,library_query)
        if scenario:options=scenario[1] if enabled else ()
        if scoped_recall:options=('rank-recall',) if enabled and recall else ()
        exact_operation='structural-source' if structure else 'verify-refactoring' if review else 'rank-recall' if scoped_recall else None
        exact_failure=UNCHECKED_STRUCTURE if structure else UNCHECKED_REFACTORING if review else UNCHECKED_RECALL
        def report(**info):
            record(self.db.parent,'model_client','role_library_operation',role=role,session_id=session_id[:36],**info)
            private_trace.record(self.db.parent,'role_library_operation',recipient=role,session=session_id,**info)
        def check_cancel():
            if cancelled():
                from .triad_errors import WorkerFailure
                raise WorkerFailure('worker_busy','Local library request cancelled')
        if options and sum(len(m['content']) for m in messages)<=6200:
            check_cancel()
            automatic='' if scoped_recall or scenario else literal_math(library_query,report=report)
            if automatic:
                messages=[*messages[:-1],{'role':'user','content':prompt+FINAL.format(result=automatic)}]
                options=()
                enhanced=messages
            elif max_tokens>=128:
                must_verify=needs_precedence_evidence(role,library_query,options)
                guide=REFACTORING_GUIDANCE if review else RECALL_GUIDANCE if recall else guidance(options)+(
                    PRECEDENCE_GUIDANCE if must_verify else STRUCTURE_GUIDANCE if structure else '')
                if scenario:
                    enhanced=[{'role':'system','content':SCENARIO_GUIDANCE},
                              {'role':'user','content':scenario_prompt(library_query,scenario)}]
                elif recall:
                    enhanced=[{'role':'system','content':guide},
                              {'role':'user','content':recall_selection_prompt(recall)}]
                else:
                    enhanced=[{'role':'system','content':system+guide},*messages[1:]]
            else:
                options=()
                enhanced=messages
        else:
            options=()
            enhanced=messages
        def selection(reply):
            if scenario:return scenario_request(reply,scenario)
            if must_verify:return prepare_precedence_request(reply,library_query)
            if structure:return checked_structure_request(reply,structure)
            if review:return checked_refactoring_request(reply,review[0])
            if recall:return checked_recall_request(reply,recall)
            return reply
        if scenario and not options:
            first=(UNCHECKED_SCENARIO,'stop',{})
        elif exact_operation and exact_operation not in options:
            first=(exact_failure,'stop',{})
        else:
            first=ask(enhanced)
        frame=selection(first[0])
        if (must_verify or exact_operation and exact_operation in options or scenario and options) and not frame:
            check_cancel()
            retry=[*enhanced[:-1],{'role':'user','content':scenario_prompt(library_query,scenario,retry=True) if scenario else recall_selection_prompt(recall,retry=True)
                if recall else prompt+
                ('\nReturn the single tool-selection line for this verification now. No answer before evidence.'+
                 (REFACTORING_GUIDANCE if review else ''))}]
            first=ask(retry)
            frame=selection(first[0])
        evidence=''
        verified_review=None
        verified_recall=None
        verified_scenario=None
        scenario_final_fields=None
        scenario_final=None
        if options and is_request(frame):
            check_cancel()
            evidence=run_request(frame,options,report=report)
            if review:
                verified_review=refactoring_comparison(evidence,review)
            if recall:
                verified_recall=recall_order(evidence,recall)
            if scenario:
                verified_scenario=scenario_summary(evidence,scenario)
            # Don't invite a model to fill missing planner evidence with guesses.
            if (not scenario or verified_scenario is not None) and (not must_verify or evidence.startswith('symbolic output on the supplied data only: ')) and (
                    (verified_review is not None if review else verified_recall is not None if recall else not exact_operation or
                     evidence.startswith(exact_operation+' output on the supplied data only: '))):
                if scenario:
                    written=prompt+FINAL.format(result=json.dumps(verified_scenario,separators=(',',':')))+(
                        '\nUse the verified fields, not an estimate or a new calculation. Report only the requested result fields if specified.')
                    scenario_final_fields=scenario_fields(library_query,verified_scenario)
                    if scenario_final_fields:
                        written=scenario_result_prompt(written,scenario_final_fields)
                elif review:
                    verified='Exact line comparison from the local concrete-syntax verifier: '+json.dumps(
                        verified_review,separators=(',',':'))
                    written=prompt+FINAL.format(result=verified)+(
                        '\nUse those checked fields exactly; do not recalculate line positions from the snippets.')
                elif recall:
                    verified='Verified scoped ordering: '+json.dumps(verified_recall,separators=(',',':'))
                    written=('The local ranking tool has already ranked the scoped records. '
                             'Return its JSON below exactly, including record IDs and order. '
                             'Do not calculate another result.\n'+verified)
                else:
                    written=prompt+FINAL.format(result=evidence)
                if must_verify:
                    written+='\nName the constraint IDs in the verified result exactly. Do not use example or renumbered IDs.'
                messages=[*messages[:-1],{'role':'user','content':written}]
                try:
                    first=ask(messages)
                except HTTPError as error:
                    from .triad_errors import http_failure
                    if not recall or error.code!=500:
                        raise
                    try:raw=error.read(4097)
                    finally:error.close()
                    restored=HTTPError(error.url,error.code,error.reason,error.headers,io.BytesIO(raw))
                    candidate=HTTPError(error.url,error.code,error.reason,error.headers,io.BytesIO(raw))
                    if len(raw)>4096 or http_failure(candidate).code!='empty_answer':
                        raise restored from error
                    # Scoped recall already ran its tool. Retry only final
                    # presentation, using the same verified result and lane.
                    check_cancel()
                    record(self.db.parent,'model_client','scoped_recall_empty_final_retry',
                           session_id=session_id[:36],role=role)
                    recovery=('Copy the complete JSON object on the next line as your answer.\n'
                              +json.dumps(verified_recall,separators=(',',':')))
                    first=ask([*messages[:-1],{'role':'user','content':recovery}],memory_final_retry=True)
                if scenario_final_fields:
                    scenario_final=scenario_checked_final(first[0],scenario_final_fields,verified_scenario)
                    if scenario_final is None:
                        check_cancel()
                        first=ask([*messages[:-1],{'role':'user','content':written+
                            '\nThe previous response was not exact valid JSON. Preserve the checked values and types.'}])
                        scenario_final=scenario_checked_final(first[0],scenario_final_fields,verified_scenario)
        if scenario and verified_scenario is None:
            content=UNCHECKED_SCENARIO
        elif scenario_final_fields:
            content=scenario_final if scenario_final is not None else SCENARIO_FINAL_INVALID
        elif exact_operation and ((review and verified_review is None) or (recall and verified_recall is None) or
                not evidence.startswith(exact_operation+' output on the supplied data only: ')):
            content=exact_failure
        elif must_verify and not evidence.startswith('symbolic output on the supplied data only: '):
            content=UNCHECKED_PRECEDENCE
        else:
            if is_request(first[0]):
                raise ValueError('Model requested another library operation instead of finishing the task')
            if review:content=checked_refactoring_answer(first[0],library_query,verified_review)
            elif recall:content=checked_recall_answer(first[0],library_query,verified_recall)
            else:content=verified_structure_format(first[0],library_query) if structure or scenario else first[0]
        if continue_output:
            from .response_continuation import extend_response
            from .workspace import materialization_budget
            content,status,requests=extend_response(first,messages,ask,
                cancelled=cancelled,budget=materialization_budget)
            record(self.db.parent,'model_client','response_continuation',
                   session_id=session_id[:36],status=status,requests=requests,
                   response_characters=len(content))
            if status not in ('single','complete'):
                content+='\n\n[Partial response: continuation '+status.replace('_',' ')+'.]'
        with self._connect() as conn:
            conn.executemany('INSERT INTO messages(session_id,role,content) VALUES(?,?,?)',[(session_id,'user',visible_prompt if visible_prompt is not None else prompt),(session_id,'assistant',content)])
        return content
