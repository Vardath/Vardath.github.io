"""Run selected independently stated deliverables of a saved, unmodified long brief."""
from contextlib import closing
from hashlib import sha256
import json
import re
from pathlib import Path
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

archive,compiler,receipt=(Path(x).resolve() for x in sys.argv[1:4])
prose=sys.argv[4:]==['prose']
ready=prose or sys.argv[4:]==['ready']
assert ready or not sys.argv[4:]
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

if prose:
    BRIEF=BRIEF.replace('Build an integer calculator from capacity.json, then package as calculator.zip.',
                        'Build an integer calculator\nfrom capacity.json.\n\nPackage it as calculator.zip.')
    BRIEF=BRIEF.replace('Create an HTML report from usage.csv, then package as usage.zip.',
                        'Create an HTML report from usage.csv.\n\nSave the outputs as usage.zip.')
    BRIEF=BRIEF.replace('## Complete delivery requirements',
                        '## Example commands\n\nCreate an HTML report from usage.csv. '
                        'Package it as not-a-deliverable.zip.\n\n'
                        '## Risk conditions\n\nCreate an HTML report from usage.csv only after approval. '
                        'Package it as before-approval.zip.\n\n## Complete delivery requirements')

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
    owner='Build the supported deliverables from brief job #1.' if ready else 'Build sections 1 and 2 of brief job #1.'
    if ready:
        assert 'no available brief' in ask(owner,isolated)
    reply=ask(owner)
    matched=re.search(r'section 1 as job #(\d+), section 2 as job #(\d+)',reply)
    assert matched and 'Other sections were not started' in reply,reply
    identified=tuple(map(int,matched.groups()))
    assert len(set(identified))==2 and all(job>1 for job in identified),identified
    if ready:
        assert 'Not queued by this request:' in reply and '3 (not a single direct local instruction)' in reply
        second=ask(owner)
        assert 'No new ready deliverables' in second and 'already linked' in second,second
    assert f'already has job #{identified[0]}' in ask('Build section 1 of brief job #1.')
    with closing(sqlite3.connect(state)) as db:
        rows={ident:(original,stage) for ident,original,stage in
              db.execute('SELECT id,original,state FROM work')}
        links=db.execute('SELECT section,section_sha256,work_id FROM commission_milestones ORDER BY section').fetchall()
        children=db.execute('SELECT work_id,child FROM bundle_children ORDER BY work_id').fetchall()
    assert rows[1]==(BRIEF,'failed') and len(rows)==5,rows
    assert all(rows[job]==(owner,'complete') for job in identified),rows
    assert [(row[0],row[2]) for row in links]==list(enumerate(identified,1)),links
    assert {parent for parent,_ in children}==set(identified) and len(children)==2,children
    assert all(rows[child][1]=='complete' for _,child in children),rows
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
    assert ('2/6 sections' if prose else '2/4 sections')+' have a checked milestone' in progress,progress
    assert ('4 not started' if prose else '2 not started') in progress and 'scenario is not verified' in progress,progress
    if prose:
        assert not (project/'not-a-deliverable.zip').exists()
        assert not (project/'before-approval.zip').exists()
    if ready:
        bad=root/'conflict'
        bad.mkdir()
        for name in ('capacity.json','usage.csv'):
            (bad/name).write_bytes((project/name).read_bytes())
        bad_brief=BRIEF.replace('usage.zip.', 'calculator.zip.')
        assert 'retained the exact' in ask(bad_brief,bad)
        with closing(sqlite3.connect(state)) as db:
            bad_id=db.execute('SELECT id FROM work WHERE project=?',(str(bad),)).fetchone()[0]
        conflict=ask(f'Build the supported deliverables in brief job #{bad_id}.',bad)
        assert 'would write calculator.zip' in conflict,conflict
        assert sorted(p.name for p in bad.iterdir())==['capacity.json','usage.csv']
result={'platform':sys.platform,'ordinary_section_selection_from_saved_brief':not ready,
        'automatic_typed_section_selection_from_saved_brief':ready,
        'prose_sections_with_separate_archive_sentences':prose,
        'unselected_examples_not_run':True,'preflight_rejected_mixed_scope_without_partial_dispatch':True,
        'exact_original_and_section_identities_preserved':True,'actual_executable_and_html_reopened':True,
        'full_brief_not_treated_as_passed':True,'app_archive_sha256':sha256(archive.read_bytes()).hexdigest()}
receipt.write_text(json.dumps(result,indent=2),encoding='utf-8')
print(json.dumps(result))
