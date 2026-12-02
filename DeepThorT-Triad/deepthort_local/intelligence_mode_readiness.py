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
def _file_guard(path,*,shared=False,wait=False):
    """Stable OS-owned byte lock; no marker contents or PID guessing."""
    import os
    path.parent.mkdir(parents=True,exist_ok=True)
    with path.open('a+b') as handle:
        if os.name=='nt':
            import ctypes
            import msvcrt
            from ctypes import wintypes
            class Overlapped(ctypes.Structure):
                _fields_=[('Internal',ctypes.c_size_t),('InternalHigh',ctypes.c_size_t),
                          ('Offset',wintypes.DWORD),('OffsetHigh',wintypes.DWORD),
                          ('hEvent',wintypes.HANDLE)]
            kernel=ctypes.WinDLL('kernel32',use_last_error=True)
            lock=kernel.LockFileEx
            unlock=kernel.UnlockFileEx
            lock.argtypes=[wintypes.HANDLE,wintypes.DWORD,wintypes.DWORD,wintypes.DWORD,wintypes.DWORD,ctypes.POINTER(Overlapped)]
            unlock.argtypes=[wintypes.HANDLE,wintypes.DWORD,wintypes.DWORD,wintypes.DWORD,ctypes.POINTER(Overlapped)]
            lock.restype=unlock.restype=wintypes.BOOL
            native=msvcrt.get_osfhandle(handle.fileno())
            offset=Overlapped()
            flags=(0 if shared else 2)|(0 if wait else 1)
            if not lock(native,flags,0,1,0,ctypes.byref(offset)):
                code=ctypes.get_last_error()
                if code in (32,33):raise RuntimeError('Native dependency operation busy; retry after installation or verification')
                raise ctypes.WinError(code)
            try:yield
            finally:
                if not unlock(native,0,1,0,ctypes.byref(offset)):
                    raise ctypes.WinError(ctypes.get_last_error())
        else:
            import fcntl
            flags=(fcntl.LOCK_SH if shared else fcntl.LOCK_EX)|(0 if wait else fcntl.LOCK_NB)
            try:fcntl.flock(handle.fileno(),flags)
            except BlockingIOError as error:raise RuntimeError('Native dependency operation busy; retry after installation or verification') from error
            try:yield
            finally:fcntl.flock(handle.fileno(),fcntl.LOCK_UN)

def installation_guard(root):
    """Exclusive runtime mutation; readers and other installers cannot enter."""
    return _file_guard(Path(root)/'runtime'/'intelligence-operation.lock')

def runtime_read_guard(root):
    """Allow concurrent readers but exclude private runtime mutation."""
    return _file_guard(Path(root)/'runtime'/'intelligence-operation.lock',shared=True)

def mode_refresh_guard(root,mode):
    """Serialize readiness refresh for only one mode, within a runtime read lease.

    Waiting is bounded by the existing supervised child execution timeout.
    Stable lock files are separate from readiness records.
    """
    if mode not in ROOTS:raise ValueError('Unknown independent operation')
    return _file_guard(Path(root)/'runtime'/'intelligence-mode-locks'/(mode[2:]+'.lock'),wait=True)
