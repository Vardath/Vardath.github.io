"""Resource and transient database recovery for the local desktop processes."""
import sqlite3

GIB = 1024**3


def db_busy(error):
    code = getattr(error, 'sqlite_errorcode', None)
    return isinstance(error, sqlite3.OperationalError) and (
        (code is not None and code & 255 in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED))
        or str(error).lower() in ('database is locked', 'database table is locked',
                                 'database schema is locked', 'database is busy'))


class PressureHold:
    """After a RAM stop, wait for sustained headroom before one auto-relaunch."""
    def __init__(self):
        self.pid = None
        self.threshold = None
        self.since = None
        self.auto_used = False

    def stop(self, pid, total, launch_available):
        self.pid = pid
        floor = max(3*GIB, total//10)
        self.threshold = max(floor + 9*GIB, (launch_available or 0) + GIB)
        self.since = None

    def automatic_allowed(self, sample, now):
        if self.threshold is None or self.auto_used:
            return False
        if not sample or sample[1] < self.threshold:
            self.since = None
            return False
        if self.since is None:
            self.since = now
        return now - self.since >= 20

    def launched(self, automatic):
        if automatic and self.threshold is not None:
            self.auto_used = True
        elif not automatic:
            self.auto_used = False
        self.pid = self.threshold = self.since = None

    def message(self, sample):
        free = f'{sample[1]/GIB:.2f} GiB available; ' if sample else ''
        next_step = ('press Start AI after freeing RAM' if self.auto_used else
                     'one automatic restart after 20 seconds of stable headroom')
        return (f'AI paused to protect Windows memory. {free}Recovery target: '
                f'{self.threshold/GIB:.2f} GiB; {next_step}. Queued requests are preserved.')
