"""Host-side exact decoded-prefix assembly for authorized provided WAV audio.

The caller must already verify the source via the authenticated submission
ledger and the independently created ORIGINAL new segment via the generation
ledger. This helper does not discover, recreate, or generate musical material.
It preserves all original PCM frames and verifies the two contiguous spans.
"""
from __future__ import annotations
import hashlib, os, re, struct, tempfile, wave
from .wav_intake import _check, _hash, _inspect, _local_absolute
MAX_RIFF_BYTES=2**32+7
def _check_cancel(cancel):
    if cancel():raise InterruptedError('Audio assembly cancelled')

def _format(d):
    return d['channels'],d['bits'],d['sample_rate']

def _read_span(reader, frames, align, sink, cancel):
    h=hashlib.sha256()
    while frames:
        _check_cancel(cancel)
        n=min(frames,65536);raw=reader.readframes(n)
        if len(raw)!=n*align:raise ValueError('Incomplete source PCM span')
        if sink is not None:sink.write(raw)
        h.update(raw);frames-=n
    return h.hexdigest()

def _audit(path, source_audio, segment_audio, target_frames, cancel):
    actual=_inspect(path,max_bytes=MAX_RIFF_BYTES)
    if _format(actual)!=_format(source_audio) or actual['frames']!=target_frames:
        raise ValueError('Output format/duration mismatch')
    align=actual['channels']*(actual['bits']//8)
    with wave.open(str(path),'rb') as reader:
        a=_read_span(reader,source_audio['frames'],align,None,cancel)
        b=_read_span(reader,segment_audio['frames'],align,None,cancel)
        if reader.readframes(1):raise ValueError('Unexpected extra PCM frames')
    if (a,b)!=(source_audio['pcm_sha256'],segment_audio['pcm_sha256']):
        raise ValueError('Exact source/new segment audio span mismatch')
    return {'source_prefix_verified':True,'new_segment_verified':True,'frames':target_frames,
        'seconds':target_frames/actual['sample_rate'],'audio':actual,'output_sha256':_hash(path)}

def assemble(source,source_receipt,segment,segment_receipt,output,*,cancel=lambda:False):
    """Combine only preverified owner file and independent original render.

    segment_receipt must be supplied by host-owned verified generation ledger,
    not by model output or the owner prompt. Existing valid output may be
    reused; never replace a different existing output.
    """
    _check_cancel(cancel)
    source,segment,output=map(_local_absolute,(source,segment,output))
    if len({source,segment,output})!=3:
        raise ValueError('Separate source, original new segment and output required')
    if output.suffix.casefold()!='.wav' or os.path.lexists(output) and not output.is_file():
        raise ValueError('Expected a separate PCM WAV output')
    if source_receipt.get('schema')!='cobble-attached-audio-intake-v1':
        raise ValueError('Authorized attached source receipt required')
    if segment_receipt.get('provenance')!='cobble-original-new-segment' or segment_receipt.get('native_generation_verified') is not True:
        raise ValueError('Independent original new segment receipt required')
    for receipt in (source_receipt,segment_receipt):
        if not isinstance(receipt.get('sha256'),str) or not re.fullmatch(r'[0-9a-f]{64}',receipt['sha256']):
            raise ValueError('Missing trusted audio receipt digest')
    a=_inspect(source);b=_inspect(segment,max_bytes=MAX_RIFF_BYTES)
    if _hash(source)!=source_receipt['sha256'] or _hash(segment)!=segment_receipt['sha256']:
        raise ValueError('Source or original segment differs from trusted bytes')
    if os.path.samefile(source,segment) or a['pcm_sha256']==b['pcm_sha256']:
        raise ValueError('The new segment cannot simply replay the complete original')
    if a!=source_receipt['audio'] or b!=segment_receipt['audio']:
        raise ValueError('Audio inspection differs from trusted evidence')
    if _format(a)!=_format(b):raise ValueError('New segment PCM format must match original')
    target=source_receipt['target_frames']
    if type(target) is not int or target!=a['frames']+b['frames']:
        raise ValueError('New segment must fill exactly the requested additional frames')
    channels,bits,rate=_format(a);align=channels*(bits//8);n=align*target
    padded=n+n%2
    if padded+36>2**32-1:raise ValueError('Requested output exceeds standard WAV RIFF capacity')
    if os.path.lexists(output):
        _check(output)
        return _audit(output,a,b,target,cancel)
    tmp=None
    try:
        with tempfile.NamedTemporaryFile(dir=output.parent,prefix='assembly-',delete=False) as f:
            tmp=type(output)(f.name)
            # Canonical standard PCM container including odd data padding.
            f.write(struct.pack('<4sI4s4sIHHIIHH4sI',b'RIFF',36+padded,b'WAVE',b'fmt ',16,
                   1,channels,rate,rate*align,align,bits,b'data',n))
            for path,expected in ((source,a),(segment,b)):
                with wave.open(str(path),'rb') as reader:
                    h=_read_span(reader,expected['frames'],align,f,cancel)
                if h!=expected['pcm_sha256']:raise ValueError('Input changed during assembly')
            if n%2:f.write(b'\0')
            f.flush();os.fsync(f.fileno())
        evidence=_audit(tmp,a,b,target,cancel)
        if _hash(source)!=source_receipt['sha256'] or _hash(segment)!=segment_receipt['sha256']:
            raise ValueError('Input changed during assembly')
        _check_cancel(cancel)
        # NTFS/POSIX hard-link creation is atomic, fails if destination exists.
        # Original and appended source aren't modified. No overwrite fallback.
        try:os.link(tmp,output)
        except FileExistsError:
            _check(output)
            return _audit(output,a,b,target,cancel)
        return evidence
    finally:
        if tmp is not None:tmp.unlink(missing_ok=True)
