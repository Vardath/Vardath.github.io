"""Verify Cobble can hand off an actual installer for a Windows app it produced."""
from contextlib import closing
from hashlib import file_digest
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory

archive,compiler,nsis,receipt=(Path(x).resolve() for x in sys.argv[1:5])
runtime=Path(sys.executable).resolve()
installed=Path(sys.argv[5]).resolve() if len(sys.argv)==6 else None
tools=['--compiler',str(compiler),'--nsis',str(nsis)]
if installed is not None:
    assert archive==installed/'Cobble.pyz'
    assert runtime.is_relative_to(installed)
    tools=['--installed-root',str(installed)]
    resolved=subprocess.run([runtime,'-I',archive,'--state',installed/'data'/'verify-settings.sqlite',
                             *tools,'--show-workspace-settings'],capture_output=True,encoding='utf-8',check=True,timeout=25)
    found=json.loads(resolved.stdout)
    assert Path(found['compiler']).resolve()==compiler and Path(found['nsis']).resolve()==nsis,found
with TemporaryDirectory(prefix='cobble-tool-release-') as directory:
    project=Path(directory)
    spec={'name':'quote','inputs':[{'name':'hours','min':1,'max':20},
                                   {'name':'price','min':1,'max':50}],
          'formula':'hours * price + 13','examples':[{'args':[3,5],'expected':28}]}
    (project/'quote.json').write_text(json.dumps(spec),encoding='utf-8')
    state=project/'state.sqlite'
    request='Build a Windows desktop calculator installer from quote.json.'
    app=subprocess.run([runtime,'-I',archive,'--state',state,'--workspace',project,*tools,'--ask',request],capture_output=True,encoding='utf-8',timeout=220,check=True)
    print(app.stdout)
    with closing(sqlite3.connect(state)) as db:
        job=db.execute('SELECT original,state,saved,detail FROM work').fetchone()
    print(json.dumps(job))
    assert job[:3]==(request,'complete',5),job
    generated=project/'quote'/'quote-Setup.exe'
    original=project/'quote'/'quote.exe'
    fresh=project/'second-clean-install'
    result=subprocess.run(f'"{generated}" /S /D={fresh}',executable=generated,timeout=35,capture_output=True)
    assert result.returncode==0,result
    installed=fresh/'quote.exe'
    def sha(path):
        with path.open('rb') as f:
            return file_digest(f,'sha256').hexdigest()
    assert sha(installed)==sha(original)
    assert subprocess.check_output([installed,'--gui-smoke','4','8'],text=True,timeout=10).strip()=='45'
    check=subprocess.run([runtime,'-I',archive,'--state',state,'--workspace',project,*tools,'--ask',"Where's my installer?"],capture_output=True,text=True,
                          encoding='utf-8',check=True,timeout=30)
    answer=json.loads(check.stdout)['response']
    assert 'has a verified installer' in answer and 'quote-Setup.exe' in answer,answer
    report={'platform':sys.platform,'installer_from_cobble_job':True,'fresh_second_install_tested':True,
            'installed_desktop_controls_reopened':True,'local_status_identifies_verified_installer':True,
            'used_packager_bundled_with_cobble':installed is not None,'generated_installer_sha256':sha(generated)}
    receipt.write_text(json.dumps(report,indent=2),encoding='utf-8')
    print(json.dumps(report))
