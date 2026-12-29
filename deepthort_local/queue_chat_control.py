"""Owner-issued chat priority controls. Questions and quoted discussions never actuate."""
import re
from pathlib import Path
from .project_queue import grouped,project_identity,task_progress

def intent(prompt):
    value=prompt.strip()
    if not value or '?' in value or '\n' in value or ';' in value:return None
    if re.fullmatch(r'(?:please )?(?:show|list) (?:me )?(?:my |the )?(?:project and task |queue )?priorities[.!]?',value,re.I):
        return ('list',None,None,None)
    m=re.fullmatch(r'(?:please )?(?:set|change) project "([^"\r\n]+)" priority to ([1-9][0-9]{0,3})[.!]?',value,re.I)
    if m:return ('project',m[1],None,int(m[2]))
    m=re.fullmatch(r'(?:please )?make (?:project )?([\w -]+?) (?:my |the )?(?:highest priority|top priority)[.!]?',value,re.I)
    if m:return ('project',m[1],None,1)
    m=re.fullmatch(r'(?:please )?(?:set|change) project ([\w -]+?) priority to ([1-9][0-9]{0,3})[.!]?',value,re.I)
    if m:return ('project',m[1],None,int(m[2]))
    m=re.fullmatch(r'(?:please )?(?:set|change) task ([1-9][0-9]{0,3}) in project "([^"\r\n]+)" priority to ([1-9][0-9]{0,3})[.!]?',value,re.I)
    if m:return ('task',m[2],int(m[1]),int(m[3]))
    m=re.fullmatch(r'(?:please )?(?:set|change) (?:this|current) (project|task) priority to ([1-9][0-9]{0,3})[.!]?',value,re.I)
    if m:return ('current-'+m[1].lower(),None,None,int(m[2]))
    return None

def project_match(groups,name):
    exact=[p for p in groups if p.casefold()==name.casefold()]
    matches=exact or [p for p in groups if Path(p).name.casefold()==name.casefold()]
    if len(matches)!=1:raise ValueError('Use an exact, unique existing project name or path from the priority list.')
    return matches[0]

def execute(policy,rows,action,current_project,current_chat):
    groups=grouped(rows,policy.snapshot())
    op,name,task_rank,rank=action
    if op=='list':
        if not groups:return 'There are no projects in the active priority queue.'
        lines=['Priority 1 is highest. Projects are ordered first, then tasks within each project.']
        for n,(project,tasks) in enumerate(groups.items(),1):
            lines.append(f'{n}. {project}')
            for i,(_chat,rs) in enumerate(tasks.items(),1):
                lines.append(f'   Task {i}: {task_progress(rs)}')
        return '\n'.join(lines)
    if op.startswith('current-'):
        matches=[p for p in groups if project_identity(p)==project_identity(current_project)]
        if len(matches)!=1:raise ValueError('This chat is not in an active project.')
        project=matches[0]
    else:project=project_match(groups,name)
    if op in ('task','current-task'):
        chats=list(groups[project])
        if op=='current-task':
            if current_chat not in chats:raise ValueError('This chat has no unfinished task in the active queue.')
            chat=current_chat
        else:
            if not 1<=task_rank<=len(chats):raise ValueError('Task number is not in the listed project.')
            chat=chats[task_rank-1]
        policy.set_rank(project,chat,rank=rank,visible=chats)
        label=f'Task in {Path(project).name or project}'
    else:
        policy.set_rank(project,rank=rank,visible=list(groups))
        label=f'Project {Path(project).name or project}'
    return f'{label} is now priority {rank}. Existing holds and approvals are unchanged. Already admitted work may finish safely before the new ordering takes effect.'
