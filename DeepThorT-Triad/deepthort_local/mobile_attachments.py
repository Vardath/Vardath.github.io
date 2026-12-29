"""Bounded, owner-paired attachment staging; never opens or executes uploaded content."""
from __future__ import annotations
import hashlib, json, re, time, os, struct
from pathlib import Path

MAX_FILE=20*1024*1024
MAX_TOTAL=40*1024*1024
MAX_META=4096
MAX_UPLOAD=MAX_FILE+MAX_META+4
MAX_AGE=24*3600
MAX_FILES=8
ID=r'[0-9a-f]{32}'
HASH=r'[0-9a-f]{64}'
SAFE_NAME=r'[\w][\w .()+@-]{0,119}'
IMAGE_MIME={'.png':('image/png',),'.jpg':('image/jpeg',),'.jpeg':('image/jpeg',),
 '.gif':('image/gif',),'.webp':('image/webp',),'.bmp':('image/bmp','image/x-ms-bmp')}
DOC_MIME={'.pdf':('application/pdf',),'.docx':('application/vnd.openxmlformats-officedocument.wordprocessingml.document',),
 '.epub':('application/epub+zip',)}
TEXT_EXTRA=('application/json','application/xml','application/javascript','application/x-sh','application/sql','application/x-yaml')
OCTET='application/octet-stream'

def schema(db):
    db.executescript("""
        CREATE TABLE IF NOT EXISTS mobile_uploads(
          device TEXT NOT NULL, file_id TEXT NOT NULL, project TEXT NOT NULL, thread TEXT NOT NULL,
          name TEXT NOT NULL, mime TEXT NOT NULL, digest TEXT NOT NULL, size INTEGER NOT NULL,
          uploaded INTEGER NOT NULL, body BLOB, request_key TEXT,
          PRIMARY KEY(device,file_id));
    """)
    columns={r[1] for r in db.execute('PRAGMA table_info(mobile_uploads)')}
    for name in ('cleanup_checked','cleanup_requested'):
        if name not in columns:db.execute('ALTER TABLE mobile_uploads ADD COLUMN '+name+' INTEGER NOT NULL DEFAULT 0')

def parse(raw):
    if len(raw)<5 or len(raw)>MAX_UPLOAD:raise ValueError('Invalid upload size')
    size=struct.unpack('>I',raw[:4])[0]
    if not 1<=size<=MAX_META or len(raw)<=4+size:raise ValueError('Invalid upload metadata')
    data=json.loads(raw[4:4+size]);body=raw[4+size:]
    if not isinstance(data,dict):raise ValueError('Invalid upload metadata')
    return data,body

def validate(data,body):
    from .media_tools import classify
    if set(data)!={'project','thread','file_id','name','mime','digest','size'}:raise ValueError('Invalid upload fields')
    name,mime,digest,ident=(data[k] for k in ('name','mime','digest','file_id'))
    if not isinstance(name,str) or not re.fullmatch(SAFE_NAME,name) or name.endswith(('.', ' ')) or '..' in name:
        raise ValueError('Invalid attachment filename')
    stem=name.split('.')[0].strip().upper()
    if stem in {'CON','PRN','AUX','NUL','COM¹','COM²','COM³','LPT¹','LPT²','LPT³'} or re.fullmatch(r'(COM|LPT)[0-9]',stem):
        raise ValueError('Windows reserved attachment filename')
    if not isinstance(ident,str) or not re.fullmatch(ID,ident) or not isinstance(digest,str) or not re.fullmatch(HASH,digest):
        raise ValueError('Invalid attachment identity')
    if not isinstance(mime,str) or len(mime)>120 or type(data['size']) is not int or data['size']!=len(body) or not 0<len(body)<=MAX_FILE:
        raise ValueError('Invalid attachment length or MIME')
    if hashlib.sha256(body).hexdigest()!=digest:raise ValueError('Attachment digest mismatch')
    ext=Path(name).suffix.casefold();kind=classify(name)
    if ext in IMAGE_MIME:
        if mime not in IMAGE_MIME[ext]+(OCTET,):raise ValueError('Image MIME mismatch')
        if not ({'.png':body.startswith(b'\x89PNG\r\n\x1a\n'),'.jpg':body.startswith(b'\xff\xd8\xff'),
          '.jpeg':body.startswith(b'\xff\xd8\xff'),'.gif':body.startswith((b'GIF87a',b'GIF89a')),
          '.webp':body[:4]==b'RIFF' and body[8:12]==b'WEBP','.bmp':body.startswith(b'BM')}[ext]):raise ValueError('Image header mismatch')
    elif ext in DOC_MIME:
        if mime not in DOC_MIME[ext]+(OCTET,):raise ValueError('Document MIME mismatch')
        if not (body.startswith(b'%PDF-') if ext=='.pdf' else body.startswith(b'PK\x03\x04')):
            raise ValueError('Document header mismatch')
    elif kind=='audio' and ext=='.wav':
        if mime not in ('audio/wav','audio/x-wav','audio/wave','audio/vnd.wave',OCTET):
            raise ValueError('WAV MIME mismatch')
        if len(body)<44 or body[:4]!=b'RIFF' or body[8:12]!=b'WAVE' or struct.unpack('<I',body[4:8])[0]+8!=len(body):
            raise ValueError('WAV header mismatch')
        # Full PCM/chunk and decoded-length validation occurs before any
        # source capture is accepted by the original conversation store.
    elif kind=='text':
        if not (mime.startswith('text/') or mime in TEXT_EXTRA or mime==OCTET):raise ValueError('Text MIME mismatch')
        # Original extraction supports UTF-8. Do not accept binary executables
        # masquerading as text, or import/execute code on transfer.
        try:body.decode('utf-8-sig')
        except UnicodeDecodeError:raise ValueError('Attachment is not UTF-8 text') from None
        if b'\0' in body:raise ValueError('Binary content in text attachment')
    else:raise ValueError('Unsupported original Cobble attachment type')

def cleanup(db):
    # Only unsubmitted files are disposable; preserve original attached sources.
    db.execute('PRAGMA secure_delete=ON')
    db.execute('DELETE FROM mobile_uploads WHERE request_key IS NULL AND uploaded<?',(int(time.time())-MAX_AGE,))
    db.execute("""UPDATE mobile_uploads SET body=NULL WHERE request_key IS NOT NULL AND body IS NOT NULL AND EXISTS
      (SELECT 1 FROM shared_requests r WHERE r.device=mobile_uploads.device AND r.request_key=mobile_uploads.request_key AND r.error IS NOT NULL)""")
    db.execute("""DELETE FROM mobile_uploads WHERE request_key IS NULL AND NOT EXISTS
      (SELECT 1 FROM shared_grants g JOIN devices d ON d.id=g.device WHERE g.device=mobile_uploads.device AND g.project=mobile_uploads.project)""")

def stage(db,device,project,data,body):
    validate(data,body);cleanup(db)
    thread=data['thread'];ident=data['file_id']
    binding=(project,thread,data['name'],data['mime'],data['digest'],len(body))
    old=db.execute('SELECT project,thread,name,mime,digest,size FROM mobile_uploads WHERE device=? AND file_id=?',(device,ident)).fetchone()
    if old:
        if old!=binding:raise ValueError('File identity reused with different content or scope')
    else:
        count,total=db.execute('SELECT count(*),coalesce(sum(size),0) FROM mobile_uploads WHERE device=? AND body IS NOT NULL',(device,)).fetchone()
        if count>=MAX_FILES or total+len(body)>MAX_TOTAL:raise BlockingIOError('Mobile staged-file limit reached')
        db.execute('INSERT INTO mobile_uploads(device,file_id,project,thread,name,mime,digest,size,uploaded,body) VALUES(?,?,?,?,?,?,?,?,?,?)',
           (device,ident,*binding,int(time.time()),body))
    return {'file_id':ident,'digest':data['digest'],'size':len(body)}

def bind(db,device,project,thread,key,files):
    if not isinstance(files,list) or not 1<=len(files)<=MAX_FILES or any(not isinstance(f,str) or not re.fullmatch(ID,f) for f in files) or len(set(files))!=len(files):
        raise ValueError('Invalid attachment list')
    rows=[]
    for ident in files:
        row=db.execute('SELECT project,thread,request_key,size FROM mobile_uploads WHERE device=? AND file_id=?',(device,ident)).fetchone()
        if not row or row[:2]!=(project,thread) or row[2] not in (None,key):raise PermissionError('Attachment is not in this conversation or already used')
        rows.append(row)
    if sum(r[3] for r in rows)>MAX_TOTAL:raise ValueError('Attachment size exceeded')
    # File order is the stable file-id order in the original transcript.
    for ident in files:db.execute('UPDATE mobile_uploads SET request_key=? WHERE device=? AND file_id=?',(key,device,ident))

def private_child(folder,name):
    path=Path(folder)/name;path.mkdir(mode=0o700,exist_ok=True)
    if path.is_symlink() or not path.is_dir() or bool(getattr(path.stat(),'st_file_attributes',0)&0x400):
        raise ValueError('Attachment staging contains an untrusted path')
    return path

def regular_private(path):
    try:
        stat=path.lstat()
        return path.is_file() and not path.is_symlink() and not bool(getattr(stat,'st_file_attributes',0)&0x400) and stat.st_nlink==1
    except OSError:return False

def existing_private_directory(folder,components):
    path=Path(folder)
    for name in components:
        path=path/name
        if path.is_symlink() or not path.is_dir() or bool(getattr(path.stat(),'st_file_attributes',0)&0x400):return None
    return path

def cleanup_materialized(db,folder,store,*,revoking=False):
    """Only failed/explicitly revoked pending materializations; never accepted files.
    Run on the original Tk owner thread. Exact original source or receipt wins.
    """
    if revoking:
        db.execute("""UPDATE mobile_uploads SET cleanup_requested=1 WHERE request_key IS NOT NULL AND EXISTS
          (SELECT 1 FROM shared_requests r WHERE r.device=mobile_uploads.device AND r.request_key=mobile_uploads.request_key AND r.original_id IS NULL AND r.result_chat IS NULL)""")
    rows=db.execute("""SELECT u.device,u.file_id,u.name,u.digest,u.size,u.request_key
      FROM mobile_uploads u LEFT JOIN shared_requests r ON r.device=u.device AND r.request_key=u.request_key
      WHERE u.cleanup_checked=0 AND (u.cleanup_requested=1 OR r.error IS NOT NULL) ORDER BY u.uploaded LIMIT 40""").fetchall()
    for device,ident,name,digest,size,key in rows:
        # Metadata came from signed validated upload. Revalidate before using any path.
        if not re.fullmatch(HASH,device) or not re.fullmatch(ID,ident) or not re.fullmatch(ID,key) or not re.fullmatch(SAFE_NAME,name) or '..' in name:
            continue
        try:root=existing_private_directory(folder,('attachments',device,ident))
        except OSError:continue
        if root is not None:
            path=root/name;partial=root/('.part-'+ident)
            def remove():
                # Do not delete replaced/tampered content or a linked object.
                if regular_private(path) and path.stat().st_size==size and hashlib.sha256(path.read_bytes()).hexdigest()==digest:path.unlink()
                if regular_private(partial) and partial.stat().st_size<=size:partial.unlink()
                try:root.rmdir()
                except OSError:pass
            try:store.remove_unlinked_mobile_stage(device+':'+key,[path,partial],remove)
            except OSError:continue # retained for a later safe retry
        db.execute('PRAGMA secure_delete=ON')
        db.execute('UPDATE mobile_uploads SET cleanup_checked=1,body=NULL WHERE device=? AND file_id=?',(device,ident))

def materialize(db,folder,device,project,thread,key):
    from .media_tools import validate_attachment
    rows=db.execute('SELECT file_id,name,digest,size,body FROM mobile_uploads WHERE device=? AND project=? AND thread=? AND request_key=? ORDER BY file_id',(device,project,thread,key)).fetchall()
    if not rows:return []
    root=private_child(folder,'attachments');root=private_child(root,device)
    paths=[]
    for ident,name,digest,size,body in rows:
        directory=private_child(root,ident);path=directory/name
        if path.exists() or path.is_symlink():
            if path.is_symlink() or not path.is_file() or bool(getattr(path.stat(),'st_file_attributes',0)&0x400) or path.stat().st_size!=size or hashlib.sha256(path.read_bytes()).hexdigest()!=digest:
                raise ValueError('Existing original attachment changed')
        else:
            if body is None or len(body)!=size or hashlib.sha256(body).hexdigest()!=digest:raise ValueError('Attachment body missing or changed')
            # A deterministic, separately recorded staging name makes a crash
            # before final rename recoverable without sweeping unrelated files.
            tmp=directory/('.part-'+ident)
            if tmp.exists() or tmp.is_symlink():
                if not regular_private(tmp) or tmp.stat().st_size>size:raise ValueError('Unexpected partial attachment')
                tmp.unlink()
            created=False
            try:
                with tmp.open('xb') as f:
                    created=True;f.write(body);f.flush();os.fsync(f.fileno())
                os.replace(tmp,path)
            finally:
                if created and regular_private(tmp):tmp.unlink()
        paths.append(str(validate_attachment(path)))
    return paths
