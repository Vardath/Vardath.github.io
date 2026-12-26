"""Staged local-only audio intake for requests explicitly carrying one owner file.

This is only an intake and provenance primitive, not an extension composer.
Caller must invoke capture on the authenticated submission path before queuing;
never derive a file from an agent response or prompt filename. The snapshot is
immutable and source-row scoped. No remote fetch or music reconstruction.
"""
from __future__ import annotations
import hashlib, json, os, re, stat, struct, tempfile, wave
from pathlib import Path

SCHEMA = 'cobble-attached-audio-intake-v1'
MAX_BYTES = 24 * 1024 * 1024  # existing general desktop attachment limit

def _canonical(x):
    return json.dumps(x, sort_keys=True, separators=(',', ':'), ensure_ascii=False, allow_nan=False).encode('utf-8')

def _digest(x):
    return hashlib.sha256(x).hexdigest()

def _identity(st):
    return (st.st_dev, st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns)

def _check(path, directory=False):
    st = path.lstat()
    if stat.S_ISLNK(st.st_mode) or getattr(st, 'st_file_attributes', 0) & 0x400:
        raise ValueError('Linked audio source path rejected')
    if not (stat.S_ISDIR(st.st_mode) if directory else stat.S_ISREG(st.st_mode)):
        raise ValueError('Unexpected audio source file type')
    return st

def _local_absolute(value):
    p = Path(value)
    if not p.is_absolute() or str(p).startswith(('//', '\\\\')) or '..' in p.parts:
        raise ValueError('Only an explicit local absolute attachment path is allowed')
    for ancestor in reversed(p.parents):
        _check(ancestor, True)
    return p

def _binding(request, recognize):
    if request.get('mode') != 'chat' or type(request.get('id')) is not int or request['id'] < 1:
        raise ValueError('Audio intake requires an authenticated chat request')
    project, chat, prompt = (request.get(k) for k in ('project', 'chat_id', 'prompt'))
    if not all(isinstance(x,str) and x.strip() for x in (project,chat,prompt)):
        raise ValueError('Missing request scope')
    intent = recognize(prompt)
    if intent is None:
        raise ValueError('No explicit extension request')
    paths = request.get('attachments')
    if isinstance(paths,str):
        paths=json.loads(paths)
    if not isinstance(paths,list) or len(paths)!=1 or not isinstance(paths[0],str):
        raise ValueError('Attach exactly one local audio source')
    # No arbitrary named source, search, or competing completed-song identity.
    if re.search(r'(?i)\brequest\s*#\s*\d+\b|https?://', prompt):
        raise ValueError('Ambiguous attached audio source')
    if not re.search(r'(?i)\b(?:this|attached|uploaded)\s+(?:original\s+)?(?:song|track|music|audio|composition|instrumental)\b', prompt):
        raise ValueError('Identify the attached recording explicitly as the source')
    p = Path(paths[0])
    if p.suffix.casefold() != '.wav':
        raise ValueError('Attached source currently requires a PCM WAV; no automatic substitution')
    binding={'schema':SCHEMA,'request_id':request['id'],'project':project,'chat_id':chat,
               'prompt_sha256':_digest(prompt.encode('utf-8')),'path_sha256':_digest(paths[0].encode('utf-8'))}
    nonce=request.get('_host_capture_nonce')
    if nonce is not None:
        if not isinstance(nonce,str) or not re.fullmatch(r'[0-9a-f]{32}',nonce):
            raise ValueError('Invalid host-only audio capture identity')
        binding['host_capture_nonce']=nonce
    return p,binding,intent

def _inspect(path, *, max_bytes=MAX_BYTES):
    size=_check(path).st_size
    if not 44<=size<=max_bytes:raise ValueError('Audio attachment size invalid')
    # Ensure RIFF length, chunks and PCM header are self-consistent; wave alone
    # can silently accept a truncated data chunk.
    with path.open('rb') as f:
        header=f.read(12)
        if header[:4]!=b'RIFF' or header[8:12]!=b'WAVE' or struct.unpack('<I',header[4:8])[0]+8!=size:
            raise ValueError('Invalid RIFF length or signature')
        fmt=None;data_size=None
        while f.tell()<size:
            b=f.read(8)
            if len(b)!=8:raise ValueError('Truncated RIFF chunk')
            tag,n=struct.unpack('<4sI',b)
            end=f.tell()+n+(n%2)
            if end>size:raise ValueError('Truncated RIFF payload')
            if tag==b'fmt ':
                if fmt is not None or n!=16:raise ValueError('Audio intake requires a single standard PCM format chunk')
                fmt=struct.unpack('<HHIIHH',f.read(16))
            elif tag==b'data':
                if data_size is not None:raise ValueError('Duplicate RIFF data chunk')
                data_size=n
            f.seek(end)
        if fmt is None or data_size is None:raise ValueError('Missing audio format or data')
    encoding,channels,rate,byte_rate,align,bits=fmt
    if encoding!=1 or channels not in (1,2) or bits not in (8,16,24,32) or not 8000<=rate<=192000:
        raise ValueError('Only standard mono/stereo integer PCM supported')
    if align!=channels*(bits//8) or byte_rate!=rate*align or not data_size or data_size%align:
        raise ValueError('PCM block alignment differs')
    frames=data_size//align
    h=hashlib.sha256()
    with wave.open(str(path),'rb') as w:
        if (w.getnchannels(),w.getsampwidth(),w.getframerate(),w.getnframes())!=(channels,bits//8,rate,frames):
            raise ValueError('PCM metadata differs from decoder')
        remaining=frames
        while remaining:
            n=min(remaining,65536)
            block=w.readframes(n)
            if len(block)!=n*align:raise ValueError('Incomplete PCM decode')
            h.update(block);remaining-=n
    return {'channels':channels,'bits':bits,'sample_rate':rate,'frames':frames,'pcm_sha256':h.hexdigest()}

def _windows_open(src):
    """Pin a regular file with read sharing only; reject final reparse points."""
    import ctypes as c
    from ctypes import wintypes as w
    import msvcrt
    k=c.WinDLL('kernel32',use_last_error=True)
    open_file=k.CreateFileW
    open_file.argtypes=[w.LPCWSTR,w.DWORD,w.DWORD,c.c_void_p,w.DWORD,w.DWORD,w.HANDLE]
    open_file.restype=w.HANDLE
    close=k.CloseHandle
    close.argtypes=[w.HANDLE];close.restype=w.BOOL
    # GENERIC_READ, FILE_SHARE_READ, OPEN_EXISTING, OPEN_REPARSE_POINT.
    handle=open_file(str(src),0x80000000,1,None,3,0x00200000,None)
    if handle==c.c_void_p(-1).value:
        raise c.WinError(c.get_last_error())
    try:
        fd=msvcrt.open_osfhandle(handle,os.O_RDONLY|os.O_BINARY)
    except BaseException:
        close(handle)
        raise
    try:
        return os.fdopen(fd,'rb')
    except BaseException:
        os.close(fd)
        raise


def _windows_identity(f):
    """Compare like-for-like native handle IDs, not CRT fstat vs path lstat."""
    import ctypes as c
    from ctypes import wintypes as w
    import msvcrt
    class Info(c.Structure):
        _fields_=[('attributes',w.DWORD),('creation',w.FILETIME),
                  ('access',w.FILETIME),('write',w.FILETIME),
                  ('volume',w.DWORD),('size_hi',w.DWORD),('size_lo',w.DWORD),
                  ('links',w.DWORD),('index_hi',w.DWORD),('index_lo',w.DWORD)]
    class FileId(c.Structure):
        _fields_=[('volume',c.c_ulonglong),('identifier',c.c_ubyte*16)]
    k=c.WinDLL('kernel32',use_last_error=True)
    get_type=k.GetFileType
    get_type.argtypes=[w.HANDLE];get_type.restype=w.DWORD
    get_info=k.GetFileInformationByHandle
    get_info.argtypes=[w.HANDLE,c.POINTER(Info)];get_info.restype=w.BOOL
    get_id=k.GetFileInformationByHandleEx
    get_id.argtypes=[w.HANDLE,c.c_int,c.c_void_p,w.DWORD];get_id.restype=w.BOOL
    handle=msvcrt.get_osfhandle(f.fileno())
    info=Info();fid=FileId()
    if get_type(handle)!=1 or not get_info(handle,c.byref(info)):
        raise ValueError('Audio source is not a regular disk file')
    if info.attributes & (0x400|0x10):
        raise ValueError('Linked audio source path rejected')
    # FileIdInfo (18) provides a 128-bit identifier, including on ReFS.
    if not get_id(handle,18,c.byref(fid),c.sizeof(fid)):
        # Older filesystems may lack FileIdInfo. The documented 64-bit ID
        # is sufficient on those filesystems; fail closed without an ID.
        identifier=(info.volume,info.index_hi,info.index_lo)
        if not (info.index_hi or info.index_lo):
            raise ValueError('Audio source has no verifiable file identity')
    else:
        identifier=(fid.volume,bytes(fid.identifier))
        if not any(fid.identifier):
            raise ValueError('Audio source has no verifiable file identity')
    return (identifier,(info.size_hi<<32)|info.size_lo,
            info.creation.dwHighDateTime,info.creation.dwLowDateTime,
            info.write.dwHighDateTime,info.write.dwLowDateTime,info.attributes)


def _copy_windows(src,out):
    _local_absolute(src)
    _check(src)
    with _windows_open(src) as f:
        before=_windows_identity(f);size=before[1]
        if not 44<=size<=MAX_BYTES:raise ValueError('Audio attachment size invalid')
        _local_absolute(src);_check(src)
        with _windows_open(src) as current:
            if _windows_identity(current)!=before:raise ValueError('Audio changed before capture')
        h=hashlib.sha256();count=0
        while True:
            b=f.read(1024*1024)
            if not b:break
            count+=len(b)
            if count>size:raise ValueError('Audio grew during capture')
            h.update(b);out.write(b)
        _local_absolute(src);_check(src)
        with _windows_open(src) as current:
            if count!=size or _windows_identity(f)!=before or _windows_identity(current)!=before:
                raise ValueError('Audio changed during capture')
        return h.hexdigest(),count


def _copy(src, out):
    if os.name=='nt':
        return _copy_windows(src,out)
    prior=_check(src)
    if not 44<=prior.st_size<=MAX_BYTES:raise ValueError('Audio attachment size invalid')
    h=hashlib.sha256()
    flags=os.O_RDONLY|getattr(os,'O_BINARY',0)|getattr(os,'O_NOFOLLOW',0)
    with os.fdopen(os.open(src,flags),'rb') as f:
        if _identity(os.fstat(f.fileno()))!=_identity(prior):raise ValueError('Audio changed before capture')
        count=0
        while True:
            b=f.read(1024*1024)
            if not b:break
            count+=len(b)
            if count>prior.st_size:raise ValueError('Audio grew during capture')
            h.update(b);out.write(b)
        if count!=prior.st_size or _identity(os.fstat(f.fileno()))!=_identity(prior) or _identity(_check(src))!=_identity(prior):
            raise ValueError('Audio changed during capture')
    return h.hexdigest(),count

def _hash(path):
    h=hashlib.sha256()
    before=_check(path)
    with path.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
    if _identity(_check(path))!=_identity(before):raise ValueError('Snapshot changed during read')
    return h.hexdigest()

def _root(state,binding,*,create=True):
    base=_local_absolute(state);_check(base,True)
    parent=base/'attached-audio-intake'
    if create:parent.mkdir(exist_ok=True)
    _check(parent,True)
    root=parent/('request-'+str(binding['request_id'])+'-'+_digest(_canonical(binding))[:32])
    if create:root.mkdir(exist_ok=True)
    _check(root,True)
    return root

def _target(intent,audio):
    rate,frames=audio['sample_rate'],audio['frames']
    target=(frames if intent.mode=='additional' else 0)+intent.seconds*rate
    if target<=frames:raise ValueError('Requested extension must be longer than the source')
    return target

def verify(state,request,recognize):
    """Only use the snapshot when exact request identity and receipt match."""
    _,binding,intent=_binding(request,recognize)
    root=_root(state,binding,create=False)
    receipt_path=root/'receipt.json'
    if _check(receipt_path).st_size>8192:raise ValueError('Intake receipt too large')
    raw=receipt_path.read_bytes();receipt=json.loads(raw)
    if _canonical(receipt)!=raw:raise ValueError('Intake receipt changed or invalid')
    path=root/'source.wav'
    if receipt.get('binding')!=binding or receipt.get('sha256')!=_hash(path) or receipt.get('bytes')!=_check(path).st_size:
        raise ValueError('Audio intake receipt mismatch')
    if receipt.get('audio')!=_inspect(path):raise ValueError('Audio measurement mismatch')
    if receipt.get('schema')!=SCHEMA:raise ValueError('Invalid intake receipt schema')
    audio=receipt['audio']
    target=_target(intent,audio)
    if receipt.get('target_frames')!=target:raise ValueError('Target duration mismatch')
    return path,receipt

def capture(state,request,recognize):
    """Capture from trusted, authenticated submission only, before worker starts."""
    p,binding,intent=_binding(request,recognize)
    p=_local_absolute(p)
    root=_root(state,binding)
    receipt_path=root/'receipt.json';dest=root/'source.wav'
    if os.path.lexists(receipt_path):
        return verify(state,request,recognize)
    # Reuse the existing OS-managed lock; a dead worker releases it without
    # ever guessing a PID or removing another live worker's lock marker.
    from deepthort_local.intelligence_mode_readiness import _file_guard
    lock=root/'capture.lock'
    if os.path.lexists(lock):_check(lock)
    with _file_guard(lock):
        if os.path.lexists(receipt_path):
            return verify(state,request,recognize)
        tmp=None;receipt_tmp=None
        try:
            with tempfile.NamedTemporaryFile(dir=root,prefix='capture-',delete=False) as out:
                tmp=Path(out.name);sha,size=_copy(p,out);out.flush();os.fsync(out.fileno())
            audio=_inspect(tmp)
            target=_target(intent,audio)
            receipt={'schema':SCHEMA,'binding':binding,'sha256':sha,'bytes':size,'audio':audio,'target_frames':target}
            if os.path.lexists(dest):
                if _hash(dest)!=sha:raise ValueError('A previous partial source differs; submit a new request')
            else:os.replace(tmp,dest)
            # A crash during receipt creation cannot leave a partial accepted receipt.
            with tempfile.NamedTemporaryFile(dir=root,prefix='receipt-',delete=False) as f:
                receipt_tmp=Path(f.name);f.write(_canonical(receipt));f.flush();os.fsync(f.fileno())
            os.replace(receipt_tmp,receipt_path)
            return verify(state,request,recognize)
        finally:
            if tmp is not None:tmp.unlink(missing_ok=True)
            if receipt_tmp is not None:receipt_tmp.unlink(missing_ok=True)
