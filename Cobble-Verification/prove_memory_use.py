"""Verify an old scoped memory changes a real artifact before it is promoted."""
from contextlib import closing
from datetime import datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

from PIL import Image

candidate,receipt=(Path(x).resolve(strict=False) for x in sys.argv[1:])
sys.path.insert(0,str(candidate))
from cobble.state import State

with TemporaryDirectory(prefix='cobble-memory-use-') as raw:
    root=Path(raw).resolve()
    state=root/'work.sqlite'
    def ask(question):
        out=subprocess.run([sys.executable,candidate,'--state',state,'--workspace',root,'--ask',question],
                           capture_output=True,text=True,encoding='utf-8',check=True,timeout=30)
        return json.loads(out.stdout)['response']
    assert 'long-term memory' in ask('Remember that palette Aurora uses background #112233 and accent #445566.')
    assert 'long-term memory' in ask('Remember that the camera reference was on a separate project.')
    accepted=ask('Render a title card using saved palette Aurora, titled Launch Card as launch.png.')
    assert 'saved palette memory #1' in accepted,accepted
    artifact=root/'launch.png'
    with Image.open(artifact) as card:
        assert card.getpixel((0,0))==(17,34,51)
    with closing(sqlite3.connect(state)) as db:
        linked=db.execute('SELECT w.id,m.memory,m.artifact,m.sha256,w.state,w.project,w.chat FROM '
                          'work_memory_uses m JOIN work w ON m.work_id=w.id').fetchone()
        assert linked[:5]==(1,1,'launch.png',sha256(artifact.read_bytes()).hexdigest(),'complete'),linked
    promoted=ask('Mark memory #1 as useful.')
    assert 'saved as useful' in promoted,promoted
    assert 'active memory' in ask('Remember for this chat palette Aurora uses background #880000 and accent #ff0000.')
    again=ask('Render a title card using saved palette Aurora, titled Launch Again as second.png.')
    assert 'saved palette memory #1' in again,again
    with Image.open(root/'second.png') as card:
        assert card.getpixel((0,0))==(17,34,51)
    store=State(state)
    store.prune_memory_traces(linked[5],linked[6],clock=lambda:datetime(2040,1,1,tzinfo=timezone.utc).timestamp())
    with closing(sqlite3.connect(state)) as db:
        assert db.execute('SELECT COUNT(*) FROM memories').fetchone()[0]==3
        assert db.execute('SELECT memory FROM useful_memories').fetchall()==[(1,)]
        assert db.execute('SELECT memory FROM work_memory_uses ORDER BY work_id').fetchall()==[(1,),(1,)]
    summary={'platform':sys.platform,'old_scoped_memory_changed_pixels':True,'artifact_provenance_recorded':True,
             'useful_first_beats_newer_unpromoted_value':True,'future_cleanup_preserved_memories':True}
    print(json.dumps(summary))
    receipt.write_text(json.dumps(summary,indent=2),encoding='utf-8')
