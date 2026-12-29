"""Render a model-composed image and use the exact verified asset in narrated video."""
from contextlib import closing
from hashlib import sha256
from io import BytesIO
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

from PIL import Image

archive,model,ffmpeg,ffprobe,receipt=(Path(x).resolve() for x in sys.argv[1:])
BRIEF='''Build a Windows desktop application for local workshop content. Keep this exact brief for future work.

## Create visual assets

The local illustration role can produce a new image from a short description. Keep the actual source and output separate from unrelated work.

## Build recordings

Render a caption-free clip with a pure local narration track. No web assets should be used in this synthetic test.

## Check originals

The final project still requires its own full acceptance. One fixture cannot count for the entire brief.
'''

with TemporaryDirectory(prefix='cobble-created-image-to-video-') as folder:
    root=Path(folder).resolve()
    state=root/'state.sqlite'
    def write(name,obj):
        (root/name).write_text(json.dumps(obj),encoding='utf-8')
    def ask(q):
        run=subprocess.run([sys.executable,archive,'--state',state,'--workspace',root,'--vision-model-dir',model,
                            '--ffmpeg',ffmpeg,'--ffprobe',ffprobe,'--ask',q],capture_output=True,
                           encoding='utf-8',timeout=540)
        if run.returncode:
            raise RuntimeError(run.stderr)
        return json.loads(run.stdout)['response']
    assert 'Job #1' in ask(BRIEF)
    write('design.json',{'landscape':'Draw a simple flat illustration of a small sun above flat ground. '
                         'The sky is #183454. The ground is #ca6a20 and starts at y=104. '
                         'The sun is #ffe069 centred near (48,38), radius 16.','file':'opening.png'})
    write('story.json',{'script':'script.txt','narration':'voice.wav','video':'film.mp4',
                        'scenes':[{'image':'opening.png','seconds':6}]})
    (root/'script.txt').write_text('An illustrated opening made by the local model.',encoding='utf-8')
    assert not (root/'opening.png').exists()
    ask_text=('Run section 1 of brief job #1: Draw a landscape from design.json. Make a narrated video from story.json. '
              'Package the checked outputs as illustrated-film.zip.')
    result=ask(ask_text)
    assert 'Job #2' in result,result
    with closing(sqlite3.connect(state)) as db:
        rows=db.execute('SELECT state,saved,detail FROM work ORDER BY id').fetchall()
        asserts=[(s,n) for s,n,_ in rows]
        assert asserts==[('failed',0),('complete',1),('complete',1),('complete',2)],rows
        wrote=db.execute('SELECT COUNT(*) FROM events WHERE detail=?',('Composing a local illustration.',)).fetchone()[0]
        assert wrote==1
        plan=json.loads(db.execute('SELECT plan FROM media_work WHERE work_id=4').fetchone()[0])
    with ZipFile(root/'illustrated-film.zip') as product:
        png=product.read('step-1/opening.png'); identity=sha256(png).hexdigest()
        assert plan['inputs']['opening.png']==identity
        expected=[(24,52,84),(255,224,105),(202,106,32)]
        with Image.open(BytesIO(png),formats=['PNG']) as card:
            assert card.size==(256,144)
            assert [card.getpixel(coords) for coords in [(200,20),(48,38),(240,130)]]==expected
        visual=root/'reopened.mp4'
        visual.write_bytes(product.read('step-2/film.mp4'))
    streams=json.loads(subprocess.check_output([ffprobe,'-v','error','-show_streams','-of','json',visual],timeout=25))
    assert {r['codec_type'] for r in streams['streams']}=={'video','audio'}
    frame=subprocess.check_output([ffmpeg,'-v','error','-ss','1','-i',visual,'-frames:v','1',
                                   '-vf','crop=2:2:134:106,format=rgb24','-f','rawvideo','-'],timeout=25)
    assert len(frame)==12 and all(abs(a-b)<=10 for a,b in zip(frame[:3],expected[1])),list(frame)
    alternate=('Draw a local landscape \"The sky is #201748. The ground is #327052 and starts at y=110. '
               'The sun is #e6bef8 centered near (184,32), radius 14.\" as alternate.png.')
    assert 'with the local model' in ask(alternate)
    with Image.open(root/'alternate.png',formats=['PNG']) as variant:
        assert [variant.getpixel(coords) for coords in [(20,20),(184,32),(240,130)]]==[
            (32,23,72),(230,190,248),(50,112,82)]
    result={'platform':sys.platform,'optional_local_model_composed_new_png':True,'observed_owner_requested_pixels':True,
            'second_worker_consumed_exact_image':True,'reopened_video_contains_image_and_narration':True,
            'app_archive_sha256':sha256(archive.read_bytes()).hexdigest(),'image_sha256':identity,
            'different_requested_palette_and_placement_verified':True,
            'scope':'bounded graphic composition and audiovisual handoff, not general text-to-image generation'}
    receipt.write_text(json.dumps(result,indent=2),encoding='utf-8');print(json.dumps(result))
