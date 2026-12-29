"""Validate local-model project plans against their *actual* specifications.

A filename being safe is necessary, not sufficient. In particular, XML-based
Project plans must match the user’s requested project type.
"""
from __future__ import annotations
import json
import re
from .flight_recorder import record
from pathlib import Path
from .workspace import safe_target

class PlanError(ValueError):
    pass

class PlanAttemptsExhausted(PlanError):
    def __init__(self,attempts,reason):
        self.reason=reason
        super().__init__(
            f'Local model could not produce a validated plan after {attempts} attempts. '
            f'Last problem: {reason[:650]}. No substitute plan was created; '
            'the original request remains available for retry.')


class RevisionContextTooLarge(PlanError):
    """The exact source plus mandatory correction context cannot fit."""


class IndexedPlanRequired(PlanError):
    """A structurally reviewed ordinary draft needs the indexed executor.

    Candidates are advisory inputs for exact-section review, never authority
    to write files or a substitute for per-requirement provenance.
    """
    def __init__(self, steps):
        self.steps=tuple(dict(step) for step in steps)
        super().__init__('Ordinary plan exceeds one job; indexed milestone planning required. '
                         'All candidate files and original requirements remain unapproved.')


# Maximum number of independent local-model planning passes. A validated
# proposal returns immediately; invalid/repeated proposals can be revised.
MAX_PLAN_ATTEMPTS = 40


def desktop_rebuild_brief(request: str) -> bool:
    """Classify the primary owned-app rebuild, not a feature/example later in the brief."""
    lead=(request or '')[:2200]
    return bool(re.search(
        r'(?is)\bold (?:desktop )?app\s+(?:is|lives)\s+in\s+[a-z]:[\\/]'
        r'[^,\n]{1,160},?\s+(?:use it|using it)\s+as\s+(?:the\s+)?reference\b'
        r'[^\n]{0,180}\b(?:upgrad(?:e|ed|ing)|rebuild|working properly)\b',lead))


def project_kind(request: str) -> str:
    request = request or ''
    if desktop_rebuild_brief(request):
        return 'general'
    # Prefer a named application over examples or supported file types later in the brief.
    if re.search(
        r'\A\s*(?:please\s+)?(?:build|make|create|develop|rebuild|implement|design)\s+'
        r'(?:me\s+)?(?:an?\s+|the\s+)?(?:[\w-]+\s+){0,4}?'
        r'(?:app(?:lication)?|software|program|website|installer|updater|plugin|extension|mod)\b',
        re.split(r'[,.;\n]|\b(?:with|for|that|which)\b', request, maxsplit=1, flags=re.I)[0], re.I
    ):
        return 'general'
    actual_android_game = re.search(
        r'\b(?:faction command|android\s+(?:2d\s+)?game|mobile\s+(?:2d\s+)?game|'
        r'game\s+(?:for\s+)?android)\b', request, re.I)
    if actual_android_game:
        return 'android_game'
    # Explicit standalone creation or inspiration is not an extension request.
    standalone = re.search(
        r'\b(?:original\s+(?:2d\s+)?(?:game|universe)|standalone\s+(?:2d\s+)?game|'
        r'(?:develop|create|build|make)\s+(?:a\s+)?(?:fully\s+playable[,\s]+)?(?:single-player[,\s]+)?(?:two-dimensional|2d))\b', request, re.I)
    if standalone:
        return 'game'
    if re.search(r'\b(?:game|faction command|apk)\b', request, re.I) and re.search(
            r'\b(?:build|make|create|develop|implement|game|android)\b', request, re.I):
        return 'android_game' if re.search(r'\b(?:android|apk)\b', request, re.I) else 'game'
    return 'general'


def validate_project_plan(steps: list[dict], request: str) -> list[dict]:
    """Fail closed on known domain-specific omissions. Never infer game IDs."""
    kind = project_kind(request)
    if kind == 'general':
        return steps
    if kind in ('game', 'android_game'):
        paths = [str(s['path']).replace('\\', '/').casefold() for s in steps]
        details = ' '.join(str(s['description']) for s in steps).casefold()
        joined = ' '.join(paths) + ' ' + details
        missing = []
        if len(steps) < 4:
            missing.append('multiple substantive project files rather than a single stub')
        if not any(re.search(r'\.(?:kt|java|gd|cs|js|ts|tsx|py|lua|rs|cpp|c|h)$', p) for p in paths):
            missing.append('actual game source code, not just documentation')
        if not re.search(r'gameplay|game logic|simulation|game loop|entity|sector|combat|movement|turn logic', joined):
            missing.append('gameplay or simulation implementation')
        if not re.search(r'interface|ui|screen|scene|view|menu|input', joined):
            missing.append('playable interface or scene/input implementation')
        if kind == 'android_game' and not re.search(
            r'gradle|androidmanifest|project\.godot|export_presets|unity|android build|apk build', joined):
            missing.append('a genuine Android-compatible game build configuration')
        if not re.search(r'test|validation|verify|acceptance', joined):
            missing.append('verification and test plan')
        if missing:
            raise PlanError('Game plan is incomplete: ' + '; '.join(missing) + '. No work was queued.')
        return steps
    return steps


def parse_build_plan(text: str, project: str | Path, *, request: str = '',
                     fragment: bool = False, inspected_evidence: str = '') -> list[dict]:
    raw = text.strip()
    if raw.startswith('```'):
        raw = re.sub(r'^```(?:json)?\s*', '', raw, flags=re.I)
        raw = re.sub(r'\s*```$', '', raw)
    try:
        data = json.loads(raw)
    except ValueError:
        # A small local model may prefix an otherwise valid plan with prose.
        # Accept only one complete JSON object with our exact known schema;
        # never infer a missing bracket, path, description, or file intention.
        decoder = json.JSONDecoder()
        embedded = []
        for match in re.finditer(r'\{', raw):
            try:
                candidate, end = decoder.raw_decode(raw, match.start())
            except ValueError:
                continue
            if isinstance(candidate, dict) and set(candidate) in ({'files'}, {'blocked'}):
                embedded.append((candidate, match.start(), end))
        if len(embedded) != 1:
            raise PlanError('Model did not return one complete valid JSON plan object; review and retry.')
        data = embedded[0][0]
    if isinstance(data, dict) and 'blocked' in data:
        raise PlanError('Plan needs source inspection: ' + str(data.get('blocked', 'source references unavailable'))[:500])
    if not isinstance(data, dict) or set(data) != {'files'}:
        raise PlanError('Plan must contain only a "files" array')
    steps = data['files']
    if not isinstance(steps,list) or not steps or (not fragment and len(steps)>24):
        raise PlanError('Plan requires model-authored files; use indexed milestones for more than 24 in a single execution job')
    paths = set()
    validated = []
    for step in steps:
        if not isinstance(step, dict) or set(step) != {'path', 'description'}:
            raise PlanError('Every file must specify path and description')
        path, desc = step['path'], step['description']
        if not isinstance(path, str) or not isinstance(desc, str) or not 3 <= len(desc) <= 1000:
            raise PlanError('Invalid step path or description')
        try:
            dest = safe_target(Path(project), path)
        except Exception as e:
            raise PlanError('Unsafe file path in model plan: ' + str(e)) from e
        rel = dest.relative_to(Path(project).resolve()).as_posix()
        from .artifact_types import require_text_target
        try:require_text_target(rel)
        except ValueError as exc:raise PlanError(str(exc)) from exc
        if rel.casefold() in paths:
            raise PlanError('Duplicate file path in model plan')
        paths.add(rel.casefold())
        validated.append({'path': rel, 'description': desc.strip()})
    return validated if fragment else validate_project_plan(validated, request)


def build_plan_prompt(request: str, inventory: dict | None = None, *, inspected_evidence: str = '') -> str:
    tools = ', '.join(x['name'] for x in (inventory or {}).get('tools', []) if x.get('found'))
    header = ('Return ONLY valid JSON with a "files" array. Each entry needs "path" '
              'and "description". Declare actual prerequisite files in descriptions as "; depends-on: path1, path2"; '
              'use "; depends-on: none" only when a file truly has no planned file prerequisite. '
              'Omit the declaration if uncertain; never invent dependencies or independence. Choose concrete relative source files, '
              'up to 2 in this first pass; subsequent passes will complete the plan. Keep each description short and concrete. No absolute paths or shell/install commands. Do not confuse an example '
              'format with the actual project type. Do not invent verified source identifiers. '
              'Plan text source and asset-generation scripts here, not binary images, models, audio, executables or packages. Native outputs require a separate artifact workflow.\n')
    if project_kind(request) in ('game', 'android_game'):
        domain = ('This request is for a functioning game, not a mockup. Inspect the existing '
                  'project if present; choose actual source, gameplay simulation, screens, '
                  'build configuration and verification files appropriate to the specified '
                  'engine and platform. Do not replace the user design with a generic demo.\n')
    else:
        domain = ('Select source files appropriate to the USER project language/framework. '
                  'Do not default to Python unless the request demands Python.\n')
    evidence = ('\nVERIFIED LOCAL SOURCE REFERENCES (inspect before selecting):\n' + inspected_evidence + '\n') if inspected_evidence else ''
    return header + domain + 'Local programs detected: ' + (tools or 'none') + evidence + '\nUSER PROJECT REQUIREMENTS:\n' + request


def build_budgeted_plan_prompt(request: str, inventory: dict | None = None, *,
                               inspected_evidence: str = '', max_chars: int = 7500) -> str:
    """Keep the exact specification and fit whole optional evidence lines."""
    base = build_plan_prompt(request, inventory)
    if len(base) > max_chars:
        raise PlanError(
            f'Planning input requires {len(base):,} characters, exceeding the '
            f'{max_chars:,}-character local-model limit. The original request is saved in full.')
    retained = []
    for line in dict.fromkeys(line.strip() for line in inspected_evidence.splitlines() if line.strip()):
        candidate = build_plan_prompt(request, inventory, inspected_evidence='\n'.join(retained + [line]))
        if len(candidate) <= max_chars:
            retained.append(line)
    return build_plan_prompt(request, inventory, inspected_evidence='\n'.join(retained))


def file_step_prompt(user_request: str, path: str, description: str, existing: str,
                     siblings: list[dict]) -> str:
    overview = '\n'.join(f"{s['path']}: {s['description']}" for s in siblings)
    return (f'Generate ONLY the complete source file, not markdown or a patch. '
            f'Do not claim to have built or tested anything.\nPROJECT REQUEST:\n{user_request}'
            f'\nCOMPLETE PLAN:\n{overview}\nCURRENT FILE: {path}\nSTEP GOAL: {description}'
            f'\nEXISTING CONTENT:\n{existing}\nReturn the complete file text.')


def remaining_plan_gaps(steps: list[dict], request: str) -> list[str]:
    """Extract the existing validator's unmet criteria for targeted model feedback.

    Nothing is added to the plan here. Validator findings (not a hardcoded
    ship or game file template) determine what the model should investigate.
    """
    try:
        validate_project_plan(steps, request)
        return []
    except PlanError as exc:
        message = str(exc)
        for prefix in ('Game plan is incomplete: ',):
            if message.startswith(prefix):
                message = message[len(prefix):]
                break
        message = message.split('. No work', 1)[0]
        message = message.split('. No work has', 1)[0]
        return [gap.strip().removesuffix('.') for gap in message.split(';') if gap.strip()]


def planning_focus(steps: list[dict], request: str, pass_number: int) -> str:
    """Rotate specific unsatisfied criteria even when invalid output adds no files."""
    gaps = remaining_plan_gaps(steps, request)
    specific = [g for g in gaps if not g.startswith(('at least four ', 'multiple substantive '))]
    pool = specific or gaps
    return pool[(max(1, pass_number) - 2) % len(pool)] if pool else 'correct the rejected output format'



def revision_focus(steps: list[dict], request: str, pass_number: int,
                   previous: str, stalled: int) -> str:
    """Give a missing criterion two attempts before rotating, not 40 repeats."""
    gaps = remaining_plan_gaps(steps, request)
    if previous and previous in gaps:
        if stalled < 2:
            return previous
        return gaps[(gaps.index(previous) + 1) % len(gaps)]
    return planning_focus(steps, request, 2)


def build_revision_prompt(request: str, steps: list[dict], problems: str, *,
                          inspected_evidence: str = '', max_chars: int = 7500,
                          path_window: int = 0, focus: str = '',
                          format_recovery: bool = False) -> str:
    """Ask the model to repair its own proposal within a bounded context.

    Never truncate the original specification or alter/drop accumulated plan
    steps. The small model sees a whole-path subset when its context cannot
    hold the entire plan. The full plan remains in ``generate_model_plan`` and
    is revalidated before a draft can ever be approved. A later revision can
    rotate the subset instead of failing just because the model proposed many
    long paths. No files/plan steps are manufactured here.
    """
    header = (
        'Revise your incomplete plan. Return ONLY JSON '
        '{"files":[{"path":"relative/file.ext","description":"precise implementation"}]}. '
        'Propose 1–2 new files or substantive corrections; no unchanged entries. '
        'Earlier model files are retained locally. Verify source identifiers; never invent them. '
        'Do not claim execution or testing.\n'
    )
    if format_recovery:
        # Repeated malformed responses have dominated actual Windows inference.
        # Ask for a single complete object, not another long truncated batch.
        # This does NOT generate a plan or weaken the normal validator.
        header = (
            'FORMAT RECOVERY: Previous response was not complete JSON. '
            'Return exactly ONE complete JSON object with ONE file: '
            '{"files":[{"path":"relative/file.ext","description":"one concrete step"}]}. '
            'Use a relevant path and a brief description (under 160 characters). '
            'Close all braces and brackets. No prose, markdown, or repeated files. '
            'Previous accepted files are retained locally.\n'
        )
    findings = str(problems).split('. No work',1)[0].strip()[:560]
    target = ('PRIMARY TARGET FOR THIS PASS (a criterion still missing from the '
              'accumulated plan): ' + focus[:180] + '\n'
              'Propose a source file addressing this target. Do not repeat an '
              'existing unchanged file. If a file already exists, improve its description. '
              'Do not write a complete essay or repeat the entire specification.\n') if focus else ''
    # Keep the complete original requirement text in EVERY model revision.
    # The user explicitly requires this; narrow the validator's focus and
    # optional metadata instead of dropping pieces of the specification.
    base = header + target + 'VALIDATOR FINDINGS:\n' + findings + \
           '\nORIGINAL SPECIFICATION (COMPLETE):\n' + request + '\n'
    if len(base) >= max_chars:
        raise RevisionContextTooLarge('Complete original specification and correction instructions do not fit '
                        f'within {max_chars:,} characters; no specification was truncated.')

    # The original request, accumulated steps and full inspected evidence are
    # authoritative in local state. Context selection is NOT a state mutation.
    # Reserve space for a truthful omitted-path count before fitting entries.
    # Use entire paths (never incomplete/ambiguous file names).
    remaining = max_chars - len(base)
    if path_window < 0:
        raise ValueError('path_window must be nonnegative')
    path_list = [str(step['path']) for step in steps]
    manifest_header = f'PREVIOUS MODEL-PROPOSED FILES (total {len(path_list)}; saved locally):\n'
    # The old manifest contained paths alone. The model consequently had no
    # information about what each existing file was intended to implement,
    # frequently overwrote good descriptions and lost validated coverage.
    # Reserve a few complete, focus-relevant descriptions before plain paths.
    terms = {word for word in re.findall(r'[a-z]{4,}', focus.casefold())
             if word not in ('this','that','with','from','file','files','plan','missing')}
    related = sorted(range(len(steps)), key=lambda i: (
        -sum(term in (steps[i]['path']+' '+steps[i]['description']).casefold() for term in terms), i))
    detailed_indices = set(related[:3]) if focus else set()
    omitted_reserve = 130
    manifest_lines = []
    selected_indices = set()
    if len(manifest_header) + omitted_reserve <= remaining and path_list:
        # Rotate first position in later passes if the manifest is too large.
        begin = path_window % len(path_list)
        ordered_indices = list(range(begin, len(path_list))) + list(range(begin))
        used = len(manifest_header) + omitted_reserve
        for index in ordered_indices:
            detail = str(steps[index]['description']).replace('\n', ' ').strip()
            line = (path_list[index] + '\n  purpose: ' + detail[:170] + '\n'
                    if index in detailed_indices else path_list[index] + '\n')
            if used + len(line) <= remaining:
                manifest_lines.append(line)
                selected_indices.add(index)
                used += len(line)
        manifest = manifest_header + ''.join(manifest_lines)
    else:
        manifest = ''
    omitted = len(path_list) - len(selected_indices)
    if omitted:
        warning = (f'{omitted} other existing paths are omitted from THIS model context '
                   'only; all are retained for merging and validation.\n')
        # This warning must fit even if the request left very little space.
        if len(manifest) + len(warning) > remaining:
            manifest = ''
        if len(warning) <= remaining - len(manifest):
            manifest += warning
    remaining -= len(manifest)

    evidence_header = 'VERIFIED SOURCE CANDIDATES (inspect before selecting):\n'
    evidence_lines = []
    if remaining >= len(evidence_header):
        ordered = dict.fromkeys(line.strip() for line in inspected_evidence.splitlines() if line.strip())
        used = len(evidence_header)
        for line in ordered:
            item = line + '\n'
            if used + len(item) <= remaining:
                evidence_lines.append(item)
                used += len(item)
        evidence = evidence_header + ''.join(evidence_lines) if evidence_lines else ''
    else:
        evidence = ''
    result = base + manifest + evidence
    assert request in result and len(result) <= max_chars
    return result


def generate_model_plan(client, session: str, request: str, project: str | Path,
                        first_prompt: str, *, inspected_evidence: str = '',
                        max_chars: int = 7500, max_rounds: int = MAX_PLAN_ATTEMPTS,
                        stage=None, cancelled=None, continuation=None,
                        chat_id: str = '', checkpoint=None, reviewer=None, allow_indexed=False, final_reviewer=None,
                        revision_evidence: str = '') -> tuple[str, list[dict]]:
    """Generate a complete plan through bounded, evidence-driven model revisions.

    No file intentions are hardcoded here. Each proposed path/description must
    originate in local model output. The validator can reject or request more;
    it never manufactures a substitute plan. No executable work is queued.
    """
    if not 1 <= max_rounds <= MAX_PLAN_ATTEMPTS:
        raise ValueError(f'max_rounds must be 1..{MAX_PLAN_ATTEMPTS}')
    if len(first_prompt) > max_chars:
        if allow_indexed:raise IndexedPlanRequired([])
        raise PlanError('Initial planning request exceeds the model context limit')
    recovered = continuation.load(project,request,inspected_evidence,context=first_prompt) if continuation else []
    if reviewer and recovered:
        accepted=[]
        for item in recovered:
            try:reviewer([item])
            except PlanError:continue
            accepted.append(item)
        recovered=accepted
    all_steps: dict[str, dict] = {x['path'].casefold():x for x in recovered}
    if len(all_steps)>24:
        if allow_indexed:raise IndexedPlanRequired(all_steps.values())
        raise PlanError('Saved draft requires indexed milestone planning; no execution approved')
    # Even a structurally valid saved fragment is not a validated project plan.
    # Re-evaluate the full current specification before accepting any draft.
    if recovered:
        if stage:stage(f'Restored {len(recovered)} prior model-authored file proposals '
                       'for this exact project, specification and inspection evidence; revalidating')
        try:
            validated=validate_project_plan(list(all_steps.values()),request)
            if final_reviewer:final_reviewer(validated)
        except PlanError:
            pass
        else:
            if continuation:continuation.clear(project,request,inspected_evidence,context=first_prompt)
            return json.dumps({'files':validated},ensure_ascii=False),validated
    failures = []
    seen_answers = set()
    invalid_format_answers = set()
    prompt = first_prompt
    previous_focus = ''
    stagnant_on_focus = 0
    malformed_streak = 0
    no_progress_streak = 0
    sentinel_rejections = 0
    from .context_compaction import MAX_REQUEST_OUTPUT_TOKENS
    for round_no in range(1, max_rounds + 1):
        if cancelled is not None and cancelled():
            raise PlanError('Planning stopped by user; original request is preserved')
        focus = ('' if round_no == 1 else revision_focus(
            list(all_steps.values()), request, round_no,
            previous_focus, stagnant_on_focus))
        # Reuse the existing indexed planner's alternating specialist strategy.
        # Only objective validator progress resets the stall counter, not a
        # newly worded reply or a file count that closes no requirements.
        alternate = (no_progress_streak >= 2 and no_progress_streak % 4 in (2, 3)
                     and not (failures and failures[-1].startswith('Sentinel '))
                     and callable(getattr(type(client), 'chat_as', None)))
        if stage:
            stage(f'Local model planning — pass {round_no}/{max_rounds}; '
                  f'{len(all_steps)} files retained; next gap: {focus[:82]}'
                  + ('; Granite alternative proposal' if alternate else ''))
        # A fresh request session prevents previous 7K-character planning inputs
        # from polluting the next call or crossing chat/project boundaries.
        # Each completed pass is already stored by LocalModelClient.chat in
        # sessions.sqlite3. An interrupted 40-pass run must replay those exact
        # model outputs locally, not spend another hour regenerating them.
        # Only reuse when the full revision prompt is identical; changed source
        # evidence or user instructions always require a fresh model answer.
        round_session = f'{session}-{round_no}' + ('-granite' if alternate else '')
        if checkpoint:
            prompt, instruction = checkpoint.attach(prompt, max_chars)
        lookup = getattr(client, 'completed_exchange', None)
        cached = lookup(round_session, prompt) if callable(lookup) else None
        if cached is None and chat_id and not alternate:
            restore = getattr(client, 'historical_plan_exchange', None)
            if callable(restore):
                cached = restore(prompt, project=project, request=request, chat_id=chat_id)
                if cached is not None and stage:
                    stage('Recovered an exact-input, pre-v46 completed model reply ' 
                          'from local session history; checking current plan rules')
        if cached is not None:
            answer = cached
            if stage:
                stage(f'Planning pass {round_no}/{max_rounds} restored from '
                      'a completed local inference; no model time consumed')
        else:
            # Use the same progressive output allowance as indexed planning;
            # native tokenization and available context remain authoritative.
            tokens = min(MAX_REQUEST_OUTPUT_TOKENS, 1024 * (2 ** min(malformed_streak, 5)))
            if alternate:
                answer = client.chat_as('implementation', round_session, prompt, max_tokens=tokens)
            else:
                answer = client.chat(round_session, prompt, max_tokens=tokens)
        if checkpoint:
            checkpoint.received(instruction, round_session, prompt, answer)
        if cancelled is not None and cancelled():
            raise PlanError('Planning stopped by user; no later passes will run')
        count_before = len(all_steps)
        gaps_before = set(remaining_plan_gaps(list(all_steps.values()), request))
        revised_count = 0
        repeated = answer.strip() in seen_answers
        if repeated:
            # Do not abort a long planning task just because the small model
            # repeated an earlier INVALID answer. Record concrete feedback and
            # give the model another opportunity to correct it. No step is
            # added and no approval is possible from a repeated invalid draft.
            if answer.strip() in invalid_format_answers:
                finding = ('Model did not return one complete valid JSON plan object; '
                           'it repeats an earlier rejected malformed response. Return one '
                           'new, short, complete JSON object.')
            else:
                finding = ('The last proposal exactly repeats an earlier rejected '
                           'answer. It contributed no valid new files. Supply '
                           'different source-backed files or corrections that '
                           'address the validator findings; do not repeat unchanged JSON.')
        else:
            seen_answers.add(answer.strip())
            try:
                fragment = parse_build_plan(answer, project, request=request, fragment=True, inspected_evidence=inspected_evidence)
                if reviewer:reviewer(fragment)
                # Merge transactionally. A bad fragment cannot permanently
                # poison the retained plan with >24 distinct paths and make
                # every remaining revision fail, regardless of its quality.
                candidate_steps = dict(all_steps)
                for entry in fragment:
                    if candidate_steps.get(entry['path'].casefold()) != entry:
                        revised_count += 1
                    candidate_steps[entry['path'].casefold()] = entry
                if len(candidate_steps) > 24 and allow_indexed:
                    if continuation:continuation.save(project,request,inspected_evidence,list(candidate_steps.values()),context=first_prompt)
                    raise IndexedPlanRequired(candidate_steps.values())
                if len(candidate_steps) > 24:
                    raise PlanError('The proposed additions would exceed the '
                                    '24-file plan limit. Correct existing paths '
                                    'rather than adding more unrelated files.')
                # A rewrite of existing descriptions must not erase coverage
                # already established by an earlier accepted model proposal.
                # Newly introduced files can create fresh registration dependencies
                # and are therefore permitted to add *conditional* gaps.
                before = set(remaining_plan_gaps(list(all_steps.values()), request))
                after = set(remaining_plan_gaps(list(candidate_steps.values()), request))
                has_new_paths = any(key not in all_steps for key in candidate_steps)
                if not has_new_paths and after - before:
                    raise PlanError('Revision would remove already satisfied requirements: '
                                    + '; '.join(sorted(after-before)))
                all_steps = candidate_steps
                if continuation and revised_count:
                    continuation.save(project,request,inspected_evidence,list(all_steps.values()),context=first_prompt)
                try:
                    approved_shape = validate_project_plan(list(all_steps.values()), request)
                    if final_reviewer:final_reviewer(approved_shape)
                except PlanError as exc:
                    finding = str(exc)
                else:
                    # Still only a draft. Execution requires explicit approval.
                    if continuation:continuation.clear(project,request,inspected_evidence,context=first_prompt)
                    return json.dumps({'files': approved_shape}, ensure_ascii=False), approved_shape
            except IndexedPlanRequired:
                raise
            except PlanError as exc:
                finding = str(exc)
        # Valid partial JSON need not pass the full project validator yet;
        # count only structural format errors, never unmet requirements.
        malformed = finding.startswith((
            'Model did not return one complete valid JSON plan object',
            'Plan must contain only a \"files\" array',
            'Plan requires 1..24 files',
            'Every file must specify path and description',
            'Invalid step path or description',
        ))
        if malformed:
            invalid_format_answers.add(answer.strip())
        malformed_streak = malformed_streak + 1 if malformed else 0
        failures.append(finding)
        if finding.startswith('Sentinel '):
            sentinel_rejections+=1
            if sentinel_rejections>=5:
                raise PlanAttemptsExhausted(5,finding)
        gaps = remaining_plan_gaps(list(all_steps.values()), request)
        no_progress_streak = 0 if gaps_before - set(gaps) else no_progress_streak + 1
        # Only counts and bounded criteria go into diagnostics, never the
        # private original specification, proposed paths or model replies.
        db = getattr(client, 'db', None)
        if db is not None:
            record(Path(db).parent, 'planner', 'model_plan_pass',
                   pass_number=round_no, max_attempts=max_rounds,
                   proposed_file_count=len(all_steps),
                   net_new_files=len(all_steps) - count_before,
                   revised_file_entries=revised_count,
                   remaining_gap_count=len(gaps),
                   response_characters=len(answer),
                   input_characters=len(prompt),
                   original_specification_characters=len(request),
                   complete_specification_included=(request in prompt),
                   rejected_duplicate=repeated,
                   invalid_json='JSON' in finding or 'json' in finding,
                   focus_category=focus[:120],
                   output_token_budget=(0 if cached is not None else tokens),
                   format_failure_streak=malformed_streak,
                   no_progress_streak=no_progress_streak,
                   proposal_role='implementation' if alternate else 'janus')
        if round_no == max_rounds:
            break
        if previous_focus == focus and len(all_steps) == count_before and revised_count == 0:
            stagnant_on_focus += 1
        elif previous_focus == focus and focus in remaining_plan_gaps(list(all_steps.values()), request):
            stagnant_on_focus += 1
        else:
            stagnant_on_focus = 0
        previous_focus = focus
        next_focus = revision_focus(list(all_steps.values()), request, round_no + 1,
                                    previous_focus, stagnant_on_focus)
        if stage:
            stage(f'Planning pass {round_no} rejected: {finding[:100]}; '
                  f'{len(all_steps)} files, {len(gaps)} gaps; '
                  f'next correction: {next_focus[:90]}')
        try:
            prompt = build_revision_prompt(
                request, list(all_steps.values()), finding, inspected_evidence=inspected_evidence,
                max_chars=max_chars-len(revision_evidence), path_window=round_no - 1, focus=next_focus,
                format_recovery=malformed_streak > 0) + revision_evidence
        except RevisionContextTooLarge:
            # Use the same existing indexed handoff as initial-context and
            # file-count overflow. Preserve every accepted candidate for
            # exact-section review; never truncate the original to fit.
            if allow_indexed:
                raise IndexedPlanRequired(all_steps.values()) from None
            raise
    raise PlanAttemptsExhausted(max_rounds,failures[-1])


def budgeted_file_step_prompt(user_request: str, path: str, description: str,
                              existing: str, siblings: list[dict], *, max_chars: int=7500) -> str:
    """Keep full user specification and current-file goal, compress only plan metadata.

    Truncation of user instructions or existing source is never permitted.
    """
    full=file_step_prompt(user_request,path,description,existing,siblings)
    if len(full)<=max_chars:
        return full
    core=(f'Generate ONLY the complete source file; no markdown or patch. Do not claim testing.\n'
          f'ORIGINAL PROJECT REQUIREMENTS (full):\n{user_request}\n'
          f'CURRENT FILE: {path}\nSTEP GOAL: {description}\n'
          f'EXISTING CONTENT (full):\n{existing}\n'
          'Return the complete file text. Verify references from installed sources; never fabricate IDs.\n')
    if len(core)>max_chars:
        raise PlanError(f'Full specification, current goal and existing content require {len(core):,} '
                        f'characters; model limit is {max_chars:,}. No user requirements were shortened.')
    overview='OTHER PLANNED FILE PATHS:\n'
    for item in siblings:
        line=str(item['path'])+'\n'
        if len(core)+len(overview)+len(line)<=max_chars:
            overview+=line
    return core+overview
