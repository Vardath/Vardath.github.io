"""Fail-closed snapshot admission for mobile subject reviews.

Shared scope is limited to the locally granted project snapshot. Derived review summaries are
restricted from ordinary model history and from other mobile device histories.
"""
from __future__ import annotations
import json,re,secrets

DEVICE=r'[0-9a-f]{64}'
KEY=r'[0-9a-f]{32}'
EPOCH=r'[0-9a-f]{64}'

def schema(db):
    db.executescript("""
      CREATE TABLE IF NOT EXISTS mobile_pair_epochs(device TEXT PRIMARY KEY,epoch TEXT NOT NULL);
      CREATE TABLE IF NOT EXISTS mobile_subject_admissions(
        device TEXT NOT NULL,request_key TEXT NOT NULL,epoch TEXT NOT NULL,
        project TEXT NOT NULL,thread TEXT NOT NULL,projects_json TEXT NOT NULL,route TEXT NOT NULL,
        PRIMARY KEY(device,request_key));
      CREATE TABLE IF NOT EXISTS mobile_attachment_admissions(
        device TEXT NOT NULL,request_key TEXT NOT NULL,epoch TEXT NOT NULL,
        project TEXT NOT NULL,thread TEXT NOT NULL,PRIMARY KEY(device,request_key));
    """)
    # Existing paired devices get a fresh durable epoch on migration. Old
    # pending requests have no admission receipt and must never expand scope.
    for device, in db.execute('SELECT id FROM devices'):
        db.execute('INSERT OR IGNORE INTO mobile_pair_epochs VALUES(?,?)',(device,secrets.token_hex(32)))

def renew_pair_epoch(db,device):
    if not isinstance(device,str) or not re.fullmatch(DEVICE,device):raise ValueError('Invalid paired device')
    if not db.execute('SELECT 1 FROM devices WHERE id=?',(device,)).fetchone():raise PermissionError('Unpaired device')
    # A new physically approved pairing, even with the same key and scopes,
    # does not resurrect an old pending or completed subject admission.
    db.execute('INSERT INTO mobile_pair_epochs VALUES(?,?) ON CONFLICT(device) DO UPDATE SET epoch=excluded.epoch',
               (device,secrets.token_hex(32)))

def revoke_pair_epochs(db):
    db.execute('DELETE FROM mobile_pair_epochs')

def _current(db,device):
    row=db.execute('SELECT e.epoch FROM mobile_pair_epochs e JOIN devices d ON d.id=e.device WHERE e.device=?',(device,)).fetchone()
    if not row:raise PermissionError('Device revoked or missing pairing epoch')
    grants=tuple(r[0] for r in db.execute('SELECT project FROM shared_grants WHERE device=? ORDER BY project',(device,)))
    return row[0],grants

def admit_attachment(db,device,key,project,thread):
    """Bind original attachments to the current physical pairing."""
    epoch,grants=_current(db,device)
    if project not in grants:raise PermissionError('Missing origin project grant')
    old=db.execute('SELECT epoch,project,thread FROM mobile_attachment_admissions WHERE device=? AND request_key=?',(device,key)).fetchone()
    if old and tuple(old)!=(epoch,project,thread):raise PermissionError('Old mobile attachment admission expired')
    if not old:db.execute('INSERT INTO mobile_attachment_admissions VALUES(?,?,?,?,?)',(device,key,epoch,project,thread))


def validated_attachment(db,device,key,project,thread):
    epoch,grants=_current(db,device)
    old=db.execute('SELECT epoch,project,thread FROM mobile_attachment_admissions WHERE device=? AND request_key=?',(device,key)).fetchone()
    if project not in grants or not old or tuple(old)!=(epoch,project,thread):
        raise PermissionError('Mobile attachment admission expired')

def admit(db,device,key,project,thread,prompt,*,legacy=False):
    """Call in the signed shared-submit transaction, after scope validation.
    Ordinary and legacy requests deliberately produce no cross-project receipt.
    """
    from .subject_recall import intent
    spec=intent(prompt)
    if not spec:return None
    if not re.fullmatch(DEVICE,device) or not re.fullmatch(KEY,key) or not isinstance(thread,str) or not thread:
        raise ValueError('Invalid subject request identity')
    epoch,grants=_current(db,device)
    if not legacy and project not in grants:raise PermissionError('Missing origin project grant')
    # Snapshot signed request scope; subsequent grants cannot widen it.
    projects=(project,) if legacy or spec['current_project'] else tuple(sorted(set(grants)))
    route='legacy' if legacy else 'shared_projects'
    encoded=json.dumps(projects,separators=(',',':'))
    old=db.execute('SELECT epoch,project,thread,projects_json,route FROM mobile_subject_admissions WHERE device=? AND request_key=?',(device,key)).fetchone()
    if old:
        if tuple(old)!=(epoch,project,thread,encoded,route):raise PermissionError('Old subject admission no longer authorised')
    else:db.execute('INSERT INTO mobile_subject_admissions VALUES(?,?,?,?,?,?,?)',(device,key,epoch,project,thread,encoded,route))
    return {'device':device,'request_key':key,'epoch':epoch,'project':project,'thread':thread,'projects':projects,'route':route}

def validated(db,device,key,project,thread,*,require_original=None,legacy=False):
    """Read exact saved admission and CURRENT owner grants; no expansion.
    Caller must hold bridge lock and an independently validated original receipt.
    """
    if not re.fullmatch(DEVICE,device) or not re.fullmatch(KEY,key):raise PermissionError('Invalid subject request')
    epoch,grants=_current(db,device)
    a=db.execute('SELECT epoch,project,thread,projects_json,route FROM mobile_subject_admissions WHERE device=? AND request_key=?',(device,key)).fetchone()
    if not a:raise PermissionError('No shared subject admission; legacy/current-chat rules only')
    projects=json.loads(a[3]);route=a[4]
    if (legacy and route!='legacy') or (not legacy and route not in ('shared','shared_projects')):raise PermissionError('Invalid subject route')
    if (a[0]!=epoch or tuple(a[1:3])!=(project,thread) or not isinstance(projects,list)
      or not projects or len(projects)!=len(set(projects)) or not all(isinstance(v,str) for v in projects)
      or project not in projects or (route in ('legacy','shared') and projects!=[project])
      or (not legacy and not set(projects).issubset(grants))):
        raise PermissionError('Subject admission revoked or altered')
    if legacy:
        row=db.execute('SELECT kind,original_id FROM mobile_inbox WHERE device=? AND request_key=?',(device,key)).fetchone()
        if not row or row[0]!='chat' or (require_original is not None and row[1]!=require_original):raise PermissionError('Original legacy request is not current')
    else:
        row=db.execute('SELECT project,thread,kind,original_id,error FROM shared_requests WHERE device=? AND request_key=?',(device,key)).fetchone()
        if not row or tuple(row[:3])!=(project,thread,'chat') or row[4] is not None or (require_original is not None and row[3]!=require_original):
            raise PermissionError('Original shared request is not current')
    return {'device':device,'request_key':key,'epoch':epoch,'project':project,'thread':thread,'projects':tuple(projects),'route':route}

def original_identity(original_db,request):
    """Independently bind the original desktop conversation receipt, not a
    transient request flag, arbitrary project token or caller-claimed device.
    """
    row=original_db.execute("""SELECT r.key,r.project,r.chat_id,r.prompt,r.mode,c.project,c.chat_id,c.prompt,c.mode
      FROM mobile_request_receipts r JOIN conversation_requests c ON c.id=r.request_id WHERE r.request_id=?""",(request['id'],)).fetchone()
    if not row or tuple(row[1:5])!=tuple(row[5:9]) or tuple(row[1:5])!=(request['project'],request['chat_id'],request['prompt'],request['mode']):
        raise PermissionError('No exact original mobile receipt')
    value=row[0]
    if not isinstance(value,str) or not re.fullmatch(DEVICE+':'+KEY,value):raise PermissionError('Invalid original mobile identity')
    device,key=value.split(':',1)
    return device,key
