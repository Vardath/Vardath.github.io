"""Exercise the production failure path with a planner that will not correct its proposal."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

archive,receipt=(Path(x).resolve() for x in sys.argv[1:])
fixture=r"""
import sys
from pathlib import Path
archive,workspace,state=sys.argv[1:]
sys.path.insert(0,archive)
from cobble.work import PlainTextModel
from cobble.__main__ import main
responses=[]
def invalid(self,frames,request,**settings):
    responses.append(request)
    return 'this is not a task list'
PlainTextModel.answer=invalid
result=main(['--workspace',workspace,'--state',state,'--work-model-dir',workspace,
             '--ask','Build a local project bundle from launch.json.'])
assert len(responses)==4 and len(set(responses))==4,responses
raise SystemExit(result)
"""
with TemporaryDirectory(prefix='cobble-five-plan-checks-') as raw:
    project=Path(raw).resolve()
    state=project/'state.sqlite'
    (project/'launch.json').write_text(json.dumps({'bundle':'cannot-publish.zip','approved_tasks':[
        {'id':'data','kind':'report','input':'data.csv','after':[]},
        {'id':'required','kind':'report','input':'review.csv','after':['data']}],
        'required':['required'],'draft':['data']}),encoding='utf-8')
    (project/'data.csv').write_text('name,value\nrow,61\n',encoding='utf-8')
    (project/'review.csv').write_text('name,value\nrow,29\n',encoding='utf-8')
    process=subprocess.run([sys.executable,'-I','-c',fixture,archive,project,state],encoding='utf-8',
                           capture_output=True,timeout=45,check=False)
    assert process.returncode==0,(process.stdout,process.stderr)
    status=subprocess.run([sys.executable,'-I',archive,'--workspace',project,'--state',state,'--ask',
                           'Is the build ready or are you still testing?'],capture_output=True,encoding='utf-8',
                          timeout=25,check=True)
    answer=json.loads(status.stdout)['response']
    assert 'Job #1 is failed' in answer and 'Five plan checks failed' in answer,answer
    assert 'did not return a valid JSON task list' in answer,answer
    with closing(sqlite3.connect(state)) as db:
        rows=db.execute('SELECT id,state,saved FROM work').fetchall()
        events=[r[0] for r in db.execute("SELECT detail FROM events WHERE kind='work_progress' ORDER BY id")]
    assert rows==[(1,'failed',0)],rows
    assert len([x for x in events if 'rejected:' in x])==5,events
    assert not (project/'cannot-publish.zip').exists() and not list(project.glob('*.html'))
    result={'platform':sys.platform,'five_rejections_recorded':True,'four_distinct_model_retry_requests':True,
            'fault_injected_model_reply_only':True,'no_unapproved_action':True,'reception_reads_failure':True,
            'app_archive_sha256':sha256(archive.read_bytes()).hexdigest()}
    print(json.dumps(result))
    receipt.write_text(json.dumps(result,indent=2),encoding='utf-8')
