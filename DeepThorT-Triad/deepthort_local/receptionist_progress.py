"""Read stored evidence for a whole-project status answer without dispatch."""
from .reasoning_council import sha

_SCOPE_MISSING = ('I don’t have a complete approved project roadmap in this chat, '
                  'so I can’t estimate whole-project completion from the current job.')


def _line(value):
    return ' '.join(str(value or '').split())[:160]


def project_reply(ui):
    project = ui._project_key()
    chat = getattr(ui, 'current_chat', None)
    if not chat or not project or project == '(general)':
        return 'Select the project and its chat first; I won’t substitute a different job.'
    conversations = ui.conversations
    last = conversations.latest_project_request(chat, project)
    jobs = ui.jobs
    active_id = getattr(ui, 'active_job', None)
    active = jobs.get(active_id) if active_id is not None else None
    active_detail = ''
    if active and (active.get('project'), active.get('chat_id')) == (project, chat):
        active_detail = (f" Current job #{active['id']} ({active['state']}): "
                         + _line(active.get('detail')))
    if not last or last.get('state') != 'responded':
        return _SCOPE_MISSING + active_detail
    run = ui.roadmap_runs.get(last['id'])
    if (not run or (run['project'],run['chat_id']) != (project,chat)
            or run['state'] not in ('active','blocked','paused','complete')
            or conversations.amendment_supersedes(last['id'],chat,project)):
        return _SCOPE_MISSING + active_detail
    milestones = ui.hierarchies.recorded_progress(last['id'],project,chat,sha(last['prompt']))
    if not milestones:
        return _SCOPE_MISSING + active_detail
    verified = sum(row['state']=='verified' for row in milestones)
    untouched = sum(row['state']=='planned' and row['job_id'] is None for row in milestones)
    reply = (f"Roadmap #{last['id']}: {verified} of {len(milestones)} milestones recorded as "
             f"verified; {untouched} not started. That’s a milestone count, not percent complete.")
    if run['state'] in ('blocked','paused'):
        reply += f" Roadmap is {run['state']}: " + _line(run['detail'])
    for row in milestones:
        if row['state']=='verified' or row['job_id'] is None:
            continue
        job = jobs.get(row['job_id'])
        if not job or (job.get('project'),job.get('chat_id')) != (project,chat):
            continue
        state=job['state']
        if state in ('running','waiting_approval','waiting_verification','waiting_repair',
                     'needs_input','paused','failed','cancelled','queued'):
            reply += f" {_line(row['title'])} ({state}): {_line(job.get('detail'))}"
            if job['id']==active_id:
                active_detail=''
    next_row = next((row for row in milestones if row['state']=='planned' and row['job_id'] is None),None)
    if next_row:
        reply += f" Next unstarted milestone: {_line(next_row['title'])}."
    return reply + active_detail
