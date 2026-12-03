"""Evidence-bound continuations for blocked tool workflows.

A continuation is a new manifest, not a mutation of prior approval. Keep
checked outputs and logs intact; do not delete uncertain partial outputs.
"""
from __future__ import annotations
import hashlib
import json
from pathlib import Path
from .workspace import safe_target
from .tool_workflows import digest


def _local_snapshot(workflows,run,manifest,depth):
    """Recheck one immutable ancestor, independently of its parent."""
    ident=run['id']
    rows=workflows.stages(ident)
    stages=manifest['stages']
    if len(rows)!=len(stages):raise ValueError('Workflow stages changed')
    prefix=[]
    remaining=[]
    failure=None
    for ordinal,(stage,row) in enumerate(zip(stages,rows),1):
        if row['ordinal']!=ordinal:raise ValueError('Stage order changed')
        if row['state']=='checked':
            if remaining:raise ValueError('Checked stage after an incomplete stage')
            receipt=workflows._check_receipt(run['project'],stage,row)
            prefix.append({'ordinal':ordinal,'output':stage['output'],'receipt':receipt})
        else:
            remaining.append({'ordinal':ordinal,'title':stage['title'],'tool':stage['tool'],
                              'input':stage['input'],'output':stage['output']})
            if failure is None:
                action=workflows.janus.action(row['action_id']) if row['action_id'] else None
                if action and action['status'] in ('approved','running'):
                    raise ValueError('Wait for the previous action to terminate')
                failure={'ordinal':ordinal,'detail':run['detail'],'status':action['status'] if action else 'not_dispatched',
                         'returncode':action.get('returncode') if action else None}
                if action and action.get('output_file'):
                    log=Path(action['output_file'])
                    if log.is_file() and not log.is_symlink() and log.stat().st_size<=8_000_000:
                        data=log.read_bytes()
                        failure['log_sha256']=hashlib.sha256(data).hexdigest()
                        # Bounded diagnostic excerpt, never executable instructions.
                        failure['log_tail']=data[-1800:].decode('utf-8',errors='replace')
                target=safe_target(run['project'],stage['output'])
                if row['state']=='rejected':
                    from .artifact_rejection import rejection
                    rejected=rejection(workflows,ident)
                    if not rejected or not rejected['archived']:
                        raise ValueError('Review and preserve rejected artifact before recovery')
                    failure['rejected_artifact']=rejected
                    # The successor may now produce the required path; the
                    # immutable rejected bytes remain separately verifiable.
                    failure['partial_output_present']=False
                else:failure['partial_output_present']=target.exists() or target.is_symlink()
    if failure is None:raise ValueError('No incomplete workflow stage')
    return {'workflow_id':ident,'manifest_sha':run['manifest_sha'],
            'depth':depth,
            'specification':manifest.get('specification'),'prefix':prefix,
            'remaining':remaining,'failure':failure}


def _binding_identity(binding):
    if (not isinstance(binding,dict) or type(binding.get('workflow_id')) is not int
        or binding['workflow_id']<1 or type(binding.get('depth')) is not int or binding['depth']<1):
        raise ValueError('Invalid recovery binding')
    return binding['workflow_id'],binding['depth']


def _ancestry(workflows,ident,project,expected=None):
    """Walk earlier immutable workflow IDs, with no recursion or depth quota.

    Each edge binds the exact parent snapshot. Strictly decreasing IDs and
    exact depth progression reject cycles, skipped ancestors and forged depth.
    """
    while True:
        run=workflows.get(ident)
        if not run or run['state']!='blocked' or run['project']!=project:
            raise ValueError('Recovery ancestor is not a blocked workflow in this project')
        manifest=json.loads(run['manifest'])
        if digest(manifest)!=run['manifest_sha'] or manifest['project']!=project:
            raise ValueError('Original workflow manifest changed')
        inherited=manifest.get('recovery')
        parent=None
        depth=1
        if inherited is not None:
            parent,parent_depth=_binding_identity(inherited)
            if parent>=ident:raise ValueError('Recovery ancestry is cyclic or out of order')
            depth=parent_depth+1
        current=_local_snapshot(workflows,run,manifest,depth)
        if expected is not None and current!=expected:
            raise ValueError('Recovery evidence changed; replan instead of replaying')
        yield current,manifest
        if parent is None:return
        ident,expected=parent,inherited


def _failure_identity(snapshot,manifest):
    """Compare exact failed operation and observed outcome, not attempt count."""
    failure=snapshot['failure']
    if failure['status']!='failed' or type(failure['returncode']) is not int:
        return None
    stage=manifest['stages'][failure['ordinal']-1]
    # Recipe labels and IDs are not evidence of a changed operation.
    return digest({'argv':stage['argv'],'guards':stage['guards'],
                   'input':stage['input'],'output':stage['output'],
                   'returncode':failure['returncode'],
                   'log_sha256':failure.get('log_sha256'),
                   'partial_output_present':failure['partial_output_present']})


def _checked_chain(workflows,ident,project,expected=None,*,require_progress=False):
    newest=None
    failure=None
    compare=False
    repeated=False
    for snapshot,manifest in _ancestry(workflows,ident,project,expected):
        if newest is None:
            newest=snapshot
            if require_progress and not snapshot['prefix']:
                failure=_failure_identity(snapshot,manifest)
                compare=failure is not None
        elif compare:
            if _failure_identity(snapshot,manifest)==failure:repeated=True
            # An accepted new stage is a real progress boundary.
            if snapshot['prefix']:compare=False
    if repeated:
        raise ValueError('Same failed operation and evidence repeated without a new checked stage; investigate a different approach')
    return newest


def recovery_snapshot(workflows,ident):
    run=workflows.get(ident)
    if not run:raise ValueError('Missing recovery workflow')
    return _checked_chain(workflows,ident,run['project'],require_progress=True)


def verify_recovery(workflows,binding,project,*,require_progress=False):
    ident,_=_binding_identity(binding)
    _checked_chain(workflows,ident,project,binding,require_progress=require_progress)
    return True


def next_recovery(workflows,conversations,drafts,project):
    """Find one unattempted blocked spec-bound workflow with valid evidence."""
    from .workflow_design import current_source
    for run in workflows.blocked_recovery_candidates(project):
        try:
            if drafts.recovery_seen(run['id']):continue
            snapshot=recovery_snapshot(workflows,run['id'])
            binding=snapshot['specification']
            if not binding or not current_source(binding,conversations):continue
            return snapshot
        except (ValueError,OSError,KeyError,TypeError):continue
    return None
