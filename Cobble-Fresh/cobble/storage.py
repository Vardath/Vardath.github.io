"""Cleanup only of identity-checked, application-owned disposable folders."""
import json
from pathlib import Path
import re
import shutil
from uuid import uuid4

NAME=re.compile(r'[A-Za-z0-9][A-Za-z0-9_-]{0,64}')
DELETE=re.compile(r'(?i)(?:please )?delete (?:the )?(?:unused )?disposable folder ["\']?'
                  r'([A-Za-z0-9][A-Za-z0-9_-]{0,64})["\']? if (?:it is|it\x27s) unused[.!]?')


def link(path):
    return path.is_symlink() or getattr(path,'is_junction',lambda:False)()


class DisposableStorage:
    def __init__(self,store,project,workspace):
        self.store,self.project=store,project
        self.workspace=Path(workspace).resolve(strict=True)
        self.root=self.workspace/'.cobble-disposable'
        with store.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS disposable_storage ('
                       'project TEXT NOT NULL,name TEXT NOT NULL,tag TEXT NOT NULL,'
                       'device INTEGER NOT NULL,inode INTEGER NOT NULL,state TEXT NOT NULL,'
                       'PRIMARY KEY(project,name))')

    def owned_root(self,create=False):
        if link(self.root) or (self.root.exists() and not self.root.is_dir()):
            raise ValueError('Disposable storage root is not an ordinary directory')
        if create:
            self.root.mkdir(exist_ok=True)
        return self.root

    def create(self,name):
        if not isinstance(name,str) or not NAME.fullmatch(name):
            raise ValueError('Choose a simple application cache name')
        root=self.owned_root(create=True)
        path=root/name
        with self.store.db() as db:
            db.execute('BEGIN IMMEDIATE')
            previous=db.execute('SELECT state FROM disposable_storage WHERE project=? AND name=?',
                                (self.project,name)).fetchone()
            if previous and previous['state']!='deleted':
                raise ValueError('This application folder is already registered')
            path.mkdir()
            tag=uuid4().hex
            try:
                with (path/'.cobble-folder.json').open('x') as f:
                    json.dump({'tag':tag,'name':name},f)
                meta=path.stat()
                db.execute("INSERT OR REPLACE INTO disposable_storage VALUES(?,?,?,?,?,'active')",
                           (self.project,name,tag,meta.st_dev,meta.st_ino))
            except BaseException:
                # Never recursively remove data on a failed registration.
                raise
        return path

    def mark_unused(self,name):
        with self.store.db() as db:
            result=db.execute("UPDATE disposable_storage SET state='unused' "
                              "WHERE project=? AND name=? AND state='active'",(self.project,name))
            if result.rowcount!=1:
                raise ValueError('An unregistered folder cannot be marked disposable')

    def delete_if_unused(self,name):
        moved=None
        with self.store.db() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute('SELECT * FROM disposable_storage WHERE project=? AND name=?',
                           (self.project,name)).fetchone()
            if not row or row['state']!='unused':
                return f'I did not delete {name}. It is active, unknown, or already removed.'
            root=self.owned_root()
            path=root/name
            if not path.is_dir() or link(path) or path.parent!=root:
                return f'I did not delete {name}. Its recorded folder identity did not match.'
            meta=path.stat()
            stamp=path/'.cobble-folder.json'
            if ((meta.st_dev,meta.st_ino)!=(row['device'],row['inode']) or link(stamp)
                    or not stamp.is_file() or stamp.stat().st_size>1024):
                return f'I did not delete {name}. Its recorded folder identity did not match.'
            try:
                stamp_content=json.loads(stamp.read_bytes())
            except (ValueError,OSError):
                return f'I did not delete {name}. Its ownership stamp could not be verified.'
            if stamp_content!={'tag':row['tag'],'name':name}:
                return f'I did not delete {name}. Its ownership stamp could not be verified.'
            if any(link(entry) for entry in path.rglob('*')):
                return f'I did not delete {name}. Disposable cleanup will not follow links.'
            moved=root/('.removing-'+row['tag'])
            if moved.exists() or link(moved):
                return f'I did not delete {name}. A previous cleanup needs attention.'
            path.rename(moved)
            db.execute("UPDATE disposable_storage SET state='deleting' WHERE project=? AND name=?",(self.project,name))
        try:
            shutil.rmtree(moved)
        except OSError:
            return f'Cleanup of {name} was interrupted after isolating its files. No unrelated paths were changed.'
        with self.store.db() as db:
            db.execute("UPDATE disposable_storage SET state='deleted' WHERE project=? AND name=? AND state='deleting'",
                       (self.project,name))
        return f'Deleted the unused app-owned disposable folder {name}.'

    def enqueue(self,request):
        match=DELETE.fullmatch(request.strip())
        return self.delete_if_unused(match[1]) if match else None

    def usage(self):
        with self.store.db() as db:
            rows=db.execute('SELECT name,state FROM disposable_storage WHERE project=? ORDER BY name',
                            (self.project,)).fetchall()
        return tuple(dict(row) for row in rows)
