"""Prove that a memory used by an installed worker can earn durable preference."""
from argparse import ArgumentParser
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

from PIL import Image

parser = ArgumentParser(description=__doc__)
parser.add_argument('archive', type=Path)
parser.add_argument('receipt', type=Path)
args = parser.parse_args()
archive = args.archive.resolve(strict=True)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


with TemporaryDirectory(prefix='cobble-verified-memory-use-') as directory:
    root = Path(directory).resolve()
    project = root/'project'
    project.mkdir()
    state = root/'state.sqlite'
    command = [sys.executable, '-I', str(archive), '--state', str(state), '--workspace', str(project)]

    def ask(*questions, chat='main'):
        args = [item for question in questions for item in ('--ask', question)]
        result = subprocess.run(command+['--chat',chat]+args, capture_output=True, check=True,
                                text=True, encoding='utf-8', timeout=90)
        replies = [json.loads(line)['response'] for line in result.stdout.splitlines() if line.strip()]
        assert len(replies)==len(questions), (replies,result.stderr)
        return replies

    def make(palette, name, chat='main'):
        reply, = ask(f'Create a title card using my saved palette {palette}, titled "Paper Coast" as {name}.',chat=chat)
        return reply

    def pixels(name, base, accent):
        with Image.open(project/name) as image:
            image.load()
            assert image.format=='PNG' and image.size==(1280,720)
            assert image.getpixel((0,0))==tuple(bytes.fromhex(base))
            assert image.getpixel((640,489))==tuple(bytes.fromhex(accent))

    def evidence(body, name, reply):
        work_id = int(re.search(r'Job #(\d+)',reply)[1])
        memory = int(re.search(r'saved palette memory #(\d+)',reply)[1])
        with closing(sqlite3.connect(state)) as db:
            row = db.execute('SELECT w.state,m.body,e.artifact,e.sha256 FROM work_memory_uses e '
                             'JOIN work w ON w.id=e.work_id JOIN memories m ON m.id=e.memory '
                             'WHERE e.work_id=? AND e.memory=?',(work_id,memory)).fetchone()
            assert row is not None and row[0]=='complete' and body in row[1]
            assert row[2:]==(name,digest(project/name)),row
        return work_id,memory

    ask('Remember that palette HarborNight uses background #182842 and accent #F5D36D.',
        'Remember that palette FernCoast uses background #334A25 and accent #F4C887.')
    first = make('HarborNight','first.png')
    work_id, memory = evidence('palette HarborNight','first.png',first)
    pixels('first.png','182842','F5D36D')
    unrelated, = ask(f'Mark memory #{memory} as useful for job #{work_id+900}.')
    foreign, = ask(f'Mark memory #{memory} as useful for job #{work_id}.',chat='other')
    assert all('Nothing changed' in reply for reply in (unrelated,foreign)), (unrelated,foreign)
    with closing(sqlite3.connect(state)) as db, db:
        assert db.execute('SELECT COUNT(*) FROM useful_memories').fetchone()==(0,)
        assert db.execute('UPDATE memory_recalls SET recalled=0 WHERE memory=?',(memory,)).rowcount==1
    promoted, = ask(f'Mark memory #{memory} as useful for job #{work_id}.')
    assert f'verified use in job #{work_id}' in promoted, promoted
    with closing(sqlite3.connect(state)) as db:
        trace_count = db.execute('SELECT COUNT(*) FROM memory_recalls WHERE memory=?',(memory,)).fetchone()[0]
        binding = db.execute('SELECT u.source_answer,o.chat_turn FROM useful_memories u '
                             'JOIN work_originating_turn o ON o.work_id=? WHERE u.memory=?',(work_id,memory)).fetchone()
        assert trace_count==0 and binding is not None and binding[0]==binding[1], (trace_count,binding)
    ask('Remember for this chat palette HarborNight uses background #555555 and accent #FFDD55.')
    repeat = make('HarborNight','chosen.png')
    assert evidence('palette HarborNight','chosen.png',repeat)[1]==memory
    pixels('chosen.png','182842','F5D36D')

    fallback = make('FernCoast','fern.png')
    _, older = evidence('palette FernCoast','fern.png',fallback)
    pixels('fern.png','334A25','F4C887')
    assert older!=memory and 'No saved palette' in make('FernCoast','foreign.png',chat='other')
    assert not (project/'foreign.png').exists()
    with closing(sqlite3.connect(state)) as db, db:
        assert db.execute('SELECT memory FROM useful_memories').fetchall()==[(memory,)]
        main_count = db.execute("SELECT COUNT(*) FROM chats WHERE chat='main'").fetchone()[0]
        preserved = db.execute('SELECT COUNT(*) FROM memory_recalls WHERE memory=?',(memory,)).fetchone()[0]
        assert min(main_count,preserved)>0
        assert db.execute('SELECT COUNT(*) FROM memory_recalls WHERE memory=?',(older,)).fetchone()[0]>0
        db.execute('UPDATE memory_recalls SET recalled=0')  # simulated age, only this disposable database
    # Opening the packaged receptionist runs the scoped maintenance.
    status, = ask(f'What is the status of job #{work_id}?')
    assert 'complete' in status.casefold(), status
    with closing(sqlite3.connect(state)) as db:
        assert db.execute('SELECT COUNT(*) FROM memory_recalls WHERE memory=?',(older,)).fetchone()==(0,)
        assert db.execute('SELECT COUNT(*) FROM memory_recalls WHERE memory=?',(memory,)).fetchone()==(preserved,)
        assert db.execute("SELECT COUNT(*) FROM chats WHERE chat='main'").fetchone()==(main_count+1,)
        assert db.execute('SELECT COUNT(*) FROM memories').fetchone()==(3,)
        assert db.execute('SELECT COUNT(*) FROM work_memory_uses').fetchone()==(3,)
    reopened = make('FernCoast','fern-restart.png')
    assert evidence('palette FernCoast','fern-restart.png',reopened)[1]==older
    pixels('fern-restart.png','334A25','F4C887')
    receipt = {'platform':sys.platform, 'app_archive_sha256':digest(archive),
               'actual_render_used_scoped_memory':True,'verified_artifact_linked_to_work':True,
               'owner_promoted_after_verified_work':True,'promotion_uses_work_receipt_after_recall_trace_expires':True,'cross_chat_and_unknown_job_rejected':True,
               'promoted_palette_chosen_over_newer_conflict':True,'older_memory_fallback_after_restart':True,
               'six_month_maintenance_only_removed_expired_unpromoted_recall_traces':True,
               'native_desktop_clicked':False, 'model_inference_measured':False}
    args.receipt.write_text(json.dumps(receipt,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(receipt))
