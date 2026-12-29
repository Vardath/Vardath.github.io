"""Local, scoped assistant material catalog with exact immutable revisions.

This component does not discover unselected files, upload, install extensions,
or infer that a model authored an imported asset. An origin label records the
caller-supplied source, not an AI authorship verification.
"""
from contextlib import closing, contextmanager
from pathlib import Path
import hashlib
import io
import sqlite3
import uuid

from .action_guards import confirm_open_file
from .source_security import exclusions
from .typed_project_tool import path_for, MAX_INPUT

TYPES={
    'avatar':{'.png','.gif','.webp','.apng'},
    'artwork':{'.png','.jpg','.jpeg','.gif','.webp','.svg'},
    'document':{'.txt','.md','.pdf','.docx','.epub','.odt'},
    'audio':{'.wav','.mp3','.flac','.ogg','.m4a','.mid','.midi'},
    'video':{'.mp4','.webm','.mov'},
    'design':{'.json','.svg','.blend','.gltf','.glb','.obj'},
    'reference':{'.csv','.tsv','.json','.txt','.md','.xlsx','.ods'},
}
ORIGINS={'owner_import','local_artifact'}
MAX_ANIMATION_PIXELS=32_000_000

def _sha(raw):
    return hashlib.sha256(raw).hexdigest()

def _label(value, limit=200):
    if not isinstance(value,str) or not 0<len(value.strip())<=limit or any(ord(c)<32 for c in value):
        raise ValueError('Invalid library label')
    return value.strip()

def _avatar(raw):
    from .texture_pixels import image_module
    Image=image_module()
    with Image.open(io.BytesIO(raw),formats=['PNG','GIF','WEBP']) as image:
        w,h=image.size
        frames=getattr(image,'n_frames',1)
        if image.format not in {'PNG','GIF','WEBP'} or not 1<=frames<=256 or min(w,h)<1 or max(w,h)>2048 or w*h*frames>MAX_ANIMATION_PIXELS:
            raise ValueError('Avatar format or decoded size exceeds supported bounds')
        # Frame count alone is not proof of observable animation.
        digests=set()
        for i in range(frames):
            image.seek(i)
            with image.convert('RGBA') as frame:
                digests.add(_sha(frame.tobytes()))
        if frames>1 and len(digests)<2:
            raise ValueError('Animated avatar has no observable frame variation')
        return frames

class AssistantLibrary:
    def __init__(self, database):
        self.database=Path(database)
        self.database.parent.mkdir(parents=True,exist_ok=True)
        with self._db() as db:
            db.execute('PRAGMA journal_mode=WAL')
            db.executescript("""
            CREATE TABLE IF NOT EXISTS asset(
              scope TEXT NOT NULL,id TEXT NOT NULL,name TEXT NOT NULL,category TEXT NOT NULL,
              PRIMARY KEY(scope,id));
            CREATE TABLE IF NOT EXISTS blob(
              digest TEXT PRIMARY KEY,content BLOB NOT NULL);
            CREATE TABLE IF NOT EXISTS revision(
              scope TEXT NOT NULL,id TEXT NOT NULL,version INTEGER NOT NULL,
              digest TEXT NOT NULL,source TEXT NOT NULL,origin TEXT NOT NULL,frames INTEGER NOT NULL,
              PRIMARY KEY(scope,id,version),
              FOREIGN KEY(scope,id) REFERENCES asset(scope,id),
              FOREIGN KEY(digest) REFERENCES blob(digest));
            CREATE TABLE IF NOT EXISTS avatar_selection(
              scope TEXT PRIMARY KEY,id TEXT NOT NULL,version INTEGER NOT NULL,
              FOREIGN KEY(scope,id,version) REFERENCES revision(scope,id,version));
            """)
    @contextmanager
    def _db(self):
        with closing(sqlite3.connect(self.database,timeout=15)) as db,db:
            db.row_factory=sqlite3.Row
            db.execute('PRAGMA foreign_keys=ON')
            yield db

    def import_asset(self, scope, root, relative, *, name, category, origin,
                     asset_id=None, expected_version=None, exclude=()):
        scope=_label(scope);name=_label(name)
        if not isinstance(category,str) or category not in TYPES or not isinstance(origin,str) or origin not in ORIGINS:
            raise ValueError('Select a supported asset category and provenance')
        root=Path(root).resolve(strict=True)
        path=path_for(root,relative,exclusions(exclude),TYPES[category],exists=True)
        before=path.stat()
        if not 0<before.st_size<=MAX_INPUT:
            raise ValueError('Asset is empty or exceeds the 16 MiB import bound')
        with path.open('rb') as stream:
            opened=confirm_open_file(path,stream,before)
            raw=stream.read(before.st_size+1)
            confirm_open_file(path,stream,before,expected=opened)
        if len(raw)!=before.st_size:
            raise ValueError('Asset changed during import')
        digest=_sha(raw)
        frames=_avatar(raw) if category=='avatar' else 0
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            if asset_id is None:
                if expected_version is not None:
                    raise ValueError('New asset cannot specify a prior revision')
                asset_id=uuid.uuid4().hex
                db.execute('INSERT INTO asset VALUES(?,?,?,?)',(scope,asset_id,name,category))
                version=1
            else:
                existing=db.execute('SELECT name,category FROM asset WHERE scope=? AND id=?',(scope,asset_id)).fetchone()
                prior=db.execute('SELECT max(version) FROM revision WHERE scope=? AND id=?',(scope,asset_id)).fetchone()[0]
                if existing is None or tuple(existing)!=(name,category) or type(expected_version) is not int or prior!=expected_version:
                    raise ValueError('Asset scope, identity or expected current revision differs')
                version=prior+1
            db.execute('INSERT OR IGNORE INTO blob VALUES(?,?)',(digest,raw))
            if _sha(db.execute('SELECT content FROM blob WHERE digest=?',(digest,)).fetchone()[0])!=digest:
                raise ValueError('Existing content failed integrity verification')
            db.execute('INSERT INTO revision VALUES(?,?,?,?,?,?,?)',(scope,asset_id,version,digest,relative,origin,frames))
        return {'id':asset_id,'version':version,'sha256':digest,'origin':origin,'category':category,
                'frames':frames,'original_preserved':True,'model_authorship_verified':False}

    def list_assets(self,scope,*,category=None,origin=None):
        scope=_label(scope)
        if (category is not None and (not isinstance(category,str) or category not in TYPES) or
                origin is not None and (not isinstance(origin,str) or origin not in ORIGINS)):
            raise ValueError('Invalid library filter')
        with self._db() as db:
            return [dict(row) for row in db.execute("""SELECT a.id,a.name,a.category,r.version,r.digest,r.source,r.origin,r.frames
                FROM asset a JOIN revision r ON r.scope=a.scope AND r.id=a.id
                WHERE a.scope=? AND r.version=(SELECT max(v.version) FROM revision v WHERE v.scope=a.scope AND v.id=a.id)
                AND (? IS NULL OR a.category=?) AND (? IS NULL OR r.origin=?)
                ORDER BY a.name,a.id""",(scope,category,category,origin,origin))]

    def read_asset(self,scope,asset_id,version):
        if type(version) is not int or version<1:raise ValueError('Exact revision required')
        with self._db() as db:
            row=db.execute("""SELECT b.content,r.digest FROM revision r JOIN blob b ON b.digest=r.digest
                WHERE r.scope=? AND r.id=? AND r.version=?""",(_label(scope),asset_id,version)).fetchone()
        if row is None or _sha(row['content'])!=row['digest']:
            raise ValueError('Asset missing or integrity verification failed')
        return row['content']

    def select_avatar(self,scope,asset_id,version):
        # Explicit selection only; importing a revision does not replace the selected avatar.
        scope=_label(scope)
        if type(version) is not int or version<1:raise ValueError('Exact revision required')
        with self._db() as db:
            db.execute('BEGIN IMMEDIATE')
            row=db.execute("""SELECT b.content,r.digest FROM asset a JOIN revision r ON r.scope=a.scope AND r.id=a.id
                JOIN blob b ON b.digest=r.digest WHERE a.scope=? AND a.id=? AND a.category='avatar' AND r.version=?""",
                (_label(scope),asset_id,version)).fetchone()
            if row is None or _sha(row['content'])!=row['digest']:
                raise ValueError('Avatar missing or integrity verification failed')
            db.execute('INSERT INTO avatar_selection VALUES(?,?,?) ON CONFLICT(scope) DO UPDATE SET id=excluded.id,version=excluded.version',
                       (scope,asset_id,version))

    def selected_avatar(self,scope):
        with self._db() as db:
            row=db.execute('SELECT id,version FROM avatar_selection WHERE scope=?',(_label(scope),)).fetchone()
        if row is None:return None
        # Recheck exact selected revision on reopen.
        self.read_asset(scope,row['id'],row['version'])
        return dict(row)
