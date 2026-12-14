"""Submit a short narrated movie using one chat message and one local still."""
from argparse import ArgumentParser
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import shutil
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import wave

parser=ArgumentParser(description=__doc__)
parser.add_argument('archive',type=Path)
parser.add_argument('receipt',type=Path)
parser.add_argument('--tools',type=Path,nargs=2)
args=parser.parse_args()
archive,receipt=args.archive.resolve(),args.receipt.resolve()
sys.path.insert(0,str(archive))
from PIL import Image

with TemporaryDirectory(prefix='cobble-single-turn-movie-') as name:
    scope=Path(name).resolve()
    state=scope/'state.sqlite'
    if args.tools:
        ffmpeg,ffprobe=map(str,args.tools)
    else:
        ffmpeg,ffprobe=map(shutil.which,('ffmpeg','ffprobe'))
    assert ffmpeg and ffprobe
    still=scope/'hill.png'
    Image.new('RGB',(320,180),'#384c74').save(still)
    baseline=sha256(still.read_bytes()).hexdigest()
    original='Create a 12-second narrated video from "hill.png" saying "The paper lighthouse stood above a blue harbor. At dusk its keeper lit a lantern for the returning boats." as "harbor.mp4".'
    app=[sys.executable,'-I',archive,'--state',state,'--workspace',scope,'--ffmpeg',ffmpeg,'--ffprobe',ffprobe,'--ask']
    def ask(prompt):
        proc=subprocess.run(app+[prompt],capture_output=True,encoding='utf-8',check=True,timeout=100)
        return json.loads(proc.stdout)['response']
    assert 'Job #1' in ask(original)
    assert 'is complete' in ask('What is the status of job #1?')
    assert 'not be overwritten' in ask(original)
    with closing(sqlite3.connect(state)) as db:
        row=db.execute('SELECT w.original,w.state,m.plan FROM work w JOIN media_work m ON m.work_id=w.id').fetchall()
        assert len(row)==1 and row[0][:2]==(original,'complete')
        plan=json.loads(row[0][2])
        assert plan['script'] is None and plan['inputs']=={'hill.png':baseline}
        assert plan['inline_narration'].startswith('The paper lighthouse stood')
    assert not list(scope.glob('*.txt')) and not list(scope.glob('*.json'))
    with wave.open(str(scope/'harbor-narration.wav'),'rb') as stream:
        assert stream.getnframes()/stream.getframerate() >= 4
    video=subprocess.run([ffprobe,'-v','error','-show_format','-show_streams','-of','json',scope/'harbor.mp4'],
                         capture_output=True,encoding='utf-8',check=True,timeout=20)
    report=json.loads(video.stdout)
    assert abs(float(report['format']['duration'])-12)<.1
    assert {stream['codec_type'] for stream in report['streams']}=={'audio','video'}
    assert sha256(still.read_bytes()).hexdigest()==baseline
proof=dict(platform=sys.platform,single_owner_message_started_real_movie=True,
           exact_owner_script_and_unchanged_still_bound=True,no_manual_manifest_or_script_file=True,
           separate_audio_and_video_reopened=True,confirmed_twelve_second_runtime=True,
           existing_output_not_overwritten=True,app_archive_sha256=sha256(archive.read_bytes()).hexdigest())
receipt.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
print(json.dumps(proof))
