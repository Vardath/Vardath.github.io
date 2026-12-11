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

archive,compiler,output=(Path(x).resolve() for x in sys.argv[1:])
with TemporaryDirectory(prefix='cobble-native-project-') as tmp:
    root=Path(tmp)
    spec={'name':'capacity','inputs':[{'name':'hours','min':1,'max':12}],
          'formula':'hours * 6 + 1','examples':[{'args':[4],'expected':25}]}
    (root/'capacity.json').write_text(json.dumps(spec),encoding='utf-8')
    (root/'data.csv').write_text('hour,capacity\n4,25\n',encoding='utf-8')
    project={'bundle':'submission.zip','tasks':[
        {'id':'native','kind':'formula','input':'capacity.json','after':[]},
        {'id':'table','kind':'report','input':'data.csv','after':['native']}]}
    (root/'launch.json').write_text(json.dumps(project),encoding='utf-8')
    state=root/'state.sqlite'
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
        assert evidence['jobs']=={'native':2,'table':3}
        key='capacity/capacity.exe' if sys.platform=='win32' else 'capacity/capacity'
        file=zipped.read('native/'+key)
        digest=sha256(file).hexdigest()
        assert evidence['files']['native'][key]==digest
        assert b'<td>25</td>' in zipped.read('table/data-report.html')
    executable=root/('final.exe' if sys.platform=='win32' else 'final')
    executable.write_bytes(file)
    executable.chmod(0o700)
    observed=subprocess.check_output([executable,'4'],timeout=10,text=True).strip()
    assert observed=='25',observed
    receipt={'platform':sys.platform,'native_binary_output':observed,'native_sha256':digest,
             'html_cell_reopened':True,'ordered_child_jobs':[2,3],'scope':'two local worker types'}
    output.write_text(json.dumps(receipt,indent=2),encoding='utf-8')
    print(json.dumps(receipt))
