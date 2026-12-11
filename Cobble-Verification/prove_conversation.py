"""Real native local model replies and changed context across separate application processes."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

archive,model,receipt=(Path(x).resolve() for x in sys.argv[1:])
with TemporaryDirectory(prefix='cobble-dialogue-') as folder:
    state=Path(folder)/'dialogue.sqlite'
    def ask(text):
        run=subprocess.run([sys.executable,'-I',archive,'--state',state,'--model-dir',model,'--ask',text],
                           capture_output=True,encoding='utf-8',timeout=110,check=True)
        return json.loads(run.stdout)['response']
    original=ask('I am comparing Cedar at $60 and Slate at $48. Which costs less and by how much?')
    assert 'Slate' in original and '12' in original,original
    later=ask('What changes if Slate now costs $72? Which costs less and by how much?')
    assert 'Cedar' in later and '12' in later,later
    checked=ask('Convert exactly 25 mi (miles) to km. Show the result using local evidence.')
    assert '40.2336' in checked,checked
    with closing(sqlite3.connect(state)) as db:
        assert db.execute('SELECT COUNT(*) FROM work').fetchone()[0]==0
        assert db.execute("SELECT COUNT(*) FROM chats WHERE state='answered'").fetchone()[0]==3
    data={'platform':sys.platform,'changed_context_after_restart':True,'numerical_evidence_verified':True,
          'no_work_queued_from_conversation':True,'app_archive_sha256':sha256(archive.read_bytes()).hexdigest()}
    receipt.write_text(json.dumps(data,indent=2),encoding='utf-8')
    print(json.dumps(data))
