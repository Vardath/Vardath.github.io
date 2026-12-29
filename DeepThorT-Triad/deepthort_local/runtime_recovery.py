"""Resource and transient database recovery for the local desktop processes."""
import sqlite3

def db_busy(error):
    code = getattr(error, 'sqlite_errorcode', None)
    return isinstance(error, sqlite3.OperationalError) and (
        (code is not None and code & 255 in (sqlite3.SQLITE_BUSY, sqlite3.SQLITE_LOCKED))
        or str(error).lower() in ('database is locked', 'database table is locked',
                                 'database schema is locked', 'database is busy'))

