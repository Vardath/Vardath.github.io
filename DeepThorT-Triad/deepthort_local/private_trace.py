"""Opt-in, expiring local workflow evidence. Never part of a standard export."""
import contextvars
from contextlib import closing,contextmanager
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import re
import sqlite3
import time
import uuid

from .secret_redaction import text,scrub

SESSION_SECONDS=30*60
MAX_EVENT_BYTES=256*1024
MAX_TRACE_BYTES=10*1024*1024
MAX_CHAT_BYTES=4*1024*1024
ID=re.compile(r'[0-9a-f]{32}\Z')
context=contextvars.ContextVar('cobble_broker_trace',default=None)


def _path(state,name):
    p=Path(state)/name
    for f in (p.parent,p):
        if f.is_symlink() or (f.exists() and getattr(f.lstat(),'st_file_attributes',0)&0x400):
            raise OSError('Linked trace path is not allowed')
    return p


def active(state):
    try:
        marker=_path(state,'private-trace-active.json')
        if marker.stat().st_size>512:return None
        data=json.loads(marker.read_text('utf-8'))
        if ID.fullmatch(data['id']) and type(data['expires']) is int and time.time()<data['expires']<=time.time()+SESSION_SECONDS:
            return data['id']
    except (OSError,ValueError,TypeError,KeyError):pass
    return None


def begin(state):
    state=Path(state)
    if current:=active(state):return current
    marker=_path(state,'private-trace-active.json')
    trace_id=uuid.uuid4().hex
    with closing(sqlite3.connect(_path(state,'private-trace.sqlite3'),timeout=1)) as db,db:
        db.execute('CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY, capture TEXT, bytes INTEGER, data TEXT)')
        db.execute('CREATE TABLE IF NOT EXISTS capture (id TEXT PRIMARY KEY, used INTEGER NOT NULL, omitted INTEGER NOT NULL)')
        db.execute('DELETE FROM events')
        db.execute('DELETE FROM capture')
        db.execute('INSERT INTO capture VALUES (?,0,0)',(trace_id,))
    tmp=_path(state,'private-trace-'+trace_id+'.tmp')
    try:
        tmp.write_text(json.dumps({'id':trace_id,'expires':int(time.time())+SESSION_SECONDS}),'utf-8')
        os.replace(tmp,marker)
    finally:tmp.unlink(missing_ok=True)
    return trace_id


def stop(state,capture):
    if active(state)==capture:
        _path(state,'private-trace-active.json').unlink(missing_ok=True)


@contextmanager
def linked_request(trace_id):
    value=context.set(trace_id)
    try:yield
    finally:context.reset(value)


def prose(value):
    # Keep longer text than support logs without weakening their redaction.
    return text(value,limit=128*1024) if isinstance(value,str) else None


def model_messages(messages):
    return [{'role':m['role'],'text':prose(m['content'])} for m in messages
            if isinstance(m,dict) and m.get('role') in ('system','user','assistant')]


def record(state,event,*,trace_id=None,messages=None,answer=None,**fields):
    try:
        capture=active(state)
        if capture is None:return
        row={'utc':datetime.now(timezone.utc).isoformat(timespec='milliseconds'),
             'event':event,'pid':os.getpid(),'trace_id':trace_id,'routing':scrub(fields)}
        if messages is not None:row['messages']=model_messages(messages)
        if answer is not None:row['answer']=prose(answer)
        data=json.dumps(row,ensure_ascii=False,separators=(',',':'))
        size=len(data.encode('utf-8'))+1
        with closing(sqlite3.connect(_path(state,'private-trace.sqlite3'),timeout=.20)) as db,db:
            # One process-safe budget for UI, broker, and worker producers.
            if size>MAX_EVENT_BYTES or not db.execute(
                'UPDATE capture SET used=used+? WHERE id=? AND used+?<=?',
                (size,capture,size,MAX_TRACE_BYTES)).rowcount:
                db.execute('UPDATE capture SET omitted=omitted+1 WHERE id=?',(capture,))
                return
            db.execute('INSERT INTO events(capture,bytes,data) VALUES (?,?,?)',(capture,size,data))
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error):
        # Tracing must not stall or fail the application.
        return


def _read(state,name):
    return sqlite3.connect(_path(state,name).resolve().as_uri()+'?mode=ro',uri=True,timeout=.7)


def add_to_archive(z,state,capture):
    info={'schema':'cobble-private-trace-v1','capture':capture,'events':0,'capture_omitted':0,
          'conversation_turns':0,'conversation_truncated':False,'issues':[],
          'privacy':'Private text and project paths. Known secret forms are masked; review before sharing. No attachment files, vault, weights or raw databases included.',
          'coverage':'Stored chat history and supported model exchanges captured during the opt-in window. Historical model traffic before opt-in is not reconstructed.'}
    with z.open('private-trace/model-routing.jsonl','w') as out:
        try:
            with closing(_read(state,'private-trace.sqlite3')) as db:
                row=db.execute('SELECT omitted FROM capture WHERE id=?',(capture,)).fetchone()
                if row is None:info['issues'].append('Requested capture not found')
                else:info['capture_omitted']=row[0]
                for (data,) in db.execute('SELECT data FROM events WHERE capture=? ORDER BY seq',(capture,)):
                    out.write((data+'\n').encode('utf-8'));info['events']+=1
        except (OSError,sqlite3.Error):info['issues'].append('Model exchanges unavailable')
    remaining=MAX_CHAT_BYTES
    with z.open('private-trace/conversations.jsonl','w') as out:
        try:
            with closing(_read(state,'conversations.sqlite3')) as db:
                db.row_factory=sqlite3.Row
                for source in db.execute('SELECT id,chat_id,project,mode,state,prompt,response,detail,source_job_id,created_at,updated_at FROM conversation_requests ORDER BY id DESC'):
                    row={k:prose(v) if isinstance(v,str) else v for k,v in dict(source).items()}
                    data=(json.dumps(row,ensure_ascii=False)+'\n').encode('utf-8')
                    if len(data)>remaining:info['conversation_truncated']=True;break
                    out.write(data);remaining-=len(data);info['conversation_turns']+=1
        except (OSError,sqlite3.Error):info['issues'].append('Conversation text unavailable')
    z.writestr('private-trace/manifest.json',json.dumps(info,indent=2))
