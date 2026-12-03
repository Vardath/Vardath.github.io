"""Reconcile interrupted approved inference without replaying mutations.

The work queue, grant, task graph, latest checkpoint and current workspace
must independently agree. Recovery creates no new permission and runs no code.
"""
from __future__ import annotations
from pathlib import Path

from .project_authority import _active, _safe_auto_path, _sha
from .workspace import WorkspaceError

INTERRUPTED='Interrupted by previous shutdown; resume or cancel'
# Existing desktop graceful-close detail; distinguish from an explicit Stop AI.
CLOSED='Application closed before reply; resume to retry'
RESOURCE_WAIT='Waiting for approved build inference resources'


class RecoveryError(ValueError):
    pass


def completed_stage_lease(graphs,job,steps,step,*,startup_lease=None):
    """A closed host lease is evidence; a running or uncertain lease is not."""
    with graphs._db() as db:
        graphs._assert_bound(db,job,steps)
        unfinished=db.execute("SELECT lease_id,kind,node,status FROM leases WHERE job_id=? AND status IN ('running','interrupted')",
                              (job['id'],)).fetchall()
        if unfinished and (startup_lease is None or unfinished!=[startup_lease]):
            return False
        row=db.execute("SELECT lease_id,kind,node,status FROM leases WHERE job_id=? AND node=? ORDER BY rowid DESC LIMIT 1",
                       (job['id'],f"file:{step['id']}")).fetchone()
        if row and row[1] in ('write','retain') and row[3]=='saved':return True
        return startup_lease is not None and row==startup_lease and row[3]=='running'

def validate_interrupted(job,steps,*,grants,graphs,checkpoints,cycles,enabled,startup_lease=None):
    if job.get('state')!='paused' or job.get('detail') not in (INTERRUPTED,CLOSED,RESOURCE_WAIT):
        raise RecoveryError('Not a shutdown-interrupted inference candidate')
    if job.get('mode')!='build' or not steps:
        raise RecoveryError('No approved bounded build')
    if cycles.get(job['id']) is not None:
        raise RecoveryError('A test or repair cycle exists; do not infer a safe replay')
    grant=_active(Path(grants),job,steps,enabled)
    graph=graphs.recovery_snapshot(job,steps) if startup_lease is None else graphs.status(job['id'])
    expected_action=None if startup_lease is None else {'kind':startup_lease[1],'node':startup_lease[2]}
    if not graph or graph['state']!='active' or graph['active_action']!=expected_action:
        raise RecoveryError('Task graph is not idle and active' if startup_lease is None else
                            'Task graph is not in the expected startup recovery state')
    nodes={node['node']:node for node in graph['nodes']}
    if any(n['state'] in ('needs_attention','invalidated','failed') for n in nodes.values()):
        raise RecoveryError('Graph has uncertain or failed work')
    records=checkpoints.list(job['id'])
    project,paths=checkpoints._verify_binding(job,steps,records)
    latest=records[-1]
    if latest['reason'] not in ('approval_baseline','artifact_saved'):
        raise RecoveryError('Latest checkpoint is not an ordinary approved build checkpoint')
    current={rel:_sha(target) for rel,target in paths}
    if current!=latest['files']:
        raise RecoveryError('Workspace differs from the latest completed source checkpoint')
    entries={x['step_id']:x for x in grant['files']}
    if len(entries)!=len(steps):
        raise RecoveryError('Grant file-stage identity is incomplete')
    planned_seen=False
    reconciled={}
    for step in steps:
        entry=entries.get(step['id'])
        node=nodes.get(f"file:{step['id']}")
        rel,_=_safe_auto_path(project,step['path'])
        if not entry or not node or entry['path']!=rel:
            raise RecoveryError('File-stage identity differs across evidence stores')
        if step['state']=='planned':
            written=entry.get('written_sha256')
            if (written is not None and not planned_seen and latest['reason']=='artifact_saved'
                    and current[rel]==written and node['state']=='saved'
                    and node['evidence_sha256']==written
                    and job['detail'] in (INTERRUPTED,CLOSED)
                    and completed_stage_lease(graphs,job,steps,step,startup_lease=startup_lease)):
                # All durable host receipts preceded the final queue update.
                # Reconcile metadata only; never rewrite the completed file.
                reconciled[step['id']]=written
                continue
            planned_seen=True
            if (written is not None or node['state']!='waiting'
                    or current[rel]!=entry.get('before_sha256')):
                raise RecoveryError('A planned file has uncertain mutation evidence')
        elif step['state']=='saved':
            if planned_seen:
                raise RecoveryError('Saved steps are not an ordered prefix')
            written=entry.get('written_sha256')
            if (not written or current[rel]!=written or node['state']!='saved'
                    or node['evidence_sha256']!=written):
                raise RecoveryError('Saved file evidence is incomplete or inconsistent')
        else:
            raise RecoveryError('File stage needs individual reconciliation')
    result={'job_id':job['id'],'saved':sum(s['state']=='saved' for s in steps)+len(reconciled),
            'planned':sum(s['state']=='planned' for s in steps)-len(reconciled)}
    if reconciled:result['reconciled']=reconciled
    return result


def reconcile_startup_leases(jobs,graphs,checkpoints,cycles,grants,*,enabled):
    """Before ordinary startup interruption, close only proven source writes.

    Do not execute, regenerate, publish or verify anything here. The existing
    queue recovery will project the saved stage after startup.
    """
    if not enabled:return []
    import json
    import sqlite3
    from .agent_contract import canonical_sha
    from .project_assignments import ProjectAssignments,sha
    with graphs._db() as db:
        candidates=db.execute("SELECT job_id,lease_id,kind,node,status FROM leases WHERE status='running' AND kind IN ('write','retain') ORDER BY rowid").fetchall()
    closed=[]
    for ident,*lease in candidates:
        lease=tuple(lease)
        try:
            job=jobs.get(ident)
            if not job or job['state']!='paused' or job['detail'] not in (INTERRUPTED,CLOSED):continue
            steps=jobs.steps(ident)
            receipt=validate_interrupted(job,steps,grants=grants,graphs=graphs,
                checkpoints=checkpoints,cycles=cycles,enabled=True,startup_lease=lease)
            step=next(s for s in steps if f"file:{s['id']}"==lease[2])
            digest=receipt.get('reconciled',{}).get(step['id'])
            if not digest:continue
            promote=None
            with graphs._db() as db:
                graphs._assert_bound(db,job,steps)
                committing=db.execute("SELECT attempt,step_id FROM project_assignments_v43 WHERE job_id=? AND state='committing'",(ident,)).fetchall()
                if lease[1]=='write':
                    # Only the latest assignment for this exact file is eligible.
                    # The candidate must match the host's already persisted
                    # source receipt, not just a proposed/reviewed response.
                    row=db.execute("SELECT attempt,contract,contract_sha,candidate_sha,state FROM project_assignments_v43 WHERE job_id=? AND step_id=? ORDER BY rowid DESC LIMIT 1",(ident,step['id'])).fetchone()
                    if not row:continue
                    attempt,raw,seal,candidate,state=row
                    if state not in ('saved','committing'):continue
                    if committing and committing!=[(attempt,step['id'])]:continue
                    if state=='committing' and committing!=[(attempt,step['id'])]:continue
                    contract=json.loads(raw)
                    plan=db.execute('SELECT plan_sha256 FROM graphs WHERE job_id=?',(ident,)).fetchone()[0]
                    if (canonical_sha(contract)!=seal or candidate!=digest or
                        contract.get('graph_sha256')!=plan or
                        contract.get('job_id')!=ident or contract.get('step_id')!=step['id'] or
                        contract.get('project')!=str(Path(job['project']).resolve()) or
                        contract.get('chat_id')!=job['chat_id'] or
                        contract.get('approval_key')!=job['approval_key'] or
                        contract.get('path')!=step['path'] or
                        contract.get('description_sha256')!=sha(step['description'])):continue
                    grant=_active(Path(grants),job,steps,True)
                    if not any(e.get('kind')=='file_saved_unverified' and e.get('path')==step['path'] and e.get('sha256')==digest for e in grant.get('events',[])):continue
                    if state=='committing':promote=attempt
                else:
                    if committing:continue
                    grant=_active(Path(grants),job,steps,True)
                    if not any(e.get('kind')=='file_retained_unverified' and e.get('path')==step['path'] and e.get('sha256')==digest for e in grant.get('events',[])):continue
            if jobs.get(ident)!=job or jobs.steps(ident)!=steps:continue
            if promote is not None:
                # The same existing saved() validation used on normal writes.
                # A further interruption after this receipt is safe: the next
                # startup recognizes the saved assignment and still-open lease.
                ProjectAssignments(graphs).saved(promote,ident,digest)
            graphs.finish_action(lease[0],ident,'saved')
            closed.append(ident)
        except (ValueError,OSError,KeyError,TypeError,StopIteration,sqlite3.Error):
            continue
    return closed


def resume_interrupted(jobs,graphs,checkpoints,cycles,grants,*,enabled):
    """Resume one confirmed inference; leave uncertain states untouched."""
    if not enabled:return None
    # Scan bounded pages, rather than letting the first 40 unresolved
    # jobs permanently starve later recoverable work. Fence this scan at the
    # initial maximum job identity so concurrent arrivals cannot extend it.
    last=jobs.interrupted_build_ceiling()
    after=0
    while after<last:
        page=jobs.interrupted_builds(after_id=after,through_id=last)
        if not page:break
        for job in page:
            try:
                steps=jobs.steps(job['id'])
                receipt=validate_interrupted(job,steps,grants=grants,
                    graphs=graphs,checkpoints=checkpoints,cycles=cycles,enabled=True)
            except (ValueError,OSError,KeyError,TypeError):
                continue
            if receipt.get('reconciled'):
                changed=jobs.requeue_interrupted_build(job['id'],reconciled=receipt['reconciled'],
                                                       expected_job=job,expected_steps=steps)
            else:
                changed=jobs.requeue_interrupted_build(job['id'])
            if changed:return receipt
        after=page[-1]['id']
    return None
