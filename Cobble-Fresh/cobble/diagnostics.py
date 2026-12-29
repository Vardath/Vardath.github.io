"""Local diagnostic exports: structural support data, or explicitly private text."""
import json
import os
import re
import sys
from pkgutil import get_data
from pathlib import Path
from zipfile import ZipFile, ZIP_DEFLATED

KINDS={'chat_received','chat_result','work_created','work_progress','recall_lane'}
STATES={'pending','answering','answered','failed','queued','running','complete','cancelled',
        'interrupted','waiting_verification','model_order_verified','scoped_retrieval'}
STAMP=re.compile(r'[0-9]{4}-[0-9]{2}-[0-9]{2}T[0-9:]{8}(?:\.[0-9]{1,9})?Z\Z')
CREDENTIALS=re.compile(
    r'(?im)-----BEGIN [A-Z ]*PRIVATE KEY-----[\s\S]*?(?:-----END [A-Z ]*PRIVATE KEY-----|\Z)'
    r'|\b(?:gh[pousr]_[\w]{12,}|github_pat_[\w]{12,}|sk-[\w-]{16,}|ya29\.[\w.-]{12,})\b'
    r'|\b(?:authorization|cookie|set-cookie)\s*[:=][^\r\n]*'
    r'|\bbearer[ \t]+[\w._~+/=-]+'
    r'|["\']?(?:access[ _-]?token|refresh[ _-]?token|client[ _-]?secret|api[ _-]?key|password|passwd|secret[ _-]?key)["\']?'
    r'[ \t]*(?:=|:)[ \t]*(?:"[^"\r\n]*"|\'[^\'\r\n]*\'|[^\s,;&}]+)'
)


def private_text(value):
    return CREDENTIALS.sub('[credential removed]',value) if isinstance(value,str) else None


def stream(archive,name,rows,private):
    count=0
    with archive.open(name,'w',force_zip64=True) as member:
        for row in rows:
            data=dict(row)
            for key,allowed in (('kind',KINDS),('old_state',STATES),('new_state',STATES),('state',STATES)):
                if key in data and data[key] is not None and data[key] not in allowed:
                    data[key]='unknown'
            if 'time_utc' in data and not STAMP.fullmatch(data['time_utc']):
                data['time_utc']=None
            for key in ('detail','request','response'):
                if key in data:
                    if private:
                        data[key]=private_text(data[key])
                    else:
                        del data[key]
            member.write((json.dumps(data,ensure_ascii=False)+'\n').encode('utf-8'))
            count+=1
    return count


def build_identity():
    try:
        info=json.loads(get_data('cobble','build-info.json') or b'{}')
        result={}
        for name,size in (('source_commit',40),('app_source_sha256',64)):
            value=info.get(name)
            if type(value) is str and re.fullmatch(r'[0-9a-f]{'+str(size)+'}',value):
                result[name]=value
        return result
    except (AttributeError,ValueError,OSError):
        return {}


def export(db,project,chat,destination,include_conversation):
    if type(include_conversation) is not bool:
        raise ValueError('Choose the support or private diagnostic export explicitly')
    destination=Path(destination)
    # Win32 and POSIX both enforce exclusive creation. Never replace existing files.
    with destination.open('xb') as file:
        identity=os.fstat(file.fileno())
        try:
            with ZipFile(file,'w',ZIP_DEFLATED) as archive:
                db.execute('BEGIN')
                scope=(project,chat)
                entries=stream(archive,'events.jsonl',db.execute(
                    'SELECT id,time_utc,kind,record_id,old_state,new_state,detail FROM events '
                    'WHERE project=? AND chat=? ORDER BY id',scope), include_conversation)
                jobs=stream(archive,'work.jsonl',db.execute(
                    'SELECT id,state,detail,planned,saved FROM work WHERE project=? AND chat=? ORDER BY id',
                    scope), include_conversation)
                turns=stream(archive,'conversations.jsonl',db.execute(
                    'SELECT id,request,response,state FROM chats WHERE project=? AND chat=? ORDER BY id',
                    scope), True) if include_conversation else 0
                manifest={'format_version':2,'contains_conversation':include_conversation,
                          'mode':'private_workflow' if include_conversation else 'support_metadata',
                          'event_count':entries,'work_items':jobs,'conversation_turns':turns,
                          'exporter_build':build_identity(),'runtime':{'platform':sys.platform,'python':list(sys.version_info[:3])}}
                archive.writestr('manifest.json',json.dumps(manifest,indent=2))
        except Exception:
            file.close()
            try:
                if os.path.samestat(identity,destination.lstat()):
                    destination.unlink()
            except OSError:
                pass
            raise
    return manifest
