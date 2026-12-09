"""Bounded, explicit read-only Studio artifact inspection; never executes a file."""
from __future__ import annotations
import hashlib
import stat
from pathlib import Path
from .action_guards import confirm_open_file
from .workspace import MAX_READ_BYTES, safe_target, WorkspaceError

PREVIEW_CHARS = 12000
TEXT_SUFFIXES = frozenset({'.txt','.md','.csv','.tsv','.json','.ipynb','.svg','.obj','.gltf'})
RECENT_JOB_LIMIT = 20
MATCH_LIMIT = 5


def inspect_bytes(root, relative):
    target = safe_target(root, relative, must_exist=True)
    first = target.stat()
    if not stat.S_ISREG(first.st_mode):
        raise WorkspaceError('Not a regular file')
    if first.st_size > MAX_READ_BYTES:
        return {'size':first.st_size,'suffix':target.suffix,'sha256':None,'preview':None,
                'note':'File exceeds the existing gaming-safe inspection limit; no contents read.'}
    with target.open('rb') as stream:
        opened=confirm_open_file(target,stream,first,'File changed before inspection',error_type=WorkspaceError)
        data = stream.read(MAX_READ_BYTES+1)
        final=safe_target(root,relative,must_exist=True)
        confirm_open_file(final,stream,first,'File changed during inspection; refresh and inspect again',
                          expected=opened,error_type=WorkspaceError)
    if len(data)>MAX_READ_BYTES or len(data)!=first.st_size:
        raise WorkspaceError('File changed during inspection; refresh and inspect again')
    preview = None
    note = 'Binary or unsupported preview format; no decoding or execution.'
    if target.suffix.casefold() in TEXT_SUFFIXES:
        try:
            decoded = data.decode('utf-8-sig')
        except UnicodeError:
            note = 'Not valid UTF-8; no text preview.'
        else:
            if '\x00' not in decoded:
                # Plain text only, with control characters made visible rather than interpreted.
                preview = ''.join(c if c.isprintable() or c in '\n\t\r' else
                                  '\\x%02x'%ord(c) for c in decoded[:PREVIEW_CHARS])
                note = ('Text preview truncated at 12,000 characters.' if len(decoded)>PREVIEW_CHARS
                        else 'Complete UTF-8 text preview.')
    return {'size':len(data),'suffix':target.suffix,'sha256':hashlib.sha256(data).hexdigest(),
            'preview':preview,'note':note}


def matching_checkpoints(project, relative, digest, jobs, checkpoints):
    """Report exact matching sealed source manifests, not author or test claims."""
    if not digest:return []
    resolved = str(Path(project).resolve(strict=True))
    result = []
    for job in jobs.items(project,limit=RECENT_JOB_LIMIT):
        if job.get('project')!=project or job.get('mode')!='build':continue
        if not any(step.get('path')==relative for step in jobs.steps(job['id'])):continue
        for row in reversed(checkpoints.list(job['id'])):
            if row.get('project')!=resolved or row.get('job_id')!=job['id']:continue
            if row.get('files',{}).get(relative)!=digest:continue
            result.append((job['id'],row['id'],row['reason']))
            if len(result)>=MATCH_LIMIT:return result
    return result
