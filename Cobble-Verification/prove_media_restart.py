"""Interrupt real narration after its checkpoint, then continue the same media job."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

candidate,ffmpeg,ffprobe,receipt=(Path(x).resolve(strict=False) for x in sys.argv[1:])
with TemporaryDirectory(prefix='cobble-media-resume-') as raw:
    root=Path(raw).resolve()
    state=root/'job.sqlite'
    mark=root/'narration-verified'
    (root/'scene.ppm').write_bytes(b'P6\n48 32\n255\n'+bytes([60,100,200])*48*32)
    (root/'narration.txt').write_text('The Cobble demonstration resumed its recording.',encoding='utf-8')
    (root/'plan.json').write_text(json.dumps({'script':'narration.txt','narration':'voice.wav',
        'video':'complete.mp4','scenes':[{'image':'scene.ppm','seconds':6}]}),encoding='utf-8')
    bootstrap="""
import sys,time
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from cobble.state import State
from cobble.__main__ import main
marker=Path(sys.argv[2])
args=sys.argv[3:]
original=State.progress
def pause(self,*args,**kwargs):
    result=original(self,*args,**kwargs)
    if kwargs.get('narration_checkpoint') is not None:
        marker.write_text('Narration committed',encoding='utf-8')
        time.sleep(60)
    return result
State.progress=pause
raise SystemExit(main(args))
"""
    args=['--state',str(state),'--workspace',str(root),'--ffmpeg',str(ffmpeg),'--ffprobe',str(ffprobe)]
    live=subprocess.Popen([sys.executable,'-c',bootstrap,str(candidate),str(mark),*args,
                           '--ask','Produce a 6-second narrated video from plan.json requiring at least 1 second of speech.'],
                          stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True)
    try:
        stop=time.monotonic()+35
        while not mark.is_file() and live.poll() is None and time.monotonic()<stop:
            time.sleep(.15)
        assert mark.is_file() and live.poll() is None,'No committed narration before interruption'
        assert not (root/'complete.mp4').exists()
        live.kill()
        live.communicate(timeout=10)
    finally:
        if live.poll() is None:
            live.kill()
            live.communicate(timeout=10)
    with closing(sqlite3.connect(state)) as db:
        before=db.execute('SELECT id,project,chat,state,saved FROM work').fetchone()
        saved_digest,stored=db.execute('SELECT voice_sha256,plan FROM media_work WHERE work_id=1').fetchone()
    assert before[0]==1 and before[3:]==('running',1),before
    contract=json.loads(stored)['production_contract']
    assert contract['minimum_measured_speech_seconds']==1 and contract['verified_frame_budget']==144,contract
    wav=root/'voice.wav'
    wav_hash=sha256(wav.read_bytes()).hexdigest()
    assert saved_digest==wav_hash
    before_write=wav.stat().st_mtime_ns

    sys.path.insert(0,str(candidate))
    from cobble.state import State
    from cobble.video import checkpoint_slices
    ten_hour_layout=tuple(checkpoint_slices(24*36000))
    assert len(ten_hour_layout)==300 and sum(ten_hour_layout)==24*36000
    store=State(state)
    assert store.detect_expired(before[1],before[2],clock=lambda:time.time()+7200)==(1,)
    out=subprocess.run([sys.executable,candidate,*args,'--ask','Continue job #1.'],capture_output=True,
                       text=True,encoding='utf-8',check=True,timeout=120)
    print(out.stdout)
    assert 'Continuing job #1' in out.stdout or 'continue' in out.stdout.lower(),out.stdout
    after=store.latest_work(before[1],before[2],1)
    assert after['state']=='complete' and after['saved']==2,dict(after)
    assert 'audible narration' in after['detail'],dict(after)
    assert len(store.list_work(before[1],before[2]))==1
    assert sha256(wav.read_bytes()).hexdigest()==wav_hash and wav.stat().st_mtime_ns==before_write
    render=root/'complete.mp4'
    result=subprocess.run([ffprobe,'-v','error','-show_entries','stream=codec_type,nb_read_frames','-count_frames','-of','json',render],
                          capture_output=True,text=True,encoding='utf-8',timeout=15,check=True)
    assert {x['codec_type'] for x in json.loads(result.stdout)['streams']}=={'video','audio'}
    assert any(str(x.get('nb_read_frames'))=='144' for x in json.loads(result.stdout)['streams'] if x['codec_type']=='video')
    data={'platform':sys.platform,'same_job_resumed':True,'narration_checkpoint_reused_unchanged':True,
          'output_video_and_audio_verified':True,'timed_speech_threshold_rechecked_on_resume':True,'representative_fixture_seconds':6,
          'ten_hour_plan_checkpoint_count':300,'ten_hour_native_video_rendered':False}
    print(json.dumps(data))
    receipt.write_text(json.dumps(data,indent=2),encoding='utf-8')
