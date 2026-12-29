"""Reformat only independently generated original audio to match an owner recording.

No source recording is opened here. Resampling is not time stretching.
The native composer generates enough original music; a subsecond excess
is trimmed only from the new segment, with a short end fade.
"""
from __future__ import annotations
import math, os, struct, tempfile
from pathlib import Path
from .source_binding import canonical,digest,hash_file,json_file,safe
from .wav_intake import _inspect
from .exact_prefix_assembly import MAX_RIFF_BYTES
CODECS={8:('pcm_u8','u8'),16:('pcm_s16le','s16le'),24:('pcm_s24le','s24le'),32:('pcm_s32le','s32le')}

def convert(segment,root,source_audio,frames,*,cancelled,stage,runner=None,tools=None):
    from deepthort_local import long_music as c
    from deepthort_local import video_render
    if cancelled():raise ValueError('New segment conversion cancelled')
    segment=Path(segment);root=Path(root);safe(segment);safe(root,directory=True)
    rate=source_audio['sample_rate'];channels=source_audio['channels'];bits=source_audio['bits']
    if type(frames) is not int or frames<=0 or channels not in (1,2) or bits not in CODECS or not 8000<=rate<=192000:
        raise ValueError('Invalid requested PCM segment profile')
    native=_inspect(segment,max_bytes=MAX_RIFF_BYTES)
    if (native['sample_rate'],native['channels'],native['bits'],native['frames'])==(rate,channels,bits,frames):
        return segment,native
    generated=math.ceil(frames/rate)
    if native['sample_rate']!=c.RATE or native['frames']!=generated*c.RATE or native['channels']!=2 or native['bits']!=16:
        raise ValueError('Independent native segment does not match exact generated duration')
    # No padding, looping, moving the source boundary, or time stretching.
    align=channels*(bits//8);size=frames*align;padded=size+size%2
    if padded+36>2**32-1:raise ValueError('New segment exceeds standard WAV capacity')
    source_hash=hash_file(segment)
    identity={'source_hash':source_hash,'native':native,'target_profile':[rate,channels,bits],'target_frames':frames}
    out=root/'new-segment.wav';rp=root/'new-segment-conversion.json'
    orphan=os.path.lexists(out) and not os.path.lexists(rp)
    if orphan:safe(out)
    elif os.path.lexists(out) or os.path.lexists(rp):
        receipt,_=json_file(rp)
        a=_inspect(out,max_bytes=MAX_RIFF_BYTES)
        if receipt!=dict(identity=identity,audio=a,sha256=hash_file(out)):
            raise ValueError('Saved converted new segment differs')
        return out,a
    runner=runner or video_render.native_runner;tools=tools or video_render.tools
    ff,_=tools()
    codec,rawfmt=CODECS[bits]
    filters=f'aresample={rate},atrim=end_sample={frames}'
    if frames!=generated*rate:
        fade=min(frames,max(1,rate//20));filters+=f',afade=t=out:ss={frames-fade}:ns={fade}'
    stage('Match independently composed new audio to original PCM format and exact remaining frame count')
    with tempfile.TemporaryDirectory(prefix='new-pcm-',dir=root) as tmp:
        folder=Path(tmp);raw=folder/'new.raw';wav=folder/'new.wav'
        args=[ff,'-hide_banner','-loglevel','error','-nostdin','-n','-protocol_whitelist','file','-i',str(segment),
            '-map','0:a:0','-map_metadata','-1','-threads','1','-af',filters,'-ar',str(rate),'-ac',str(channels),
            '-c:a',codec,'-f',rawfmt,str(raw)]
        runner(args,folder,cancelled,300)
        if cancelled():raise ValueError('New segment conversion cancelled')
        if safe(raw).st_size!=size:raise ValueError('Converted segment has wrong frame count; no padding applied')
        with raw.open('rb') as inp,wav.open('xb') as f:
            f.write(struct.pack('<4sI4s4sIHHIIHH4sI',b'RIFF',36+padded,b'WAVE',b'fmt ',16,1,channels,rate,rate*align,align,bits,b'data',size))
            while block:=inp.read(1024*1024):
                if cancelled():raise ValueError('New segment conversion cancelled')
                f.write(block)
            if size%2:f.write(b'\0')
            f.flush();os.fsync(f.fileno())
        a=_inspect(wav,max_bytes=MAX_RIFF_BYTES)
        if a['frames']!=frames or (a['sample_rate'],a['channels'],a['bits'])!=(rate,channels,bits) or hash_file(segment)!=source_hash:
            raise ValueError('New segment conversion changed source or timing')
        receipt=dict(identity=identity,audio=a,sha256=hash_file(wav))
        if cancelled():raise ValueError('New segment conversion cancelled')
        if orphan:
            # An interruption between publish and receipt creation may leave
            # exactly the deterministic converted bytes. Recover only after
            # re-rendering and matching the complete file; never adopt another
            # output or remove an unknown pre-existing file.
            if hash_file(out)!=receipt['sha256'] or _inspect(out,max_bytes=MAX_RIFF_BYTES)!=a:
                raise ValueError('Interrupted converted output differs from verified rerender')
            c.write_once(rp,receipt)
        else:
            os.link(wav,out)
            try:c.write_once(rp,receipt)
            except BaseException:
                out.unlink();raise
    return out,a
