"""Run an ordinary structured local request without magic per-section markers."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from time import time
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


# Kill the real packaged process only after the first linked artifact is
# verified, but before the parent has registered the second section.
crash_driver=r"""
import sys
import os
import runpy
from time import monotonic, sleep
from pathlib import Path
sys.path.insert(0,sys.argv.pop(1))
from cobble.project_bundle import ProjectBundle
original=ProjectBundle.enqueue_data
def wrapped(self,*a,**kw):
    if kw.get('brief_lease') and kw['brief'][1]==2:
        target=self.root/'stock.zip'
        until=monotonic()+20
        while monotonic()<until:
            if target.exists() and self.store.latest_work(self.project,self.chat,2)['state']=='complete':
                os._exit(74)
            sleep(.03)
        os._exit(78)
    return original(self,*a,**kw)
mode=sys.argv.pop(1)
if mode=='after-registration':
    def stop_before_scheduling(self,*a,**kw):
        os._exit(75)
    ProjectBundle._schedule=stop_before_scheduling
else:
    ProjectBundle.enqueue_data=wrapped
sys.argv[0]='cobble'
runpy.run_module('cobble',run_name='__main__')
"""

def interrupted_brief(*, change_last=False, before_scheduling=False):
    with TemporaryDirectory(prefix='cobble-resumed-brief-') as directory:
        root=Path(directory)
        state=root/'state.sqlite'
        for number,data in enumerate(jobs,17):
            (root/(data+'.csv')).write_text(f'item,total\n{data},{number}\n',encoding='utf-8')
        options=['--state',str(state),'--workspace',str(root)]
        mode='after-registration' if before_scheduling else 'after-verified-output'
        stopped=subprocess.run([sys.executable,'-I','-c',crash_driver,str(archive),mode,*options,'--ask',brief],
                               capture_output=True,text=True,encoding='utf-8',timeout=45)
        assert stopped.returncode==(75 if before_scheduling else 74),(stopped.returncode,stopped.stderr,stopped.stdout)
        first=root/'stock.zip'
        if before_scheduling:
            assert not first.exists()
        original=None if before_scheduling else first.read_bytes()
        with closing(sqlite3.connect(state)) as db, db:
            assert db.execute('SELECT section,work_id FROM commission_milestones').fetchall()==[(1,2)]
            db.execute('UPDATE work_leases SET expires=? WHERE work_id=1',(time()-1,))
        if change_last:
            (root/'ledger.csv').write_text('item,total\nledger,999\n',encoding='utf-8')
        command=[sys.executable,'-I',str(archive),*options]
        subprocess.run(command+['--chat','unrelated','--ask','Continue job #1.'],
                       capture_output=True,text=True,encoding='utf-8',timeout=30,check=True)
        assert not (root/'supply.zip').exists()
        resumed=subprocess.run(command+['--ask','Continue job #1.'],
                               capture_output=True,text=True,encoding='utf-8',timeout=30,check=True)
        assert 'Continued the same job #1' in resumed.stdout,resumed.stdout
        with closing(sqlite3.connect(state)) as db:
            rows=db.execute('SELECT section,work_id,w.state FROM commission_milestones m '
                            'JOIN work w ON w.id=m.work_id ORDER BY section').fetchall()
            parent=db.execute('SELECT state,detail FROM work WHERE id=1').fetchone()
        assert len(rows)==3 and rows[0]==(1,2,'complete'),(rows,parent)
        assert [x[2] for x in rows]==['complete','complete','failed' if change_last else 'complete'],(rows,parent)
        assert parent[0]=='waiting_verification',parent
        assert original is None or first.read_bytes()==original
        for number,name in enumerate(jobs[:2] if change_last else jobs,17):
            with ZipFile(root/(name+'.zip')) as report:
                body=report.read(next(x for x in report.namelist() if x.endswith('-report.html')))
                assert f'<td>{number}</td>'.encode() in body
        if change_last:
            assert (root/'ledger.csv').read_text(encoding='utf-8')=='item,total\nledger,999\n'
            assert not (root/'ledger.zip').exists() and not (root/'ledger-report.html').exists()

interrupted_brief(change_last=False)
interrupted_brief(change_last=True)
interrupted_brief(before_scheduling=True)


# File-based intake is the same supported canonical build, with a distinct
# owner turn and an exact CRLF/BOM source snapshot. No manual JSON or paste.
with TemporaryDirectory(prefix='cobble-file-brief-') as directory:
    root=Path(directory)
    state=root/'state.sqlite'
    for number,name in enumerate(jobs,17):
        (root/(name+'.csv')).write_text(f'item,total\n{name},{number}\n',encoding='utf-8')
    source=(strip:=brief.replace('\n','\r\n')+'\r\n').encode('utf-8')
    source=b'\xef\xbb\xbf'+source
    filename=root/'Project requirements.md'
    filename.write_bytes(source)
    args=[sys.executable,'-I',str(archive),'--state',str(state),'--workspace',str(root)]
    query='Read "Project requirements.md" and build it.'
    denied=subprocess.run(args+['--ask','Read "../outside.md" and build it.'],
                          capture_output=True,encoding='utf-8',timeout=30,check=True)
    assert 'No delivery was started' in json.loads(denied.stdout)['response']
    response=subprocess.run(args+['--ask',query],capture_output=True,encoding='utf-8',timeout=45,check=True)
    reply=json.loads(response.stdout)['response']
    assert 'retained the exact build brief from "Project requirements.md"' in reply, reply
    with closing(sqlite3.connect(state)) as db:
        item=db.execute('SELECT w.original,c.brief_index,ch.request FROM work w '
            'JOIN commission_work c ON c.work_id=w.id JOIN work_originating_turn t ON t.work_id=w.id '
            'JOIN chats ch ON ch.id=t.chat_turn').fetchone()
        assert item[0].encode()==source and item[2]==query
        assert json.loads(item[1])['brief_sha256']==sha256(source).hexdigest()
        assert db.execute('SELECT section FROM commission_milestones ORDER BY section').fetchall()==[(1,),(2,),(3,)]
    for number,name in enumerate(jobs,17):
        with ZipFile(root/(name+'.zip')) as package:
            data=package.read(next(x for x in package.namelist() if x.endswith('-report.html')))
            assert f'<td>{number}</td>'.encode() in data
    assert filename.read_bytes()==source

proof=dict(platform=sys.platform, rejected_entire_request_before_any_write_when_last_input_missing=True,
           links_preserve_exact_original_section_digests=True, three_verified_archives_reopened=True,
           started_from_initial_request_without_manual_section_numbers=True,
           resumed_original_dispatch_without_rebuilding_verified_output=True,
           queued_child_restarted_without_a_second_attempt=True,
           rejected_cross_chat_resume=True, changed_waiting_input_not_silently_replanned=True,
           named_project_file_dispatched_three_checked_outputs=True,
           exact_bom_crlf_brief_separate_from_owner_turn=True, refused_outside_project_path=True,
           whole_app_release_verified=False,
           app_archive_sha256=sha256(archive.read_bytes()).hexdigest())
receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
print(json.dumps(proof))
