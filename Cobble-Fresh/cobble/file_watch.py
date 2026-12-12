"""Owner-selected local file changes; no external service or model is queried."""
from hashlib import sha256
import os
from pathlib import Path
import re
import stat

MONITOR=re.compile(r'(?i)(?:please )?(?:tell|notify) me when ["\']?([\w .()/-]{1,160}?)["\']? changes[.!]?')
STOP=re.compile(r'(?i)(?:please )?stop watching ["\']?([\w .()/-]{1,160}?)["\']?[.!]?')


class FileWatcher:
    def __init__(self,store,project,chat,workspace):
        self.store,self.project,self.chat=store,project,chat
        self.workspace=Path(workspace).resolve(strict=True)
        with store.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS local_file_watch ('
                       'id INTEGER PRIMARY KEY,project TEXT NOT NULL,chat TEXT NOT NULL,'
                       'path TEXT NOT NULL,probe TEXT NOT NULL,identity TEXT NOT NULL,'
                       'checked INTEGER NOT NULL DEFAULT 0,enabled INTEGER NOT NULL DEFAULT 1,'
                       'UNIQUE(project,chat,path))')

    def scoped(self,name):
        relative=Path(name)
        if relative.is_absolute() or not relative.parts or '..' in relative.parts:
            raise ValueError('The watch target must be a named file inside the selected project')
        path=self.workspace/relative
        for parent in (path,*path.parents):
            if parent==self.workspace:
                break
            if parent.is_symlink():
                raise ValueError('Watch paths cannot follow symbolic links')
        if not path.resolve().is_relative_to(self.workspace):
            raise ValueError('Watch path escaped its project')
        return path

    def sample(self,path,known=None):
        try:
            meta=path.stat()
        except FileNotFoundError:
            return 'missing','missing'
        if not stat.S_ISREG(meta.st_mode):
            raise ValueError('The selected watch target is not a regular file')
        probe=':'.join(map(str,(meta.st_dev,meta.st_ino,meta.st_size,meta.st_mtime_ns,meta.st_ctime_ns)))
        if known and probe==known['probe']:
            return probe,known['identity']
        if meta.st_size>32*1024*1024:
            raise ValueError('Content verification currently supports files up to 32 MiB')
        result=sha256()
        with path.open('rb') as f:
            while block:=f.read(1024*1024):
                result.update(block)
            actual=os.fstat(f.fileno())
        if (meta.st_dev,meta.st_ino,meta.st_size,meta.st_mtime_ns,meta.st_ctime_ns)!=(
                actual.st_dev,actual.st_ino,actual.st_size,actual.st_mtime_ns,actual.st_ctime_ns):
            raise ValueError('The watched file changed while sampled; it will be rechecked')
        return probe,result.hexdigest()

    def enqueue(self,message):
        action=MONITOR.fullmatch(message.strip()) or STOP.fullmatch(message.strip())
        if not action:
            return None
        name=action[1].strip()
        try:
            file=self.scoped(name)
            name=file.relative_to(self.workspace).as_posix()
            if STOP.fullmatch(message.strip()):
                with self.store.db() as db:
                    db.execute('UPDATE local_file_watch SET enabled=0 WHERE project=? AND chat=? AND path=?',
                               (self.project,self.chat,name))
                return f'No further changes to {name} will be reported here.'
            probe,identity=self.sample(file)
        except (OSError,ValueError) as error:
            return f'No file watch was created: {error}.'
        with self.store.db() as db:
            db.execute('INSERT INTO local_file_watch(project,chat,path,probe,identity) VALUES (?,?,?,?,?) '
                       'ON CONFLICT(project,chat,path) DO UPDATE SET probe=excluded.probe,identity=excluded.identity,enabled=1',
                       (self.project,self.chat,name,probe,identity))
        return f'I’ll check {name} for content changes while Cobble is open.'

    def check(self,limit=24):
        with self.store.db() as db:
            rows=db.execute('SELECT * FROM local_file_watch WHERE project=? AND chat=? AND enabled=1 ORDER BY checked,id LIMIT ?',
                            (self.project,self.chat,limit)).fetchall()
        output=[]
        for row in rows:
            try:
                probe,digest=self.sample(self.scoped(row['path']),row)
            except (OSError,ValueError):
                # Rotate even an unavailable target. Otherwise a full batch
                # of unavailable paths permanently starves later watches.
                # Preserve the last verified identity so a successful retry
                # can still report any actual content change.
                probe=digest=None
            with self.store.db() as db:
                db.execute('BEGIN IMMEDIATE')
                current=db.execute('SELECT * FROM local_file_watch WHERE id=? AND enabled=1',(row['id'],)).fetchone()
                if (current is None or current['probe']!=row['probe'] or current['identity']!=row['identity']
                        or current['checked']!=row['checked']):
                    continue
                streak=db.execute('SELECT COALESCE(MAX(checked),0)+1 FROM local_file_watch WHERE project=? AND chat=?',
                                  (self.project,self.chat)).fetchone()[0]
                if probe is None:
                    db.execute('UPDATE local_file_watch SET checked=? WHERE id=?',(streak,row['id']))
                    continue
                db.execute('UPDATE local_file_watch SET probe=?,identity=?,checked=? WHERE id=?',(probe,digest,streak,row['id']))
                if current['identity']!=digest:
                    text=(f"File no longer exists: {row['path']}." if digest=='missing'
                          else f"File content changed: {row['path']}.")
                    db.execute("INSERT INTO chats(project,chat,request,response,state) VALUES (?,?,?,?,'answered')",
                               (self.project,self.chat,'Local file monitor',text))
                    output.append(text)
        return tuple(output)
