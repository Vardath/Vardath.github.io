"""Chat-to-background production for an owner-selected local audiovisual plan."""
from .work_receipt import Submitted
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import re
import sys
from threading import Event,Thread

from .speech_local import narrate
from .video import Scene,VideoRenderer,EXTENSIONS,allocate_frames,local_file,media_tool

REQUEST=re.compile(r'(?i)(?:please )?(?:produce|build|make|render) (?:a )?narrated video from '
                   r'["\']?([A-Za-z0-9][A-Za-z0-9_. -]{0,100}\.json)["\']?[.!]?')

SPEECH_REQUEST=re.compile(
    r"""(?ix)(?:please\ )?narrate\ ["']?([A-Za-z0-9][A-Za-z0-9_. -]{0,100}\.(?:txt|md))["']?
          \ (?:to|as)\ ["']?([A-Za-z0-9][A-Za-z0-9_. -]{0,100}\.wav)["']?[.!]?"""
)


def audiovisual_plan(root,name,*,allowed_missing_images=(),enforce_new_outputs=True):
    source=local_file(root,name,{'.json'})
    with source.open('rb') as f:
        raw=f.read(1024*1024+1)
    if len(raw)>1024*1024:
        raise ValueError('Split very large storyboard metadata into independent phases')
    plan=json.loads(raw)
    if type(plan) is not dict or set(plan)!={'script','narration','video','scenes'}:
        raise ValueError('A plan names an approved script, narration path, video path, and scenes')
    names=(plan['narration'],plan['video'])
    suffixes=('.wav','.mp4')
    for filename,suffix in zip(names,suffixes):
        if not isinstance(filename,str) or not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_. -]{0,100}',filename) or not filename.lower().endswith(suffix):
            raise ValueError('Audio and video outputs must be simple new filenames in this project')
        dest=root/filename
        if enforce_new_outputs and (dest.exists() or dest.is_symlink()):
            raise ValueError(f'An existing output will not be overwritten: {filename}')
    local_file(root,plan['script'],{'.txt','.md'})
    if type(plan['scenes']) is not list or not plan['scenes']:
        raise ValueError('A production plan requires local scenes')
    scenes=[]
    for row in plan['scenes']:
        if type(row) is not dict or set(row)!={'image','seconds'}:
            raise ValueError('Each scene needs an approved image and duration')
        image=row['image']
        if type(image) is not str or image not in allowed_missing_images:
            local_file(root,image,EXTENSIONS)
        else:
            proposed=Path(image)
            if proposed.name!=image or proposed.suffix.casefold() not in EXTENSIONS:
                raise ValueError('A dependent image must be a local file declared by a producer')
        scenes.append(Scene(**row))
    duration=sum(allocate_frames(scenes))/24
    return plan['script'],*names,tuple(scenes),duration


class MediaWorker:
    def __init__(self,store,project,chat,root,ffmpeg=None,ffprobe=None):
        self.store,self.project,self.chat,self.root=store,project,chat,Path(root).resolve(strict=True)
        self.ffmpeg,self.ffprobe=ffmpeg,ffprobe
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='cobble-media')

    def enqueue(self,request,*,bundle_parent=None):
        spoken=SPEECH_REQUEST.fullmatch(request.strip())
        if spoken:
            script,voice_name=spoken.groups()
            try:
                local_file(self.root,script,{'.txt','.md'})
                destination=self.root/voice_name
                if destination.exists() or destination.is_symlink():
                    raise ValueError('The narration output already exists and will not be overwritten')
                if sys.platform!='win32':
                    media_tool(self.ffmpeg,'ffmpeg')
            except (OSError,ValueError,TypeError) as error:
                return f'I did not queue a narration job: {error}.'
            token=self.store.register_work(self.project,self.chat,request,1)
            self.pool.submit(self.build,token,(script,voice_name,None,(),0))
            return f'Job #{token} will narrate the local script. Nothing will be uploaded.'
        match=REQUEST.fullmatch(request.strip())
        if not match:
            return None
        try:
            plan=audiovisual_plan(self.root,match[1])
            media_tool(self.ffmpeg,'ffmpeg');media_tool(self.ffprobe,'ffprobe')
        except (OSError,ValueError,TypeError) as error:
            return f'I did not queue a production job: {error}.'
        token=self.store.register_work(self.project,self.chat,request,2,bundle_parent=bundle_parent)
        self.pool.submit(self.build,token,plan)
        return Submitted(f'Job #{token} will build the local narration and video. Nothing will be uploaded.',token)

    def build(self,token,plan):
        lease=self.store.claim_work(token)
        if not lease:
            return
        stopped=Event()
        def renew():
            while not stopped.wait(20):
                if not self.store.heartbeat(token,lease):
                    return
        renewal=Thread(target=renew,daemon=True)
        renewal.start()
        script,voice_name,video_name,scenes,duration=plan
        saved=0
        try:
            speech=narrate(self.root,script,voice_name,ffmpeg=self.ffmpeg)
            saved=1
            if video_name is None:
                message=(f'Local narration saved as {voice_name} and checked: '
                         f'{speech["actual_seconds"]:.3f} seconds. Nothing was uploaded.')
                self.store.progress(token,'running','waiting_verification',message,saved,lease=lease)
                self.store.progress(token,'waiting_verification','complete',message,saved)
                return
            self.store.progress(token,'running','running',
                                f'Verified local narration of {speech["actual_seconds"]:.3f} seconds.',saved,lease=lease)
            if speech['actual_seconds']>duration+0.001:
                raise ValueError('Storyboard ends before narration; the verified WAV was kept and video was not cut short')
            if not self.store.heartbeat(token,lease):
                return
            video=VideoRenderer(self.root,self.ffmpeg,self.ffprobe).render(scenes,video_name,audio=voice_name)
            saved=2
            message=(f'Local narrated video saved and checked: {video["verified_seconds"]:.3f} seconds, '
                     f'{video["scene_count"]} scene(s), audio present. Nothing was uploaded.')
            self.store.progress(token,'running','waiting_verification',message,saved,lease=lease)
            self.store.progress(token,'waiting_verification','complete',message,saved)
        except Exception as error:
            try:
                self.store.progress(token,'running','failed',str(error)[:260],saved,lease=lease)
            except RuntimeError:
                pass
        finally:
            stopped.set()
            renewal.join(1)

    def close(self):
        self.pool.shutdown(wait=False)
