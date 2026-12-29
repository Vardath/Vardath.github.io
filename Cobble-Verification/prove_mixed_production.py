"""Exercise typed work together through the packaged Cobble conversation."""
from argparse import ArgumentParser
from array import array
import hashlib
import json
from pathlib import Path
import re
import shutil
from contextlib import closing
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import wave
from xml.etree import ElementTree
from zipfile import ZipFile

parser=ArgumentParser(description=__doc__)
parser.add_argument('archive',type=Path)
parser.add_argument('receipt',type=Path)
parser.add_argument('--tools',type=Path,nargs=2)
args=parser.parse_args()
archive,receipt=args.archive.resolve(),args.receipt.resolve()


def sha(data):
    return hashlib.sha256(data).hexdigest()

with TemporaryDirectory(prefix='cobble-mixed-production-') as name:
    root = Path(name).resolve()
    if args.tools:
        ffmpeg,ffprobe=(path.resolve(strict=True) for path in args.tools)
    elif sys.platform == 'win32':
        sys.path.insert(0,str(archive))
        from cobble.tool_setup import install_video_tools
        tools = install_video_tools(root/'verified-tools')
        ffmpeg, ffprobe = tools['ffmpeg'], tools['ffprobe']
    else:
        ffmpeg, ffprobe = shutil.which('ffmpeg'), shutil.which('ffprobe')
    if not (ffmpeg and ffprobe):
        raise RuntimeError('The test needs a real local FFmpeg and FFprobe.')
    work = root / 'project'
    work.mkdir()
    (work/'costs.csv').write_text('Item,Cost\nInk,10\nPaper,13\n', encoding='utf-8')
    (work/'voice.txt').write_text('Paper islands and mountains rise from the sea.', encoding='utf-8')
    files = {
        'art.json': {'file':'islands.png','width':640,'height':360,'title':'Paper Islands','background':'#172040','accent':'#F3C971'},
        'film.json': {'script':'voice.txt','narration':'voice.wav','video':'islands.mp4',
                      'scenes':[{'image':'islands.png','seconds':8}]},
        'project.json': {'bundle':'film-project.zip','tasks':[
            {'id':'art','kind':'card','input':'art.json','after':[]},
            {'id':'film','kind':'video','input':'film.json','after':['art']}]},
    }
    for filename, spec in files.items():
        (work/filename).write_text(json.dumps(spec), encoding='utf-8')
    command = [sys.executable, '-I', str(archive), '--state', str(root/'state.sqlite'),
               '--workspace', str(work), '--ffmpeg', ffmpeg, '--ffprobe', ffprobe]
    def ask(*questions):
        run = subprocess.run(command + [arg for q in questions for arg in ('--ask', q)],
                             capture_output=True, text=True, encoding='utf-8', check=True, timeout=180)
        return [json.loads(line)['response'] for line in run.stdout.splitlines() if line.strip()]
    answers = ask('Build a local project bundle from project.json.',
                  'Create a spreadsheet from "costs.csv" as "costs.xlsx" and total the "Cost" column.')
    assert len(answers) == 2 and all(re.search(r'Job #\d+', answer) for answer in answers), answers
    parent, workbook = (int(re.search(r'Job #(\d+)', answer)[1]) for answer in answers)
    asked_later = ask(f'What is the status of job #{parent}?', f'What is the status of job #{workbook}?')
    assert all('complete' in item.casefold() for item in asked_later), asked_later
    with closing(sqlite3.connect(root/'state.sqlite')) as db:
        jobs = db.execute('SELECT id,state FROM work ORDER BY id').fetchall()
        assert len(jobs) == 4 and all(state == 'complete' for _,state in jobs), jobs
        children = db.execute('SELECT task,child FROM bundle_children WHERE work_id=? ORDER BY task',(parent,)).fetchall()
        assert [task for task,_ in children] == ['art','film'] and workbook not in dict(children).values(), children
    wb = work/'costs.xlsx'
    with ZipFile(wb) as spreadsheet:
        tree = ElementTree.fromstring(spreadsheet.read('xl/worksheets/sheet1.xml'))
        ns = {'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
        assert tree.findtext('.//s:f', namespaces=ns) == 'SUM(B2:B3)'
        assert any(element.text == '23' for element in tree.findall('.//s:v', ns))
    art = (work/'islands.png').read_bytes()
    assert art.startswith(b'\x89PNG\r\n\x1a\n') and len(art) > 4096
    with wave.open(str(work/'voice.wav'), 'rb') as source:
        assert source.getnframes() > source.getframerate()
        assert any(source.readframes(source.getnframes()))
    clip = work/'islands.mp4'
    streams = subprocess.run([ffprobe,'-v','error','-show_streams','-of','json',str(clip)],
                             check=True, capture_output=True, text=True, timeout=15)
    assert {row['codec_type'] for row in json.loads(streams.stdout)['streams']} == {'audio','video'}
    decoded = subprocess.run([ffmpeg,'-v','error','-i',str(clip),'-map','0:a:0','-ac','1',
                              '-ar','16000','-f','s16le','-'],check=True,capture_output=True,timeout=25)
    samples = array('h',decoded.stdout)
    assert len(samples) >= 7*16000 and sum(abs(sample)>350 for sample in samples) >= 3200
    image = subprocess.run([ffmpeg,'-v','error','-i',str(clip),'-frames:v','1','-vf','scale=64:36',
                            '-pix_fmt','rgb24','-f','rawvideo','-'],check=True,capture_output=True,timeout=25)
    assert len(image.stdout) == 64*36*3 and len(set(image.stdout)) > 20
    with ZipFile(work/'film-project.zip') as package:
        for stage, product in [('art','islands.png'),('film','voice.wav'),('film','islands.mp4')]:
            assert sha(package.read(f'{stage}/{product}')) == sha((work/product).read_bytes())
    result = {'platform':sys.platform,'checked_same_project_bundle_from_chat':True,
              'authored_title_art_used_in_completed_narrated_film':True,
              'independent_workbook_reopened_with_live_total':True,'four_jobs_complete_after_restart':True,
              'decoded_video_contains_picture_and_audible_speech':True,'actual_model_inference':False,'native_desktop_clicked':False,'app_archive_sha256':sha(archive.read_bytes())}
    receipt.write_text(json.dumps(result, indent=2)+'\n',encoding='utf-8')
    print(json.dumps(result))
