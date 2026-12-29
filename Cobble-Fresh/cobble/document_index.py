"""Search an explicitly selected local text document with persisted provenance."""
from dataclasses import dataclass
from hashlib import sha256
from pathlib import Path
import re
import sqlite3
from .document_readers import SUPPORTED, extract


@dataclass(frozen=True)
class Passage:
    section: str
    text: str
    part: int


MAX_FILE=24*1024*1024
EXTENSIONS=SUPPORTED
HEADING=re.compile(r'^#{1,6}\s+(.{1,250})$')
WORDS=re.compile(r'[^\W_]{3,}',re.UNICODE)
STOP={'the','and','for','are','was','with','this','please','how','what','can','does','into','that','tell','document'}


class DocumentChanged(ValueError):
    pass


def passages(document, limit=2400):
    topic='Document opening'
    block=[]
    length=0
    part=0
    for line in document.splitlines():
        starts=HEADING.fullmatch(line.strip())
        if starts:
            if block:
                part+=1
                yield Passage(topic,'\n'.join(block),part)
                block,length=[],0
            topic=starts[1]
            continue
        logical=[line[i:i+limit] for i in range(0,len(line),limit)] or ['']
        for fragment in logical:
            if length+len(fragment)+1>limit and block:
                part+=1
                yield Passage(topic,'\n'.join(block),part)
                block,length=[],0
            block.append(fragment)
            length+=len(fragment)+1
    if block:
        yield Passage(topic,'\n'.join(block),part+1)


class DocumentIndex:
    def __init__(self,store,project,chat,workspace):
        self.store,self.project,self.chat=store,project,chat
        self.workspace=Path(workspace).resolve(strict=True)
        with self.store.db() as db:
            db.execute('CREATE TABLE IF NOT EXISTS documents(id INTEGER PRIMARY KEY, '
                       'project TEXT NOT NULL, chat TEXT NOT NULL, name TEXT NOT NULL, '
                       'sha256 TEXT NOT NULL, byte_length INTEGER NOT NULL, '
                       'UNIQUE(project,chat,name))')
            db.execute('CREATE TABLE IF NOT EXISTS attached_documents('
                       'project TEXT NOT NULL,chat TEXT NOT NULL,name TEXT NOT NULL,'
                       'PRIMARY KEY(project,chat,name))')
            db.execute('CREATE VIRTUAL TABLE IF NOT EXISTS document_passages USING fts5('
                       'document_id UNINDEXED, part UNINDEXED, heading, body)')

    def _source(self, relative):
        path=Path(relative)
        if path.is_absolute() or '..' in path.parts or path.suffix.casefold() not in EXTENSIONS:
            raise ValueError('Choose a text, Markdown, DOCX, EPUB or text PDF document inside the current project')
        path=(self.workspace/path).resolve(strict=True)
        if not path.is_relative_to(self.workspace) or not path.is_file():
            raise ValueError('The document is outside the current project or is not a normal file')
        return path

    def index(self, relative, maximum_bytes=MAX_FILE):
        source=self._source(relative)
        with source.open('rb') as handle:
            data=handle.read(maximum_bytes+1)
        if len(data)>maximum_bytes:
            raise ValueError('Document is too large for the local text index')
        digest=sha256(data).hexdigest()
        identity=(self.project,self.chat,source.relative_to(self.workspace).as_posix())
        def existing(db):
            old=db.execute('SELECT id,sha256 FROM documents WHERE project=? AND chat=? AND name=?',identity).fetchone()
            if old and old['sha256']==digest:
                count=db.execute('SELECT COUNT(*) FROM document_passages WHERE document_id=?',(old['id'],)).fetchone()[0]
                if count:
                    return {'name':identity[2],'sha256':digest,'passages':count,'updated':False}
        with self.store.db() as db:
            current=existing(db)
        if current is not None:
            return current
        document=extract(data,source)
        parts=tuple(passages(document))
        if not parts:
            raise ValueError('No text to index')
        with self.store.db() as db:
            db.execute('BEGIN IMMEDIATE')
            current=existing(db)
            if current is not None:
                return current
            db.execute('INSERT INTO documents(project,chat,name,sha256,byte_length) VALUES (?,?,?,?,?) '
                       'ON CONFLICT(project,chat,name) DO UPDATE SET sha256=excluded.sha256,'
                       'byte_length=excluded.byte_length',(*identity,digest,len(data)))
            item=db.execute('SELECT id FROM documents WHERE project=? AND chat=? AND name=?',identity).fetchone()['id']
            db.execute('DELETE FROM document_passages WHERE document_id=?',(item,))
            db.executemany('INSERT INTO document_passages VALUES(?,?,?,?)',
                           ((item,p.part,p.section,p.text) for p in parts))
        return {'name':identity[2],'sha256':digest,'passages':len(parts),'updated':True}

    def attach(self,paths):
        if not 1<=len(paths)<=8:
            raise ValueError('Choose one to eight project documents at a time')
        names=[]
        for candidate in paths:
            resolved=Path(candidate).resolve(strict=True)
            if not resolved.is_relative_to(self.workspace):
                raise ValueError('The selected file must be inside the current project folder')
            source=self._source(resolved.relative_to(self.workspace))
            name=source.relative_to(self.workspace).as_posix()
            if name.casefold() in {item.casefold() for item in names}:
                raise ValueError('Select distinct documents')
            names.append(name)
        # Resolve the entire selection before reading any file. A broken file
        # may leave an unreferenced index but cannot partially alter collection scope.
        for name in names:
            self.index(name)
        with self.store.db() as db:
            db.execute('BEGIN IMMEDIATE')
            existing={row['name'].casefold():row['name'] for row in db.execute(
                'SELECT name FROM attached_documents WHERE project=? AND chat=?',(self.project,self.chat))}
            combined=existing.keys()|{item.casefold() for item in names}
            if len(combined)>64:
                raise ValueError('The local chat collection can hold up to 64 documents')
            db.executemany('INSERT OR IGNORE INTO attached_documents VALUES(?,?,?)',
                           ((self.project,self.chat,name) for name in names if name.casefold() not in existing))
        return tuple(names)

    def attached(self):
        with self.store.db() as db:
            return tuple(row['name'] for row in db.execute(
                'SELECT name FROM attached_documents WHERE project=? AND chat=? ORDER BY name COLLATE NOCASE',
                (self.project,self.chat)))

    def assert_revision(self,name,digest):
        try:
            source=self._source(name)
            if source.relative_to(self.workspace).as_posix()!=name:
                raise ValueError('Source resolves to another name')
            value=sha256()
            total=0
            with source.open('rb') as handle:
                while piece:=handle.read(256*1024):
                    total+=len(piece)
                    if total>MAX_FILE:
                        raise ValueError('The source grew beyond the local document limit')
                    value.update(piece)
        except (OSError,ValueError) as error:
            raise DocumentChanged(f'{name} changed or became unavailable; ask again for the current file') from error
        if value.hexdigest()!=digest:
            raise DocumentChanged(f'{name} changed while I was reading it; ask again for the current file')

    def _index_identity(self,db,name,digest):
        if not name:
            raise ValueError('Revision checks require the exact local document name')
        row=db.execute('SELECT id,sha256 FROM documents WHERE project=? AND chat=? AND name=?',
                       (self.project,self.chat,name)).fetchone()
        if row is None or row['sha256']!=digest:
            raise DocumentChanged(f'{name} was reindexed; ask again for the current file')
        return row['id']

    def ordered_passages(self,name,digest,*,expected_count,after=0,limit=16):
        """Complete scans use ordered, version-pinned batches, not relevance snippets."""
        if (type(expected_count) is not int or expected_count<1 or type(after) is not int or
                not 0<=after<=expected_count or type(limit) is not int or not 1<=limit<=64):
            raise ValueError('Choose a valid passage window')
        with self.store.db() as db:
            db.execute('BEGIN')
            document_id=self._index_identity(db,name,digest)
            rows=db.execute('SELECT part,heading,body FROM document_passages WHERE document_id=? '
                            'AND part>? ORDER BY part LIMIT ?', (document_id,after,limit)).fetchall()
        if (len(rows)!=min(limit,expected_count-after) or
                any(int(row['part'])!=after+i for i,row in enumerate(rows,1))):
            raise DocumentChanged(f'{name} has an incomplete passage sequence; reindex before reading')
        return tuple(dict(row,name=name,sha256=digest) for row in rows)

    def search(self, question, *, name=None, limit=6, latest=False, expected_sha256=None):
        skipped=STOP if not latest else STOP|{'latest','last','recent','current','final','newest','most','each',
                                                'book','books','volumes','volume','stated','named','chapter'}
        words=tuple(dict.fromkeys(x.lower() for x in WORDS.findall(question) if x.lower() not in skipped))[:20]
        if not words:
            return ()
        terms=' OR '.join(f'"{word}"' for word in words)
        name_condition='' if name is None else ' AND d.name=?'
        params=(terms,self.project,self.chat) if name is None else (terms,self.project,self.chat,name)
        order='p.part DESC, bm25(document_passages)' if latest and name is not None else 'bm25(document_passages), p.part'
        with self.store.db() as db:
            if expected_sha256 is not None:
                db.execute('BEGIN')
                self._index_identity(db,name,expected_sha256)
            rows=db.execute('SELECT d.name,d.sha256,p.part,p.heading,p.body '
                            'FROM document_passages p JOIN documents d ON d.id=p.document_id '
                            'WHERE document_passages MATCH ? AND d.project=? AND d.chat=?'
                            +name_condition+' ORDER BY '+order+' LIMIT ?',
                            (*params,limit)).fetchall()
        return tuple(dict(row) for row in rows)
