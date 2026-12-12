"""Run selected independently stated deliverables of a saved, unmodified long brief."""
from contextlib import closing
from hashlib import sha256
import json
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

archive,compiler,receipt=(Path(x).resolve() for x in sys.argv[1:])
BRIEF="""Build the local Windows desktop application described below. Use actual executable tests before treating anything as ready.

# Workshop

## Capacity calculator

Build an integer calculator from capacity.json, then package as calculator.zip.

## Utilisation report

Create an HTML report from usage.csv, then package as usage.zip.

## Examples and background

This reference describes potential future commands; none are authorised here.

```text
Build an HTML report from usage.csv, then package as example.zip.
```

## Complete delivery requirements

The final Windows installer and every workflow still need native, end-to-end checks.

### Scenario A — Installation
Install the actual app into an empty folder and reopen it.
"""

with TemporaryDirectory(prefix='cobble-selected-brief-') as folder:
    root=Path(folder).resolve()
    project=root/'workshop'
    isolated=root/'other'
    project.mkdir()
    isolated.mkdir()
    state=root/'state.sqlite'
    def ask(query,where=project):
        cmd=[sys.executable,'-I',archive,'--workspace',where,'--state',state,'--compiler',compiler,'--ask',query]
        return json.loads(subprocess.run(cmd,check=True,capture_output=True,encoding='utf-8',
                                         timeout=160).stdout)['response']
    (project/'capacity.json').write_text(json.dumps({'name':'capacity','inputs':[{'name':'n','min':0,'max':10}],
                  'formula':'n*5+2','examples':[{'args':[4],'expected':22}]}),encoding='utf-8')
    (project/'usage.csv').write_text('hour,units\n4,22\n',encoding='utf-8')
    assert 'retained the exact build brief' in ask(BRIEF)
    with closing(sqlite3.connect(state)) as db:
        assert db.execute('SELECT original,state FROM work').fetchall()==[(BRIEF,'failed')]
    assert not list(project.glob('*.zip'))
    assert 'not a single local' in ask('Build sections 1 and 3 of brief job #1.')
    assert 'distinct sections' in ask('Run sections 1 and 1 of brief job #1.')
    assert 'found no brief' in ask('Run section 1 of brief job #1.',isolated)
    with closing(sqlite3.connect(state)) as db:
        assert db.execute('SELECT COUNT(*) FROM work').fetchone()==(1,)
    owner='Build sections 1 and 2 of brief job #1.'
    reply=ask(owner)
    assert 'section 1 as job #2, section 2 as job #3' in reply,reply
    assert 'Other sections were not started' in reply,reply
    assert 'already has job #2' in ask('Build section 1 of brief job #1.')
    with closing(sqlite3.connect(state)) as db:
        rows=db.execute('SELECT id,original,state FROM work ORDER BY id').fetchall()
        links=db.execute('SELECT section,section_sha256 FROM commission_milestones ORDER BY section').fetchall()
    assert rows[:3]==[(1,BRIEF,'failed'),(2,owner,'complete'),(3,owner,'complete')],rows
    assert len(rows)==5 and all(row[2]=='complete' for row in rows[1:]),rows
    assert [row[0] for row in links]==[1,2],links
    for i,name in enumerate(('calculator.zip','usage.zip')):
        with ZipFile(project/name) as z:
            info=json.loads(z.read('verified-output.json'))
            assert info['brief_milestone']=={'brief_job':1,'section':i+1,'section_sha256':links[i][1],
                                             'brief_sha256':sha256(BRIEF.encode()).hexdigest()}
            if i==0:
                binary=root/('probe.exe' if sys.platform=='win32' else 'probe')
                binary.write_bytes(z.read('step-1/capacity/capacity'+('.exe' if sys.platform=='win32' else '')))
                binary.chmod(0o700)
                assert subprocess.check_output([binary,'4'],timeout=10,text=True).strip()=='22'
            else:
                assert b'<td>22</td>' in z.read('step-1/usage-report.html')
    assert not (project/'example.zip').exists()
    progress=ask('What is the status of brief job #1?')
    assert '2/4 sections have a checked milestone' in progress,progress
    assert '2 not started' in progress and 'scenario is not verified' in progress,progress
result={'platform':sys.platform,'ordinary_section_selection_from_saved_brief':True,
        'unselected_examples_not_run':True,'preflight_rejected_mixed_scope_without_partial_dispatch':True,
        'exact_original_and_section_identities_preserved':True,'actual_executable_and_html_reopened':True,
        'full_brief_not_treated_as_passed':True,'app_archive_sha256':sha256(archive.read_bytes()).hexdigest()}
receipt.write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result))
