"""Reject deficient proposals, run a separate candidate, and never alter the live app."""
from hashlib import sha256
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

archive,receipt=(Path(value).resolve() for value in sys.argv[1:])
sys.path.insert(0,str(archive))
from cobble.reception import Reception
from cobble.self_repair_work import SelfRepairWorker
from cobble.software_work import WorkHub
from cobble.state import State
from cobble.theme_repair import prepare


baseline=sha256(archive.read_bytes()).hexdigest()
with TemporaryDirectory(prefix='cobble-qualified-upgrade-') as temp:
    root=Path(temp).resolve()
    live=root/'owner-install'
    live.mkdir()
    (live/'saved-project.txt').write_bytes(b'User workspace data not part of the trial.')
    project=root/'review-output'
    project.mkdir()
    state=State(root/'unshared.sqlite')
    class Proposer:
        def answer(self,frames,question,**kwargs):
            assert '#4c566a' in question and '#2e3440' in question
            return json.dumps(['#141a26','application source is not accepted','#8298ce'])
    work=SelfRepairWorker(state,str(project),'main',project,model=Proposer())
    front=Reception(state,str(project),'main',None,work=WorkHub(self_repair=work))
    try:
        initial='Prepare a separate Cobble upgrade trial as candidate.zip version 2.0.1.'
        submitted=front.submit(initial).result(timeout=8)
        assert 'Job #1' in submitted and 'will not change your install' in submitted,submitted
        work.pool.submit(lambda:None).result(timeout=180)
        updated=state.latest_work(str(project),'main',1)
        assert updated['state']=='complete' and '2 proposal(s) rejected' in updated['detail'],dict(updated)
        with ZipFile(project/'candidate.zip') as bundle:
            change=json.loads(bundle.read('change.json'))
            candidate=bundle.read('Cobble.pyz')
        assert not change['activation_approved'] and set(change['changed_source'])=={'cobble/ui/chat_interface.py'}
        assert change['selected_origin']=='local_model' and len(change['rejected_proposals'])==2
        assert change['before_ratio']<3<=change['after_ratio']
        assert len(change['independent_checks'])==3
        assert change['native_window_tested']==(sys.platform=='win32')
        assert change['verified_launcher_sha256']==sha256(candidate).hexdigest()
        assert sha256(archive.read_bytes()).hexdigest()==baseline
        assert (live/'saved-project.txt').read_bytes()==b'User workspace data not part of the trial.'

        def require_real_result(path,stage):
            assert path.read_bytes()!=archive.read_bytes()
            raise ValueError('Deliberate checked runtime failure')
        try:
            prepare(archive,project/'must-not-exist.zip','2.0.2',verify_candidate=require_real_result)
        except ValueError as error:
            assert 'runtime failure' in str(error)
        else:
            raise AssertionError('An unqualified candidate was published')
        assert not (project/'must-not-exist.zip').exists()
    finally:
        front.close()

proof=dict(platform=sys.platform, known_own_defect_measured_and_repaired=True,
           independently_rejected_bad_local_proposals=True, scoped_change_and_separate_runtime_verified=True,
           native_window_tested=change['native_window_tested'], original_installed_archive_unchanged=True,
           failed_candidate_never_published=True, activated=False, arbitrary_self_rewrite_verified=False,
           controlled_proposal_boundary=True, app_archive_sha256=baseline)
receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
print(json.dumps(proof))
