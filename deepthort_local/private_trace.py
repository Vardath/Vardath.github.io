"""Local startup-to-export workflow timeline, never included in a standard ZIP."""
import contextvars
from contextlib import closing,contextmanager
from datetime import datetime,timezone
import json
import os
from pathlib import Path
import re
import shutil
import sqlite3
import threading
import uuid

from .secret_redaction import text,scrub

MAX_TEXT_CHARS=1024*1024
MIN_FREE_BYTES=256*1024*1024
ID=re.compile(r'[0-9a-f]{32}\Z')
context=contextvars.ContextVar('cobble_broker_trace',default=None)
_errors_lock=threading.Lock()

def _now():
    return datetime.now(timezone.utc).isoformat(timespec='milliseconds')

def _path(state,name):
    p=Path(state)/name
    for f in (p.parent,p):
        if f.is_symlink() or (f.exists() and getattr(f.lstat(),'st_file_attributes',0)&0x400):
            raise OSError('Linked trace path is not allowed')
    return p

def marker(state):
    try:
        path=_path(state,'private-trace-active.json')
        if path.stat().st_size>512:return None
        data=json.loads(path.read_text('utf-8'))
        if data.get('schema')==2 and ID.fullmatch(data['id']) and isinstance(data['started_utc'],str):
            return data
    except (OSError,ValueError,TypeError,KeyError):pass
    return None

def active(state):
    row=marker(state)
    return row['id'] if row else None

def begin(state):
    """Start one capture only after the launcher acquires the install lock."""
    state=Path(state);state.mkdir(parents=True,exist_ok=True)
    path=_path(state,'private-trace-active.json')
    trace_id=uuid.uuid4().hex
    prior=active(state)
    # Do not use the old timed-capture database. Keep that file untouched for
    # installations upgrading while a previous trace still exists.
    with closing(sqlite3.connect(_path(state,'private-session.sqlite3'),timeout=3)) as db:
        db.execute('PRAGMA journal_mode=WAL')
        db.execute('PRAGMA secure_delete=ON')
        with db:
            db.execute('CREATE TABLE IF NOT EXISTS events (seq INTEGER PRIMARY KEY, capture TEXT, channel TEXT, data TEXT)')
            db.execute('CREATE TABLE IF NOT EXISTS capture (id TEXT PRIMARY KEY, started TEXT, omitted INTEGER NOT NULL)')
            db.execute('DELETE FROM events WHERE capture!=?',(prior or '',))
            db.execute('DELETE FROM capture WHERE id!=?',(prior or '',))
            db.execute('INSERT INTO capture VALUES (?,?,0)',(trace_id,_now()))
    _path(state,'private-session-write-errors.txt').unlink(missing_ok=True)
    tmp=_path(state,'private-session-'+trace_id+'.tmp')
    try:
        tmp.write_text(json.dumps({'schema':2,'id':trace_id,'started_utc':_now(),'previous_unclean':prior}),'utf-8')
        os.replace(tmp,path)
    finally:tmp.unlink(missing_ok=True)
    record(state,'session_started',capture_id=trace_id)
    return trace_id

def stop(state,capture):
    if active(state)==capture:
        record(state,'session_closed')
        _path(state,'private-trace-active.json').unlink(missing_ok=True)

@contextmanager
def linked_request(trace_id):
    value=context.set(trace_id)
    try:yield
    finally:context.reset(value)

def prose(value):
    return text(value,limit=MAX_TEXT_CHARS,max_input=MAX_TEXT_CHARS) if isinstance(value,str) else None

def model_messages(messages):
    return [{'role':m['role'],'text':prose(m['content'])} for m in messages
            if isinstance(m,dict) and m.get('role') in ('system','user','assistant')]

def _capture_gap(state,capture,cause):
    # Preserve evidence of a dropped write, without storing any event content.
    try:
        with _errors_lock, _path(state,'private-session-write-errors.txt').open('a',encoding='ascii') as out:
            out.write(capture+' '+cause+'\n')
    except OSError:pass

def record(state,event,*,trace_id=None,messages=None,answer=None,channel='model',**fields):
    capture=None
    try:
        capture=active(state)
        if capture is None:return
        row={'utc':_now(),'event':event,'pid':os.getpid(),'thread':threading.current_thread().name,
             'trace_id':trace_id,'routing':scrub(fields)}
        if messages is not None:row['messages']=model_messages(messages)
        if answer is not None:row['answer']=prose(answer)
        data=json.dumps(row,ensure_ascii=False,separators=(',',':'))
        with closing(sqlite3.connect(_path(state,'private-session.sqlite3'),timeout=.20)) as db,db:
            if shutil.disk_usage(state).free<MIN_FREE_BYTES:
                db.execute('UPDATE capture SET omitted=omitted+1 WHERE id=?',(capture,))
                return
            db.execute('INSERT INTO events(capture,channel,data) SELECT ?,?,? WHERE EXISTS(SELECT 1 FROM capture WHERE id=?)',
                       (capture,channel,data,capture))
    except (OSError,ValueError,TypeError,KeyError,sqlite3.Error) as error:
        if capture:_capture_gap(state,capture,type(error).__name__)


def _read(state,name):
    return sqlite3.connect(_path(state,name).resolve().as_uri()+'?mode=ro',uri=True,timeout=2)


def add_to_archive(z,state,capture):
    info={'schema':'cobble-private-trace-v2','capture':capture,'events':0,'timeline_events':0,
          'capture_omitted':0,'capture_write_errors':0,'conversation_turns':0,'oversized_fields':0,'issues':[],
          'privacy':'Private text and project paths. Known secret forms are masked; review before sharing. No attachment files, vault, weights or raw databases included.',
          'coverage':'App timeline and supported model exchanges from launcher startup through this export snapshot. Private records stay on this computer unless you share the ZIP.',
          'snapshot_utc':_now()}
    try:
        with closing(_read(state,'private-session.sqlite3')) as db:
            db.execute('BEGIN')
            row=db.execute('SELECT started,omitted FROM capture WHERE id=?',(capture,)).fetchone()
            if row is None:info['issues'].append('Requested session capture not found')
            else:info['started_utc'],info['capture_omitted']=row
            for filename,where,metric in (('timeline.jsonl','','timeline_events'),
                                           ('model-routing.jsonl'," AND channel='model'",'events')):
                with z.open('private-trace/'+filename,'w',force_zip64=True) as out:
                    for (data,) in db.execute('SELECT data FROM events WHERE capture=?'+where+' ORDER BY seq',(capture,)):
                        out.write((data+'\n').encode('utf-8'));info[metric]+=1
            prior=next(db.execute('SELECT id,started,omitted FROM capture WHERE id!=?',(capture,)),None)
            if prior:
                info['previous_unclean_session']={'capture':prior[0],'started_utc':prior[1],'omitted':prior[2],'events':0}
                with z.open('private-trace/previous-unclean-timeline.jsonl','w',force_zip64=True) as out:
                    for (data,) in db.execute('SELECT data FROM events WHERE capture=? ORDER BY seq',(prior[0],)):
                        out.write((data+'\n').encode('utf-8'))
                        info['previous_unclean_session']['events']+=1
    except (OSError,sqlite3.Error):info['issues'].append('Session timeline unavailable or incomplete')
    try:
        path=_path(state,'private-session-write-errors.txt')
        if path.is_file():
            with path.open('r',encoding='ascii',errors='replace') as stream:
                info['capture_write_errors']=sum(row.startswith(capture+' ') for row in stream)
    except OSError:info['issues'].append('Write gap count unavailable')
    if info['capture_omitted']:info['issues'].append('Some events not recorded while disk space was low')
    if info['capture_write_errors']:info['issues'].append('Some event writes failed; the session is incomplete')
    with z.open('private-trace/conversations.jsonl','w',force_zip64=True) as out:
        try:
            with closing(_read(state,'conversations.sqlite3')) as db:
                db.row_factory=sqlite3.Row
                sql=('SELECT id,chat_id,project,mode,state,'
                     'CASE WHEN length(prompt)<=? THEN prompt END AS prompt, length(prompt) AS prompt_characters,'
                     'CASE WHEN length(response)<=? THEN response END AS response,length(response) AS response_characters,'
                     'detail,source_job_id,created_at,updated_at FROM conversation_requests ORDER BY id DESC')
                for source in db.execute(sql,(MAX_TEXT_CHARS,MAX_TEXT_CHARS)):
                    row=dict(source)
                    for key in ('prompt','response'):
                        if row[key] is None and row[key+'_characters']>MAX_TEXT_CHARS:
                            row[key]='[OMITTED oversized text; see character count]'
                            info['oversized_fields']+=1
                    row={k:prose(v) if isinstance(v,str) else v for k,v in row.items()}
                    out.write((json.dumps(row,ensure_ascii=False)+'\n').encode('utf-8'));info['conversation_turns']+=1
        except (OSError,sqlite3.Error):info['issues'].append('Conversation text unavailable')
    z.writestr('private-trace/manifest.json',json.dumps(info,indent=2))
