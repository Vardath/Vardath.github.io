"""Build and resume a scoped still-image video from independently verified scenes."""
from dataclasses import dataclass
from decimal import Decimal, ROUND_HALF_UP
from hashlib import sha256
import json
import math
import os
import shutil
from pathlib import Path
from .media_process import run_media
from tempfile import NamedTemporaryFile


@dataclass(frozen=True)
class Scene:
    image: str
    seconds: float


EXTENSIONS={'.png','.jpg','.jpeg','.ppm','.webp'}


def digest(file):
    result=sha256()
    with Path(file).open('rb') as f:
        while block:=f.read(1024*1024):
            result.update(block)
    return result.hexdigest()


def local_file(folder,relative,types):
    name=Path(relative)
    if name.is_absolute() or '..' in name.parts or name.suffix.casefold() not in types:
        raise ValueError('Media input must reference a supported file in its project')
    # Compare canonical paths on both sides, including Windows short-name aliases.
    folder=Path(folder).resolve(strict=True)
    path=(folder/name).resolve(strict=True)
    if not path.is_relative_to(folder) or not path.is_file():
        raise ValueError('Media input is outside the project')
    return path


def allocate_frames(scenes, fps=24):
    """Round the complete timeline, not every scene separately."""
    elapsed=Decimal(0)
    frames=0
    output=[]
    for scene in scenes:
        seconds=scene.seconds
        if type(seconds) not in (int,float) or not math.isfinite(seconds) or seconds<1/fps:
            raise ValueError('Every scene needs a positive duration of at least one frame')
        elapsed+=Decimal(str(seconds))
        total=int((elapsed*fps).to_integral_value(rounding=ROUND_HALF_UP))
        output.append(total-frames)
        frames=total
    return tuple(output)


def media_tool(configured, name):
    selected=configured if configured is not None else shutil.which(name)
    if selected is None:
        raise ValueError(f'Configure the local {name} executable before producing media.')
    path=Path(selected)
    if not path.is_absolute() or not path.is_file():
        raise ValueError(f'Configure an absolute path to a local {name} executable.')
    return path


CHECKPOINT_FRAMES=24*120


def checkpoint_slices(frames,maximum=CHECKPOINT_FRAMES):
    if type(frames) is not int or frames<1 or type(maximum) is not int or maximum<1:
        raise ValueError('A scene needs positive whole frames and a positive checkpoint size')
    whole,remainder=divmod(frames,maximum)
    for _ in range(whole):
        yield maximum
    if remainder:
        yield remainder


class VideoRenderer:
    def __init__(self, workspace, ffmpeg=None, ffprobe=None, *, checkpoint_frames=CHECKPOINT_FRAMES, keep_running=None):
        self.root=Path(workspace).resolve(strict=True)
        self.ffmpeg,self.ffprobe=media_tool(ffmpeg,'ffmpeg'),media_tool(ffprobe,'ffprobe')
        if type(checkpoint_frames) is not int or checkpoint_frames<1:
            raise ValueError("A checkpoint must contain positive whole frames")
        self.checkpoint_frames=checkpoint_frames
        self.keep_running=keep_running
        self.profile='720x404:24fps:h264:v2'
        self.cache=self.root/'.cobble-video-scenes'
        self.cache.mkdir(exist_ok=True)
        if self.cache.is_symlink() or not self.cache.is_dir():
            raise ValueError('Scene cache must stay inside the project')

    def _exec(self,args):
        return run_media(args,check=True,cwd=self.root,keep_running=self.keep_running)

    def _inspect(self,path,seconds,expect_audio=False):
        details=json.loads(self._exec([
            self.ffprobe,'-v','error','-show_streams','-show_format','-of','json',path]).stdout)
        length=float(details['format']['duration'])
        video=[stream for stream in details['streams'] if stream.get('codec_type')=='video']
        expected=round(seconds*24)
        if (abs(length-seconds)>.12 or len(video)!=1 or video[0].get('width')!=720
                or video[0].get('height')!=404 or str(video[0].get('nb_frames'))!=str(expected)):
            raise ValueError('Rendered video did not match the requested duration, dimensions and frame count')
        audio=[stream for stream in details['streams'] if stream.get('codec_type')=='audio']
        if expect_audio!=bool(audio):
            raise ValueError('Output audio stream differs from the requested track')
        if audio and abs(float(audio[0]['duration'])-seconds)>.12:
            raise ValueError('Audio did not cover the requested whole media timeline')
        return length

    def render_scene(self,scene,frames):
        source=local_file(self.root,scene.image,EXTENSIONS)
        duration=frames/24
        identity=sha256(f'{digest(source)}:{frames}:{self.profile}'.encode()).hexdigest()
        video=self.cache/f'{identity}.mp4'
        note=self.cache/f'{identity}.json'
        if video.is_symlink() or note.is_symlink():
            raise ValueError('Scene proof path cannot be a link')
        if video.exists() and note.exists():
            saved=json.loads(note.read_text())
            if saved['sha256']!=digest(video):
                raise ValueError('Scene cache failed its content check')
            self._inspect(video,duration)
            return video,True
        with NamedTemporaryFile(prefix='scene-',suffix='.pending.mp4',dir=self.cache,delete=False) as f:
            temp=Path(f.name)
        try:
            self._exec([self.ffmpeg,'-nostdin','-hide_banner','-loglevel','error','-y','-threads','2',
                        '-protocol_whitelist','file,pipe','-framerate','24','-loop','1','-i',source,
                        '-frames:v',str(frames),'-vf','scale=720:404:force_original_aspect_ratio=decrease,'
                        'pad=720:404:(ow-iw)/2:(oh-ih)/2','-an','-c:v','libx264','-threads','2',
                        '-pix_fmt','yuv420p',temp])
            actual=self._inspect(temp,duration)
            sha=digest(temp)
            if note.exists() and json.loads(note.read_text())['sha256']!=sha:
                raise ValueError('Regenerated scene does not match prior committed receipt')
            try:
                os.link(temp,video)
            except FileExistsError:
                if video.is_symlink() or digest(video)!=sha:
                    raise ValueError('Recovered scene does not match the verified render')
            receipt={'frames':frames,'verified_seconds':actual,'sha256':sha}
            with NamedTemporaryFile(prefix='receipt-',suffix='.json',dir=self.cache,delete=False) as f:
                receipt_temp=Path(f.name)
                f.write(json.dumps(receipt).encode())
            try:
                os.link(receipt_temp,note)
            except FileExistsError:
                if note.is_symlink() or json.loads(note.read_text())!=receipt:
                    raise ValueError('Recovered scene receipt does not match tested content')
            finally:
                receipt_temp.unlink(missing_ok=True)
        finally:
            temp.unlink(missing_ok=True)
        return video,False

    def render(self,scenes,filename,audio=None,*,progress=None,recover_existing=False,publish=None):
        base=Path(filename)
        if base.name!=filename or base.suffix.lower()!='.mp4' or not scenes:
            raise ValueError('Supply a new local MP4 filename and at least one scene')
        target=self.root/base
        if target.is_symlink() or (target.exists() and (not recover_existing or not target.is_file())):
            raise FileExistsError('An existing video will not be overwritten')
        soundtrack=local_file(self.root,audio,{'.wav','.flac','.mp3'}) if audio else None
        paths=[]
        reused=0
        frame_counts=allocate_frames(scenes)
        pinned={}
        count=sum((frames+self.checkpoint_frames-1)//self.checkpoint_frames for frames in frame_counts)
        emit_every=max(1,count//20)
        for scene,frames in zip(scenes,frame_counts):
            for clip_frames in checkpoint_slices(frames,self.checkpoint_frames):
                key=(scene.image,clip_frames)
                if key in pinned:
                    path,was_cached=pinned[key],True
                else:
                    path,was_cached=self.render_scene(scene,clip_frames)
                    pinned[key]=path
                paths.append(path)
                reused+=int(was_cached)
                if progress and (len(paths)==1 or len(paths)%emit_every==0 or len(paths)==count):
                    progress(f'Checked or reused {len(paths)}/{count} video checkpoints.')
        if progress:
            progress('All video checkpoints verified; assembling the final media file.')
        list_path=temp_path=None
        try:
            with NamedTemporaryFile(dir=self.cache,suffix='.txt',mode='w',delete=False,encoding='utf-8') as f:
                list_path=Path(f.name)
                for path in paths:
                    f.write("file '"+path.name+"'\n")
            with NamedTemporaryFile(dir=self.root,suffix='.mp4',delete=False) as f:
                temp_path=Path(f.name)
            duration=sum(frame_counts)/24
            command=[self.ffmpeg,'-nostdin','-hide_banner','-loglevel','error','-y','-safe','1',
                     '-protocol_whitelist','file,pipe','-f','concat','-i',list_path]
            if soundtrack:
                command+=['-protocol_whitelist','file,pipe','-i',soundtrack,'-map','0:v:0','-map','1:a:0',
                          '-c:v','copy','-c:a','aac','-af','apad','-t',str(duration)]
            else:
                command+=['-c','copy']
            self._exec([*command,temp_path])
            seconds=self._inspect(temp_path,duration,expect_audio=bool(soundtrack))
            identity=digest(temp_path)
            def commit():
                try:
                    os.link(temp_path,target)
                except FileExistsError:
                    if not recover_existing or target.is_symlink() or not target.is_file() or digest(target)!=identity:
                        raise FileExistsError('The existing video differs from the verified job; it was not overwritten') from None
                if target.is_symlink() or identity!=digest(target):
                    raise OSError('Reopened MP4 changed after verification')
            if publish is None:
                commit()
            elif not publish(commit):
                raise RuntimeError('The job no longer owns video publication')
            return dict(artifact=filename,scene_count=len(scenes),checkpoint_clips=len(paths),frames=sum(frame_counts),verified_seconds=seconds,
                        cached_scenes=reused,distinct_scene_clips=len(pinned),sha256=identity,has_audio=bool(soundtrack))
        finally:
            for path in (list_path,temp_path):
                if path is not None:
                    path.unlink(missing_ok=True)
