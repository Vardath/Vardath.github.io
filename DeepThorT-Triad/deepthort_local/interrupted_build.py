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


def completed_stage_lease(graphs,job,steps,step):
    """A closed host lease is evidence; a running or uncertain lease is not."""
    with graphs._db() as db:
        graphs._assert_bound(db,job,steps)
        if db.execute("SELECT 1 FROM leases WHERE job_id=? AND status IN ('running','interrupted')",
                      (job['id'],)).fetchone():
            return False
        row=db.execute("SELECT kind,status FROM leases WHERE job_id=? AND node=? ORDER BY rowid DESC LIMIT 1",
                       (job['id'],f"file:{step['id']}")).fetchone()
        return row in (('write','saved'),('retain','saved'))

def validate_interrupted(job,steps,*,grants,graphs,checkpoints,cycles,enabled):
    if job.get('state')!='paused' or job.get('detail') not in (INTERRUPTED,CLOSED,RESOURCE_WAIT):
        raise RecoveryError('Not a shutdown-interrupted inference candidate')
    if job.get('mode')!='build' or not steps:
        raise RecoveryError('No approved bounded build')
    if cycles.get(job['id']) is not None:
        raise RecoveryError('A test or repair cycle exists; do not infer a safe replay')
    grant=_active(Path(grants),job,steps,enabled)
    graph=graphs.recovery_snapshot(job,steps)
    if graph['state']!='active' or graph['active_action']:
        raise RecoveryError('Task graph is not idle and active')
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
                    and completed_stage_lease(graphs,job,steps,step)):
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
