"""Kill an actual reading controller, then resume its exact cited outline job."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
import time

archive, receipt = (Path(arg).resolve() for arg in sys.argv[1:])
bootstrap=r"""
from pathlib import Path
from threading import Lock
import json,sys,time
archive,root,stage=sys.argv[1:]
sys.path.insert(0,archive)
from cobble.book_review import BookReview
from cobble.document_index import DocumentIndex
from cobble.reception import Reception
from cobble.software_work import WorkHub
from cobble.state import State
root=Path(root)
project=str(root)
chat='second' if stage in ('competing','other-retry') else 'main'
state=State(root/'reading.sqlite')
index=DocumentIndex(state,project,chat,root)
class Model:
 def answer(self,frames,query,*,documents,max_tokens):
    assert len(documents)==1
    row=documents[0]
    part=row['part']
    if stage=='start' and part==3:
        (root/'third-ready').touch()
        time.sleep(90)
    if stage=='continue':
        assert part>=3,part
    if stage=='invalid' and part==19:
        return json.dumps({'note':'Unsupported note','quote':'Made up words cannot meet the source check.'})
    if stage=='retry':
        assert part>=19, ('repeated a verified source passage',part)
    return json.dumps({'note':f'Chapter says its code is {part}.','quote':f'The documented code is {part}.'})
if stage in ('crashed-native','double-native-exit'):
    from cobble.chat_process import ChatProcess
    child_code = (
        "import json,os,sys\n"
        "from pathlib import Path\n"
        "root=Path(sys.argv[1])\n"
        "for line in sys.stdin:\n"
        " row=json.loads(line)['documents'][0]; part=row['part']\n"
        " with (root/sys.argv[2]).open('a') as trace: trace.write(f'{part} {os.getpid()}\\n')\n"
        " if part==19 and (sys.argv[2]=='repeat-trace' or not (root/'native-exit').exists()):\n"
        "  (root/'native-exit').touch(); os._exit(31)\n"
        " answer=json.dumps(dict(note=f'Chapter says its code is {part}.',quote=f'The documented code is {part}.'))\n"
        " print(json.dumps(dict(answer=answer)),flush=True)\n"
    )
    model=ChatProcess(None,command=[sys.executable,'-I','-c',child_code,str(root),'repeat-trace' if stage=='double-native-exit' else 'worker-trace'])
else:
    model=Model()
worker=BookReview(state,project,chat,index,model,Lock())
reception=Reception(state,project,chat,None,work=WorkHub(book=worker),documents=index)
goal='Read all of "Manual.md" and write a cited outline to "outline.md".'
if stage=='crashed-native':
 goal=goal.replace('outline.md','after-exit.md')
if stage=='double-native-exit':
 goal=goal.replace('outline.md','no-output.md')
if stage=='invalid':
 goal=goal.replace('outline.md','wrong.md')
if stage in ('other-retry','retry'):
 goal='Continue job #2.'
if stage=='continue':
 assert state.detect_expired(project,chat,clock=lambda:time.time()+600)==(1,)
 goal='Continue job #1.'
answer=reception.submit(goal).result(timeout=8)
print(json.dumps(answer),flush=True)
try:
 worker.wait()
finally:
 reception.close()
 if stage in ('crashed-native','double-native-exit'):
    model.close()
"""

with TemporaryDirectory(prefix='cobble-durable-book-') as raw:
    root=Path(raw).resolve()
    source=root/'Manual.md'
    source.write_text(''.join(f'## Chapter {i}\nThe documented code is {i}.\n' for i in range(1,65)),encoding='utf-8')
    original=sha256(source.read_bytes()).hexdigest()
    base=[sys.executable,'-I','-c',bootstrap,str(archive),str(root)]
    started=subprocess.Popen([*base,'start'],stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                             encoding='utf-8')
    try:
        deadline=time.monotonic()+15
        while time.monotonic()<deadline and not (root/'third-ready').is_file() and started.poll() is None:
            time.sleep(.05)
        assert started.poll() is None and (root/'third-ready').is_file()
        with closing(sqlite3.connect(root/'reading.sqlite')) as db:
            assert db.execute('SELECT part FROM book_review_passages ORDER BY part').fetchall()==[(1,),(2,)]
        other=subprocess.run([*base,'competing'],check=True,capture_output=True,encoding='utf-8',timeout=12)
        assert 'another unfinished reading job' in json.loads(other.stdout).lower(),other.stdout
        assert not (root/'outline.md').exists()
    finally:
        if started.poll() is None:
            started.kill()
        started.communicate(timeout=10)
    resumed=subprocess.run([*base,'continue'],check=True,capture_output=True,encoding='utf-8',timeout=25)
    assert 'Continued the same job #1' in json.loads(resumed.stdout),resumed.stdout
    checked=(root/'outline.md').read_text(encoding='utf-8')
    assert 'Checked extracted passages: 64' in checked and original in checked
    assert all(checked.count(f'> The documented code is {i}.')==1 for i in range(1,65))
    assert sha256(source.read_bytes()).hexdigest()==original
    bad=subprocess.run([*base,'invalid'],check=True,capture_output=True,encoding='utf-8',timeout=20)
    assert 'Job #2' in json.loads(bad.stdout),bad.stdout
    assert not (root/'wrong.md').exists()
    with closing(sqlite3.connect(root/'reading.sqlite')) as db:
        rows=db.execute('SELECT id,state,detail FROM work ORDER BY id').fetchall()
        assert [(job,state) for job,state,_ in rows]==[(1,'complete'),(2,'interrupted')],rows
        assert 'No checked citation for passage 19 after three attempts' in rows[1][2],rows
        assert '18/64' in rows[1][2] and 'Continue' in rows[1][2],rows
        before=db.execute('SELECT part,note,quote FROM book_review_passages WHERE work_id=2 ORDER BY part').fetchall()
        assert [p for p,*_ in before]==list(range(1,19))
    other=subprocess.run([*base,'other-retry'],check=True,capture_output=True,encoding='utf-8',timeout=15)
    assert 'cannot be continued in this conversation' in json.loads(other.stdout),other.stdout
    assert not (root/'wrong.md').exists()
    repaired=subprocess.run([*base,'retry'],check=True,capture_output=True,encoding='utf-8',timeout=25)
    assert 'Continued the same job #2' in json.loads(repaired.stdout),repaired.stdout
    assert (root/'wrong.md').read_bytes()==(root/'outline.md').read_bytes()
    with closing(sqlite3.connect(root/'reading.sqlite')) as db:
        assert db.execute('SELECT id,state FROM work ORDER BY id').fetchall()==[(1,'complete'),(2,'complete')]
        assert db.execute('SELECT part,note,quote FROM book_review_passages WHERE work_id=2 AND part<19 ORDER BY part').fetchall()==before
    assert sha256(source.read_bytes()).hexdigest()==original
    crashed=subprocess.run([*base,'crashed-native'],check=True,capture_output=True,encoding='utf-8',timeout=25)
    assert 'Job #3' in json.loads(crashed.stdout),crashed.stdout
    trace=[tuple(map(int,row.split())) for row in (root/'worker-trace').read_text().splitlines()]
    assert [p for p,_ in trace]==[*range(1,20),*range(19,65)],trace
    assert trace[18][1]!=trace[19][1],trace
    assert (root/'after-exit.md').read_bytes()==(root/'outline.md').read_bytes()
    assert sha256(source.read_bytes()).hexdigest()==original
    with closing(sqlite3.connect(root/'reading.sqlite')) as db:
        assert db.execute('SELECT id,state FROM work ORDER BY id').fetchall()==[(1,'complete'),(2,'complete'),(3,'complete')]
    repeated=subprocess.run([*base,'double-native-exit'],check=True,capture_output=True,encoding='utf-8',timeout=25)
    assert 'Job #4' in json.loads(repeated.stdout),repeated.stdout
    trace=[tuple(map(int,row.split())) for row in (root/'repeat-trace').read_text().splitlines()]
    assert [p for p,_ in trace]==[*range(1,20),19] and trace[18][1]!=trace[19][1],trace
    assert not (root/'no-output.md').exists()
    with closing(sqlite3.connect(root/'reading.sqlite')) as db:
        state,detail=db.execute('SELECT state,detail FROM work WHERE id=4').fetchone()
        assert state=='interrupted' and 'stopped twice while reading passage 19' in detail and '18/64' in detail,detail

proof=dict(platform=sys.platform, verified_ordered_extracted_passages=64,
           resumed_same_job_after_process_kill=True, completed_passages_not_repeated=True,
           verified_literal_quotes=True, refused_new_competing_job=True, invalid_quote_never_published=True,
           exhausted_citation_attempts_resumed_same_job=True, rejected_cross_chat_retry=True,
           restarted_actual_subprocess_after_mid_book_exit=True,
           repeated_exit_paused_without_discarding_saved_passages=True,
           controlled_model_boundary=True, real_model_quality_verified=False,
           app_archive_sha256=sha256(archive.read_bytes()).hexdigest())
receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
print(json.dumps(proof))
