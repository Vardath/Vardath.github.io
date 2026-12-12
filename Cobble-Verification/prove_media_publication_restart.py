"""Kill the app after a media file is published but before its job record is updated."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

archive,ffmpeg,ffprobe,receipt=(Path(x).resolve(strict=False) for x in sys.argv[1:])
pause=r"""
import sys,time
from pathlib import Path
archive,stage,mark=sys.argv[1:4]
sys.path.insert(0,archive)
from cobble import media_work
from cobble.__main__ import main
def freeze(method):
    def wrapped(*args,**kwargs):
        verified=method(*args,**kwargs)
        Path(mark).touch()
        time.sleep(90)
        return verified
    return wrapped
if stage=='wav':
    media_work.narrate=freeze(media_work.narrate)
else:
    media_work.VideoRenderer.render=freeze(media_work.VideoRenderer.render)
raise SystemExit(main(sys.argv[4:]))
"""
for stage in ('wav','mp4'):
    with TemporaryDirectory(prefix='cobble-media-publish-') as raw:
        root=Path(raw).resolve()
        state=root/'state.sqlite'
        ready=root/'publication-finished'
        (root/'image.ppm').write_bytes(b'P6\n32 24\n255\n'+bytes([100,80,170])*32*24)
        (root/'story.txt').write_text('Cobble saved this media checkpoint.',encoding='utf-8')
        (root/'film.json').write_text(json.dumps({
            'script':'story.txt','narration':'voice.wav','video':'movie.mp4',
            'scenes':[{'image':'image.ppm','seconds':6}]
        }),encoding='utf-8')
        arguments=['--state',str(state),'--workspace',str(root),'--ffmpeg',str(ffmpeg),'--ffprobe',str(ffprobe)]
        running=subprocess.Popen([sys.executable,'-I','-c',pause,archive,stage,ready,*arguments,
                                  '--ask','Produce a narrated video from film.json.'],
                                 stdout=subprocess.PIPE,stderr=subprocess.PIPE,text=True,encoding='utf-8')
        try:
            finish=time.monotonic()+38
            while not ready.exists() and running.poll() is None and time.monotonic()<finish:
                time.sleep(.08)
            assert ready.is_file() and running.poll() is None,'The verified publication boundary was not reached'
            artifact=root/('voice.wav' if stage=='wav' else 'movie.mp4')
            old=sha256(artifact.read_bytes()).hexdigest()
            written_at=artifact.stat().st_mtime_ns
            running.kill()
            running.communicate(timeout=10)
        finally:
            if running.poll() is None:
                running.kill()
                running.communicate(timeout=10)

        with closing(sqlite3.connect(state)) as db:
            step=db.execute('SELECT id,project,chat,state,saved FROM work').fetchone()
        expected=0 if stage=='wav' else 1
        assert step[0]==1 and step[3:]==('running',expected),(stage,step)

        sys.path.insert(0,str(archive))
        from cobble.state import State
        store=State(state)
        assert store.detect_expired(step[1],step[2],clock=lambda:time.time()+7200)==(1,)
        result=subprocess.run([sys.executable,'-I',archive,*arguments,'--ask','Continue job #1.'],
                              capture_output=True,text=True,encoding='utf-8',check=True,timeout=95)
        print(result.stdout)
        assert artifact.stat().st_mtime_ns==written_at and sha256(artifact.read_bytes()).hexdigest()==old
        after=store.latest_work(step[1],step[2],1)
        assert after['state']=='complete' and after['saved']==2,(stage,dict(after))
        assert len(store.list_work(step[1],step[2]))==1
        info=subprocess.check_output([ffprobe,'-v','error','-show_entries','stream=codec_type','-of','json',
                                      root/'movie.mp4'],encoding='utf-8',timeout=20)
        assert {stream['codec_type'] for stream in json.loads(info)['streams']}=={'video','audio'}
        del store

proof={'platform':sys.platform,'wav_publication_crash_recovered':True,'mp4_publication_crash_recovered':True,
       'output_bytes_and_mtime_unchanged':True,'same_job_completed_after_explicit_continue':True,
       'app_archive_sha256':sha256(archive.read_bytes()).hexdigest()}
print(json.dumps(proof))
receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
