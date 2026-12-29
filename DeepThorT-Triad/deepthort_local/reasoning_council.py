"""Two actual local-model reasoning turns, coordinated by JANUS and Sentinel.

JANUS proposes testable alternatives; Sentinel challenges them against observed
source/acceptance evidence. Triad routes them to distinct pinned native OpenVINO model workers.
The outputs are untrusted *advice*, never executable authority or proof.
"""
from __future__ import annotations

import hashlib
import json
import sqlite3
from datetime import datetime, timezone
from contextlib import contextmanager
from pathlib import Path


def sha(value: str) -> str:
    return hashlib.sha256(value.encode('utf-8')).hexdigest()


class ReasoningCouncil:
    def __init__(self, db_path: str | Path):
        self.db_path=Path(db_path)
        self.db_path.parent.mkdir(parents=True,exist_ok=True)
        with self._db() as db:
            db.execute('''CREATE TABLE IF NOT EXISTS deliberations (
                evidence_sha TEXT NOT NULL, role TEXT NOT NULL,
                prompt_sha TEXT NOT NULL, answer TEXT NOT NULL,
                recorded_at TEXT NOT NULL,
                PRIMARY KEY(evidence_sha,role))''')

    @contextmanager
    def _db(self):
        db=sqlite3.connect(self.db_path,timeout=6)
        try:
            with db:
                yield db
        finally:
            db.close()

    def _run(self, client, *, role, session, evidence_sha, prompt, stage=None, max_tokens=240) -> str:
        from .triad_profiles import role_for_council, PROFILES, MEMORY_PROFILE, RUNTIME_VERSION
        from .agent_doctrine import fingerprint
        assigned=role_for_council(role)
        from .context_compaction import MAX_REQUEST_OUTPUT_TOKENS
        if type(max_tokens) is not int or not 1<=max_tokens<=MAX_REQUEST_OUTPUT_TOKENS:
            raise ValueError('Invalid council output budget')
        # Never reuse a verdict produced by an obsolete checkpoint, runtime
        # or output mode, even if the candidate and user specification match.
        prompt_hash=sha(prompt)
        evidence_sha=sha(json.dumps({'schema':'triad-council-model-v6-tool-turn','prompt_sha':prompt_hash,
            'evidence':evidence_sha,'model':(MEMORY_PROFILE if assigned=='memory' else PROFILES[assigned])[2],
            'runtime':RUNTIME_VERSION,'tokens':max_tokens,'doctrine':fingerprint(assigned)},sort_keys=True))
        with self._db() as db:
            row=db.execute('SELECT answer,prompt_sha FROM deliberations WHERE evidence_sha=? AND role=?',
                           (evidence_sha,role)).fetchone()
        if row:
            if row[1]!=prompt_hash:
                raise ValueError('Reasoning evidence changed; previous advice cannot be reused')
            from . import private_trace
            private_trace.record(self.db_path.parent,'council_cache_reuse',session=session,stage=role,
                                 model_role=assigned,answer=row[0])
            return row[0]
        if stage:
            stage(f'{role} neural reasoning: consulting the assigned local model in the Cobble team; no files changed')
        # Completed identical responses from local durable client history can
        # be reused after a restart; no second server and no concurrent model.
        call_id=f'{session}-council-{role.casefold()}-{evidence_sha[:18]}'
        lookup=getattr(client,'completed_exchange',None)
        result=lookup(call_id,prompt) if callable(lookup) else None
        if result is None:
            if callable(getattr(type(client),'chat_as',None)):
                result=client.chat_as(assigned,call_id,prompt,max_tokens=max_tokens)
            else:result=client.chat(call_id,prompt,max_tokens=max_tokens)
        else:
            from . import private_trace
            private_trace.record(self.db_path.parent,'client_history_reuse',session=session,stage=role,
                                 model_role=assigned,answer=result)
        if not isinstance(result,str) or not result.strip():
            if role in ('MEMORY_SELECT','SENTINEL_MEMORY_SELECT','SENTINEL_MEMORY_CHALLENGE'):
                from .triad_errors import WorkerFailure
                raise WorkerFailure('empty_answer','Historical memory review returned no final text')
            raise ValueError(f'{role} model did not supply a reasoning response')
        # Retain the complete answer; slicing structured JSON at an arbitrary
        # character offset causes false invalid selections and unrecoverable
        # cached responses. Consumers still validate the whole contract.
        result=result.strip()
        with self._db() as db:
            db.execute('''INSERT OR IGNORE INTO deliberations
                (evidence_sha,role,prompt_sha,answer,recorded_at) VALUES(?,?,?,?,?)''',
                (evidence_sha,role,prompt_hash,result,datetime.now(timezone.utc).isoformat()))
            # Concurrent identical calls must converge on the durable answer,
            # not expose a second verdict that was never persisted.
            saved=db.execute('SELECT answer,prompt_sha FROM deliberations WHERE evidence_sha=? AND role=?',
                             (evidence_sha,role)).fetchone()
            if not saved or saved[1]!=prompt_hash:
                raise ValueError('Council could not persist exact review evidence')
        return saved[0]

    def deliberate(self, client, *, session: str, original: str, project: str | Path,
                   gaps: list[str], saved_steps: list[dict], source_section: str,
                   inspected_evidence: str = '', stage=None, cancelled=None) -> dict:
        if not gaps:
            raise ValueError('Deliberation requires a concrete unsatisfied requirement')
        # Key by actual task/evidence, never by wall clock. A changed specification,
        # source, or file-plan invalidates previous counsel. The reference summary
        # is explicitly marked as inspection evidence, not tested compatibility.
        facts={'original_sha':sha(original),'project':str(Path(project).resolve()),
               'gaps_sha':sha(json.dumps(gaps,sort_keys=True,ensure_ascii=False)),
               'saved_sha':sha(json.dumps(saved_steps,sort_keys=True,ensure_ascii=False)),
               'section_sha':sha(source_section),'inspection_sha':sha(inspected_evidence)}
        identity=sha(json.dumps(facts,sort_keys=True,ensure_ascii=False))
        focus=gaps[0]
        context=(f'UNMET VALIDATOR REQUIREMENTS: {json.dumps(gaps[:9],ensure_ascii=False)}\n'
                 f'SAVED MODEL INTENTIONS: {json.dumps(saved_steps[:5],ensure_ascii=False)[:900]}\n'
                 f'EXACT SOURCE EXCERPT (not a completed plan): {source_section[:1300]}\n'
                 f'INSPECTED SOURCE EVIDENCE (candidates do not prove compatibility): '
                 f'{inspected_evidence[:1400] or "no source evidence supplied"}')
        janus_prompt=(
            'JANUS / ACTIVE REASONING. As the assigned local Triad planning role, '
            'think through a concrete failing planning constraint. '
            'Propose TWO materially different testable explanations or approaches for the FIRST unmet check: '
            f'{focus}. For each: what evidence would confirm it, and what smallest source file '
            'intention could address it? Distinguish VERIFIED facts from hypotheses. '
            'Do not invent source identifiers; do not propose shell commands or claim files were written. '
            'Return a concise analysis, not JSON.\n'+context)
        if len(janus_prompt)>7200:
            raise ValueError('Reasoning prompt exceeded bounded ONNX input')
        if cancelled and cancelled():raise ValueError('Neural council cancelled before JANUS turn')
        janus=self._run(client,role='JANUS',session=session,evidence_sha=identity,
                        prompt=janus_prompt,stage=stage)
        if cancelled and cancelled():raise ValueError('Neural council cancelled before Sentinel turn')
        sentinel_prompt=(
            'SENTINEL / INDEPENDENT NEURAL CRITIQUE. Use your assigned independent Triad verification role. '
            'Challenge the JANUS hypotheses using ONLY recorded evidence; identify invented identifiers, '
            'unproven compatibility, safety risks, and the exact missing acceptance criterion. '
            'Choose ONE smallest testable alternative or report that verified source is missing. '
            'No tools, file writes, shell commands or unsupported claims. Return concise reasoning.\n'
            +context[:3800]+'\nJANUS PROPOSAL (UNTRUSTED): '+janus[:900])
        if len(sentinel_prompt)>7200:raise ValueError('Sentinel prompt exceeded bounded ONNX input')
        sentinel=self._run(client,role='SENTINEL',session=session,evidence_sha=identity,
                           prompt=sentinel_prompt,stage=stage)
        return {'evidence_sha':identity,'janus':janus,'sentinel':sentinel,
                'verified':False,'model':'assigned local Triad roles'}


def limited_guidance(review: dict | None, *, max_chars: int = 1000) -> str:
    """Model prose can guide the next proposal, but is never an accepted file."""
    if not review:
        return ''
    return ('UNVERIFIED JANUS HYPOTHESES (do not treat as source facts): '
            +str(review.get('janus',''))[:390]+'\n'
            'SENTINEL CRITIQUE (also unverified): '
            +str(review.get('sentinel',''))[:390])[:max_chars]
