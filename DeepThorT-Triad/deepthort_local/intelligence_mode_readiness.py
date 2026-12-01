"""Refresh an individual native operation receipt in the private interpreter.

Only fixed, already registered fixtures run here. No network, project code
execution, model calls or package installation. Caller retains resource cap.
"""
from pathlib import Path
from .intelligence_mode_identity import ROOTS,scoped_identity
from .intelligence_mode_fixtures import run_fixture
from .intelligence_mode_receipts import binding,receipt,matches,load,publish,receipt_path

def observe(root,mode):
    root=Path(root)
    manifest=(root/'requirements-intelligence.txt').read_text('utf-8')
    identity=scoped_identity(mode,manifest)
    if identity['status']!='metadata_consistent':
        raise ValueError('Inconsistent scoped dependencies: '+str(identity.get('issues',[])))
    return binding(root,mode,identity)

def ensure(root,mode,*,force=False,observe_identity=None,fixture=None):
    """Reuse matching evidence, or verify and atomically publish just this mode.

    A previous receipt cannot make missing/incompatible dependencies ready.
    Every refresh checks identity before and after the native fixture.
    """
    if mode not in ROOTS:raise ValueError('Unknown independent operation')
    root=Path(root).resolve()
    observe_identity=observe_identity or observe
    fixture=fixture or run_fixture
    try:
        before=observe_identity(root,mode)
    except (OSError,ValueError,RuntimeError):
        receipt_path(root,mode).unlink(missing_ok=True)
        raise
    existing=load(root,mode)
    if not force and matches(existing,before):
        return {'mode':mode,'status':'ready','evidence':'reused_verified_fixture'}
    # Failed refresh must not leave a matching earlier receipt authorizing
    # this mode. Invalidation never touches a different operation's record.
    receipt_path(root,mode).unlink(missing_ok=True)
    evidence=fixture(mode)
    after=observe_identity(root,mode)
    record=receipt(before,after,evidence)
    publish(root,mode,record,after)
    return {'mode':mode,'status':'ready','evidence':'new_verified_fixture'}

from contextlib import contextmanager

@contextmanager
def installation_guard(root):
    """Serialize a fallback native operation against dependency installation.

    OS-owned lock releases on process exit, including cancellation/crash.
    The lock file is never removed, avoiding split lock identities.
    """
    import os
    path=Path(root)/'runtime'/'intelligence-operation.lock'
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('a+b') as handle:
        # Windows byte-range locks may cover bytes beyond EOF. No data
        # needs to be read or written: a competing handle would otherwise
        # hit PermissionError before the nonblocking lock attempt.
        handle.seek(0)
        if os.name=='nt':
            import msvcrt
            try:msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
            except OSError as error:raise RuntimeError('Native dependency operation busy; retry after installation or verification') from error
            try:yield
            finally:
                handle.seek(0);msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)
        else:
            import fcntl
            try:fcntl.flock(handle.fileno(),fcntl.LOCK_EX|fcntl.LOCK_NB)
            except OSError as error:raise RuntimeError('Native dependency operation busy; retry after installation or verification') from error
            try:yield
            finally:fcntl.flock(handle.fileno(),fcntl.LOCK_UN)
