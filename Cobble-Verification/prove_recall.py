"""Verify both production recall workers actually use the optional local model."""
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import subprocess
import sys

archive,data,receipt=(Path(x).resolve() for x in sys.argv[1:])
state=data/'memory-proof.sqlite'

def ask(question):
    result=subprocess.run([sys.executable,'-I',archive,'--state',state,'--ask',question],
                          capture_output=True,encoding='utf-8',timeout=90,check=False)
    if result.returncode:
        raise RuntimeError(f'Installed recall process exited with {result.returncode} (0x{result.returncode & 0xffffffff:08X}).\n{result.stderr[-4000:]}')
    reply=json.loads(result.stdout)['response']
    if 'local recall model stopped' in reply.lower():
        print(result.stderr[-4000:],file=sys.stderr)
    return reply
assert 'active memory' in ask('Remember for this chat that the orchid render is lavender.')
assert 'long-term memory' in ask('Remember that the orchid library label is Fern-93.')
answer=ask('Recall the saved notes about the orchid.')
assert 'lavender' in answer and 'Fern-93' in answer,answer
with closing(sqlite3.connect(state)) as db:
    observed=db.execute("SELECT detail,new_state FROM events WHERE kind='recall_lane' ORDER BY detail").fetchall()
    assert db.execute('SELECT COUNT(*) FROM work').fetchone()[0]==0
assert observed==[('active','model_order_verified'),('long_term','model_order_verified')],observed
evidence={'platform':sys.platform,'pinned_local_model_ran_in_both_lanes':True,
          'raw_notes_remained_verbatim':True,'no_software_job_queued':True}
receipt.write_text(json.dumps(evidence,indent=2),encoding='utf-8')
print(json.dumps(evidence))
