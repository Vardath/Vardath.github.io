"""Execute exact, user-reviewed recipe templates at approved roadmap boundaries.

No blanket command authority: new or changed recipes require review. Inputs
are resolved by the existing frozen-workflow validator. Never runs processes.
"""
import json
from pathlib import Path
from .tool_workflows import freeze,digest
from .workspace import safe_target
from .action_guards import snapshot_file,verify_guards
from .workflow_design import source_binding,current_source
from .roadmap_tool_bridge import make_binding,boundary_open,gate
from .mixed_roadmap import require_output

def template(acquisition,project,row):
    root=Path(project).resolve(strict=True)
    args=json.loads(row['args_json'])
    if not row['artifact'] or '{{output}}' not in args:raise ValueError('Recipe lacks exact output')
    dest=safe_target(root,row['artifact'])
    if dest.exists() or dest.is_symlink():raise ValueError('Recipe output already exists')
    if acquisition.script_needs_review(row['id'],root):raise ValueError('Script requires review')
    # Build with a correctly typed placeholder, not an invented existing file.
    fmt=row.get('portable_input_format','')
    placeholder='roadmap-input' if fmt=='extensionless' else 'roadmap-input.'+(fmt or 'input')
    argv=acquisition._build_recipe_command(row,placeholder if '{{input}}' in args else '',allow_future_input=True)
    guards=[snapshot_file(argv[0],kind='stat')]
    if row['script_path']:
        guards.append(snapshot_file(safe_target(root,row['script_path'],must_exist=True)))
    return {'recipe_id':row['id'],'title':row['title'],'tool':row['name'],
            'output':dest.relative_to(root).as_posix(),'args':args,'exe':argv[0],
            'script':row['script_path'],'input_format':fmt,'guards':guards}

def catalog(acquisition,review,mixed):
    if not mixed or not mixed['tasks']:return []
    project=review['project']
    code={s['path'].casefold() for m in review['schedule'] for s in m['steps']}
    result=[]
    for row in acquisition.recipes(project):
        try:
            item=template(acquisition,project,row)
            if item['output'].casefold() not in code:result.append(item)
        except (ValueError,OSError,KeyError,TypeError):continue
    return sorted(result,key=lambda x:x['recipe_id'])

def activate(acquisition,workflows,drafts,conversations,hierarchies,index,jobs,
             run,mixed,task,request,draft_id,*,enabled=False):
    """Return queued workflow ID or None; errors leave exact manual review available."""
    if not enabled or run['state']!='active' or not run.get('recipe_authority'):return None
    authority=json.loads(run['recipe_authority'])
    if not authority or not mixed or mixed['sha']!=run['mixed_sha'] or task not in mixed['tasks']:return None
    if task.get('imports'):return None  # import commands retain their separate exact review
    binding=source_binding(request)
    if not current_source(binding,conversations):raise ValueError('Specification superseded')
    for existing in workflows.roadmap_members(request['id']):
        manifest=json.loads(existing['manifest'])
        if manifest.get('mixed_task')==task:
            if manifest.get('roadmap_draft_id')==draft_id and digest(manifest)==existing['manifest_sha']:
                drafts.mark(draft_id,'approved')
            return None
    draft=drafts.get(draft_id)
    reply=conversations.get(draft_id)
    if (not draft or draft['state']!='review' or not reply or reply['state']!='responded'
        or json.loads(draft['binding'])!=binding or drafts.mixed(draft_id)!=task
        or drafts.recovery(draft_id)):return None
    proposal=json.loads(draft['proposal'])
    if proposal['missing']:return None
    approved={item['recipe_id']:item for item in authority}
    for step in proposal['stages']:
        ident=step['recipe_id']
        if ident not in approved:return None
        now=template(acquisition,request['project'],acquisition._recipe_row(ident,request['project']))
        if now!=approved[ident]:raise ValueError('Reviewed recipe template changed')
        verify_guards(now['guards'])
    manifest=freeze(acquisition,request['project'],proposal['stages'],continuation=True)
    manifest['specification']=binding
    require_output(task,manifest)
    manifest['mixed_task']=task
    if manifest!=json.loads(draft['manifest']):raise ValueError('Reviewed workflow changed')
    obligations={t['output'].casefold() for t in mixed['tasks'] if t!=task}
    if any(s['output'].casefold() in obligations for s in manifest['stages']):
        raise ValueError('Workflow collides with another required artifact')
    link=make_binding(run,request,hierarchies,index,manifest,task['after'])
    if not boundary_open(link,request,run,conversations,hierarchies,index,jobs):return None
    if gate(workflows,request['id'],run['manifest_sha256'],task['after']+1):return None
    manifest['roadmap']=link
    manifest['roadmap_draft_id']=draft_id
    # Explicit user consent came from the displayed exact templates in the
    # roadmap dialog, not from the model. Workflow tick still checks boundary,
    # input/output guards and the dispatch-time memory review.
    ident=workflows.approve(manifest,user_approved=True)
    drafts.mark(draft_id,'approved')
    return ident
