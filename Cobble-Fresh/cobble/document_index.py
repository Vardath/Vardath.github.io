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


EXTENSIONS=SUPPORTED
HEADING=re.compile(r'^#{1,6}\s+(.{1,250})$')
WORDS=re.compile(r'[^\W_]{3,}',re.UNICODE)
STOP={'the','and','for','are','was','with','this','please','how','what','can','does','into','that','tell','document'}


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

    def index(self, relative, maximum_bytes=24*1024*1024):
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

    def search(self, question, *, name=None, limit=6, latest=False):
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
            rows=db.execute('SELECT d.name,d.sha256,p.part,p.heading,p.body '
                            'FROM document_passages p JOIN documents d ON d.id=p.document_id '
                            'WHERE document_passages MATCH ? AND d.project=? AND d.chat=?'
                            +name_condition+' ORDER BY '+order+' LIMIT ?',
                            (*params,limit)).fetchall()
        return tuple(dict(row) for row in rows)
