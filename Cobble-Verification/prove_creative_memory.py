"""Apply a scoped, earlier memory to a new PNG and reopen its actual narrated video."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

archive,receipt=(Path(x).resolve() for x in sys.argv[1:3])
local_tools=[Path(x).resolve() for x in sys.argv[3:]]
sys.path.insert(0,str(archive))
from cobble.tool_setup import install_video_tools

with TemporaryDirectory(prefix='cobble-creativity-with-memory-') as folder:
    root=Path(folder).resolve()
    data=root/'data'
    state=data/'state.sqlite'
    tools=dict(zip(('ffmpeg','ffprobe'),local_tools)) if local_tools else install_video_tools(data)
    project=root/'owner project'
    project.mkdir()
    other=root/'separate project'
    other.mkdir()
    def write(where,name,value):
        (where/name).write_text(json.dumps(value),encoding='utf-8')
    def ask(where,scope,request):
        out=subprocess.run([sys.executable,'-I',str(archive),'--state',str(state),'--workspace',str(where),
                            '--project',scope,'--ffmpeg',str(tools['ffmpeg']),'--ffprobe',str(tools['ffprobe']),
                            '--ask',request],
                           capture_output=True,encoding='utf-8',timeout=160)
        if out.returncode:
            raise RuntimeError(out.stderr)
        return json.loads(out.stdout)['response']
    assert 'long-term memory' in ask(project,'owner','Remember that palette Orchid uses background #6a3418 and accent #e7a95b.')
    assert 'long-term memory' in ask(other,'other','Remember that palette Moss uses background #0a4621 and accent #70af44.')
    def fixtures(where,palette):
        write(where,'cover.json',{'palette':palette,'file':'generated-cover.png','title':'Orchid Bench'})
        (where/'script.txt').write_text('This is the new cover card.',encoding='utf-8')
        write(where,'storyboard.json',{'script':'script.txt','narration':'voice.wav','video':'clip.mp4',
                                     'scenes':[{'image':'generated-cover.png','seconds':6}]})
        write(where,'project.json',{'bundle':'showcase.zip','tasks':[
            {'id':'cover','kind':'card','input':'cover.json','after':[]},
            {'id':'export','kind':'video','input':'storyboard.json','after':['cover']}]})
    fixtures(project,'Orchid')
    fixtures(other,'Orchid')
    request='Build a local project bundle from project.json.'
    assert 'Job #1' in ask(other,'other',request)
    assert 'Job #2' in ask(project,'owner',request)
    with closing(sqlite3.connect(state)) as db:
        states=db.execute('SELECT id,project,state,saved,detail FROM work ORDER BY id').fetchall()
        assert [x[:4] for x in states]==[(1,str(other),'failed',0),(2,str(project),'complete',1),
                                       (3,str(project),'complete',1),(4,str(project),'complete',2)],states
        assert 'No saved palette with that exact name' in states[0][4],states
        linked=db.execute('SELECT work_id,memory,artifact,sha256 FROM work_memory_uses').fetchall()
        pinned=json.loads(db.execute('SELECT plan FROM media_work WHERE work_id=4').fetchone()[0])
    assert not (other/'generated-cover.png').exists() and not (other/'showcase.zip').exists()
    with ZipFile(project/'showcase.zip') as bundle:
        card=bundle.read('cover/generated-cover.png')
        assert card.startswith(bytes.fromhex('89504e470d0a1a0a'))
        video=bundle.read('export/clip.mp4')
        identity=json.loads(bundle.read('verified-output.json'))
        assert identity['jobs']=={'cover':3,'export':4}
        card_hash=sha256(card).hexdigest()
        assert linked==[(3,1,'generated-cover.png',card_hash)],linked
        assert pinned['inputs']['generated-cover.png']==card_hash
        assert identity['files']['cover']['generated-cover.png']==card_hash
        assert identity['files']['export']['clip.mp4']==sha256(video).hexdigest()
        observed=root/'reopened.mp4'
        observed.write_bytes(video)
    decoded=subprocess.check_output([
        tools['ffmpeg'],'-v','error','-ss','1','-i',observed,'-frames:v','1',
        '-vf','crop=2:2:16:16,format=rgb24','-f','rawvideo','-'],timeout=25)
    assert len(decoded)==12,decoded
    expected=(106,52,24)
    assert all(abs(q-w)<=10 for q,w in zip(decoded[:3],expected)),(list(decoded[:3]),expected)
    streams=json.loads(subprocess.check_output([tools['ffprobe'],'-v','error','-show_streams',
                                               '-of','json',observed],timeout=25))['streams']
    assert {r['codec_type'] for r in streams}=={'video','audio'}
    timed={'script':'script.txt','narration':'timed-voice.wav','video':'timed.mp4',
           'scenes':[{'image':'generated-cover.png','seconds':6}]}
    write(project,'timed-story.json',timed)
    request='Produce a 6-second narrated video from timed-story.json requiring at least 1 second of speech.'
    assert '6-second resumable plan' in ask(project,'owner',request)
    with closing(sqlite3.connect(state)) as db:
        duration=db.execute('SELECT voice_seconds,plan FROM media_work WHERE work_id=5').fetchone()
        status=db.execute('SELECT original,state,saved FROM work WHERE id=5').fetchone()
    assert status==(request,'complete',2),status
    assert 1<=duration[0]<=6
    contract=json.loads(duration[1])['production_contract']
    assert contract['verified_frame_budget']==144 and contract['minimum_measured_speech_seconds']==1,contract
    measured=json.loads(subprocess.check_output([tools['ffprobe'],'-v','error','-count_frames','-show_streams',
                                                '-show_format','-of','json',project/'timed.mp4'],timeout=25))
    assert abs(float(measured['format']['duration'])-6)<0.12
    assert next(int(row['nb_read_frames']) for row in measured['streams'] if row['codec_type']=='video')==144
    timed.update(narration='not-enough.wav',video='not-enough.mp4')
    write(project,'too-short.json',timed)
    assert '6-second resumable plan' in ask(project,'owner',
        'Produce a 6-second narrated video from too-short.json requiring at least 6 seconds of speech.')
    with closing(sqlite3.connect(state)) as db:
        stopped=db.execute('SELECT state,saved,detail FROM work WHERE id=6').fetchone()
    assert stopped[:2]==('failed',1) and 'no video was filled out with silence' in stopped[2],stopped
    assert (project/'not-enough.wav').is_file() and not (project/'not-enough.mp4').exists()
    result={'platform':sys.platform,'older_scoped_memory_used_in_new_png':True,
            'other_scope_could_not_use_memory':True,'video_worker_pinned_exact_png':True,
            'reopened_package_video_matches_palette_and_has_audio':True,
            'explicit_duration_reopened_and_measured':True,'under_narrated_target_did_not_publish_video':True,
            'app_archive_sha256':sha256(archive.read_bytes()).hexdigest(),'card_sha256':card_hash,
            'scope':'typed local memory to creative handoff; no model-generated images'}
    receipt.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result))
