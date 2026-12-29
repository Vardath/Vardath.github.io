"""Prove a new raster asset was produced, then consumed by the timed media worker."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

archive,ffmpeg,ffprobe,receipt=(Path(x).resolve() for x in sys.argv[1:])
with TemporaryDirectory(prefix='cobble-creative-handoff-') as folder:
    root=Path(folder)
    state=root/'state.sqlite'
    def write(name,value):
        (root/name).write_text(json.dumps(value),encoding='utf-8')
    write('cover.json',{'file':'generated-cover.png','width':480,'height':270,
                        'title':'Orchid Bench','background':'#6a3418','accent':'#e7a95b'})
    (root/'script.txt').write_text('This is the new cover card.',encoding='utf-8')
    write('storyboard.json',{'script':'script.txt','narration':'voice.wav','video':'clip.mp4',
                             'scenes':[{'image':'generated-cover.png','seconds':6}]})
    write('project.json',{'bundle':'showcase.zip','tasks':[
        {'id':'cover','kind':'card','input':'cover.json','after':[]},
        {'id':'export','kind':'video','input':'storyboard.json','after':['cover']}]})
    output=subprocess.run([sys.executable,archive,'--state',state,'--workspace',root,
                           '--ffmpeg',ffmpeg,'--ffprobe',ffprobe,
                           '--ask','Build a local project bundle from project.json.'],
                           capture_output=True,encoding='utf-8',timeout=130,check=True)
    print(output.stdout)
    with closing(sqlite3.connect(state)) as db:
        statuses=db.execute('SELECT id,state,saved,detail FROM work ORDER BY id').fetchall()
    assert [(x[0],x[1],x[2]) for x in statuses]==[(1,'complete',1),(2,'complete',1),(3,'complete',2)],statuses
    with ZipFile(root/'showcase.zip') as bundle:
        card=bundle.read('cover/generated-cover.png')
        assert card.startswith(b'\x89PNG\r\n\x1a\n')
        video=bundle.read('export/clip.mp4')
        identity=json.loads(bundle.read('verified-output.json'))
        assert identity['jobs']=={'cover':2,'export':3}
        assert identity['files']['cover']['generated-cover.png']==sha256(card).hexdigest()
        assert identity['files']['export']['clip.mp4']==sha256(video).hexdigest()
        observed=root/'reopened.mp4'
        observed.write_bytes(video)
    decoded=subprocess.check_output([
        ffmpeg,'-v','error','-ss','1','-i',observed,'-frames:v','1',
        '-vf','crop=2:2:16:16,format=rgb24','-f','rawvideo','-'],timeout=25)
    assert len(decoded)==12,decoded
    expected=(106,52,24)
    assert all(abs(q-w)<=10 for q,w in zip(decoded[:3],expected)),(list(decoded[:3]),expected)
    result={'platform':sys.platform,'distinct_local_workers':True,'new_png_actually_consumed_in_video':True,
            'derived_video_reopened_and_pixel_sample_matches':True,'card_sha256':sha256(card).hexdigest(),
            'scope':'typed local creative handoff, not arbitrary multimedia generation'}
    receipt.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result))
