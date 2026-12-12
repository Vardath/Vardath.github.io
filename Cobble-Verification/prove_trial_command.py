"""Exercise the owner approval path via the packaged application, with synthetic release data."""
import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

source,receipt=(Path(value).resolve() for value in sys.argv[1:])
project=Path(__file__).resolve().parents[1]/'Cobble-Fresh'


def sha(payload):
    return hashlib.sha256(payload).hexdigest()


def stamped_bundle(path, version, payload):
    with ZipFile(path,'x') as archive:
        archive.writestr('manifest.json',json.dumps({
            'version':version,'launcher':'Cobble.pyz','members':{'Cobble.pyz':sha(payload)}}))
        archive.writestr('Cobble.pyz',payload)
    return sha(path.read_bytes())


def invoke(*args):
    return subprocess.run([sys.executable,'-I',source,'--release-trial',*args],
                          text=True,encoding='utf-8',capture_output=True,timeout=95)


def ready(result):
    assert result.returncode==0,(result.stdout,result.stderr)
    return json.loads(result.stdout)


with TemporaryDirectory(prefix='cobble-trial-cli-') as directory:
    root=Path(directory)
    # Build a separate candidate from a real source change, not just a new version stamp.
    dev=root/'independent candidate source'
    shutil.copytree(project/'cobble',dev/'cobble',ignore=shutil.ignore_patterns('__pycache__'))
    (dev/'installer').mkdir()
    shutil.copyfile(project/'installer'/'package_app.py',dev/'installer'/'package_app.py')
    path=dev/'cobble'/'reception.py'
    old_text=b'There is no recorded work in this conversation.'
    new_text=old_text+b' This is the candidate trial.'
    content=path.read_bytes()
    assert content.count(old_text)==1
    path.write_bytes(content.replace(old_text,new_text))
    candidate=root/'candidate.pyz'
    subprocess.run([sys.executable,dev/'installer'/'package_app.py',candidate],check=True,timeout=30)
    original=source.read_bytes()
    proposed=candidate.read_bytes()
    assert sha(original)!=sha(proposed)
    first,second,bad=(root/name for name in ('first.zip','second.zip','bad.zip'))
    one=stamped_bundle(first,'0.1.0',original)
    two=stamped_bundle(second,'0.1.1',proposed)
    rejected=stamped_bundle(bad,'0.1.2',b'Not a runnable application')
    trial=root/'New Cobble Trial'
    target=['--trial-folder',trial]
    marker=trial/'cobble-install.json'
    def approve(file,identity):
        return invoke('install',file,'--sha256',identity,'--approve-sha256',identity,*target)
    review=ready(invoke('review',first,'--sha256',one))
    assert review['launcher_sha256']==sha(original) and review['candidate_executed'] is False
    assert not trial.exists()
    assert invoke('install',first,'--sha256',one,*target).returncode!=0 and not trial.exists()
    assert invoke('install',first,'--sha256',one,'--approve-sha256',two,*target).returncode!=0
    assert not trial.exists()
    assert ready(approve(first,one))['active']=='0.1.0'
    data=trial/'user-data'/'owner-state.txt'
    data.write_bytes(b'keep these\x00 bytes')
    before=marker.read_bytes()
    assert approve(bad,rejected).returncode!=0 and marker.read_bytes()==before
    assert not (trial/'releases'/'0.1.2').exists()
    assert ready(approve(second,two))['active']=='0.1.1'
    active=trial/'releases'/'0.1.1'/'Cobble.pyz'
    build1=ready(subprocess.run([sys.executable,'-I',source,'--build-info'],
                               text=True,encoding='utf-8',capture_output=True,timeout=25))
    build2=ready(subprocess.run([sys.executable,'-I',active,'--build-info'],
                               text=True,encoding='utf-8',capture_output=True,timeout=25))
    assert build1['app_source_sha256']!=build2['app_source_sha256']
    assert active.read_bytes()==proposed
    active_status=ready(invoke('open',*target,'--status'))['response']
    assert 'candidate trial' in active_status
    state=trial/'user-data'/'state.sqlite'
    assert state.is_file()
    if sys.platform=='win32':
        assert ready(invoke('open',*target,'--window-check'))['gui_verified'] is True
    active.write_bytes(proposed+b'modified')
    tampered=invoke('open',*target,'--status')
    assert tampered.returncode!=0 and 'Release bytes changed' in tampered.stderr
    active.write_bytes(proposed)
    assert invoke('rollback',*target).returncode!=0
    assert json.loads(marker.read_bytes())['active']=='0.1.1'
    assert ready(invoke('rollback',*target,'--approve-rollback'))['active']=='0.1.0'
    assert json.loads(marker.read_bytes())['active']=='0.1.0'
    assert 'candidate trial' not in ready(invoke('open',*target,'--status'))['response']
    assert state.is_file()
    assert data.read_bytes()==b'keep these\x00 bytes'
    live=root/'Original App'
    live.mkdir()
    (live/'Launch-Cobble.cmd').write_bytes(b'retain')
    assert invoke('install',second,'--sha256',two,'--approve-sha256',two,'--trial-folder',live).returncode!=0
    assert invoke('install',second,'--sha256',two,'--approve-sha256',two,'--trial-folder',live/'Never create').returncode!=0
    assert [p.name for p in live.iterdir()]==['Launch-Cobble.cmd']
    unmanaged=root/'Unmanaged App'
    unmanaged.mkdir()
    (unmanaged/'owner.txt').write_bytes(b'untouched')
    assert invoke('install',second,'--sha256',two,'--approve-sha256',two,'--trial-folder',unmanaged).returncode!=0
    assert [p.name for p in unmanaged.iterdir()]==['owner.txt']
    result={'platform':sys.platform,'app_sha256':sha(original),'candidate_app_sha256':sha(proposed),
            'initial_source_sha256':build1['app_source_sha256'],'candidate_source_sha256':build2['app_source_sha256'],
            'review_did_not_execute':True,'owner_approval_bound_to_archive':True,'failed_candidate_not_activated':True,
            'installed_trial_candidate_verified':True,'rollback_verified_with_owner_approval':True,
            'open_follows_verified_version':True,'tampered_active_release_not_opened':True,
            'native_window_opened_from_trial':sys.platform=='win32',
            'existing_install_and_trial_state_preserved':True,'scope':'packaged CLI, separate portable trial; not live self-development'}
    receipt.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result))
