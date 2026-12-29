"""Build a long synthetic narrated video; independently reopen voice and MP4."""
from array import array
from contextlib import closing
from hashlib import file_digest
import json
import re
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import wave

from argparse import ArgumentParser

parser=ArgumentParser(description=__doc__)
parser.add_argument('archive',type=Path)
parser.add_argument('receipt',type=Path)
parser.add_argument('--duration',type=int,default=36000)
parser.add_argument('--tools',type=Path,nargs=2,metavar=('FFMPEG','FFPROBE'))
parser.add_argument('--job-timeout',type=int,default=6000)
parser.add_argument('--require-native-restart-receipt',type=Path,
                    help='Prove real shorter output and same-job restart before measuring a long output')
parser.add_argument('--mixed-production-receipt',type=Path,help='Prove linked artwork, film and workbook using the same verified tools')
parser.add_argument('--one-message-receipt',type=Path,help='Run the exact one-message narrated clip using the same tools')
args=parser.parse_args()
archive,receipt=(x.resolve() for x in (args.archive,args.receipt))
duration=args.duration
if not 240<=duration<=36000 or not 180<=args.job_timeout<=7200:
    parser.error('Choose a runtime from 240 seconds to ten hours and a harness timeout between 180 and 7200 seconds')
if args.tools is None and sys.platform!='win32':
    parser.error('Provide local FFmpeg and FFprobe paths on this platform')
sys.path.insert(0,str(archive))
from cobble.speech_local import narrate,active_audio_seconds
from cobble.tool_setup import install_video_tools

paragraph=('The survey team took careful notes beside the river crossing. Their maps described a gentle hillside '
           'where the winter sunlight reached the lane. Each observer recorded the colour of the vegetation, '
           'the height of the water, and the number of birds passing over. They compared those observations '
           'over lunch and set aside the measurements that needed another independent check.')


def script(count):
    return '\n\n'.join(paragraph+f' Section {index+101} recorded a different part of the landscape.'
                       for index in range(count))


def digest(file):
    with file.open('rb') as stream:
        return file_digest(stream,'sha256').hexdigest()


def run(*args,timeout=60):
    result=subprocess.run(args,capture_output=True,timeout=timeout)
    if result.returncode:
        raise RuntimeError(f'{Path(str(args[0])).name} exited {result.returncode}: '
                           +result.stderr.decode(errors='replace')[-500:])
    return result.stdout


with TemporaryDirectory(prefix='cobble-long-voice-') as folder:
    root=Path(folder)
    if args.tools:
        ffmpeg,ffprobe=(path.resolve(strict=True) for path in args.tools)
    else:
        tools=install_video_tools(root/'verified-tools')
        ffmpeg,ffprobe=tools['ffmpeg'],tools['ffprobe']
    if args.mixed_production_receipt is not None:
        mixed=args.mixed_production_receipt.resolve()
        if mixed.exists() or mixed.is_symlink():
            raise FileExistsError('Mixed production evidence needs a fresh output path')
        script_path=Path(__file__).with_name('prove_mixed_production.py')
        print(run(sys.executable,'-I',script_path,archive,mixed,'--tools',ffmpeg,ffprobe,timeout=240).decode('utf-8'),
              end='',flush=True)
    if args.one_message_receipt is not None:
        one_message=args.one_message_receipt.resolve()
        if one_message.exists() or one_message.is_symlink():
            raise FileExistsError('One-message movie evidence needs a fresh output path')
        script_path=Path(__file__).with_name('prove_one_message_movie.py')
        print(run(sys.executable,'-I',script_path,archive,one_message,'--tools',ffmpeg,ffprobe,timeout=120).decode('utf-8'),
              end='',flush=True)
    restart_sha=None
    if args.require_native_restart_receipt is not None:
        restart=args.require_native_restart_receipt.resolve()
        if restart.exists() or restart.is_symlink():
            raise FileExistsError('Restart evidence needs a fresh output path')
        proof_script=Path(__file__).with_name('prove_media_restart.py')
        output=run(sys.executable,'-I',proof_script,archive,ffmpeg,ffprobe,restart,timeout=220)
        print(output.decode('utf-8',errors='replace').strip(),flush=True)
        proof=json.loads(restart.read_bytes())
        if (proof.get('platform')!=sys.platform or proof.get('ten_hour_plan_checkpoint_count')!=300
                or proof.get('representative_fixture_seconds')!=6
                or any(proof.get(k) is not True for k in ('same_job_resumed',
                        'narration_checkpoint_reused_unchanged','output_video_and_audio_verified',
                        'timed_speech_threshold_rechecked_on_resume'))):
            raise RuntimeError('The shorter fixture did not prove same-job recovery and a valid long plan')
        restart_sha=digest(restart)
    with TemporaryDirectory(prefix='calibrate-',dir=root) as data:
        sample=Path(data)
        (sample/'script.txt').write_text(script(8),encoding='utf-8')
        calibration=narrate(sample,'script.txt','voice.wav',ffmpeg=ffmpeg)
        audible=active_audio_seconds(sample/'voice.wav')
    if audible<.77*calibration['actual_seconds']:
        raise RuntimeError('Calibration voice is too quiet for the long narrated fixture')
    count=max(3,int((duration*.68)*8/calibration['actual_seconds']))
    (root/'narrative.txt').write_text(script(count),encoding='utf-8')
    for name,color in [('opening',bytes([225,30,25])),('closing',bytes([20,45,215]))]:
        (root/(name+'.ppm')).write_bytes(b'P6\n48 32\n255\n'+color*48*32)
    first=duration//2
    storyboard=dict(script='narrative.txt',narration='story.wav',video='story.mp4',
                    scenes=[dict(image='opening.ppm',seconds=first),
                            dict(image='closing.ppm',seconds=duration-first)])
    (root/'storyboard.json').write_text(json.dumps(storyboard),encoding='utf-8')
    state=root/'state.sqlite'
    request=f'Produce a {duration} second narrated video from storyboard.json.'
    print(json.dumps(dict(calibrated_voice=calibration['speech_backend'],
                          calibrated_seconds=calibration['actual_seconds'],
                          proposed_script_segments=count,target_seconds=duration)),flush=True)
    run(sys.executable,'-I',archive,'--state',state,'--workspace',root,'--ffmpeg',ffmpeg,
        '--ffprobe',ffprobe,'--ask',request,timeout=args.job_timeout)
    with closing(sqlite3.connect(state)) as db:
        job=db.execute('SELECT original,state,saved,detail FROM work').fetchone()
        voice=db.execute('SELECT voice_sha256,voice_seconds FROM media_work').fetchone()
    if job is None or job[:3]!=(request,'complete',2):
        raise RuntimeError(f'The production job did not complete: {job}')
    match=re.search(r'([0-9.]+) seconds of audible narration',job[3])
    if not match or float(match[1])<duration*.5:
        raise AssertionError(f'The app did not record the measured speech minimum: {job}')
    measured_audible=float(match[1])
    wav,video=root/'story.wav',root/'story.mp4'
    independent=json.loads(run(ffprobe,'-v','error','-show_streams','-show_format','-of','json',video))
    audio=[x for x in independent['streams'] if x['codec_type']=='audio']
    visual=[x for x in independent['streams'] if x['codec_type']=='video']
    assert len(audio)==len(visual)==1 and int(visual[0]['nb_frames'])==duration*24
    assert abs(float(independent['format']['duration'])-duration)<.12
    assert abs(float(audio[0]['duration'])-duration)<.12
    assert digest(wav)==voice[0] and voice[1]>=duration*.5
    with wave.open(str(wav),'rb') as stream:
        assert abs(stream.getnframes()/stream.getframerate()-voice[1])<.001
    sampled=[]
    for at in (3,duration//6,duration//3,duration//2):
        pcm=run(ffmpeg,'-v','error','-ss',str(at),'-i',video,'-t','4',
                '-vn','-ar','16000','-ac','1','-f','s16le','-')
        samples=array('h',pcm)
        if sys.byteorder!='little':
            samples.byteswap()
        if not samples:
            raise AssertionError(f'Missing reopened audio at {at} seconds')
        rms=(sum(value*value for value in samples)/len(samples))**.5
        assert rms>=180,(at,rms)
        sampled.append((at,round(rms,1)))
    for at,channel in ((2,0),(duration-2,2)):
        pixel=run(ffmpeg,'-v','error','-ss',str(at),'-i',video,'-frames:v','1',
                  '-vf','crop=32:32,scale=1:1,format=rgb24','-pix_fmt','rgb24','-f','rawvideo','-')
        assert len(pixel)==3 and pixel[channel]-max(q for i,q in enumerate(pixel) if i!=channel)>60
    result={'platform':sys.platform,'duration_seconds':duration,'frames':duration*24,
            'synthetic_speech_backend':calibration['speech_backend'],'synthesized_wav_seconds':voice[1],
            'same_archive_restart_receipt_sha256':restart_sha,
            'required_audible_seconds':duration*.5,'measured_audible_seconds':measured_audible,'decoded_audio_seek_rms':sampled,
            'video_sha256':digest(video),'voice_sha256':voice[0],'app_archive_sha256':digest(archive),
            'fixture_scope':'synthetic long media mechanics; not creative quality or whole app acceptance'}
    receipt.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result),flush=True)
