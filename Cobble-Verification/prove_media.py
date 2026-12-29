"""An actual synthetic narrated-video acceptance on the platform running Cobble."""
from hashlib import sha256
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
import tempfile
import wave

archive,encoder,probe,receipt=(Path(v).resolve() for v in sys.argv[1:])
with tempfile.TemporaryDirectory(prefix='cobble-media-proof-') as folder:
    root=Path(folder)
    workspace=root/'project'
    workspace.mkdir()
    state=root/'session.sqlite'
    for label,rgb in (('red',b'\xff\x00\x00'),('blue',b'\x00\x00\xff')):
        (workspace/(label+'.ppm')).write_bytes(b'P6\n120 96\n255\n'+rgb*(120*96))
    (workspace/'script.txt').write_text('First, a red scene. Then a blue scene.',encoding='utf-8')
    (workspace/'storyboard.json').write_text(json.dumps({
        'script':'script.txt','narration':'narration.wav','video':'screening.mp4',
        'scenes':[{'image':'red.ppm','seconds':3},{'image':'blue.ppm','seconds':3}]
    }),encoding='utf-8')
    def run(*cmd):
        result=subprocess.run(cmd,capture_output=True,encoding='utf-8',timeout=135)
        if result.returncode:
            raise RuntimeError(f'Local acceptance subprocess exited {result.returncode}: {result.stderr}')
        return result.stdout
    request='Produce a narrated video from storyboard.json.'
    out=run(sys.executable,archive,'--state',state,'--workspace',workspace,
            '--ffmpeg',encoder,'--ffprobe',probe,'--ask',request)
    assert 'Job #1 will build the local narration and video' in json.loads(out)['response']
    with closing(sqlite3.connect(state)) as db:
        job=db.execute('SELECT original,state,planned,saved,detail FROM work').fetchone()
    assert job[:4]==(request,'complete',2,2),job
    assert 'audio present' in job[4],job
    video=workspace/'screening.mp4'
    info=json.loads(run(probe,'-v','error','-count_frames','-show_streams','-show_format','-of','json',video))
    visuals=[s for s in info['streams'] if s['codec_type']=='video']
    audio=[s for s in info['streams'] if s['codec_type']=='audio']
    assert len(visuals)==len(audio)==1
    assert int(visuals[0]['nb_read_frames'])==144
    assert abs(float(info['format']['duration'])-6)<0.12
    assert abs(float(audio[0]['duration'])-6)<0.12
    with wave.open(str(workspace/'narration.wav'),'rb') as f:
        pcm=f.readframes(f.getnframes())
        assert 16000<f.getnframes()<=96000 and any(pcm)
    report={'platform':sys.platform,'native_seconds':6,'decoded_frames':144,
            'audio_stream_verified':True,'narration_samples_nonzero':True,
            'native_ten_hour_render_verified':False,
            'video_sha256':sha256(video.read_bytes()).hexdigest(),
            'package_sha256':sha256(archive.read_bytes()).hexdigest()}
    receipt.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report))
