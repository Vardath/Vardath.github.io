"""Model-authored artifact requirements interleaved with code milestones.

Each exact indexed specification section receives an independent assessment.
The approved artifact obligations are separate from executable commands.
Missing capabilities block their boundary, rather than silently disappearing.
"""
from __future__ import annotations
from contextlib import closing
import json
import re
import sqlite3
from pathlib import Path
from .workspace import safe_target
from .tool_workflows import digest
from .structured_source import strict_json
from .roadmap_runs import manifest as code_manifest

MAX_TASKS=80
MAX_SECTION_PROPOSALS=5
ARTIFACT_PROPOSAL_PROTOCOL="grounded-prerequisite-v4"
ARTIFACT_OUTPUT_TOKENS=960


class ArtifactPlanExhausted(ValueError):
    """JANUS could not produce an accepted exact-section artifact plan."""


def _check_candidate(proposed, previous):
    """Reject the conflicting proposal before it can become a checkpoint."""
    merged=dict(previous)
    for task in proposed:
        key=task['output'].casefold()
        old=merged.get(key)
        if old and any(old.get(k)!=task.get(k) for k in (
                'after','goal','output','acceptance','imports','prepare_after')):
            raise ValueError(f'Artifact {task["output"]} already has a different accepted obligation from '
                             f'section {old["section"]}. Keep its boundary and contract or propose a distinct output.')
        merged[key]=old or task
    if len(merged)>MAX_TASKS:raise ValueError('Artifact obligation count exceeds bound')


class ArtifactReplyFormat(ValueError):
    """The model did not deliver exactly one complete JSON response."""


def _artifact_response(answer):
    value=answer.strip()
    # Accept a single complete fence, never select one JSON fragment out of several.
    fenced=re.fullmatch(r"```(?:json)?[ \t]*\r?\n(.*?)\r?\n```", value, re.I|re.S)
    if fenced:value=fenced[1]
    try:
        return strict_json(value)
    except ValueError as exc:
        raise ArtifactReplyFormat('Return exactly one complete JSON object; no second object or commentary.') from exc


class ArtifactSourceMismatch(ValueError):
    """Source was proposed as native artwork instead of a distinct deliverable."""


class ArtifactPrerequisiteMismatch(ValueError):
    """No owner evidence permits this artifact to block first source work."""


# A tool name or an assertion by the proposing model cannot block source
# work. Require explicit timing in the exact owner section for boundary zero.
_BEFORE_CODE=re.compile(
    r"\b(?:before|prior to)\s+(?:starting\s+|writing\s+|generating\s+|any\s+|the\s+){0,4}"
    r"(?:source(?:\s+code|\s+work)?|code|coding|implementation|first\s+milestone|"
    r"software\s+development|development\s+starts)\b", re.I)


def blocked_artifact_path(detail):
    prefix='Roadmap ready, but automatic source work is blocked: Required artifact '
    suffix=' must precede source work'
    if isinstance(detail,str) and detail.startswith(prefix) and detail.endswith(suffix):
        return detail[len(prefix):-len(suffix)]
    return ''


def parse_tasks(answer,roadmap,section,*,covered_sources=None,exact=None):
    data=_artifact_response(answer)
    if not isinstance(data,dict) or set(data)!={'artifacts'} or not isinstance(data['artifacts'],list) or len(data['artifacts'])>3:
        raise ArtifactReplyFormat('Expected one JSON object with only an artifacts array of zero to three obligations')
    paths={s['path'].casefold() for m in roadmap['schedule'] for s in m['steps']}
    root=Path(roadmap['project']).resolve(strict=True)
    result=[]
    for task in data['artifacts']:
        if not isinstance(task,dict) or not {'after','goal','output'}<=set(task) or set(task)-{'after','goal','output','acceptance','imports','prepare_after','source_quote'}:
            raise ValueError('Expected boundary, goal and output')
        after=task['after']
        if type(after) is not int or not 0<=after<=len(roadmap['schedule']):
            raise ValueError('Invalid artifact boundary')
        if not isinstance(task['goal'],str) or not 5<=len(task['goal'].strip())<=300:
            raise ValueError('Artifact goal must be specific and bounded')
        output=safe_target(root,task['output']).relative_to(root).as_posix()
        from .artifact_types import artifact_type
        info=artifact_type(output)
        if output.casefold() in paths:
            # This is already a bounded source operation, not an additional
            # artifact. Do not suppress specialized acceptance/import metadata
            # or native artifacts. Sentinel still reviews the normalized list
            # against the original section and the actual saved source plan.
            if (covered_sources is not None and info['kind']=='source'
                    and set(task)=={'after','goal','output'}):
                covered_sources.append(output)
                continue
            raise ArtifactSourceMismatch(
                f'{output} already belongs to the code plan. Do not add it as an artifact: '
                'list only separate deliverable files not in the code plan.')
        if info['kind']=='source':
            raise ArtifactSourceMismatch(
                f'{output} is ordinary source. Leave it to source planning; '
                'if the section needs no separate artifact, return {"artifacts":[]}.')
        if safe_target(root,output).exists():raise ValueError('Artifact already exists; do not silently replace it')
        quote=task.get('source_quote')
        if 'source_quote' in task and (not isinstance(quote,str) or not 12<=len(quote)<=400
                or (exact is not None and quote not in exact)):
            raise ArtifactPrerequisiteMismatch('source_quote must be a verbatim requirement in this exact section')
        if exact is not None and paths and after==0 and (
                not quote or not _BEFORE_CODE.search(quote) or len(re.findall(r'\w+',task['goal']))<3):
            raise ArtifactPrerequisiteMismatch(
                f'{output} cannot block first source work: cite the owner clause requiring this specific '
                'deliverable before coding, or omit it. Tool support and examples are not deliverables.')
        entry={'after':after,'goal':task['goal'].strip(),'output':output,'section':section,'artifact_type':info}
        if quote:entry['source_quote']=quote
        if 'acceptance' in task:
            from .artifact_acceptance import validate
            entry['acceptance']=validate(output,task['acceptance'])
        if 'imports' in task:
            from .asset_import_probe import validate_imports
            entry['imports']=validate_imports(output,task['imports'])
        if 'prepare_after' in task:
            from .project_midi import supports
            if (type(task['prepare_after']) is not int or after<1 or task['prepare_after']!=after-1
                    or not supports(entry)):
                raise ValueError('Early preparation is only for independent native MIDI one milestone before publication')
            entry['prepare_after']=task['prepare_after']
        result.append(entry)
    return result


class MixedRoadmaps:
    def __init__(self,path):
        self.path=Path(path)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.executescript("""
            CREATE TABLE IF NOT EXISTS mixed_sections(
              request_id INTEGER NOT NULL, code_sha TEXT NOT NULL, ordinal INTEGER NOT NULL,
              section_sha TEXT NOT NULL, tasks TEXT NOT NULL,
              PRIMARY KEY(request_id,code_sha,ordinal));
            CREATE TABLE IF NOT EXISTS mixed_section_rejections(
              request_id INTEGER NOT NULL, code_sha TEXT NOT NULL, ordinal INTEGER NOT NULL,
              section_sha TEXT NOT NULL, failures INTEGER NOT NULL, reason TEXT NOT NULL,
              PRIMARY KEY(request_id,code_sha,ordinal,section_sha));
            CREATE TABLE IF NOT EXISTS mixed_plans(
              request_id INTEGER PRIMARY KEY, code_sha TEXT NOT NULL, body TEXT NOT NULL, sha TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS mixed_reassessment_archive(
              request_id INTEGER NOT NULL, mixed_sha TEXT NOT NULL, body TEXT NOT NULL, sections TEXT NOT NULL,
              PRIMARY KEY(request_id,mixed_sha));
            CREATE TABLE IF NOT EXISTS mixed_requests(
              task_id TEXT PRIMARY KEY, request_id INTEGER UNIQUE NOT NULL);
            """)
    def section(self,request_id,code_sha,ordinal,section_sha):
        with closing(sqlite3.connect(self.path)) as db, db:
            row=db.execute('SELECT section_sha,tasks FROM mixed_sections WHERE request_id=? AND code_sha=? AND ordinal=?',
                           (request_id,code_sha,ordinal)).fetchone()
        if not row:return None
        if row[0]!=section_sha:raise ValueError('Indexed section changed')
        return json.loads(row[1])
    def save_section(self,request_id,code_sha,ordinal,section_sha,tasks):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('INSERT OR IGNORE INTO mixed_sections VALUES(?,?,?,?,?)',
                       (request_id,code_sha,ordinal,section_sha,json.dumps(tasks,ensure_ascii=False)))
    def _proposal_key(self,key):
        # Old counters remain as history, but incompatible prompts do not exhaust
        # the corrected protocol. Accepted section keys are unchanged.
        ident,code_sha,ordinal,section_sha=key
        return ident,digest([ARTIFACT_PROPOSAL_PROTOCOL,code_sha]),ordinal,section_sha

    def rejection(self, key):
        with closing(sqlite3.connect(self.path)) as db:
            return db.execute('SELECT failures,reason FROM mixed_section_rejections WHERE '
                              'request_id=? AND code_sha=? AND ordinal=? AND section_sha=?',
                              self._proposal_key(key)).fetchone() or (0,'')

    def reject(self,key,reason):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('''INSERT INTO mixed_section_rejections VALUES(?,?,?,?,1,?)
                ON CONFLICT(request_id,code_sha,ordinal,section_sha)
                DO UPDATE SET failures=failures+1, reason=excluded.reason''',(*self._proposal_key(key),reason[:460]))

    def save(self,body):
        identity=digest(body)
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT sha FROM mixed_plans WHERE request_id=?',(body['request_id'],)).fetchone()
            if row and row[0]!=identity:raise ValueError('Mixed roadmap changed; create a new specification revision')
            db.execute('INSERT OR IGNORE INTO mixed_plans VALUES(?,?,?,?)',
                       (body['request_id'],body['code_sha'],json.dumps(body,ensure_ascii=False),identity))
        return identity
    def get(self,request_id,code_sha):
        with closing(sqlite3.connect(self.path)) as db, db:
            row=db.execute('SELECT code_sha,body,sha FROM mixed_plans WHERE request_id=?',(request_id,)).fetchone()
        if not row:return None
        body=json.loads(row[1])
        if row[0]!=code_sha or digest(body)!=row[2]:raise ValueError('Mixed roadmap is stale')
        return {**body,'sha':row[2]}
    def reopen_legacy_prerequisite(self,ident,code_sha,output):
        """Archive an ungrounded pre-code gate; preserve other section reviews."""
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT code_sha,body,sha FROM mixed_plans WHERE request_id=?',(ident,)).fetchone()
            if not row:return False
            body=json.loads(row[1])
            if row[0]!=code_sha or digest(body)!=row[2]:return False
            targets=[t for t in body['tasks'] if t['output']==output and t['after']==0
                     and not t.get('source_quote')]
            if len(targets)!=1:return False
            if any(db.execute('SELECT 1 FROM mixed_requests WHERE task_id=?',(t['id'],)).fetchone()
                   for t in body['tasks']):return False
            section_rows=[]
            for section in targets[0]['sections']:
                saved=db.execute('SELECT ordinal,section_sha,tasks FROM mixed_sections WHERE '
                                 'request_id=? AND code_sha=? AND ordinal=?',
                                 (ident,code_sha,section-1)).fetchone()
                if not saved or not any(t['output']==output and t['after']==0 and not t.get('source_quote')
                                        for t in json.loads(saved[2])):return False
                section_rows.append(saved)
            if not section_rows:return False
            db.execute('INSERT OR IGNORE INTO mixed_reassessment_archive VALUES(?,?,?,?)',
                       (ident,row[2],row[1],json.dumps(section_rows)))
            db.executemany('DELETE FROM mixed_sections WHERE request_id=? AND code_sha=? AND ordinal=?',
                           ((ident,code_sha,r[0]) for r in section_rows))
            db.execute('DELETE FROM mixed_plans WHERE request_id=? AND sha=?',(ident,row[2]))
            return True

    def request_for(self,task_id):
        with closing(sqlite3.connect(self.path)) as db, db:
            row=db.execute('SELECT request_id FROM mixed_requests WHERE task_id=?',(task_id,)).fetchone()
            return row[0] if row else None
    def bind_request(self,task_id,request_id):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('INSERT INTO mixed_requests VALUES(?,?)',(task_id,request_id))


def assess(store,hierarchies,index,request,council,client,review,*,cancelled=None,stage=None):
    roadmap=code_manifest(hierarchies,index,request)
    ident=request['id'];code_sha=roadmap['manifest_sha256']
    existing=store.get(ident,code_sha)
    if existing:return existing
    _,rows,_,_=hierarchies._checked(index,ident,request['prompt'])
    from .production_intent import requires_mixed_roadmap
    complete_project=requires_mixed_roadmap(request['prompt'])
    tasks={}
    previous={}
    for ordinal,start,end,section_sha,_,plan_json in rows:
        if cancelled and cancelled():raise ValueError('Mixed roadmap assessment cancelled')
        prior=store.section(ident,code_sha,ordinal,section_sha)
        if prior is None:
            exact=request['prompt'][start:end]
            scoped=json.loads(plan_json)
            scoped_paths={x['path'].casefold() for x in scoped}
            schedule=[{'ordinal':m['ordinal'],'paths':[s['path'] for s in m['steps'] if s['path'].casefold() in scoped_paths]}
                      for m in roadmap['schedule']]
            schedule=[m for m in schedule if m['paths']]
            prompt=('Assess this exact specification section for required external-tool artifact work NOT '
                    'already represented by the code-file plan. Examples include mesh conversion, raster textures, '
                    'rendering, packaging. Do not invent requirements or treat ordinary code as an external artifact. '
                    'A capability the app must support, a list of engines or tools, and illustrative acceptance scenarios '
                    'are not promises to produce those projects or example outputs as part of this build. '
                    + ('For a complete product request, consider the actual runnable or installable deliverable for the stated platform, '
                       'and any media, audio, data or conversion needed for the requested functionality. Include implied necessary outputs '
                       'not already produced by the code plan; omit optional embellishments and existing usable assets. '
                       'Do not assume a platform, engine, format or packaging requirement that the user did not specify or that the plan does not establish. '
                       if complete_project else '')+
                    'Write one JSON object only, without reasoning, prose, or another object. All outputs belong inside its single artifacts array. '
                    'Optional acceptance object ONLY for explicitly requested measurable properties: PNG/DDS width,height; '
                    'PNG min_visible_pixels,min_distinct_visible_colors (8-bit noninterlaced, max 1048576 pixels, distinct count capped at 256); '
                    'OBJ min_vertices,min_faces and min_extent_x,max_extent_x (also y,z; raw Cartesian units, no scene transforms); '
                    'WAV channels,sample_rate,min_frames; short monophonic MIDI bpm,notes (4–48 notes); ZIP/APK/AAB/JAR required_members (array of exact filenames). '
                    'Do not invent numeric targets. Omit acceptance when no supported criterion is explicit. '
                    'Optional imports array: Blender for OBJ/GLB/PNG; Godot for GLB/PNG. Include only when '
                    'the artifact is intended for that application in the user specification. This requires a real '
                    'headless import smoke check before later milestones, not a rendering or gameplay test. '
                    'Use an empty array if no separate artifact is required. after=N means after verified milestone N '
                    'and before N+1; 0 means before code, and requires source_quote: a verbatim owner clause '
                    'stating that this specific artifact is required before coding. Do not invent a pre-code prerequisite. Maximum three artifacts. '
                    'Only for a native MIDI whose entire brief is independent of milestone N code outputs, '
                    'you may include prepare_after:N-1 for private preparation during N; publication still waits for N verified. '
                    'Omit if any dependency is uncertain. '
                    f'Total milestones: {len(roadmap["schedule"])}. '
                    f'Related code milestones and paths: {json.dumps(schedule,ensure_ascii=False)}\n'
                    f'EXACT USER SECTION {ordinal+1}:\n{exact}\nEND USER SECTION')
            if len(prompt)>7000:raise ValueError('Artifact assessment context exceeds model bound')
            key=(ident,code_sha,ordinal,section_sha)
            failures,feedback=store.rejection(key)
            while failures<MAX_SECTION_PROPOSALS:
                if cancelled and cancelled():raise ValueError('Mixed roadmap assessment cancelled')
                query=prompt
                format_repair=feedback.startswith('Artifact reply format:')
                role=f'GRANITE_ARTIFACTS_{failures}' if format_repair and failures%2 else f'JANUS_ARTIFACTS_{failures}'
                lane_repair=feedback.startswith(('Artifact source mismatch:','Artifact prerequisite mismatch:'))
                if lane_repair and failures%2:role=f'GRANITE_ARTIFACTS_{failures}'
                if feedback:
                    query+=f'\nPROPOSAL {failures+1}: correct this issue without changing user scope: '+feedback
                if format_repair:
                    query+='\nIgnore the previous malformed reply. Re-assess the exact section from scratch.'
                if lane_repair:
                    query+=('\nFor a user interface implemented in code, do not propose .py or other source files. '
                            'A border implemented in code is not a texture request. Do not invent an asset to fill the array.')
                query+=('\nReply with exactly one JSON object, then stop. Use {"artifacts":[]} if nothing separate is required. '
                        'Otherwise put all entries in that array; each needs after (integer), goal (short string), '
                        'and output (one relative filename, not a directory, drive path, or ordinary source file).')
                # A transport failure propagates without charging a proposal.
                answer=council._run(client,role=role,session=f'mixed-{ident}',
                    evidence_sha=digest([ARTIFACT_PROPOSAL_PROTOCOL,code_sha,section_sha,query]),
                    prompt=query,stage=stage,max_tokens=ARTIFACT_OUTPUT_TOKENS)
                try:
                    covered_sources=[]
                    proposed=parse_tasks(answer,roadmap,ordinal+1,covered_sources=covered_sources,exact=exact)
                    _check_candidate(proposed,previous)
                except ArtifactReplyFormat as exc:
                    feedback='Artifact reply format: '+str(exc)
                except ArtifactPrerequisiteMismatch as exc:
                    feedback='Artifact prerequisite mismatch: '+str(exc)
                except ArtifactSourceMismatch as exc:
                    feedback='Artifact source mismatch: '+str(exc)
                except ValueError as exc:
                    feedback='Artifact proposal validation: '+str(exc)
                else:
                    # Pass the saved plan, not the model's redundant claim.
                    # Scope the evidence to reviewed section files and exact
                    # source duplicates. An omission can still be rejected.
                    relevant=scoped_paths|{path.casefold() for path in covered_sources}
                    evidence=[{'path':s['path'],'description':s.get('description','')[:220]}
                              for m in roadmap['schedule'] for s in m['steps']
                              if s['path'].casefold() in relevant][:8]
                    try:
                        review(exact,proposed,ordinal+1,evidence)
                    except ValueError as exc:
                        feedback='Sentinel review: '+str(exc)
                    else:
                        if cancelled and cancelled():raise ValueError('Mixed roadmap assessment cancelled')
                        store.save_section(*key,proposed)
                        prior=proposed
                        break
                if cancelled and cancelled():raise ValueError('Mixed roadmap assessment cancelled')
                store.reject(key,feedback)
                failures,feedback=store.rejection(key)
                if stage:stage(f'Artifact plan section {ordinal+1}/{len(rows)}: '
                               f'proposal {failures}/{MAX_SECTION_PROPOSALS} rejected. '+feedback[:240])
            if prior is None:
                raise ArtifactPlanExhausted(
                    f'Artifact plan section {ordinal+1}/{len(rows)} failed after {MAX_SECTION_PROPOSALS} proposals. '
                    f'Last reason: {feedback}. Earlier accepted sections are kept; no build was queued.')
        _check_candidate(prior,previous)
        for task in prior:previous.setdefault(task['output'].casefold(),task)
        for task in prior:
            key=task['output'].casefold()
            if key in tasks:
                old=tasks[key]
                if any(old.get(k)!=task.get(k) for k in ('after','goal','output','acceptance','imports','prepare_after')):
                    raise ValueError('Conflicting artifact requirements; reconcile the roadmap')
                if task['section'] not in old['sections']:old['sections'].append(task['section'])
            else:tasks[key]={k:v for k,v in task.items() if k!='section'}|{'sections':[task['section']]}
            if len(tasks)>MAX_TASKS:raise ValueError('Artifact obligation count exceeds bound')
    ordered=sorted(tasks.values(),key=lambda x:(x['after'],x['output']))
    for task in ordered:task['id']=digest([ident,code_sha,task])
    body={'request_id':ident,'code_sha':code_sha,'tasks':ordered}
    store.save(body)
    return store.get(ident,code_sha)


def pending_task(plan,workflows,before,*,creative=None):
    """All earlier required outputs must have current checked workflow receipts."""
    from .roadmap_tool_bridge import check_complete
    runs=workflows.roadmap_members(plan['request_id'])
    for task in plan['tasks']:
        if task['after']>=before:continue
        if creative is not None:
            status=creative.checked(plan,task)
            if status is True:continue
            if status is False:return task
        matches=[]
        for run in runs:
            manifest=json.loads(run['manifest'])
            if manifest.get('mixed_task')!=task:continue
            if run['state']=='complete':
                check_complete(workflows,run)
                outputs={s['output'] for s in manifest['stages']}
                if task['output'] in outputs:
                    from .artifact_types import require_checked_receipt
                    rows=workflows.stages(run['id'])
                    for step,row in zip(manifest['stages'],rows):
                        if step['output']==task['output']:
                            require_checked_receipt(task,json.loads(row['receipt'])['artifact'])
                            break
                    else:raise ValueError('Required artifact receipt missing')
                    from .asset_import_probe import required_imports
                    if required_imports(workflows,run):return task
                    break
            matches.append(run)
        else:return task
    return None


def require_output(task,manifest):
    info=task.get('artifact_type')
    if info and info['verification']!='structural':
        raise ValueError('Required artifact lacks a supported format verifier; learn or add one before approval')
    if 'acceptance' in task:
        from .artifact_acceptance import validate
        validate(task['output'],task['acceptance'])
    if 'imports' in task:
        from .asset_import_probe import validate_imports
        validate_imports(task['output'],task['imports'])
    if task['output'] not in {s['output'] for s in manifest['stages']}:
        raise ValueError('Workflow does not produce the exact required roadmap artifact')
    return True
