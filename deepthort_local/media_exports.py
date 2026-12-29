"""Verified requested-format media outputs from the app's own completed media.

Explicit, local FFmpeg argument lists. Never change file extensions without
encoding, pass model-authored commands, upload, or read arbitrary remote URLs.
"""
from __future__ import annotations
import array,hashlib,json,math,os,re,shutil,struct,tempfile,wave
from fractions import Fraction
from pathlib import Path
from . import video_render, musical_arrangement as midi
from .source_security import linked
from .reasoning_council import sha

# muxer, encoder, decoded codec, expected container names, lossless
AUDIO={
 'wav':('wav','pcm_s16le','pcm_s16le',('wav',),True),
 'flac':('flac','flac','flac',('flac',),True),
 'mp3':('mp3','libmp3lame','mp3',('mp3',),False),
 'ogg':('ogg','libvorbis','vorbis',('ogg',),False),
 'opus':('opus','libopus','opus',('ogg',),False),
 'm4a':('ipod','aac','aac',('mov','mp4','m4a'),False),
 'aac':('adts','aac','aac',('aac',),False),
 'aiff':('aiff','pcm_s16be','pcm_s16be',('aiff',),True),
 'wma':('asf','wmav2','wmav2',('asf',),False),
 'au':('au','pcm_s16be','pcm_s16be',('au',),True),
 'caf':('caf','pcm_s16le','pcm_s16le',('caf',),True),
 'mka':('matroska','flac','flac',('matroska',),True),
}
# muxer, video encoder/codec, audio encoder/codec, supported container signatures
VIDEO={
 'mp4':('mp4','libx264','h264','aac','aac',('mp4',)),
 'mov':('mov','libx264','h264','aac','aac',('mov',)),
 'mkv':('matroska','libx264','h264','aac','aac',('matroska',)),
 'webm':('webm','libvpx-vp9','vp9','libopus','opus',('webm',)),
 'avi':('avi','mpeg4','mpeg4','libmp3lame','mp3',('avi',)),
 'm4v':('mp4','libx264','h264','aac','aac',('mp4',)),
 'wmv':('asf','wmv2','wmv2','wmav2','wmav2',('asf',)),
 'ts':('mpegts','libx264','h264','aac','aac',('mpegts',)),
 'flv':('flv','libx264','h264','aac','aac',('flv',)),
 'ogv':('ogg','libtheora','theora','libvorbis','vorbis',('ogg',)),
}
ALIASES={'mid':'midi','aif':'aiff','matroska':'mkv','wave':'wav','oga':'ogg'}
KNOWN=set(AUDIO)|set(VIDEO)|{'midi'}|set(ALIASES)


def requested_formats(brief,kind):
    """Recognize explicit destination formats in a media creation brief."""
    if kind not in ('audio','video'):raise ValueError('Unknown media kind')
    if not isinstance(brief,str):raise ValueError('Expected ordinary-language brief')
    words='|'.join(sorted(KNOWN,key=lambda x:(-len(x),x)))
    pattern=rf'(?<![A-Za-z])(?:\.?({words}))(?![A-Za-z0-9])'
    tokens=[]
    for match in re.finditer(pattern,brief,re.I):
        before=brief[max(0,match.start()-35):match.start()].lower()
        after=brief[match.end():match.end()+24].lower()
        if re.search(r'\b(?:not|without|from|source|input)\s+(?:an?\s+)?$',before):continue
        if re.search(r'\b(?:source|input)\s*$',before):continue
        if re.match(r'\s+(?:source|input)\b',after):continue
        if re.match(r'\s+as\s+(?:the\s+)?(?:source|input)\b',after):continue
        # "as MP3", "in FLAC format", "an MP3 song", lists following an
        # explicit export directive, or a filename extension.
        explicit=(match.group(0).startswith('.') or
           re.search(r'\b(?:as|in|to|format|formats|output|export|save|deliver)(?:\s+an?)?\s*$',before) or
           re.match(r'\s+(?:format|file|song|track|audio|video)\b',after) or
           tokens and re.search(r'(?:[,/;]|\band\b)\s*$',before) or
           # Common chat shorthand: "make a song, MP3 please" or "FLAC".
           # Short ambiguous aliases such as MID, TS, AU and WAVE still
           # require an explicit directive unless written as an extension.
           (match.group(1).lower() not in {'mid','ts','au','wave','aif','oga','caf','mov'} and
            re.search(r'(?:[,;:]|[.!?]|\b(?:song|music|track|video|movie))\s*$',before) and
            re.match(r'\s*(?:please\b|thanks\b|[,/;.!?]|$|and\b)',after)))
        if explicit:
            fmt=ALIASES.get(match.group(1).lower(),match.group(1).lower())
            valid=set(AUDIO)|{'midi'} if kind=='audio' else set(VIDEO)
            if fmt not in valid:raise ValueError('Requested '+fmt+' is not a supported '+kind+' output')
            if fmt not in tokens:tokens.append(fmt)
    # Explicit unfamiliar extension: do not silently fall back.
    for pattern in (r'(?i)\b(?:as|in|to|format)\s+\.(\w{2,8})\b',
                    r'(?i)\b(?:as|in|to)\s+(?:an?\s+)?([A-Za-z0-9]{2,9})\s+format\b',
                    r'\b(?i:export|save|output)\s+(?i:as|to|in)\s+(?i:an?\s+)?([A-Z0-9]{2,9})\b'):
        for match in re.finditer(pattern,brief):
            if match[1].lower() not in KNOWN and not re.fullmatch(r'(?:\d+[pk]|hd|uhd|sd)',match[1],re.I):
                raise ValueError('Requested output '+match[1]+' needs a verified compatible codec/tool')
    return tokens or (['wav'] if kind=='audio' else ['mp4'])


def _safe(path):
    path=Path(path)
    if linked(path) or not path.is_file():raise ValueError('Missing or linked completed media source')
    return path.resolve(strict=True)


def _sha_file(path):
    return video_render.file_hash(path,limit=None)


def _source_wave(path):
    h=hashlib.sha256();peak=0
    with wave.open(str(path),'rb') as f:
        rate=f.getframerate();channels=f.getnchannels();frames=f.getnframes()
        if f.getsampwidth()!=2 or not 1<=channels<=2 or not rate or not frames:
            raise ValueError('Expected playable 16-bit PCM WAV source')
        while block:=f.readframes(8192):
            h.update(block)
            a=array.array('h',block)
            if os.sys.byteorder!='little':a.byteswap()
            peak=max(peak,max(abs(x) for x in a))
    if peak<32:raise ValueError('Source audio is silent')
    return rate,channels,frames,h.hexdigest()


def _pcm_meta(path,channels):
    h=hashlib.sha256();size=peak=0
    with path.open('rb') as f:
        while block:=f.read(65536):
            if len(block)%2:raise ValueError('Broken decoded PCM extent')
            h.update(block);size+=len(block)
            a=array.array('h',block)
            if os.sys.byteorder!='little':a.byteswap()
            if a:peak=max(peak,max(abs(x) for x in a))
    if size%(channels*2) or peak<32:raise ValueError('Decoded audio missing or silent')
    return size//(channels*2),h.hexdigest(),peak


def _probe(probe,path,folder,runner,cancelled,*,frames=False):
    cmd=[probe,'-v','error','-threads','1','-protocol_whitelist','file','-show_streams','-show_format','-of','json']
    if frames:cmd+=['-count_frames']
    # The supervised runner merges stdout/stderr into one bounded log.
    # FFprobe can report a decoder error even with exit code zero; keep its
    # machine-readable output separate and never discard those diagnostics.
    with tempfile.TemporaryDirectory(prefix='.probe-',dir=folder) as temp:
        report=Path(temp)/'metadata.json'
        diagnostic=runner(cmd+['-o',str(report),str(path)],folder,cancelled,300)
        if diagnostic.strip():
            raise ValueError('FFprobe reported an error for '+path.suffix+': '+diagnostic.strip()[-800:])
        if linked(report) or not report.is_file() or report.stat().st_size>1024*1024:
            raise ValueError('FFprobe did not write a bounded JSON report for '+path.suffix)
        try:meta=json.loads(report.read_text('utf8'))
        except (UnicodeError,ValueError) as err:
            raise ValueError('FFprobe returned invalid JSON for '+path.suffix) from err
        if not isinstance(meta,dict):raise ValueError('FFprobe metadata is not an object')
        return meta


def _container(meta,expected):
    if not set(meta.get('format',{}).get('format_name','').split(','))&set(expected):
        raise ValueError('Actual output container differs from requested format')


def _video_shape(meta):
    v=[x for x in meta.get('streams',[]) if x.get('codec_type')=='video']
    a=[x for x in meta.get('streams',[]) if x.get('codec_type')=='audio']
    if len(v)!=1 or len(a)!=1 or len(meta['streams'])!=2:raise ValueError('Expected one video and one audio track')
    v,a=v[0],a[0]
    rate=Fraction(v['avg_frame_rate']);duration=float(meta['format']['duration'])
    frames=int(v.get('nb_read_frames') or v.get('nb_frames') or 0)
    if rate<=0 or duration<=0 or not math.isfinite(duration) or not frames:raise ValueError('Invalid video timing evidence')
    return v,a,rate,duration,frames


def _audio_export(source,dst,fmt,folder,pair,runner,cancelled):
    ff,probe=pair;mux,encoder,codec,containers,lossless=AUDIO[fmt]
    rate,channels,frames,source_pcm=_source_wave(source)
    args=[ff,'-hide_banner','-loglevel','error','-nostdin','-n','-protocol_whitelist','file','-i',str(source),'-map','0:a:0',
          '-map_metadata','-1','-threads','1','-c:a',encoder]
    if fmt=='mp3':args+=['-b:a','128k']
    elif fmt in ('m4a','aac','wma','opus'):args+=['-b:a','96k']
    elif fmt=='ogg':args+=['-q:a','5']
    runner(args+['-f',mux,str(dst)],folder,cancelled,300)
    meta=_probe(probe,dst,folder,runner,cancelled);_container(meta,containers)
    streams=meta.get('streams',[])
    if len(streams)!=1 or streams[0].get('codec_name')!=codec or streams[0].get('channels')!=channels:
        raise ValueError('Actual encoded audio stream does not match request')
    out_rate=int(streams[0]['sample_rate'])
    if out_rate!=rate and not (fmt=='opus' and out_rate==48000):
        raise ValueError('Encoder unexpectedly changed source sample rate')
    pcm=folder/'decoded.pcm'
    runner([ff,'-hide_banner','-loglevel','error','-nostdin','-n','-xerror','-protocol_whitelist','file','-i',str(dst),
            '-map','0:a:0','-ar',str(rate),'-ac',str(channels),'-threads','1','-c:a','pcm_s16le','-f','s16le',str(pcm)],folder,cancelled,300)
    decoded_frames,digest,peak=_pcm_meta(pcm,channels)
    if lossless:
        if decoded_frames!=frames or digest!=source_pcm:raise ValueError('Lossless output failed exact PCM verification')
    elif abs(decoded_frames-frames)>round(rate*.12):raise ValueError('Decoded time changed beyond codec padding tolerance')
    return {'container':fmt,'codec':codec,'sample_rate':out_rate,'decoded_sample_rate':rate,'channels':channels,
            'target_frames':frames,'decoded_frames':decoded_frames,'decoded_seconds':decoded_frames/rate,'peak_pcm':peak,
            'source_pcm_sha256':source_pcm,'decoded_pcm_sha256':digest,'lossless_pcm_verified':lossless,'full_decode_verified':True}


def _video_export(source,dst,fmt,folder,pair,runner,cancelled):
    ff,probe=pair;mux,ve,vc,ae,ac,containers=VIDEO[fmt]
    original=_probe(probe,source,folder,runner,cancelled,frames=True)
    v,a,rate,duration,frames=_video_shape(original)
    cmd=[ff,'-hide_banner','-loglevel','error','-nostdin','-n','-threads','2','-filter_threads','1','-filter_complex_threads','1',
         '-protocol_whitelist','file','-i',str(source),'-map','0:v:0','-map','0:a:0','-map_metadata','-1']
    # Container-only changes do not needlessly decode/re-encode compatible
    # codecs. Preserve the original elementary streams and quality.
    remux=v['codec_name']==vc and a['codec_name']==ac
    if remux:cmd+=['-c','copy']
    else:
        cmd+=['-threads','2','-c:v',ve,'-pix_fmt','yuv420p','-c:a',ae]
        if ve=='libx264':cmd+=['-preset','veryfast','-crf','20']
        elif ve=='libvpx-vp9':cmd+=['-crf','28','-b:v','0','-deadline','good','-cpu-used','4','-row-mt','0','-tile-columns','0']
        else:cmd+=['-q:v','4']
        cmd+=['-b:a','128k']
    runner(cmd+['-f',mux,str(dst)],folder,cancelled,300)
    recovery=None
    try:
        meta=_probe(probe,dst,folder,runner,cancelled,frames=True)
    except ValueError as exc:
        # Some builds of the actual Theora encoder produce an invalid
        # inter-frame block-QPI stream. Do not accept decoder diagnostics
        # or silently substitute a different codec. Retry from the original
        # with intra-only Theora frames, then perform the same full check.
        if (fmt!='ogv' or remux or not str(exc).startswith('FFprobe reported an error for .ogv:')
                or 'error in unpack_block_qpis' not in str(exc)):
            raise
        if linked(dst) or not dst.is_file():raise
        video_render.stop(cancelled)
        dst.unlink()
        runner(cmd+['-g','1','-f',mux,str(dst)],folder,cancelled,300)
        meta=_probe(probe,dst,folder,runner,cancelled,frames=True)
        recovery='theora_intra_only_after_invalid_block_qpi'
    _container(meta,containers)
    out_v,out_a,out_rate,out_duration,out_frames=_video_shape(meta)
    if (out_v['codec_name']!=vc or out_a['codec_name']!=ac or (out_v['width'],out_v['height'])!=(v['width'],v['height'])
       or out_rate!=rate or out_frames!=frames or out_a['channels']!=a['channels'] or abs(out_duration-duration)>.25):
        raise ValueError('Decoded media structure, frame count, dimensions or timing changed')
    runner([ff,'-hide_banner','-loglevel','error','-xerror','-nostdin','-threads','2','-protocol_whitelist','file','-i',str(dst),
            '-map','0:v:0','-map','0:a:0','-f','null','-'],folder,cancelled,300)
    return {'container':fmt,'video_codec':vc,'audio_codec':ac,'width':v['width'],'height':v['height'],
            'fps':str(rate),'frames':frames,'source_seconds':duration,'decoded_seconds':out_duration,
            'audio_channels':a['channels'],'full_decode_verified':True,'remux_without_reencoding':remux,
            'encoder_recovery':recovery}


def export(source,fmt,kind,*,cancelled=None,runner=None,tools=None):
    """Keep exact playable production source; publish a verified new output."""
    source=_safe(source);runner=runner or video_render.native_runner;tools=tools or video_render.tools
    table=AUDIO if kind=='audio' else VIDEO if kind=='video' else {}
    if fmt not in table:raise ValueError('Unsupported reviewed media output')
    if source.suffix.casefold()=='.'+fmt:return source,{'source_format':fmt,'source_already_verified':True}
    root=source.parent/'exports'
    root.mkdir(exist_ok=True)
    if linked(root):raise ValueError('Linked export directory')
    dest=root/(source.stem+'.'+fmt);receipt_path=root/(dest.name+'.receipt.json')
    pair=tuple(tools())
    from .action_guards import snapshot_file,verify_guards
    tool_guards=[snapshot_file(x,kind='stat') for x in pair]
    source_sha=_sha_file(source)
    identity={'source_sha256':source_sha,'format':fmt,'kind':kind,'tools':tool_guards}
    if dest.exists() or receipt_path.exists():
        if not dest.is_file() or not receipt_path.is_file() or linked(dest) or linked(receipt_path):raise ValueError('Incomplete or linked media export')
        receipt=json.loads(receipt_path.read_text('utf8'))
        if receipt['identity']!=identity or receipt['sha256']!=_sha_file(dest):
            raise ValueError('Existing media export changed')
        return dest,receipt
    with tempfile.TemporaryDirectory(prefix='.export-',dir=root) as temp:
        folder=Path(temp);out=folder/dest.name
        video_render.stop(cancelled);verify_guards(tool_guards)
        if shutil.disk_usage(root).free<source.stat().st_size*3+512*1024**2:raise ValueError('Insufficient media export disk space')
        evidence=(_audio_export if kind=='audio' else _video_export)(source,out,fmt,folder,pair,runner,cancelled)
        verify_guards(tool_guards);video_render.stop(cancelled)
        if _sha_file(source)!=source_sha or dest.exists() or receipt_path.exists():raise ValueError('Source or destination changed')
        receipt={'identity':identity,'sha256':_sha_file(out),'verification':evidence}
        staged_receipt=folder/'receipt.json';staged_receipt.write_text(json.dumps(receipt,sort_keys=True),encoding='utf8')
        # No destination overwrite; hard links work on local NTFS/exFAT fallback
        # is not claimed. A partial publication fails closed on subsequent use.
        os.link(out,dest)
        try:os.link(staged_receipt,receipt_path)
        except BaseException:dest.unlink();raise
    return dest,receipt


def _read_midi(raw,expected_ticks,expected_parts):
    """Independent bounded parser for the generated full-song type-1 SMF."""
    if len(raw)>32*1024**2 or raw[:8]!=b'MThd\x00\x00\x00\x06':raise ValueError('Invalid full MIDI file')
    fmt,count,division=struct.unpack_from('>HHH',raw,8)
    if fmt!=1 or count!=expected_parts+1 or division!=midi.PPQ:raise ValueError('MIDI header mismatch')
    cursor=14;tracks=[]
    for _ in range(count):
        if raw[cursor:cursor+4]!=b'MTrk' or cursor+8>len(raw):raise ValueError('Invalid MIDI track chunk')
        size=int.from_bytes(raw[cursor+4:cursor+8],'big');cursor+=8
        if size<4 or cursor+size>len(raw):raise ValueError('Truncated MIDI track')
        tracks.append(raw[cursor:cursor+size]);cursor+=size
    if cursor!=len(raw):raise ValueError('Trailing MIDI bytes')
    if tracks[0][:4]!=b'\x00\xff\x51\x03' or tracks[0][-3:]!=b'\xff\x2f\x00':raise ValueError('Missing MIDI tempo')
    tempo=int.from_bytes(tracks[0][4:7],'big')
    def variable(data,pos):
        n=0
        for _ in range(4):
            if pos>=len(data):raise ValueError('Truncated MIDI variable length')
            b=data[pos];pos+=1;n=(n<<7)|(b&127)
            if not b&128:return n,pos
        raise ValueError('MIDI variable length exceeded bound')
    end,offset=variable(tracks[0],7)
    if end!=expected_ticks or offset!=len(tracks[0])-3:raise ValueError('Conductor length mismatch')
    result=[]
    for ch,t in enumerate(tracks[1:]):
        if t[:3]!=b'\x00\xff\x03':raise ValueError('Missing part name')
        size,p=variable(t,3);name=t[p:p+size].decode('ascii');p+=size
        if t[p:p+2]!=bytes([0,0xc0|ch]):raise ValueError('Missing part program')
        program=t[p+2];p+=3;tick=0;active={};notes=[]
        while p<len(t):
            delta,p=variable(t,p);tick+=delta
            if tick>expected_ticks:raise ValueError('MIDI event exceeds song length')
            if t[p:]==b'\xff\x2f\x00':
                if tick!=expected_ticks or active:raise ValueError('Part track duration or dangling notes')
                p=len(t);break
            if p+3>len(t):raise ValueError('Truncated musical event')
            status,pitch,velocity=t[p:p+3];p+=3
            if status==(0x90|ch) and velocity>0 and pitch not in active:active[pitch]=(tick,velocity)
            elif status==(0x80|ch) and velocity==0 and pitch in active:
                start,vel=active.pop(pitch);notes.append([start,tick-start,pitch,vel])
            else:raise ValueError('Unexpected MIDI event')
        else:raise ValueError('Missing MIDI end-of-track')
        result.append({'name':name,'program':program,'notes':sorted(notes,key=lambda n:(n[0],n[2]))})
    return tempo,result


def join_song_midi(root,rows,receipts,seconds,bpm,*,cancelled=None):
    """Join the actual original phrase scores into one duration-correct MIDI."""
    root=Path(root);out=root/'complete'/'song.mid';proof=out.with_suffix('.mid.receipt.json')
    combined=None;elapsed=0;phrase_hashes=[];vocal_hashes=[]
    for row,receipt in zip(rows,receipts):
        video_render.stop(cancelled)
        file=_safe(root/f"phrase-{row['index']:04d}"/'section.mid')
        raw=file.read_bytes();digest=hashlib.sha256(raw).hexdigest()
        if digest!=receipt['midi_sha256'] or row!=receipt['grid']:raise ValueError('Phrase MIDI source changed')
        song=midi.inspect(raw)
        if 'vocal_midi_sha256' in receipt:
            voice=_safe(root/f"phrase-{row['index']:04d}"/'vocal.mid').read_bytes()
            voice_digest=hashlib.sha256(voice).hexdigest()
            if voice_digest!=receipt['vocal_midi_sha256']:raise ValueError('Vocal MIDI source changed')
            vocal_song=midi.inspect(voice)
            if vocal_song['bpm']!=bpm or len(vocal_song['parts'])!=1:raise ValueError('Unexpected vocal MIDI identity')
            song['parts']+=vocal_song['parts'];vocal_hashes.append(voice_digest)
        if song['bpm']!=bpm:raise ValueError('Phrase tempo changed')
        if combined is None:combined=[dict(name=p['name'],program=p['program'],notes=[]) for p in song['parts']]
        if len(combined)!=len(song['parts']):raise ValueError('Phrase part count changed')
        for p,d in zip(song['parts'],combined):
            if (p['name'],p['program'])!=(d['name'],d['program']):raise ValueError('Phrase MIDI instrument changed')
            for start,length,pitch,vel in p['notes']:
                if start+length>row['ticks']:raise ValueError('Phrase note exceeds allocated time')
                d['notes'].append([elapsed+start,length,pitch,vel])
        elapsed+=row['ticks'];phrase_hashes.append(digest)
    if not combined or len(rows)!=len(receipts) or Fraction(elapsed*60,bpm*midi.PPQ)!=seconds:
        raise ValueError('Complete MIDI target duration mismatch')
    tempo=round(60_000_000/bpm)
    tracks=[midi.chunk(b'\x00\xff\x51\x03'+tempo.to_bytes(3,'big')+midi.vlq(elapsed)+b'\xff\x2f\x00')]
    for channel,part in enumerate(combined):
        name=part['name'].encode('ascii');track=bytearray(b'\x00\xff\x03'+midi.vlq(len(name))+name+bytes((0,0xc0|channel,part['program'])))
        events=[]
        for start,length,pitch,vel in part['notes']:
            events.extend(((start,1,pitch,vel),(start+length,0,pitch,0)))
        cursor=0
        for tick,on,pitch,vel in sorted(events):
            track.extend(midi.vlq(tick-cursor)+bytes(((0x90 if on else 0x80)|channel,pitch,vel)));cursor=tick
        track.extend(midi.vlq(elapsed-cursor)+b'\xff\x2f\x00');tracks.append(midi.chunk(track))
    payload=b'MThd'+struct.pack('>IHHH',6,1,len(tracks),midi.PPQ)+b''.join(tracks)
    actual_tempo,actual_parts=_read_midi(payload,elapsed,len(combined))
    if actual_tempo!=tempo or actual_parts!=combined:raise ValueError('Complete MIDI decoded notes differ from authored score')
    record={'format':'midi','sha256':hashlib.sha256(payload).hexdigest(),'bpm':bpm,'ticks':elapsed,'duration_seconds':seconds,
            'parts':len(combined),'notes':sum(len(p['notes']) for p in combined),'phrase_midi_sha256':phrase_hashes,
            'vocal_phrase_midi_sha256':vocal_hashes,'full_symbolic_roundtrip_verified':True,'audio_waveform':False}
    from .long_music import write_once
    if out.exists():
        if linked(out) or out.read_bytes()!=payload:raise ValueError('Saved full song MIDI changed')
    else:
        fd,name=tempfile.mkstemp(prefix='.song-midi-',dir=out.parent)
        try:
            with os.fdopen(fd,'wb') as f:f.write(payload);f.flush();os.fsync(f.fileno())
            os.link(name,out)
        finally:
            if os.path.exists(name):os.unlink(name)
    write_once(proof,record)
    return out,record
