"""Reopen and execute a Windows program delivered by independent local workers."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

archive,compiler,output=(Path(x).resolve() for x in sys.argv[1:4])
natural=sys.argv[4:]==['natural']
with TemporaryDirectory(prefix='cobble-native-project-') as tmp:
    root=Path(tmp)
    spec={'name':'capacity','inputs':[{'name':'hours','min':1,'max':12}],
          'formula':'hours * 6 + 1','examples':[{'args':[4],'expected':25}]}
    (root/'capacity.json').write_text(json.dumps(spec),encoding='utf-8')
    (root/'data.csv').write_text('hour,capacity\n4,25\n',encoding='utf-8')
    project={'bundle':'submission.zip','tasks':[
        {'id':'native','kind':'formula','input':'capacity.json','after':[]},
        {'id':'table','kind':'report','input':'data.csv','after':['native']}]}
    state=root/'state.sqlite'
    if natural:
        request='Build an integer calculator from capacity.json and an HTML report from data.csv, then package as submission.zip.'
        bad='Build an integer calculator from capacity.json and an HTML report from data.csv and email it, then package as refused.zip.'
        swapped='Build an integer calculator from data.csv and an HTML report from capacity.json, then package as refused.zip.'
        trailing='Build an integer calculator from capacity.json and an HTML report from data.csv, then package and email as refused.zip.'
        for wrong,expected in ((bad,'did not queue the requested project bundle'),(trailing,'did not queue the requested project bundle'),
                               (swapped,'does not match its requested deliverable')):
            refused=subprocess.run([sys.executable,archive,'--state',state,'--workspace',root,
                                    '--compiler',compiler,'--ask',wrong],
                                   capture_output=True,encoding='utf-8',timeout=100,check=True)
            assert expected in json.loads(refused.stdout)['response'],refused.stdout
    else:
        (root/'launch.json').write_text(json.dumps(project),encoding='utf-8')
        request='Build a local project bundle from launch.json.'
    command=subprocess.run([sys.executable,archive,'--state',state,'--workspace',root,
                            '--compiler',compiler,'--ask',request],
                           capture_output=True,encoding='utf-8',timeout=215,check=True)
    assert 'Job #1 will verify' in json.loads(command.stdout)['response'],command.stdout
    with closing(sqlite3.connect(state)) as db:
        rows=db.execute('SELECT id,original,state,saved,detail FROM work ORDER BY id').fetchall()
    print(json.dumps(rows))
    assert len(rows)==3 and rows[0][1]==request
    assert [(row[2],row[3]) for row in rows]==[('complete',1),('complete',3),('complete',1)],rows
    with ZipFile(root/'submission.zip') as zipped:
        evidence=json.loads(zipped.read('verified-output.json'))
        left,right=('step-1','step-2') if natural else ('native','table')
        assert set(evidence['jobs'])=={left,right} and set(evidence['jobs'].values())=={2,3}
        key='capacity/capacity.exe' if sys.platform=='win32' else 'capacity/capacity'
        file=zipped.read(left+'/'+key)
        digest=sha256(file).hexdigest()
        assert evidence['files'][left][key]==digest
        assert b'<td>25</td>' in zipped.read(right+'/data-report.html')
    executable=root/('final.exe' if sys.platform=='win32' else 'final')
    executable.write_bytes(file)
    executable.chmod(0o700)
    observed=subprocess.check_output([executable,'4'],timeout=10,text=True).strip()
    assert observed=='25',observed
    if natural:
        assert not (root/'launch.json').exists() and not (root/'refused.zip').exists()
    failure={}
    if natural:
        failed_root=root/'isolated-failed-project'
        failed_root.mkdir()
        (failed_root/'capacity.json').write_text(json.dumps(spec),encoding='utf-8')
        (failed_root/'broken.csv').write_text('a,b\n1,2,3\n',encoding='utf-8')
        (failed_root/'dependent.csv').write_text('a,b\n1,2\n',encoding='utf-8')
        (failed_root/'launch.json').write_text(json.dumps({'bundle':'mixed.zip','tasks':[
            {'id':'broken','kind':'report','input':'broken.csv','after':[]},
            {'id':'independent','kind':'formula','input':'capacity.json','after':[]},
            {'id':'blocked','kind':'report','input':'dependent.csv','after':['broken']}]}),encoding='utf-8')
        failed_state=failed_root/'state.sqlite'
        subprocess.run([sys.executable,archive,'--state',failed_state,'--workspace',failed_root,
                        '--compiler',compiler,'--ask','Build a local project bundle from launch.json.'],
                       capture_output=True,encoding='utf-8',timeout=180,check=True)
        with closing(sqlite3.connect(failed_state)) as db:
            parent=db.execute('SELECT state,detail FROM work WHERE id=1').fetchone()
            children=dict(db.execute('SELECT c.task,w.state FROM bundle_children c JOIN work w ON w.id=c.child'))
            outputs=json.loads(db.execute("SELECT file_hashes FROM bundle_checked_outputs WHERE task='independent'").fetchone()[0])
        assert parent[0]=='failed' and 'different column counts' in parent[1],parent
        assert children=={'broken':'failed','independent':'complete'},children
        assert not (failed_root/'mixed.zip').exists()
        assert not (failed_root/'dependent-report.html').exists()
        surviving=failed_root/key
        assert outputs=={key:sha256(surviving.read_bytes()).hexdigest()},outputs
        assert subprocess.check_output([surviving,'4'],timeout=10,text=True).strip()=='25'
        failure={'failed_worker_did_not_abandon_independent_executable':True,
                 'failed_dependency_not_run_or_packaged':True}
        before=surviving.stat().st_mtime_ns
        revised=json.loads((failed_root/'launch.json').read_text(encoding='utf-8'))
        revised['tasks'][0]['input']='corrected.csv'
        (failed_root/'corrected.csv').write_text('a,b\n1,29\n',encoding='utf-8')
        (failed_root/'repair.json').write_text(json.dumps(revised),encoding='utf-8')
        patched=subprocess.run([sys.executable,archive,'--state',failed_state,'--workspace',failed_root,
                               '--compiler',compiler,'--ask',
                               'Amend job #1: use project plan repair.json and replace unpublished work.'],
                              capture_output=True,encoding='utf-8',timeout=180,check=True)
        assert 'Reopened job #1' in json.loads(patched.stdout)['response'],patched.stdout
        assert surviving.stat().st_mtime_ns==before and sha256(surviving.read_bytes()).hexdigest()==outputs[key]
        assert subprocess.check_output([surviving,'4'],timeout=10,text=True).strip()=='25'
        with closing(sqlite3.connect(failed_state)) as db:
            records=db.execute('SELECT state,detail FROM work ORDER BY id').fetchall()
            retired=db.execute('SELECT work_id,task,child FROM bundle_superseded_children').fetchall()
        assert [stage for stage,_ in records]==['complete','failed','complete','complete','complete'],records
        assert 'different column counts' in records[1][1] and retired==[(1,'broken',2)],(records,retired)
        with ZipFile(failed_root/'mixed.zip') as recovered:
            assert b'<td>29</td>' in recovered.read('broken/corrected-report.html')
            assert b'<td>2</td>' in recovered.read('blocked/dependent-report.html')
            assert sha256(recovered.read('independent/'+key)).hexdigest()==outputs[key]
            history=json.loads(recovered.read('verified-output.json'))
            assert history['jobs']=={'broken':4,'independent':3,'blocked':5},history
            assert history['original_manifest_sha256']!=history['workflow_source_sha256'],history
        failure['owner_repaired_only_failed_source_without_rebuilding_verified_executable']=True
    receipt={'platform':sys.platform,'native_binary_output':observed,'ordinary_chat_without_manifest':natural,'native_sha256':digest,
             'html_cell_reopened':True,'ordered_child_jobs':[2,3],'scope':'two local worker types'}
    receipt.update(failure,app_archive_sha256=sha256(archive.read_bytes()).hexdigest())
    output.write_text(json.dumps(receipt,indent=2),encoding='utf-8')
    print(json.dumps(receipt))
