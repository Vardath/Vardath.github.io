"""Fixed offline video renderer for reviewed, locally acquired scene assets.

No model-generated commands, network inputs, silent installation or publication.
The native runner uses Triad's inherited Windows job and nested cleanup cap.
"""
import hashlib
import json
import math
import os
import re
import shutil
import tempfile
import time
import wave
from contextlib import contextmanager
import array
import sys
from pathlib import Path
from .video_planning import canonical,validate_plan
from .video_visuals import root_for,read_scene,inspect
from .local_speech import inspect_audio,json_read,BACKEND,voice_record,await_media_headroom
from .reasoning_council import sha

FPS=24
RATE=22050
DIMENSIONS={'16:9':(1920,1080),'9:16':(1080,1920),'1:1':(1080,1080)}
MAX_FILE=512*1024**2
MEMORY=512*1024**2

class MissingTools(ValueError):pass
class RenderStoragePressure(RuntimeError):pass

def stop(cancelled):
    if cancelled and cancelled():raise ValueError('Video rendering cancelled or deferred')

def file_hash(path,limit=MAX_FILE):
    path=Path(path)
    if not path.is_file() or path.is_symlink() or not 0<path.stat().st_size or (limit is not None and path.stat().st_size>limit):
        raise ValueError('Render input or output missing or oversized')
    before=path.stat();h=hashlib.sha256();size=0
    with path.open('rb') as f:
        while block:=f.read(1024*1024):
            size+=len(block)
            if limit is not None and size>limit:raise ValueError('Video file exceeds bound')
            h.update(block)
    after=path.stat()
    if size!=before.st_size or (after.st_size,after.st_mtime_ns)!=(before.st_size,before.st_mtime_ns):
        raise ValueError('File changed while hashing')
    return h.hexdigest()

def tools():
    from .video_tools import find_pair
    found=find_pair()
    if not found:raise MissingTools('FFmpeg and FFprobe not found in PATH or known WinGet package folders. Install the reviewed FFmpeg package, then retry.')
    return found

def await_render_storage(folder,cancelled=None,*,extra_bytes=0,wait=False,notify=None,
                         usage=None,sleep=time.sleep):
    """Measure the actual output volume; reserve and stage scratch are not quotas."""
    from .disk_gate import STATE_RESERVE_BYTES
    if type(extra_bytes) is not int or extra_bytes<0:raise ValueError('Invalid render storage forecast')
    required=STATE_RESERVE_BYTES+extra_bytes
    usage=usage or shutil.disk_usage
    notified=False
    while True:
        stop(cancelled)
        sample=usage(folder)
        if required>sample.total:
            raise RuntimeError('Render storage requirement exceeds volume capacity; completed scenes retained')
        if sample.free>=required:
            stop(cancelled)
            return
        if not wait:
            raise RuntimeError('Insufficient render disk space; completed scenes retained')
        if not notified:
            if notify:notify(f'Video waiting for {required} bytes of free storage; completed scenes retained')
            notified=True
        for _ in range(5):
            stop(cancelled)
            sleep(1)


def assembly_storage_bytes(samples,clip_bytes):
    """Conservative scratch forecast, not a maximum permitted video size.

    Joined and decoded mono PCM coexist with the muxed video. The scene
    files already occupy disk and are not counted again except for their
    copied payload in the output. AAC uses the existing 128 kbit/s setting.
    Container overhead is estimated; active reserve monitoring still applies.
    """
    if (type(samples) is not int or samples<=0 or type(clip_bytes) is not int or clip_bytes<=0):
        raise ValueError('Invalid measured assembly inputs')
    pcm=2*samples
    aac=(samples*16000+RATE-1)//RATE
    mux=clip_bytes+aac
    return 2*pcm+mux+max(1024**2,mux//20)


def native_runner(command,folder,cancelled=None,seconds=120,*,wait_for_resources=False,notify=None):
    from .triad_job import child_server
    await_media_headroom(cancelled,reserve=MEMORY,operation='rendering',
                         wait=wait_for_resources,notify=notify,cancel_check=stop)
    await_render_storage(folder,cancelled,wait=wait_for_resources,notify=notify)
    stop(cancelled)
    log=Path(folder)/'ffmpeg.log'
    with child_server(command,folder,log,memory_limit=MEMORY) as (_,alive):
        from .unattended_work import ActivityWatch
        from .disk_gate import STATE_RESERVE_BYTES
        watch=ActivityWatch(alive)
        next_storage=0
        while alive():
            stop(cancelled)
            watch.check('Video render or verification')
            if time.monotonic()>=next_storage:
                if shutil.disk_usage(folder).free<STATE_RESERVE_BYTES:raise RenderStoragePressure('Video storage reserve exhausted; completed scenes retained')
                next_storage=time.monotonic()+5
            if log.exists() and log.stat().st_size>1024*1024:raise ValueError('Video process log exceeded bound')
            time.sleep(.15)
        if alive.code()!=0:raise ValueError('Video tool exited '+str(alive.code())+'; check installed FFmpeg codec support')
    stop(cancelled)
    if log.stat().st_size>1024*1024:raise ValueError('Video process log exceeded bound')
    return log.read_text('utf-8',errors='replace')

def load_inputs(audio_root,visual_root,request,plan):
    validate_plan(request,plan)
    digest=sha(canonical(plan))
    audio_root=Path(audio_root)
    from .workspace import materialization_budget
    manifest=json_read(audio_root/'narration.json',materialization_budget())
    identity=manifest['identity']
    if (manifest.get('schema')!='deepthort-video-narration-v1' or identity.get('backend')!=BACKEND
            or identity.get('plan_sha256')!=digest or identity.get('binding')!=plan['binding']
            or manifest.get('identity_sha256')!=sha(canonical(identity))
            or len(manifest.get('scenes',[]))!=len(plan['scripts'])):
        raise ValueError('Narration does not belong to reviewed video plan')
    voice_record(identity['voice'])
    root,_=root_for(visual_root,request,plan)
    rows=[];samples=frames=0
    for row,saved in zip(plan['scripts'],manifest['scenes']):
        n=row['scene'];audio=audio_root/f'scene-{n:02d}'/'speech.wav'
        if audio.parent.is_symlink():raise ValueError('Narration directory is a symlink')
        receipt={'scene':n,'identity_sha256':manifest['identity_sha256'],'text_sha256':sha(row['narration']),'audio':inspect_audio(audio)}
        if receipt!=saved or receipt!=json_read(audio.parent/'receipt.json'):
            raise ValueError('Narration receipt changed')
        visual=read_scene(root,digest,n)
        if visual is None:raise ValueError('Missing scene image '+str(n))
        end=samples+receipt['audio']['frames']
        end_frame=(end*FPS+RATE-1)//RATE
        rows.append({'scene':n,'start_sample':samples,'end_sample':end,'start_frame':frames,'end_frame':end_frame,
                     'audio_path':audio,'image_path':root/f'scene-{n:02d}'/'image.png',
                     'audio':receipt['audio'],'visual':visual,'narration':row['narration']})
        samples=end;frames=end_frame
    if samples<=0 or abs(manifest['total_seconds']-samples/RATE)>1e-5:
        raise ValueError('Narration total changed')
    return rows,identity

def stamp(ms):
    hours,ms=divmod(ms,3600000);minutes,ms=divmod(ms,60000);seconds,ms=divmod(ms,1000)
    return f'{hours:02d}:{minutes:02d}:{seconds:02d},{ms:03d}'

def captions(rows):
    import textwrap
    lines=[];i=0
    for row in rows:
        # Approximate cue timing within exact measured scene boundaries.
        # This is not forced word alignment.
        parts=textwrap.wrap(' '.join(row['narration'].split()),width=72,break_long_words=True,break_on_hyphens=False)
        if not parts:raise ValueError('Missing caption text')
        start=row['start_sample']*1000//RATE;end=row['end_sample']*1000//RATE
        if end-start<len(parts):raise ValueError('Insufficient duration for captions')
        weights=[max(1,len(x)) for x in parts];total=sum(weights);used=0
        for p,w in zip(parts,weights):
            a=start+(end-start)*used//total;used+=w
            b=start+(end-start)*used//total
            if b<=a:raise ValueError('Invalid subtitle interval')
            i+=1;lines.extend([str(i),stamp(a)+' --> '+stamp(b),p.replace('-->','—>'),''])
    return '\n'.join(lines)+'\n'

def scene_command(exe,n,width,height,count):
    return [exe,'-hide_banner','-loglevel','error','-nostdin','-n','-filter_threads','1',
            '-protocol_whitelist','file','-loop','1','-framerate',str(FPS),'-i',f'image-{n:02d}.png',
            '-frames:v',str(count),'-vf',f'scale={width}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1',
            '-an','-c:v','libx264','-preset','ultrafast','-crf','22','-pix_fmt','yuv420p','-threads','2',
            '-map_metadata','-1',f'clip-{n:02d}.mp4']

def concat_manifest(rows):
    """Exact accumulated frame boundaries, expressed in FFmpeg microseconds.

    Rounding absolute boundaries (not each duration independently) prevents
    fractional-frame rounding from accumulating over hundreds of clips.
    """
    lines=[]
    previous=0
    for row in rows:
        n=row['scene']
        start=(row['start_frame']*1000000+FPS//2)//FPS
        end=(row['end_frame']*1000000+FPS//2)//FPS
        if start!=previous or end<=start:raise ValueError('Noncontiguous render frame timeline')
        seconds,micros=divmod(end-start,1000000)
        lines.extend([f"file 'scene-{n:02d}/clip.mp4'",f'duration {seconds}.{micros:06d}'])
        previous=end
    return '\n'.join(lines)+'\n'


def probe_video(exes,folder,width,height,samples,frames,runner,cancelled):
    ffmpeg,ffprobe=exes
    raw=runner([ffprobe,'-v','error','-protocol_whitelist','file','-count_frames','-show_streams','-show_format','-of','json','video.mp4'],folder,cancelled,180)
    data=json.loads(raw)
    streams=data['streams']
    if len(streams)!=2:raise ValueError('Expected exactly one video and one audio stream')
    v=next((s for s in streams if s['codec_type']=='video'),{})
    a=next((s for s in streams if s['codec_type']=='audio'),{})
    if (v.get('codec_name')!='h264' or v.get('pix_fmt')!='yuv420p' or (v.get('width'),v.get('height'))!=(width,height)
        or v.get('avg_frame_rate')!=f'{FPS}/1' or int(v.get('nb_read_frames',-1))!=frames
        or a.get('codec_name')!='aac' or a.get('channels')!=1):
        raise ValueError('Rendered stream format or frame count mismatch')
    duration=float(data['format']['duration']);ad=float(a['duration']);vd=float(v['duration'])
    if not all(math.isfinite(x) for x in (duration,ad,vd)) or abs(ad-samples/RATE)>.15 or abs(vd-frames/FPS)>.08 or abs(duration-max(ad,vd))>.15:
        raise ValueError('Rendered duration or A/V synchronization mismatch')
    runner([ffmpeg,'-hide_banner','-loglevel','error','-xerror','-nostdin','-protocol_whitelist','file',
            '-threads','2','-i','video.mp4','-map','0:v','-map','0:a','-f','null','-'],folder,cancelled,300)
    runner([ffmpeg,'-hide_banner','-loglevel','error','-xerror','-nostdin','-n','-protocol_whitelist','file',
            '-i','video.mp4','-map','0:a','-ac','1','-ar',str(RATE),'-c:a','pcm_s16le','-f','s16le','decoded.pcm'],folder,cancelled,120)
    with (folder/'decoded.pcm').open('rb') as w:
        size=(folder/'decoded.pcm').stat().st_size;count=size//2;active=0;seen=0
        if size%2 or abs(count-samples)>RATE*.15:
            raise ValueError('Decoded audio sample count mismatch')
        while block:=w.read(16384):
            stop(cancelled)
            values=array.array('h',block)
            if sys.byteorder!='little':values.byteswap()
            active+=sum(abs(x)>=100 for x in values);seen+=len(values)
        if not seen or active/seen<.005:raise ValueError('Rendered audio nearly silent')
    (folder/'decoded.pcm').unlink()
    return {'width':width,'height':height,'fps':FPS,'frames':frames,'duration_seconds':duration,
            'audio_seconds':ad,'video_seconds':vd,'audio_active_fraction':round(active/seen,6),'full_decode':True,
            'sha256':file_hash(folder/'video.mp4',None)}

def _storage_retry_delay(cancelled,seconds,*,sleep=time.sleep):
    for _ in range(seconds):
        stop(cancelled)
        sleep(1)
    stop(cancelled)


def render(folder,request,plan,audio_root,visual_root,*,exes=None,runner=None,cancelled=None,stage=None,
           wait_for_resources=False):
    """Retry only observed storage interruption, after the attempt unwinds.

    Native cleanup, temporary-directory cleanup and the render lock must
    all exit normally before this handler can re-enter the same plan.
    Other errors, including unconfirmed cleanup, are not replayed.
    """
    delay=5
    while True:
        try:
            return _render_once(folder,request,plan,audio_root,visual_root,exes=exes,runner=runner,
                                cancelled=cancelled,stage=stage,wait_for_resources=wait_for_resources)
        except RenderStoragePressure:
            if not wait_for_resources:raise
            stop(cancelled)
            if stage:stage('Video interrupted by measured storage pressure; verified scenes retained, retrying after storage recovery')
            # Scratch cleanup may itself restore the reserve. Back off even
            # then, rather than immediately cycling the same failed stage.
            _storage_retry_delay(cancelled,delay)
            await_render_storage(Path(folder),cancelled,wait=True,notify=stage)
            delay=min(60,delay*2)


def _render_once(folder,request,plan,audio_root,visual_root,*,exes=None,runner=None,cancelled=None,stage=None,
                 wait_for_resources=False):
    from functools import partial
    stop(cancelled)
    exes=exes or tools()
    if runner is None:runner=partial(native_runner,wait_for_resources=wait_for_resources,notify=stage)
    rows,voice=load_inputs(audio_root,visual_root,request,plan)
    width,height=DIMENSIONS[plan['outline']['aspect']]
    timeline=[{k:v for k,v in r.items() if k not in ('audio_path','image_path')} for r in rows]
    identity={'schema':'deepthort-video-render-v1','plan_sha256':sha(canonical(plan)),'voice':voice,
              'timeline':timeline,'width':width,'height':height,'fps':FPS,
              'tools':[{'name':Path(x).name,'sha256':file_hash(x)} for x in exes]}
    key=sha(canonical(identity))
    root=Path(folder);root.mkdir(parents=True,exist_ok=True)
    dest=root/('request-'+str(request['id'])+'-'+key[:20])
    from .intelligence_mode_readiness import _file_guard
    from .workspace import materialization_budget
    from .disk_gate import STATE_RESERVE_BYTES
    lock=root/('.'+dest.name+'.lock')
    work=root/('.'+dest.name+'.work')
    if lock.is_symlink() or work.is_symlink():raise ValueError('Linked render staging location')
    with _file_guard(lock):
        if dest.exists():
            if dest.is_symlink():raise ValueError('Output directory is a symlink')
            saved=json_read(dest/'render.json',materialization_budget())
            if (saved.get('identity_sha256')!=key or saved.get('identity')!=identity or saved.get('verification',{}).get('sha256')!=file_hash(dest/'video.mp4',None)
                or saved.get('subtitles_sha256')!=file_hash(dest/'captions.srt',None) or saved.get('credits_sha256')!=file_hash(dest/'credits.json',None)):
                raise ValueError('Existing render changed; new output or repair required')
            return saved,dest
        work.mkdir(exist_ok=True)
        # A hard process exit may leave an incomplete temporary directory.
        # Only our own uniquely named scratch trees are discarded, never
        # scene checkpoints or published files. The OS lock excludes peers.
        from .source_security import linked
        for partial in work.iterdir():
            if re.fullmatch(r'\.(?:scene|assembly)-[a-z0-9_]{8}',partial.name) and partial.is_dir() and not linked(partial):
                shutil.rmtree(partial)
        ffmpeg,ffprobe=exes
        for row in rows:
            stop(cancelled)
            n=row['scene'];count=row['end_frame']-row['start_frame']
            if count<=0:raise ValueError('Scene has no video frames')
            target=work/f'scene-{n:02d}'
            expected={'identity_sha256':key,'scene':n,'frames':count}
            if target.exists():
                if target.is_symlink():raise ValueError('Linked rendered scene')
                receipt=json_read(target/'receipt.json')
                if receipt!={**expected,'clip_sha256':file_hash(target/'clip.mp4',None)}:
                    raise ValueError('Saved rendered scene changed; repair required')
                if stage:stage(f'Reuse verified video scene {n}/{len(rows)}')
                continue
            await_render_storage(work,cancelled,extra_bytes=row['image_path'].stat().st_size,
                                 wait=wait_for_resources,notify=stage)
            if stage:stage(f'Render video scene {n}/{len(rows)}')
            with tempfile.TemporaryDirectory(prefix='.scene-',dir=work) as temp:
                scene=Path(temp);ready=scene/'complete';ready.mkdir()
                image=scene/f'image-{n:02d}.png'
                shutil.copyfile(row['image_path'],image)
                if inspect(image)!=row['visual']['image']:raise ValueError('Scene image changed')
                runner(scene_command(ffmpeg,n,width,height,count),scene,cancelled,300)
                clip=scene/f'clip-{n:02d}.mp4'
                receipt={**expected,'clip_sha256':file_hash(clip,None)}
                shutil.move(str(clip),str(ready/'clip.mp4'))
                (ready/'receipt.json').write_text(canonical(receipt),encoding='utf-8')
                stop(cancelled)
                ready.rename(target)
        # Raw PCM is written incrementally: no RIFF 4 GiB duration ceiling.
        # Rendered scenes are durable. Only the final mux/decode is restarted
        # on cancellation or interruption.
        # Forecast the full assembly before creating large scratch files.
        clip_bytes=sum((work/f"scene-{row['scene']:02d}"/'clip.mp4').stat().st_size for row in rows)
        await_render_storage(work,cancelled,extra_bytes=assembly_storage_bytes(rows[-1]['end_sample'],clip_bytes),
                             wait=wait_for_resources,notify=stage)
        with tempfile.TemporaryDirectory(prefix='.assembly-',dir=work) as temp:
            assembly=Path(temp);complete=assembly/'complete';complete.mkdir()
            with (assembly/'narration.pcm').open('wb') as joined:
                for row in rows:
                    stop(cancelled)
                    if inspect_audio(row['audio_path'])!=row['audio']:raise ValueError('Scene narration changed')
                    with wave.open(str(row['audio_path']),'rb') as part:
                        while block:=part.readframes(8192):
                            stop(cancelled)
                            joined.write(block)
                    if shutil.disk_usage(assembly).free<STATE_RESERVE_BYTES:raise RenderStoragePressure('Insufficient disk for video audio; completed scenes retained')
            # The concat list lives next to its relative safe scene paths.
            clip_list=work/'clips.txt'
            if clip_list.is_symlink():raise ValueError('Linked render concat list')
            clip_list.write_text(concat_manifest(rows),encoding='ascii')
            if stage:stage('Mux measured narration and scene video')
            runner([ffmpeg,'-hide_banner','-loglevel','error','-nostdin','-n','-protocol_whitelist','file',
                    '-f','concat','-safe','1','-i',str(clip_list.resolve()),'-protocol_whitelist','file',
                    '-f','s16le','-ar',str(RATE),'-ac','1','-i','narration.pcm',
                    '-map','0:v:0','-map','1:a:0','-c:v','copy','-c:a','aac','-b:a','128k','-movflags','+faststart',
                    '-map_metadata','-1','video.mp4'],assembly,cancelled,180)
            verified=probe_video(exes,assembly,width,height,rows[-1]['end_sample'],rows[-1]['end_frame'],runner,cancelled)
            (complete/'captions.srt').write_text(captions(rows),encoding='utf-8')
            (complete/'credits.json').write_text(canonical({'sources':[r['visual']['source'] for r in rows],
                'voice':voice['voice'],'publication_rights_verified':False,'research_needed':[r['research_needed'] for r in plan['scripts']]}),encoding='utf-8')
            shutil.move(str(assembly/'video.mp4'),str(complete/'video.mp4'))
            result={'identity':identity,'identity_sha256':key,'verification':verified,
                    'subtitles_sha256':file_hash(complete/'captions.srt',None),'credits_sha256':file_hash(complete/'credits.json',None),
                    'publication_rights_verified':False,'creative_quality_verified':False,'captions_word_aligned':False}
            (complete/'render.json').write_text(canonical(result),encoding='utf-8')
            if any(file_hash(x)!=item['sha256'] for x,item in zip(exes,identity['tools'])):raise ValueError('Renderer executable changed')
            stop(cancelled)
            if dest.exists():raise ValueError('Render output appeared during operation')
            complete.rename(dest)
        # Delete only the application-owned scratch after verified publication.
        shutil.rmtree(work,ignore_errors=True)
    return result,dest
