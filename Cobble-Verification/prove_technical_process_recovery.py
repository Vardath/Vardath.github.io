"""Test the real shipped worker boundary with a controlled fatal child exit."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory

archive,receipt=(Path(value).resolve() for value in sys.argv[1:])
sys.path.insert(0,str(archive))
from cobble.chat_process import ChatProcess
from cobble.reception import Reception
from cobble.software_work import WorkHub
from cobble.state import State
from cobble.work import PlainTextModel, DocumentWorker

child=r"""
import json,os,sys
for line in sys.stdin:
    request=json.loads(line)
    if 'crash.md' in request['question']:
        os._exit(65)
    assert 'good.md' in request['question']
    print(json.dumps({'answer':'# Recovery note\nThe restarted technical process returned this checked document.'}),flush=True)
"""

with TemporaryDirectory(prefix='cobble-technical-crash-') as name:
    root=Path(name).resolve()
    state=State(root/'state.sqlite')
    guarded=PlainTextModel(root/'model',platform='win32')
    assert isinstance(guarded._process,ChatProcess)
    guarded.close()
    technical=PlainTextModel(root/'model',process=ChatProcess(None,command=[sys.executable,'-I','-c',child]))
    docs=DocumentWorker(state,'test','main',root,technical)
    receptionist=Reception(state,'test','main',None,work=WorkHub(docs=docs))
    try:
        assert 'Job #1' in receptionist.submit('Write crash.md about the test.').result(8)
        docs._pool.submit(lambda:None).result(12)
        status=receptionist.submit('What is the status of job #1?').result(8)
        assert 'failed' in status and 'Process exit code: 65' in status,status
        assert not (root/'crash.md').exists()
        assert 'Job #2' in receptionist.submit('Write good.md about the test.').result(8)
        docs._pool.submit(lambda:None).result(12)
        status=receptionist.submit('What is the status of job #2?').result(8)
        assert 'complete' in status,status
        assert (root/'good.md').read_text(encoding='utf-8').startswith('# Recovery note\n')
        assert len(state.list_work('test','main'))==2
    finally:
        receptionist.close()
        technical.close()

data=dict(platform=sys.platform, actual_controlled_model_child_died=True,
          no_failed_artifact_published=True, exact_exit_status_in_work_record=True,
          same_app_kept_answering=True, next_job_reopened_valid_document=True,
          real_native_model_fault_reproduced=False,
          app_archive_sha256=sha256(archive.read_bytes()).hexdigest())
receipt.write_text(json.dumps(data,indent=2),encoding='utf-8')
print(json.dumps(data))
