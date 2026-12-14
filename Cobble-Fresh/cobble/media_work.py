"""Chat-to-background production for an owner-selected local audiovisual plan."""
from .work_receipt import Submitted
from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal, ROUND_HALF_UP
import json
from pathlib import Path
import re
import sys
from threading import Event,Thread

from .speech_local import active_audio_seconds, narrate, make_sections, sections_from_bytes
from .video import Scene,VideoRenderer,EXTENSIONS,allocate_frames,digest,local_file,media_tool
from .formula_build import WIN_NAMES

REQUEST=re.compile(r'(?i)(?:please )?(?:produce|build|make|render) (?:a )?narrated video from '
                   r'["\']?([A-Za-z0-9][A-Za-z0-9_. -]{0,100}\.json)["\']?[.!]?')

TIMED_REQUEST=re.compile(r"(?ix)(?:please\ )?(?:produce|build|make|render)\ (?:a\ )?"
                         r"([0-9]{1,5}(?:\.[0-9]{1,3})?)[ -](hours?|minutes?|seconds?)\ narrated\ video\ from\ "
                         r"[\"']?([A-Za-z0-9][A-Za-z0-9_. -]{0,100}\.json)[\"']?"
                         r"(?:\ requiring\ at\ least\ ([0-9]{1,5}(?:\.[0-9]{1,3})?)[ -](hours?|minutes?|seconds?)\ of\ speech)?[.!]?")


INLINE_REQUEST=re.compile(
    r'(?i)(?:please )?(?:produce|build|make|render|create) (?:a )?([1-9][0-9]{0,2})[- ]second '
    r'narrated video from "([A-Za-z0-9][A-Za-z0-9_. -]{0,90})" saying "([^"\r\n]{1,900})" '
    r'as "([A-Za-z][A-Za-z0-9_-]{0,54}\.mp4)"[.!]?')


def inline_plan(root,seconds,image,words,output):
    duration=int(seconds)
    if not 4<=duration<=120 or not words.isprintable():
        raise ValueError('Choose 4–120 seconds and a short literal narration')
    if Path(output).stem.casefold() in WIN_NAMES:
        raise ValueError('Choose a non-reserved Windows filename')
    voice=Path(output).stem+'-narration.wav'
    for name in (voice,output):
        target=root/name
        if target.exists() or target.is_symlink():
            raise ValueError('An existing WAV or video will not be overwritten')
    image_hash=digest(local_file(root,image,EXTENSIONS))
    segments,text_hash=sections_from_bytes(words.encode('utf-8'))
    data={'script':None,'voice':voice,'video':output,'duration':duration,'scenes':[(image,duration)],
          'inputs':{image:image_hash},'inline_narration':words,
          'production_contract':{'requested_seconds':duration,'verified_frame_budget':duration*24,
                                 'minimum_measured_speech_seconds':max(1,duration*.25),
                                 'script_sections':len(segments),'script_sha256':text_hash}}
    return json.dumps(data,sort_keys=True,ensure_ascii=False).encode()


def as_seconds(number,unit):
    multiplier={'hour':3600,'minute':60,'second':1}
    return Decimal(number)*multiplier[unit.lower().rstrip('s')]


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


def freeze_plan(root,plan,*,contract=None):
    script,voice,video,scenes,duration=plan
    inputs={script:digest(local_file(root,script,{'.txt','.md'}))}
    for scene in scenes:
        if scene.image not in inputs:
            inputs[scene.image]=digest(local_file(root,scene.image,EXTENSIONS))
    snapshot={'script':script,'voice':voice,'video':video,'scenes':[(scene.image,scene.seconds) for scene in scenes],
              'duration':duration,'inputs':inputs}
    if contract is not None:
        snapshot['production_contract']=contract
    return json.dumps(snapshot,sort_keys=True).encode()


def restore_plan(root,raw):
    snapshot=json.loads(raw)
    for name,wanted in snapshot['inputs'].items():
        scope={'.txt','.md'} if name==snapshot['script'] else EXTENSIONS
        if digest(local_file(root,name,scope))!=wanted:
            raise ValueError('A media input changed after this job was recorded; start a new job to use it')
    return (snapshot['script'],snapshot['voice'],snapshot['video'],
            tuple(Scene(image,seconds) for image,seconds in snapshot['scenes']),snapshot['duration'])


class MediaWorker:
    def __init__(self,store,project,chat,root,ffmpeg=None,ffprobe=None):
        self.store,self.project,self.chat,self.root=store,project,chat,Path(root).resolve(strict=True)
        self.ffmpeg,self.ffprobe=ffmpeg,ffprobe
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='cobble-media')

    def enqueue(self,request,*,bundle_parent=None,verified_inputs=None):
        own=INLINE_REQUEST.fullmatch(request.strip())
        if own:
            if bundle_parent is not None:
                return 'Inline narration is a direct chat job, not an implicit bundle task.'
            try:
                media_tool(self.ffmpeg,'ffmpeg');media_tool(self.ffprobe,'ffprobe')
                frozen=inline_plan(self.root,*own.groups())
                token=self.store.register_work(self.project,self.chat,request,2,media_input=frozen)
            except (OSError,ValueError,TypeError) as error:
                return f'I did not queue an inline narration video: {error}.'
            self.pool.submit(self.build,token)
            return Submitted(f'Job #{token} will use your exact words and named image. No separate storyboard is needed.',token)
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
                frozen=freeze_plan(self.root,(script,voice_name,None,(),0))
            except (OSError,ValueError,TypeError) as error:
                return f'I did not queue a narration job: {error}.'
            try:
                token=self.store.register_work(self.project,self.chat,request,1,media_input=frozen)
            except ValueError as error:
                return f'I did not queue a narration job: {error}.'
            self.pool.submit(self.build,token)
            return f'Job #{token} will narrate the local script. Nothing will be uploaded.'
        match=REQUEST.fullmatch(request.strip())
        timed=TIMED_REQUEST.fullmatch(request.strip())
        if not match and not timed:
            return None
        contract=None
        try:
            plan=audiovisual_plan(self.root,timed[3] if timed else match[1])
            if timed:
                wanted=as_seconds(timed[1],timed[2])
                frames=int((wanted*24).to_integral_value(rounding=ROUND_HALF_UP))
                minimum=as_seconds(timed[4],timed[5]) if timed[4] else wanted*Decimal('0.5')
                if frames<1 or minimum<=0 or minimum>wanted:
                    raise ValueError('Choose a positive runtime and a speech minimum no greater than that runtime')
                observed=sum(allocate_frames(plan[3]))
                if observed!=frames:
                    raise ValueError(f'The storyboard is {observed/24:g} seconds, not the requested {wanted:g} seconds')
                segments,script_hash=make_sections(local_file(self.root,plan[0],{'.txt','.md'}))
                contract={'requested_seconds':float(wanted),'verified_frame_budget':frames,
                          'minimum_measured_speech_seconds':float(minimum),'script_sections':len(segments),
                          'script_sha256':script_hash}
            media_tool(self.ffmpeg,'ffmpeg');media_tool(self.ffprobe,'ffprobe')
            frozen=freeze_plan(self.root,plan,contract=contract)
            inputs=json.loads(frozen)['inputs']
            if any(inputs[name]!=identity for name,identity in (verified_inputs or {}).items() if name in inputs):
                raise ValueError('A verified creative input changed before the video job was recorded')
        except (OSError,ValueError,TypeError) as error:
            return f'I did not queue a production job: {error}.'
        try:
            token=self.store.register_work(self.project,self.chat,request,2,bundle_parent=bundle_parent,
                                           media_input=frozen)
        except ValueError as error:
            return f'I did not queue a production job: {error}.'
        self.pool.submit(self.build,token)
        if contract is not None:
            text=(f'Job #{token} saved a {contract["requested_seconds"]:g}-second resumable plan with '
                  f'{contract["script_sections"]} speech segments. It will check actual narration and video before delivery.')
            return Submitted(text,token)
        return Submitted(f'Job #{token} will build the local narration and video. Nothing will be uploaded.',token)

    def can_continue(self,token):
        media=self.store.media_order(self.project,self.chat,token)
        return bool(media and media['state']=='interrupted')

    def continue_job(self,token):
        if not self.can_continue(token) or not self.store.resolve_interruption(self.project,self.chat,token,proceed=True):
            return False
        self.pool.submit(self.build,token)
        return True

    def start_existing_queued(self,token):
        record=self.store.media_order(self.project,self.chat,token)
        if not record or record['state']!='queued':
            return False
        self.pool.submit(self.build,token)
        return True

    def build(self,token):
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
        saved=0
        def still_owned():
            return self.store.media_lease_is_live(token,lease)
        def publish(operation):
            return self.store.publish_work(token,lease,operation)
        try:
            record=self.store.media_order(self.project,self.chat,token)
            if record is None:
                raise ValueError('No durable media plan exists for this job')
            saved=record['saved']
            script,voice_name,video_name,scenes,duration=restore_plan(self.root,record['plan'])
            snapshot=json.loads(record['plan'])
            contract=snapshot.get('production_contract')
            inline=snapshot.get('inline_narration')
            if inline is not None:
                if script is not None or contract is None or type(inline) is not str or not 1<=len(inline)<=900 or not inline.isprintable():
                    raise ValueError('The saved inline narration plan is not valid')
                _,text_hash=sections_from_bytes(inline.encode('utf-8'))
            else:
                text_hash=snapshot['inputs'][script]
            if contract is not None and (sum(allocate_frames(scenes))!=contract['verified_frame_budget']
                                         or text_hash!=contract['script_sha256']):
                raise ValueError('The timed plan no longer matches its saved frame budget or original script')
            if record['voice_sha256'] is not None:
                voice=local_file(self.root,voice_name,{'.wav'})
                if voice!=(self.root/voice_name) or digest(voice)!=record['voice_sha256']:
                    raise ValueError('The saved narration no longer matches its checkpoint; no files were replaced')
                speech={'actual_seconds':record['voice_seconds']}
                self.store.progress(token,'running','running','Reopened and verified the saved narration checkpoint.',
                                    saved,lease=lease)
            else:
                def speech_progress(detail):
                    self.store.progress(token,'running','running',detail,saved,lease=lease)
                speech=narrate(self.root,script,voice_name,ffmpeg=self.ffmpeg,
                               progress=speech_progress,recover_existing=True,publish=publish,keep_running=still_owned,inline=inline)
                saved=1
                voice=local_file(self.root,voice_name,{'.wav'})
                self.store.progress(token,'running','running',
                                    f'Verified local narration of {speech["actual_seconds"]:.3f} seconds.',
                                    saved,lease=lease,narration_checkpoint=(digest(voice),speech['actual_seconds']))
            if video_name is None:
                message=(f'Local narration saved as {voice_name} and checked: '
                         f'{speech["actual_seconds"]:.3f} seconds. Nothing was uploaded.')
                self.store.progress(token,'running','waiting_verification',message,saved,lease=lease)
                self.store.progress(token,'waiting_verification','complete',message,saved)
                return
            measured=None
            if contract is not None:
                measured=active_audio_seconds(self.root/voice_name,keep_running=still_owned)
                if measured<contract['minimum_measured_speech_seconds']:
                    raise ValueError(f'The verified WAV has {measured:.3f} seconds of audible narration; '
                                     f'the plan requires at least {contract["minimum_measured_speech_seconds"]:g}. '
                                     'The WAV was kept; no video was filled out with silence.')
            if speech['actual_seconds']>duration+0.001:
                raise ValueError('Storyboard ends before narration; the verified WAV was kept and video was not cut short')
            if not self.store.heartbeat(token,lease):
                return
            def video_progress(detail):
                self.store.progress(token,'running','running',detail,saved,lease=lease)
            restore_plan(self.root,record['plan'])
            video=VideoRenderer(self.root,self.ffmpeg,self.ffprobe,keep_running=still_owned).render(
                scenes,video_name,audio=voice_name,progress=video_progress,recover_existing=True,publish=publish)
            saved=2
            audible=(f'{measured:.3f} seconds of audible narration and '
                     if measured is not None else '')
            message=(f'Local narrated video saved and checked: {video["verified_seconds"]:.3f} seconds, '
                     f'{video["scene_count"]} scene(s), audio present, {audible}'
                     f'{speech["actual_seconds"]:.3f} seconds total narration WAV. Nothing was uploaded.')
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
