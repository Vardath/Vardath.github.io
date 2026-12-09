"""Recover a completed indexed review when sections propose conflicting file owners."""
from __future__ import annotations

import json
import re
from pathlib import Path, PurePosixPath

from .agent_plan import PlanError, parse_build_plan
from .hierarchical_planning import MAX_SCOPE_SOURCE_CHARS
from .specification_library import sha
from .workspace import safe_target


def _conflicts(rows, root, fixed):
    paths={}
    for row in rows:
        for step in json.loads(row[5]):
            key=safe_target(root,step['path']).relative_to(root).as_posix().casefold()
            paths.setdefault(key,[]).append((row,step))
    collisions={}
    for key, owners in paths.items():
        if len(owners)<2:
            continue
        # An ordinary-plan handoff candidate must survive verbatim.
        owner=next((pair for pair in owners if pair[1]==fixed.get(key)),owners[0])
        if (sum(row[2]-row[1] for row,_ in owners)>MAX_SCOPE_SOURCE_CHARS
                or any(step!=owner[1] for _,step in owners)):
            for row,step in owners:
                if row[0]!=owner[0][0]:
                    collisions.setdefault(row[0], []).append((step,owner[1]))
    return paths,collisions


def _plain_description(value):
    # Structured reference clauses must be deliberately reconsidered, not
    # moved/combined mechanically. Legacy repair still has full validation.
    return not re.search(r'\b(?:depends-on|uses|provides|verifies)\s*:',value,re.I)


def _deterministic_revisions(owners,rows,paths,root,original,fixed):
    """Allocate a shared owner, or unique scoped modules when it cannot fit.

    Scope hashes and behavior descriptions remain unchanged; the only new
    duty is explicit integration into the one canonical owner. The caller
    must review every changed proposal before the atomic commit.
    """
    primary=owners[0][1]
    old_path=primary['path']
    key=old_path.casefold()
    if key in fixed or any(pair[1]['path']!=old_path or not _plain_description(pair[1]['description'])
                           for pair in owners):
        return None
    total=sum(row[2]-row[1] for row,_ in owners)
    if total<=MAX_SCOPE_SOURCE_CHARS:
        combined='\n'.join(dict.fromkeys(step['description'] for _,step in owners))
        replacements={row[0]:dict(primary,description=combined) for row,_ in owners}
    else:
        # Large overlap: no invented relocation of a user-named file, an
        # existing module, or a planned import/dependency. Keep the declared
        # original as the owner and make it explicitly integrate the new modules.
        p=PurePosixPath(old_path)
        if p.suffix!='.py' or safe_target(root,old_path).exists():
            return None
        ref=re.compile(r'(?<![\w.-])'+re.escape(p.name)+r'(?![\w-])',re.I)
        if ref.search(original) or any(ref.search(step['description']) for row in rows
                                      for step in json.loads(row[5])):
            return None
        occupied=set(paths)
        replacements={};linked=[]
        for row,step in owners[1:]:
            rel=p.with_name(f'{p.stem}_section_{row[0]+1}.py').as_posix()
            if rel.casefold() in occupied or safe_target(root,rel).exists():
                return None
            occupied.add(rel.casefold());linked.append(rel)
            replacements[row[0]]={'path':rel,'description':step['description']+
                f' Expose this behavior for {old_path} to integrate.'}
        replacements[owners[0][0][0]]=dict(primary,description=primary['description']+
            ' Integrate the scoped modules '+', '.join(linked)+'; depends-on: '+', '.join(linked))
    return {row[0]:[replacements[row[0]] if step['path'].casefold()==key else step
                    for step in json.loads(row[5])] for row,_ in owners}


def _try_deterministic(index,request_id,rows,paths,conflicts,root,original,reviewer,fixed,
                       *, labels,inspected_evidence,stage,cancelled,attempted):
    for ordinal in sorted(conflicts):
        for old,_ in conflicts[ordinal]:
            key=old['path'].casefold()
            if key in attempted:
                continue
            attempted.add(key)
            try:
                changes=_deterministic_revisions(paths[key],rows,paths,root,original,fixed)
                if not changes:
                    continue
                if stage:
                    stage(f'All {len(rows)} sections reviewed. Checking one owner for {old["path"]}.')
                for i,items in changes.items():
                    if cancelled and cancelled():
                        raise PlanError('File ownership repair stopped; reviewed sections remain saved')
                    row=rows[i]
                    checked=parse_build_plan(json.dumps({'files':items},ensure_ascii=False),root,
                                             request=original,fragment=True,
                                             inspected_evidence=inspected_evidence)
                    if checked!=items:
                        raise PlanError('Ownership revision was not preserved by validation')
                    if labels is not None:
                        from .acceptance_contracts import check_section_verification
                        check_section_verification(checked,labels)
                    before=json.loads(row[5])
                    reviewer([step for step in checked if step not in before],original[row[1]:row[2]])
                if cancelled and cancelled():
                    raise PlanError('File ownership repair stopped; reviewed sections remain saved')
            except (PlanError,ValueError) as exc:
                if cancelled and cancelled():raise
                if stage:stage('Shared ownership proposal was not accepted; keeping the original reviews: '+str(exc)[:160])
                continue
            index.replace_owner_revisions(request_id,rows,changes)
            return True
    return False


def repair(client,index,request_id,session,original,project,reviewer, *,
           inspected_evidence='',stage=None,cancelled=None,attempt_limit=5,fixed_steps=(),labels=None):
    """Keep clean sections; have JANUS/Granite rewrite only colliding file steps.

    No repair is trusted without an independent review against the exact
    section. No build permissions, shell commands, or files are created.
    """
    root=Path(project).resolve()
    fixed={step['path'].casefold():step for step in fixed_steps}
    attempted=set()
    while True:
        if cancelled and cancelled():
            raise PlanError('File ownership repair stopped; reviewed sections remain saved')
        rows=index._verified_rows(request_id,original)
        paths,conflicts=_conflicts(rows,root,fixed)
        if not conflicts:return
        if _try_deterministic(index,request_id,rows,paths,conflicts,root,original,reviewer,fixed,
                              labels=labels,inspected_evidence=inspected_evidence,
                              stage=stage,cancelled=cancelled,attempted=attempted):
            continue
        ordinal=min(conflicts)
        row=rows[ordinal]
        exact=original[row[1]:row[2]]
        pairs=conflicts[ordinal]
        replaced={old['path'].casefold() for old,_ in pairs}
        retained=[s for s in json.loads(row[5]) if s['path'].casefold() not in replaced]
        last_error=''
        while True:
            if cancelled and cancelled():
                raise PlanError('File ownership repair stopped; reviewed sections remain saved')
            attempt=index.reserve_owner_attempt(request_id,row,root,attempt_limit)
            if attempt is None:
                raise PlanError(f'File ownership repair exhausted for section {ordinal+1}/{len(rows)}. '
                                f'All reviewed sections were kept; no build was queued. {last_error}'.rstrip())
            if stage:stage(f'All {len(rows)} sections reviewed. Resolving overlapping files in '
                           f'section {ordinal+1} (attempt {attempt}/{attempt_limit}).')
            heading=(
                'Resolve overlapping file ownership, not the whole roadmap. This is a source-only '
                'plan. Another section owns each conflicting path. Propose distinct feature-specific '
                'relative source modules implementing the displaced duties from this exact section. '
                'Preserve the behavior, acceptance declarations and real dependencies. Do not rename '
                'or recopy the shared entry point. Leave the other steps in this section unchanged. '
                'Return exactly one JSON object: {"files":[{"path":"relative/module.py",'
                '"description":"exact implementation and declarations"}]}. No tool commands.\n')
            context=json.dumps(pairs,ensure_ascii=False)
            suffix='\nEXACT USER SECTION:\n'+exact+'\nEND USER SECTION.'
            note=('\nPrevious revision rejected: '+last_error[:220]) if last_error else ''
            if len(heading)+len(context)+len(note)+len(suffix)+2>7500:
                raise PlanError('Conflicting file proposals exceed the ownership review input; '
                                'reviewed sections and original intent retained')
            prompt=heading+context+note+suffix
            exchange=f'{session}-owner-{ordinal}-{attempt}-{sha(prompt)[:12]}'
            if attempt%2==0 and callable(getattr(type(client),'chat_as',None)):
                response=client.chat_as('implementation',exchange,prompt,max_tokens=512)
            else:
                response=client.chat(exchange,prompt,max_tokens=512)
            if cancelled and cancelled():
                raise PlanError('File ownership repair stopped; reviewed sections remain saved')
            try:
                repairs=parse_build_plan(response,root,request=original,fragment=True,
                                         inspected_evidence=inspected_evidence)
                if any(step['path'].casefold() in paths for step in repairs):
                    raise PlanError('Replacement reused a path already planned; propose an unowned file')
                if labels is not None:
                    from .acceptance_contracts import check_section_verification
                    check_section_verification([*retained,*repairs],labels)
                reviewer([*retained,*repairs],exact)
                if cancelled and cancelled():
                    raise PlanError('File ownership repair stopped; reviewed sections remain saved')
            except PlanError as exc:
                if cancelled and cancelled():raise
                last_error=str(exc)
                if stage:stage(f'Section {ordinal+1} ownership revision rejected: {last_error[:220]}')
                continue
            index.replace_owner_collision(request_id,rows,row,[*retained,*repairs])
            break
