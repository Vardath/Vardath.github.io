"""Prove exact approval and rollback of a qualified Cobble repair in a disposable trial."""
from hashlib import sha256
import json
from pathlib import Path
from contextlib import closing
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

archive,receipt=(Path(value).resolve() for value in sys.argv[1:])
sys.path.insert(0,str(archive))
from cobble.release_deploy import active_trial
from cobble.self_upgrade import qualify
from cobble.theme_repair import prepare

def digest(data):
    return sha256(data).hexdigest()

prior_bytes=archive.read_bytes()
prior_hash=digest(prior_bytes)
with TemporaryDirectory(prefix='cobble-qualified-trial-rollback-') as name:
    scope=Path(name).resolve()
    base=scope/'baseline.zip'
    prior_version='2.1.0'
    next_version='2.1.1'
    with ZipFile(base,'x') as z:
        z.writestr('manifest.json',json.dumps({'version':prior_version,'launcher':'Cobble.pyz',
                                             'members':{'Cobble.pyz':prior_hash}}))
        z.writestr('Cobble.pyz',prior_bytes)
    candidate=scope/'qualified.zip'
    trial=scope/'disposable managed trial'
    report=prepare(archive,candidate,next_version,verify_candidate=qualify)
    candidate_hash=digest(candidate.read_bytes())
    assert report['archive_sha256']==candidate_hash and report['activation_approved'] is False
    assert report['native_window_tested']==(sys.platform=='win32')
    assert not trial.exists()  # Preparation did not activate or create any install.
    def invoke(*args,ok=True):
        result=subprocess.run([sys.executable,'-I',archive,'--release-trial',*args],capture_output=True,
                              encoding='utf-8',check=ok,timeout=100)
        if ok:
            return json.loads(result.stdout)
        assert result.returncode!=0,(result.stdout,result.stderr)
        return result.stderr
    checksum=digest(base.read_bytes())
    base_review=invoke('review',base,'--sha256',checksum)
    assert base_review['version']==prior_version and not base_review['candidate_executed']
    assert invoke('install',base,'--sha256',checksum,'--approve-sha256',checksum,
                  '--trial-folder',trial)['active']==prior_version
    launcher,state_path=active_trial(trial)
    assert digest(launcher.read_bytes())==prior_hash
    memo='Remember that the trial notebook is named Paper Harbor.'
    def run_trial(*questions):
        result=subprocess.run([sys.executable,'-I',launcher,'--state',state_path,
            *(piece for text in questions for piece in ('--ask',text))],capture_output=True,encoding='utf-8',
            check=True,timeout=100)
        return [json.loads(line)['response'] for line in result.stdout.splitlines() if line.strip()]
    assert 'long-term memory' in run_trial(memo)[0].lower()
    reviewed=invoke('review',candidate,'--sha256',candidate_hash)
    assert reviewed['version']==next_version and not reviewed['candidate_executed']
    denied=invoke('install',candidate,'--sha256',candidate_hash,'--approve-sha256','0'*64,
                  '--trial-folder',trial,ok=False)
    assert 'Approval must match the exact reviewed' in denied
    assert digest(active_trial(trial)[0].read_bytes())==prior_hash
    assert not (trial/'releases'/next_version).exists()
    upgraded=invoke('install',candidate,'--sha256',candidate_hash,'--approve-sha256',candidate_hash,
                    '--trial-folder',trial)
    assert upgraded['active']==next_version and upgraded['previous']==prior_version
    launcher,state_after=active_trial(trial)
    assert state_after==state_path and digest(launcher.read_bytes())==reviewed['launcher_sha256']!=prior_hash
    assert 'no recorded work' in invoke('open','--trial-folder',trial,'--status')['response'].lower()
    without=invoke('rollback','--trial-folder',trial,ok=False)
    assert 'approve-rollback' in without
    assert active_trial(trial)[0]==launcher
    reverted=invoke('rollback','--trial-folder',trial,'--approve-rollback')
    assert reverted['active']==prior_version and reverted['previous']==next_version
    launcher,state_after=active_trial(trial)
    assert state_after==state_path and digest(launcher.read_bytes())==prior_hash
    assert 'no recorded work' in invoke('open','--trial-folder',trial,'--status')['response'].lower()
    with closing(sqlite3.connect(state_path)) as db:
        assert db.execute("SELECT body FROM memories ORDER BY id").fetchall()==[('the trial notebook is named Paper Harbor.',)]
    assert digest(archive.read_bytes())==prior_hash
proof={'platform':sys.platform,'typed_repair_qualified_in_separate_copy':True,
       'wrong_digest_never_activated':True,'explicit_approved_trial_started':True,
       'rollback_required_separate_approval':True,'prior_bytes_launched_after_rollback':True,
       'trial_memory_preserved':True,'real_source_install_unchanged':True,
       'native_candidate_window_qualified':report['native_window_tested'],
       'real_owner_install_activated':False,'app_archive_sha256':prior_hash}
receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
print(json.dumps(proof))
