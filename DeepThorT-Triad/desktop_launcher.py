"""Fail-closed Windows Job-Object supervisor for the desktop application.

Invoked from the GUI-subsystem DeepThorT.exe. Never opens a terminal.
"""
from __future__ import annotations
import ctypes
import os
import sys
import traceback
from pathlib import Path
from contextlib import contextmanager
import errno
from deepthort_local.win_cpu_cap import run_capped,MAX_RAM_PERCENT
from deepthort_local.flight_recorder import record, install_crash_hooks
from deepthort_local.resource_policy import HIGH_RESERVE,DESKTOP_CPU_PERCENT

@contextmanager
def installation_owner(base):
    """Exclusive OS-owned lock for this state directory, including across sessions.

    Do not delete the lock file: kernel ownership, not file existence or a
    saved PID, determines whether the installation is available.
    """
    if os.name!='nt':raise RuntimeError('Windows launcher required')
    import msvcrt
    folder=Path(base).resolve()/'state'
    folder.mkdir(parents=True,exist_ok=True)
    with (folder/'desktop-owner.lock').open('a+b') as handle:
        handle.seek(0)
        try:
            msvcrt.locking(handle.fileno(),msvcrt.LK_NBLCK,1)
        except OSError as error:
            if error.errno not in (errno.EACCES,errno.EAGAIN):raise
            yield False
            return
        try:yield True
        finally:
            handle.seek(0)
            msvcrt.locking(handle.fileno(),msvcrt.LK_UNLCK,1)


if __name__ == '__main__':
    base = Path(__file__).resolve().parent
    install_crash_hooks(base / 'state', 'launcher')
    record(base / 'state','launcher','launcher_started',cpu_cap=DESKTOP_CPU_PERCENT,ram_cap=MAX_RAM_PERCENT)
    def event(message):
        record(base/'state','launcher','resource_profile',detail=message)
    try:
        with installation_owner(base) as owned:
            if not owned:
                record(base/'state','launcher','duplicate_launch_declined')
                result=0
            else:
                result = run_capped([sys.executable, str(base / 'desktop_app.py')],
                                    cwd=str(base), percent=DESKTOP_CPU_PERCENT, ram_percent=MAX_RAM_PERCENT,
                                    free_reserve_percent=HIGH_RESERVE,policy_event=event,
                                    fixed_ram_ceiling=True)
    except BaseException:
        details = traceback.format_exc()
        record(base/'state','launcher','launcher_exception',level='ERROR',stack=details[-12000:])
        try:
            target = base / 'state' / 'launch-error.txt'
            target.parent.mkdir(parents=True,exist_ok=True)
            target.write_text(details,encoding='utf-8')
        except OSError:
            pass
        if os.name=='nt':
            try:
                ctypes.windll.user32.MessageBoxW(0,
                    'DeepThorT could not start within the High-only 40% CPU / 80% RAM-sized commit limits.\n\n'
                    + details[-1250:] + '\n\nDetails: state\\launch-error.txt',
                    'DeepThorT - Startup Error',0x10)
            except Exception:
                pass
        sys.exit(1)
    if result != 0 and os.name == 'nt':
        try:
            ctypes.windll.user32.MessageBoxW(0,
                'DeepThorT desktop exited during startup.\n\n'
                'Check state\\launch-error.txt for any recorded details.\n'
                'The resource caps were not bypassed.',
                'DeepThorT - Desktop stopped', 0x10)
        except Exception:
            pass
    sys.exit(result)
