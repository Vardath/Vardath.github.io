"""Prove real local recall ranks both scoped lanes without dropping or inventing notes."""
from contextlib import closing
from hashlib import file_digest
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

archive,data,receipt=(Path(value).resolve() for value in sys.argv[1:])
sys.path.insert(0,str(archive))
from cobble.model_profiles import PROFILES, provisioned

model=provisioned(data,'recall')
if model is None:
    raise RuntimeError('The pinned local recall checkpoint must be provisioned in the supplied data directory')
state=data/'recall-proof.sqlite'
if state.exists():
    raise FileExistsError('Run on a new fixture state, not an existing conversation')

def ask(workspace,text):
    result=subprocess.run([sys.executable,'-I',archive,'--state',state,'--workspace',workspace,
                           '--ask',text],capture_output=True,text=True,encoding='utf-8',timeout=240)
    if result.returncode:
        raise RuntimeError(result.stderr[-1000:])
    return json.loads(result.stdout)['response']

with TemporaryDirectory(prefix='cobble-real-recall-') as temp:
    root=Path(temp).resolve()
    owner=root/'owner project'
    other=root/'other project'
    owner.mkdir()
    other.mkdir()
    known={'active':('Riverline draft uses violet border.',
                     'Riverline active checklist requires five columns.'),
           'long_term':('Riverline archive uses a cream background.',
                        'Riverline fallback uses two checklists.')}
    unrelated='Riverline unrelated project private sentinel value LTN471.'
    for lane, entries in known.items():
        for note in entries:
            prefix='Remember that ' if lane=='long_term' else 'Remember for this chat '
            assert 'memory.' in ask(owner,prefix+note)
    assert 'memory.' in ask(other,'Remember that '+unrelated)
    request='Recall my saved notes about Riverline border colour or background'
    answer=ask(owner,request)
    assert all(note in answer for notes in known.values() for note in notes),answer
    assert unrelated not in answer,answer
    assert answer.count('Active memory:')==answer.count('Long-term memory:')==1,answer
    active,long_term=answer.split('Long-term memory:')
    assert active.index(known['active'][0])<active.index(known['active'][1]),answer
    assert long_term.index(known['long_term'][0])<long_term.index(known['long_term'][1]),answer
    observed=set(map(int,re.findall(r'^#(\d+)[ :]',answer,re.M)))
    with closing(sqlite3.connect(state)) as conn:
        chat=conn.execute('SELECT id FROM chats WHERE project=? AND state=? ORDER BY id DESC LIMIT 1',
                          (str(owner),'answered')).fetchone()[0]
        lanes=conn.execute('SELECT detail,new_state FROM events WHERE kind=? AND record_id=? ORDER BY detail',
                           ('recall_lane',chat)).fetchall()
        assert lanes==[('active','model_order_verified'),('long_term','model_order_verified')],lanes
        wanted={row[0] for row in conn.execute('SELECT id FROM memories WHERE project=?',(str(owner),))}
        supplied={row[0] for row in conn.execute('SELECT memory FROM memory_recalls WHERE answer=?',(chat,))}
        assert len(wanted)==4 and observed==wanted==supplied,(observed,wanted,supplied)
        assert conn.execute('SELECT count(*) FROM work').fetchone()[0]==0
with archive.open('rb') as stream:
    app_hash=file_digest(stream,'sha256').hexdigest()
profile=PROFILES['recall']
output=dict(platform=sys.platform,app_archive_sha256=app_hash,model_repository=profile.repository,
            model_revision=profile.revision,verified_model_order_lanes=[lane for lane,_ in lanes],
            exact_scoped_notes=4,most_relevant_exact_fact_first_in_each_lane=True,cross_project_note_excluded=True,work_queued=False)
receipt.write_text(json.dumps(output,indent=2),encoding='utf-8')
print(json.dumps(output),flush=True)
