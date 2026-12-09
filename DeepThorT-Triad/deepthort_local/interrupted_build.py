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


def validate_saved_repair(job,steps,*,grants,graphs,checkpoints,cycles,enabled):
    """Only a completed repair and its exact receipts permit a new retest."""
    from .project_authority import _plan_digest,authorize_verification_sources
    if job.get('state')!='paused' or job.get('detail') not in (INTERRUPTED,CLOSED):
        raise RecoveryError('Not a shutdown-interrupted repair')
    cycle=cycles.get(job['id'])
    project=Path(job['project']).resolve(strict=True)
    if (not cycle or cycle['phase']!='repair_saved' or
            cycle['plan_sha256']!=_plan_digest(job,steps) or cycle['project']!=str(project)):
        raise RecoveryError('No completed repair cycle bound to this plan')
    grant=_active(Path(grants),job,steps,enabled)
    authorize_verification_sources(Path(grants),dict(job,state='waiting_verification'),steps,enabled=enabled)
    records=checkpoints.list(job['id'])
    _,paths=checkpoints._verify_binding(job,steps,records)
    current={rel:_sha(target) for rel,target in paths}
    latest=records[-1]
    path=cycle['last_changed_path'];digest=cycle['last_source_sha256']
    if (latest['reason']!='repair_saved' or current!=latest['files'] or
            not digest or current.get(path)!=digest or
            not any(e.get('kind')=='source_repair_saved_unverified' and
                    e.get('path')==path and e.get('sha256')==digest for e in grant.get('events',[]))):
        raise RecoveryError('Repair checkpoint and current source disagree')
    graph=graphs.status(job['id'])
    if not graph or graph['state']!='active':raise RecoveryError('No active approved graph')
    nodes={n['node']:n for n in graph['nodes']}
    for step in steps:
        n=nodes.get(f"file:{step['id']}")
        if not n or n['state']!='saved' or n['evidence_sha256']!=current.get(step['path']):
            raise RecoveryError('Repair graph source evidence differs')
    if any(nodes.get(key,{}).get('state')!='waiting' for key in ('verify','evidence')):
        raise RecoveryError('Repair must await fresh verification')
    with graphs._db() as db:
        graphs._assert_bound(db,job,steps)
        lease=db.execute("SELECT lease_id,kind,node,status FROM leases WHERE job_id=? ORDER BY rowid DESC LIMIT 1",(job['id'],)).fetchone()
        if not lease or lease[1:3]!=('repair','verify') or lease[3] not in ('running','saved'):
            raise RecoveryError('No matching completed repair lease')
        unfinished=db.execute("SELECT lease_id,kind,node,status FROM leases WHERE job_id=? AND status IN ('running','interrupted')",(job['id'],)).fetchall()
        if unfinished!=( [lease] if lease[3]=='running' else []):
            raise RecoveryError('Another operation is uncertain')
    return cycle,lease


def validate_completed_test(job,steps,*,grants,graphs,checkpoints,cycles,enabled):
    """Require the exact completed host test, not a mere passing status."""
    import hashlib
    import json
    from .project_authority import _plan_digest,authorize_verification_sources
    if job.get('mode')!='build' or job.get('state')!='paused' or job.get('detail') not in (INTERRUPTED,CLOSED):
        raise RecoveryError('Not a shutdown-interrupted verification')
    cycle=cycles.get(job['id'])
    project=Path(job['project']).resolve(strict=True)
    if (not cycle or cycle['phase'] not in ('testing','verified') or
            cycle['plan_sha256']!=_plan_digest(job,steps) or cycle['project']!=str(project) or
            (cycle['phase']=='verified' and cycle['last_exit']!=0)):
        raise RecoveryError('No matching completed or interrupted test cycle')
    authorize_verification_sources(Path(grants),dict(job,state='waiting_verification'),steps,enabled=enabled)
    receipt=graphs.accepted_test_receipt(job,steps)
    if not receipt:raise RecoveryError('No current accepted test receipt')
    records=checkpoints.list(job['id'])
    _,paths=checkpoints._verify_binding(job,steps,records)
    current={rel:_sha(target) for rel,target in paths}
    if (records[-1]['reason'] not in ('artifact_saved','repair_saved','manual_review_save') or
            current!=records[-1]['files'] or current!=receipt['snapshot']['files']):
        raise RecoveryError('Test and source checkpoint disagree')
    command_sha=hashlib.sha256(json.dumps(receipt['argv']).encode()).hexdigest()
    source_sha=hashlib.sha256(json.dumps(
        [(s['path'],current[s['path']]) for s in steps],sort_keys=True).encode()).hexdigest()
    with cycles._db() as db:
        source=db.execute('SELECT source_sha FROM cycle_test_sources WHERE job_id=?',(job['id'],)).fetchone()
    if cycle['command_sha256']!=command_sha or source!=(source_sha,):
        raise RecoveryError('Test attempt source or command identity changed')
    return cycle,receipt


def reconcile_startup_leases(jobs,graphs,checkpoints,cycles,grants,*,enabled):
    """Before ordinary startup interruption, reconcile proven source and test receipts.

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
    # Repair_saved is recorded only after the grant, graph and checkpoint
    # receipts. Close a still-open repair lease before generic interruption.
    with graphs._db() as db:
        repair_ids=[r[0] for r in db.execute("SELECT DISTINCT job_id FROM leases WHERE status='running' AND kind='repair'")]
    for ident in repair_ids:
        try:
            job=jobs.get(ident)
            if not job:continue
            steps=jobs.steps(ident)
            cycle,lease=validate_saved_repair(job,steps,grants=grants,graphs=graphs,
                checkpoints=checkpoints,cycles=cycles,enabled=True)
            if lease[3]!='running' or jobs.get(ident)!=job or jobs.steps(ident)!=steps or cycles.get(ident)!=cycle:continue
            graphs.finish_action(lease[0],ident,'saved')
            closed.append(ident)
        except (ValueError,OSError,KeyError,TypeError,sqlite3.Error):continue
    # A successful graph receipt can precede the cycle outcome on disk.
    # Restore only historical test evidence before generic cycle interruption;
    # leave queue completion to ordinary admission and amendment checks.
    last=jobs.interrupted_build_ceiling()
    after=0
    while after<last:
        page=jobs.interrupted_builds(after_id=after,through_id=last)
        if not page:break
        for job in page:
            try:
                cycle=cycles.get(job['id'])
                if not cycle or cycle['phase']!='testing':continue
                steps=jobs.steps(job['id'])
                cycle,receipt=validate_completed_test(job,steps,grants=grants,graphs=graphs,
                    checkpoints=checkpoints,cycles=cycles,enabled=True)
                if jobs.get(job['id'])!=job or jobs.steps(job['id'])!=steps or cycles.get(job['id'])!=cycle:continue
                cycles.finish_test(job['id'],0,True,[],reason='Recovered exact accepted host verification receipt '+receipt['lease'])
            except (ValueError,OSError,KeyError,TypeError,sqlite3.Error):continue
        after=page[-1]['id']
    return closed


def resume_interrupted(jobs,graphs,checkpoints,cycles,grants,*,enabled,can_complete=None,owner_choice=None):
    """Resume one confirmed inference; leave uncertain or held work untouched.

    The existing desktop admission predicate also covers amendments and
    project/task holds. Shutdown-held jobs also require an exact owner choice.
    Resource-only deferrals may still recover as before.
    """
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
                if owner_choice is not None and job['id']!=owner_choice:continue
                if jobs.restart_choice_pending(job['id']) and job['id']!=owner_choice:continue
                if can_complete is not None and not can_complete(job):continue
                steps=jobs.steps(job['id'])
                cycle=cycles.get(job['id'])
                if cycle and cycle['phase']=='verified':
                    if can_complete is None or not can_complete(job):continue
                    cycle,accepted=validate_completed_test(job,steps,grants=grants,graphs=graphs,
                        checkpoints=checkpoints,cycles=cycles,enabled=True)
                    if cycles.get(job['id'])==cycle and can_complete(job):
                        if jobs.restore_verified_after_shutdown(job,steps,accepted['snapshot']):
                            return {'job_id':job['id'],'saved':len(steps),'planned':0,'verified':True}
                    continue
                if cycle and cycle['phase']=='repair_saved':
                    cycle,lease=validate_saved_repair(job,steps,grants=grants,graphs=graphs,
                        checkpoints=checkpoints,cycles=cycles,enabled=True)
                    if (lease[3]=='saved' and cycles.get(job['id'])==cycle
                            and (can_complete is None or can_complete(job))):
                        if jobs.restore_retest_after_shutdown(job,steps):
                            return {'job_id':job['id'],'saved':len(steps),'planned':0,'retest':True}
                    continue
                receipt=validate_interrupted(job,steps,grants=grants,
                    graphs=graphs,checkpoints=checkpoints,cycles=cycles,enabled=True)
            except (ValueError,OSError,KeyError,TypeError):
                continue
            if can_complete is not None and not can_complete(job):continue
            changed=jobs.requeue_interrupted_build(job['id'],reconciled=receipt.get('reconciled'),
                                                   expected_job=job,expected_steps=steps)
            if changed:return receipt
        after=page[-1]['id']
    return None
