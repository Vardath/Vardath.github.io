"""Use the pinned local vision model to inspect a graphics worker’s real output."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

archive,checkpoint,receipt=(Path(x).resolve() for x in sys.argv[1:])
with TemporaryDirectory(prefix='cobble-visual-handoff-') as folder:
    root=Path(folder)
    state=root/'workspace.sqlite'
    def write(name,value):
        (root/name).write_text(json.dumps(value),encoding='utf-8')
    write('cover.json',{'file':'generated.png','width':480,'height':270,'title':'Orchid Bench',
                       'background':'#df1616','accent':'#212844'})
    write('inspection.json',{'image':'generated.png','question':'What is the dominant background color? Answer in one word.',
                             'report':'vision-proof.json'})
    write('launch.json',{'bundle':'visual.zip','tasks':[
        {'id':'cover','kind':'card','input':'cover.json','after':[]},
        {'id':'vision','kind':'vision','input':'inspection.json','after':['cover']}]})
    out=subprocess.run([sys.executable,'-I',archive,'--state',state,'--workspace',root,
                        '--vision-model-dir',checkpoint,'--ask','Build a local project bundle from launch.json.'],
                       capture_output=True,encoding='utf-8',check=True,timeout=180)
    print(out.stdout)
    with closing(sqlite3.connect(state)) as db:
        work=db.execute('SELECT id,state,saved,detail FROM work ORDER BY id').fetchall()
    print(json.dumps(work))
    assert len(work)==3 and all(row[1:3]==('complete',1) for row in work),work
    with ZipFile(root/'visual.zip') as deliverable:
        raster=deliverable.read('cover/generated.png')
        observation=json.loads(deliverable.read('vision/vision-proof.json'))
        assert observation['image_sha256']==sha256(raster).hexdigest()
        assert 'red' in observation['response'].casefold(),observation
        assert 'not independent verification' in observation['evidence']
        manifest=json.loads(deliverable.read('verified-output.json'))
        assert manifest['jobs']=={'cover':2,'vision':3}
    info={'platform':sys.platform,'actual_vision_model_observed_graphics_workers_output':True,
          'exact_visual_source_matches_saved_artifact':True,'tested_dominant_color':'red'}
    receipt.write_text(json.dumps(info,indent=2),encoding='utf-8')
    print(json.dumps(info))
