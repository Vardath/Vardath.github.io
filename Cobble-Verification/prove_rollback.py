"""Run release stage, denied activation, verified upgrade and rollback against real Cobble."""
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'Cobble-Fresh'))
from cobble.release_deploy import deploy,rollback

source,receipt=(Path(x).resolve(strict=False) for x in sys.argv[1:])
payload=source.read_bytes()

def stamp(bundle,version):
    members={'Cobble.pyz':sha256(payload).hexdigest()}
    with ZipFile(bundle,'x') as z:
        z.writestr('manifest.json',json.dumps({'members':members,'version':version,'launcher':'Cobble.pyz'}))
        z.writestr('Cobble.pyz',payload)
    return sha256(bundle.read_bytes()).hexdigest()

def verify(launcher,staging):
    result=subprocess.run([sys.executable,launcher,'--state',staging/'candidate.sqlite','--ask','Status?'],
                          text=True,encoding='utf-8',capture_output=True,check=True,timeout=35)
    return 'no recorded work' in json.loads(result.stdout)['response']

with TemporaryDirectory(prefix='cobble-verified-release-') as folder:
    root=Path(folder)
    install=root/'portable-install'
    first=root/'first.zip'; first_id=stamp(first,'0.1.0')
    next_=root/'next.zip'; second_id=stamp(next_,'0.1.1')
    def approved(path,staging):
        if not verify(path,staging):
            raise ValueError('The actual staged Cobble application did not return the expected output')
    assert deploy(first,first_id,install,approved)['active']=='0.1.0'
    data=install/'user-data'/'projects.sqlite'
    db=sqlite3.connect(data)
    try:
        db.execute('CREATE TABLE keep(value)')
        db.execute('INSERT INTO keep VALUES ("synthetic record")')
        db.commit()
    finally:
        db.close()
    old=data.read_bytes()
    def rejected(path,staging):
        assert verify(path,staging)
        raise PermissionError('Controlled failed verification for this fixture')
    try:
        deploy(next_,second_id,install,rejected)
    except PermissionError:
        pass
    else:
        raise AssertionError('A failed update became active')
    marker=install/'cobble-install.json'
    assert json.loads(marker.read_bytes())['active']=='0.1.0'
    assert not (install/'releases'/'0.1.1').exists()
    assert deploy(next_,second_id,install,approved)['active']=='0.1.1'
    reverted=rollback(install,approved)
    assert reverted['active']=='0.1.0'
    assert json.loads(marker.read_bytes())['active']=='0.1.0'
    assert data.read_bytes()==old
    result={'platform':sys.platform,'app_sha256':sha256(payload).hexdigest(),
            'verified_upgrade':True,'failed_release_not_activated':True,
            'verified_rollback':True,'user_data_unchanged':True,'scope':'isolated portable transaction'}
    receipt.write_text(json.dumps(result,indent=2),encoding='utf-8')
    print(json.dumps(result))
