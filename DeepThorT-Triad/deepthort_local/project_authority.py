"""Explicit, durable authority for reversible operations inside ONE approved build.

A standing preference is not a shell permission. Each grant is bound to an
already approved job and its exact file plan. Existing file hashes are pinned
before the first automatic write. Model text, chat and remote documentation
cannot create grants. SHA receipts detect accidental corruption, not hostile
tampering by software running as the same Windows user.
"""
from __future__ import annotations

import hashlib
import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

from .diagnostic_evidence import read_snapshot, save_snapshot
from .workspace import MAX_READ_BYTES, safe_target

POLICY_SCHEMA = 'deepthort-project-work-policy-v1'
GRANT_SCHEMA = 'deepthort-project-job-grant-v1'
LEGACY_GRANT_DAYS = 30
DENIED_PARTS = frozenset({
    '.git', '.github', '.venv', '.vs', '.idea', '.cache', 'state', 'models',
    'node_modules', 'cache', 'dist', 'build', '__pycache__', 'backups'
})
DENIED_SUFFIXES = frozenset({
    '.exe', '.dll', '.msi', '.msp', '.bat', '.cmd', '.ps1', '.com', '.scr',
    '.sys', '.lnk', '.reg', '.pif', '.vbs', '.vbe', '.wsf', '.hta'
})


class GrantError(ValueError):
    """An unattended action is outside the explicit reviewed job boundary."""


def default_policy() -> dict:
    return {'schema': POLICY_SCHEMA, 'enabled': True, 'revision': 1}


def load_policy(path: Path) -> dict:
    path = Path(path)
    if not path.exists():
        return default_policy()
    row = read_snapshot(path)
    if not isinstance(row, dict) or row.get('schema') != POLICY_SCHEMA or type(row.get('enabled')) is not bool:
        return {**default_policy(), 'enabled': False}
    return {**default_policy(), 'enabled': row['enabled']}


def set_policy(path: Path, enabled: bool) -> dict:
    if type(enabled) is not bool:
        raise GrantError('Project authority setting must be a boolean')
    row = {**default_policy(), 'enabled': enabled}
    if not save_snapshot(Path(path), row):
        raise OSError('Project work setting was not saved')
    return row


def _sha(path: Path) -> str | None:
    if not path.exists():
        return None
    if not path.is_file() or path.is_symlink() or getattr(path.lstat(),'st_file_attributes',0)&0x400:
        raise GrantError('Existing target is not an eligible regular file')
    h = hashlib.sha256()
    with path.open('rb') as stream:
        for block in iter(lambda: stream.read(65536), b''):
            h.update(block)
    return h.hexdigest()


def _safe_auto_path(project: Path, name: str) -> tuple[str, Path]:
    dest = safe_target(project, name)
    rel = dest.relative_to(project).as_posix()
    parts = rel.replace('\\', '/').split('/')
    if any(part.casefold() in DENIED_PARTS or part.startswith('.') for part in parts):
        raise GrantError('Protected/hidden project paths require manual file review')
    if dest.suffix.casefold() in DENIED_SUFFIXES:
        raise GrantError('Executable/install/script launch formats require separate review')
    return rel, dest


def _plan_digest(job: dict, steps: list[dict]) -> str:
    payload = {
        'job_id': job.get('id'), 'approval_key': job.get('approval_key'),
        'project': str(Path(job['project']).resolve(strict=True)),
        'chat_id': job.get('chat_id'),
        'steps': [[s.get('id'), s.get('sequence'), s.get('path'), s.get('description')]
                  for s in steps]
    }
    return hashlib.sha256(json.dumps(payload, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def _seal(row: dict) -> dict:
    clean = {k: v for k, v in row.items() if k != 'record_sha256'}
    return {**clean, 'record_sha256': hashlib.sha256(
        json.dumps(clean, sort_keys=True, ensure_ascii=False).encode()).hexdigest()}


def _read_grant(folder: Path, job_id: int) -> dict | None:
    row = read_snapshot(Path(folder) / f'job-{int(job_id)}.json')
    if not isinstance(row, dict) or row.get('schema') != GRANT_SCHEMA:
        return None
    if row.get('record_sha256') != _seal(row)['record_sha256']:
        return None
    return row


def _write_grant(folder: Path, row: dict) -> None:
    if not save_snapshot(Path(folder) / f"job-{int(row['job_id'])}.json", _seal(row)):
        raise OSError('Job authority was not durably saved')


def issue_grant(folder: Path, job: dict, steps: list[dict], *, source_only=False) -> dict:
    """Called ONLY after the GUI's existing explicit project-plan approval."""
    if type(source_only) is not bool:raise GrantError('Invalid source-only authority setting')
    if job.get('mode') != 'build' or job.get('state') != 'queued':
        raise GrantError('Only a queued, explicitly approved build can receive unattended authority')
    if not isinstance(job.get('id'), int) or not job.get('project') or not job.get('chat_id'):
        raise GrantError('Incomplete job identity')
    if not isinstance(steps, list) or not 1 <= len(steps) <= 24:
        raise GrantError('Unattended grants require 1..24 exact file steps')
    project = Path(job['project']).resolve(strict=True)
    paths, seen = [], set()
    for step in steps:
        relative, target = _safe_auto_path(project, step['path'])
        if relative.casefold() in seen:
            raise GrantError('Duplicate automatic file target')
        seen.add(relative.casefold())
        paths.append({'path': relative, 'step_id': step['id'],
                      'before_sha256': _sha(target), 'written_sha256': None})
    existing = _read_grant(folder, job['id'])
    if existing is not None:
        raise GrantError('A previous grant exists; revoke it instead of renewing silently')
    now = datetime.now(timezone.utc)
    row = {
        'schema': GRANT_SCHEMA, 'job_id': job['id'], 'project': str(project),
        'approval_key': job.get('approval_key'), 'plan_sha256': _plan_digest(job, steps),
        'issued_at': now.isoformat(), 'expires_at': None,
        'active': True, 'revoked_at': None, 'files': paths,
        'events': [{'kind': 'approved_plan', 'at': now.isoformat(), 'count': len(paths)}],
        'assurance': ('chat-approved bounded source writes and backups, no code execution' if source_only
                      else 'approved bounded paths; source hash checks; backups; fixed test profiles'),
        'source_only':source_only,
    }
    _write_grant(folder, row)
    return row


def _active(folder: Path, job: dict, steps: list[dict], enabled: bool) -> dict:
    if not enabled:
        raise GrantError('Unattended project work is disabled')
    if job.get('mode') != 'build':
        raise GrantError('Not an approved build')
    row = _read_grant(folder, job.get('id', 0))
    if not row or row.get('active') is not True or row.get('revoked_at') is not None:
        raise GrantError('No active durable authority for this job')
    if row.get('plan_sha256') != _plan_digest(job, steps):
        raise GrantError('Approved plan or job identity changed')
    if row.get('project') != str(Path(job['project']).resolve(strict=True)):
        raise GrantError('Project folder changed')
    # A build approval is scoped to the exact approved job, not a calendar
    # lease. Legacy records used a mandatory 30-day default, never a user
    # chosen duration. Recognize only that exact legacy shape; respect
    # any other finite expiry and reject malformed records.
    expiry = row.get('expires_at')
    if 'expires_at' not in row:
        raise GrantError('Grant has no valid expiry field')
    try:
        issued = datetime.fromisoformat(row['issued_at'])
        if issued.tzinfo is None:
            raise ValueError('Naive issue time')
        expires = None if expiry is None else datetime.fromisoformat(expiry)
        if expires is not None and expires.tzinfo is None:
            raise ValueError('Naive expiry time')
    except (KeyError, TypeError, ValueError) as exc:
        raise GrantError('Grant has invalid time metadata') from exc
    if (expires is not None and expires != issued + timedelta(days=LEGACY_GRANT_DAYS)
            and datetime.now(timezone.utc) >= expires):
        raise GrantError('Job grant expired')
    if len(row.get('files') or []) != len(steps):
        raise GrantError('Granted file count does not match current plan')
    return row


def inspect_grant(folder: Path, job: dict, steps: list[dict], *, enabled: bool):
    """Recorded grant scope only; never authorize a file, test, or process."""
    ident=job['id']
    if not (Path(folder)/f'job-{int(ident)}.json').exists():
        return None
    row=_read_grant(folder,ident)
    if not row:
        return {'status':'Unreadable / invalid seal','files':[],'expires_at':'','detail':'Stored record unavailable.'}
    if (row.get('job_id')!=ident or row.get('project')!=str(Path(job['project']).resolve(strict=True))
            or row.get('plan_sha256')!=_plan_digest(job,steps)
            or row.get('approval_key')!=job.get('approval_key')):
        return {'status':'Identity mismatch','files':[],'expires_at':'','detail':'Stored record does not match current job.'}
    try:
        _active(folder,job,steps,enabled=True)
        status='Recorded active' if enabled else 'Policy disabled'
        detail='Exact job and plan record match; per-action checks still required.'
    except (GrantError,OSError,ValueError) as exc:
        status='Not currently eligible'
        detail=str(exc)
    expiry=row.get('expires_at','')
    try:
        if expiry is None or datetime.fromisoformat(expiry)==datetime.fromisoformat(row['issued_at'])+timedelta(days=LEGACY_GRANT_DAYS):
            expiry='Until revoked or superseded'
    except (KeyError,TypeError,ValueError):pass
    return {'status':status,'files':row.get('files',[]),'expires_at':expiry,
            'issued_at':row.get('issued_at',''),'plan_sha256':row['plan_sha256'],
            'revoked_at':row.get('revoked_at'),'detail':detail}


def is_source_only(folder,job_id):
    row=_read_grant(folder,job_id)
    return bool(row and row.get('source_only') is True)


def authorize_file(folder: Path, job: dict, steps: list[dict],
                   step: dict, *, enabled: bool) -> dict:
    """Return a checked existing-file hash for apply_approved_file's race guard."""
    row = _active(folder, job, steps, enabled)
    if job.get('state') != 'running' or step.get('state') != 'planned':
        raise GrantError('File stage is no longer awaiting model generation')
    project = Path(job['project']).resolve(strict=True)
    relative, target = _safe_auto_path(project, step['path'])
    matching = [x for x in row['files'] if x.get('path') == relative
                and x.get('step_id') == step.get('id')]
    if len(matching) != 1 or matching[0].get('written_sha256') is not None:
        raise GrantError('File is not an unwritten approved stage')
    before = matching[0]['before_sha256']
    if _sha(target) != before:
        raise GrantError('File changed since the full project plan was approved')
    return {'before_sha256': before, 'path': relative}


def record_file(folder: Path, job: dict, steps: list[dict], step: dict,
                *, enabled: bool) -> dict:
    """Persist evidence of one completed file write, never code correctness."""
    row = _active(folder, job, steps, enabled)
    project = Path(job['project']).resolve(strict=True)
    relative, target = _safe_auto_path(project, step['path'])
    entry = next((x for x in row['files'] if x['path'] == relative
                  and x['step_id'] == step['id']), None)
    if not entry or entry['written_sha256'] is not None:
        raise GrantError('File stage is absent or already recorded')
    sha = _sha(target)
    if not sha:
        raise GrantError('Expected source file was not saved')
    entry['written_sha256'] = sha
    row['events'].append({'kind': 'file_saved_unverified', 'path': relative,
                          'sha256': sha, 'at': datetime.now(timezone.utc).isoformat()})
    _write_grant(folder, row)
    return {'path': relative, 'sha256': sha}


def record_retained_file(folder,job,steps,step,expected_sha,prior_job_id,review_sha,*,enabled):
    """Record a newly authorized unchanged artifact without claiming a write."""
    checked=authorize_file(folder,job,steps,step,enabled=enabled)
    if (not expected_sha or checked['before_sha256']!=expected_sha or
            not isinstance(review_sha,str) or len(review_sha)!=64 or
            type(prior_job_id) is not int or prior_job_id==job['id']):
        raise GrantError('Retention evidence does not match the new approval baseline')
    row=_active(folder,job,steps,enabled)
    project=Path(job['project']).resolve(strict=True)
    rel,target=_safe_auto_path(project,step['path'])
    if _sha(target)!=expected_sha:raise GrantError('Retained source changed during review')
    entry=next(x for x in row['files'] if x['step_id']==step['id'] and x['path']==rel)
    if entry.get('written_sha256') is not None:raise GrantError('Stage already has a source receipt')
    entry['written_sha256']=expected_sha
    row['events'].append({'kind':'file_retained_unverified','path':rel,'sha256':expected_sha,
        'prior_job_id':prior_job_id,'review_sha256':review_sha,'at':datetime.now(timezone.utc).isoformat()})
    _write_grant(folder,row)
    return {'path':rel,'sha256':expected_sha}


def _same_current_python(executable: str) -> bool:
    """Accept the identical interpreter through harmless absolute path spelling.

    Launches can normalize dot components or Windows path case between sessions.
    Both lexical identity and filesystem identity must agree: another symlink,
    copy, hardlink path, PATH lookup or different virtual environment is not
    an approved executable.
    """
    if executable == sys.executable:
        return True
    try:
        if not os.path.isabs(executable) or not os.path.isabs(sys.executable):
            return False
        if os.path.normcase(os.path.normpath(executable)) != os.path.normcase(os.path.normpath(sys.executable)):
            return False
        return os.path.samefile(executable, sys.executable)
    except (OSError, ValueError, TypeError):
        return False


def recognized_test_command(argv: list[str], project: Path) -> bool:
    """Exact bounded profiles already offered by the desktop, no shell recipe."""
    if not isinstance(argv, list) or not argv or any(not isinstance(a, str) for a in argv):
        return False
    project = Path(project).resolve(strict=True)
    if _same_current_python(argv[0]) and argv[1:] in (['-m', 'unittest', 'discover'], ['-m', 'unittest', 'discover', '-v']):
        return True
    if argv == ['npm.cmd' if sys.platform == 'win32' else 'npm', 'test']:
        return True
    if argv == ['dotnet', 'test', '--no-restore']:
        return True
    if (len(argv) == 4 and _same_current_python(argv[0])
        and Path(argv[1]).name == 'engine_acceptance_cli.py'
        and Path(argv[2]).resolve() == project and argv[3] == '--summary'):
        return True
    if len(argv) < 6 or not argv[0] or argv[0].startswith('-'):
        return False
    if argv[1:4] != ['--headless', '--path', str(project)]:
        return False
    if argv[4:] == ['--editor', '--quit']:
        return True
    from .godot_integration import recognized
    if recognized(argv,project):return True
    return (len(argv) == 8 and argv[4:6] == ['-s', 'addons/gut/gut_cmdln.gd']
            and argv[6].startswith('-gdir=res://') and '..' not in argv[6]
            and argv[7] == '-ginclude_subdirs') or (
            len(argv) == 9 and argv[4:6] == ['-s', 'addons/gut/gut_cmdln.gd']
            and argv[6].startswith('-gdir=res://') and '..' not in argv[6]
            and argv[7:] == ['-ginclude_subdirs', '-gexit'])


def authorize_verification_sources(folder: Path, job: dict, steps: list[dict], *, enabled: bool) -> bool:
    row = _active(folder, job, steps, enabled)
    if row.get('source_only'):raise GrantError('Chat source work did not authorize executing project code')
    if job.get('state') != 'waiting_verification' or not steps or any(
            step.get('state') != 'saved' for step in steps):
        raise GrantError('File stages are not all saved and awaiting verification')
    project = Path(job['project']).resolve(strict=True)
    for entry in row['files']:
        target = _safe_auto_path(project, entry['path'])[1]
        if not entry.get('written_sha256') or _sha(target) != entry['written_sha256']:
            raise GrantError('A generated source file changed or lacks saved-file evidence')
    return True


def authorize_test(folder: Path, job: dict, steps: list[dict],
                   argv: list[str], *, enabled: bool) -> bool:
    authorize_verification_sources(folder,job,steps,enabled=enabled)
    if not recognized_test_command(argv,Path(job['project']).resolve(strict=True)):
        raise GrantError('Test command does not match a fixed supported profile')
    return True


def revoke_grant(folder: Path, job_id: int) -> bool:
    row = _read_grant(folder, job_id)
    if row is None or row.get('active') is not True:
        return False
    row['active'] = False
    row['revoked_at'] = datetime.now(timezone.utc).isoformat()
    row['events'].append({'kind': 'revoked', 'at': row['revoked_at']})
    _write_grant(folder, row)
    return True


def authorize_repair(folder: Path, job: dict, steps: list[dict],
                     step: dict, *, enabled: bool) -> dict:
    """Permit one further replacement ONLY of a currently saved approved file.

    This is not a new write capability: its checked baseline is the SHA-256
    captured by the prior approved file write. Changed files fail closed.
    """
    row = _active(folder, job, steps, enabled)
    if row.get('source_only'):raise GrantError('Chat source work did not authorize test-driven repair')
    if job.get('state') != 'running' or step.get('state') != 'saved':
        raise GrantError('Only a running repair for an already saved stage is eligible')
    project = Path(job['project']).resolve(strict=True)
    relative, target = _safe_auto_path(project, step['path'])
    entry = next((x for x in row['files'] if x['path'] == relative
                  and x['step_id'] == step['id']), None)
    if not entry or not entry.get('written_sha256'):
        raise GrantError('No saved-file receipt for this approved repair target')
    # Repair counts are audit information; the development cycle detects repeated failures.
    if _sha(target) != entry['written_sha256']:
        raise GrantError('Approved source changed since the last recorded write')
    return {'path': relative, 'before_sha256': entry['written_sha256']}


def record_repair(folder: Path, job: dict, steps: list[dict],
                  step: dict, *, enabled: bool) -> dict:
    """Advance the exact approved file receipt after an atomic backup/write.

    A crash after file replacement but before receipt persistence blocks
    further automatic work rather than assuming the write was authorized.
    """
    row = _active(folder, job, steps, enabled)
    project = Path(job['project']).resolve(strict=True)
    relative, target = _safe_auto_path(project, step['path'])
    entry = next((x for x in row['files'] if x['path'] == relative
                  and x['step_id'] == step['id']), None)
    if not entry or not entry.get('written_sha256'):
        raise GrantError('No eligible approved source repair receipt')
    current = _sha(target)
    if not current or current == entry['written_sha256']:
        raise GrantError('No changed source file was actually saved')
    entry['written_sha256'] = current
    entry['repairs'] = int(entry.get('repairs') or 0) + 1
    row['events'].append({'kind': 'source_repair_saved_unverified', 'path': relative,
                          'sha256': current, 'at': datetime.now(timezone.utc).isoformat()})
    _write_grant(folder, row)
    return {'path': relative, 'sha256': current, 'repair_count': entry['repairs']}


def authorize_repair_context(folder: Path, job: dict, steps: list[dict], *, enabled: bool) -> bool:
    """Check every saved file receipt before allowing the model to diagnose it.

    This does not itself grant or execute a filesystem change.
    """
    row = _active(folder, job, steps, enabled)
    if job.get('state') != 'waiting_repair' or any(s.get('state') != 'saved' for s in steps):
        raise GrantError('Repair can start only for a complete, saved approved build')
    project = Path(job['project']).resolve(strict=True)
    for entry in row['files']:
        target = _safe_auto_path(project, entry['path'])[1]
        if not entry.get('written_sha256') or _sha(target) != entry['written_sha256']:
            raise GrantError('Approved file was changed outside the development cycle')
    return True
