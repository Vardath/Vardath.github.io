"""Run an ordinary structured local request without magic per-section markers."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

archive, receipt = (Path(arg).resolve() for arg in sys.argv[1:])
with TemporaryDirectory(prefix='cobble-direct-brief-') as name:
    root = Path(name).resolve()
    state = root / 'state.sqlite'
    jobs = ('stock', 'supply', 'ledger')
    for number, data in enumerate(jobs, 17):
        if data != 'ledger':
            (root / (data+'.csv')).write_text(f'item,total\n{data},{number}\n',encoding='utf-8')

    brief = ('Build the following independent local deliverables for Windows.\n\n'+
             '\n\n'.join(f'## {data.title()}\n\nBuild a local web report from {data}.csv and package as {data}.zip.'
                         for data in jobs))
    def run():
        return json.loads(subprocess.run(
            [sys.executable, '-I', str(archive), '--state', str(state), '--workspace', str(root), '--ask', brief],
            capture_output=True, encoding='utf-8', check=True, timeout=45,
        ).stdout)

    assert 'retained the exact build brief' in run()['response']
    with closing(sqlite3.connect(state)) as db:
        attempts = db.execute('SELECT original,state,detail FROM work').fetchall()
    assert len(attempts)==1 and attempts[0][:2]==(brief,'failed'), attempts
    assert not list(root.glob('*.zip'))

    (root/'ledger.csv').write_text('item,total\nledger,19\n',encoding='utf-8')
    assert 'retained the exact build brief' in run()['response']
    with closing(sqlite3.connect(state)) as db:
        links = db.execute(
            'SELECT m.section,m.section_sha256,w.state FROM commission_milestones m JOIN work w ON w.id=m.work_id '
            'WHERE m.brief_id=2 ORDER BY m.section').fetchall()
        meta = db.execute('SELECT brief_index FROM commission_work WHERE work_id=2').fetchone()
        original,state,detail = db.execute('SELECT original,state,detail FROM work WHERE id=2').fetchone()
    assert original==brief and state=='waiting_verification',(original,state,detail)
    index = json.loads(meta[0])['index']
    assert links==[(i,row['sha256'],'complete') for i,row in enumerate(index,1)],links
    for number, data in enumerate(jobs,17):
        with ZipFile(root/(data+'.zip')) as checked:
            member = next(path for path in checked.namelist() if path.endswith(data+'-report.html'))
            body=checked.read(member)
            assert f'<td>{number}</td>'.encode() in body

proof=dict(platform=sys.platform, rejected_entire_request_before_any_write_when_last_input_missing=True,
           links_preserve_exact_original_section_digests=True, three_verified_archives_reopened=True,
           started_from_initial_request_without_manual_section_numbers=True, whole_app_release_verified=False,
           app_archive_sha256=sha256(archive.read_bytes()).hexdigest())
receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
print(json.dumps(proof))
