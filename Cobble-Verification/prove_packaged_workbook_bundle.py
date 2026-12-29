"""Drive a single local chat bundle through the installed artwork and data workers."""
from argparse import ArgumentParser
from contextlib import closing
from hashlib import sha256
import io
import json
from pathlib import Path
import re
import sqlite3
import subprocess
import sys
from tempfile import TemporaryDirectory
from xml.etree import ElementTree as ET
from zipfile import ZipFile

from PIL import Image

parser=ArgumentParser(description=__doc__)
parser.add_argument('archive',type=Path)
parser.add_argument('receipt',type=Path)
args=parser.parse_args()
archive=args.archive.resolve(strict=True)


def digest(data):
    return sha256(data).hexdigest()


with TemporaryDirectory(prefix='cobble-workbook-bundle-') as directory:
    root=Path(directory).resolve()
    work=root/'deliverables'
    work.mkdir()
    state=root/'state.sqlite'
    raw='Item,Cost\nInk,10\nPaper,13\n=2+2,0\n'
    (work/'costs.csv').write_text(raw,encoding='utf-8')
    inputs={
        'budget.json':dict(source='costs.csv',destination='budget.xlsx',total_column='Cost'),
        'cover.json':dict(file='cover.png',width=640,height=360,title='Paper Coast',
                          background='#172040',accent='#F3C971')}
    for file,content in inputs.items():
        (work/file).write_text(json.dumps(content),encoding='utf-8')
    cmd=[sys.executable,'-I',str(archive),'--state',str(state),'--workspace',str(work)]

    def ask(question):
        run=subprocess.run(cmd+['--ask',question],check=True,capture_output=True,
                           text=True,encoding='utf-8',timeout=100)
        return json.loads(run.stdout)['response']

    request=('Create a title card from cover.json, a workbook from budget.json, and a report from costs.csv, '
             'then package everything as paper-coast.zip.')
    response=ask(request)
    parent=int(re.search(r'Job #(\d+)',response)[1])
    status=ask(f"What is the status of job #{parent}?")
    assert "complete" in status.casefold(), (response,status)
    with closing(sqlite3.connect(state)) as db:
        rows=db.execute('SELECT id,state FROM work ORDER BY id').fetchall()
        assert len(rows)==4 and all(status=='complete' for _,status in rows), rows
        assert db.execute('SELECT original FROM work WHERE id=?',(parent,)).fetchone()==(request,)
        actual=dict(db.execute('SELECT task,child FROM bundle_children WHERE work_id=?',(parent,)))
        assert len(actual)==3 and parent not in actual.values()
        assert db.execute('SELECT destination FROM workbook_work WHERE work_id=?',(actual['step-2'],)).fetchone()==('budget.xlsx',)
    assert (work/'costs.csv').read_text(encoding='utf-8')==raw
    with ZipFile(work/'paper-coast.zip') as bundle:
        names=('step-1/cover.png','step-2/budget.xlsx','step-3/costs-report.html')
        assert set(bundle.namelist())=={'verified-output.json',*names}
        verified=json.loads(bundle.read('verified-output.json'))
        assert verified['jobs']==actual
        for name in names:
            step,filename=name.split('/')
            content=bundle.read(name)
            assert verified['files'][step][filename]==digest(content)==digest((work/filename).read_bytes())
        with Image.open(io.BytesIO(bundle.read(names[0]))) as png:
            png.load()
            assert png.size==(640,360) and png.getpixel((0,0))==(23,32,64)
        with ZipFile(io.BytesIO(bundle.read(names[1]))) as workbook:
            ns={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
            sheet=ET.fromstring(workbook.read('xl/worksheets/sheet1.xml'))
            formulas=sheet.findall('.//s:f',ns)
            assert [f.text for f in formulas]==['SUM(B2:B4)']
            assert sheet.findtext(".//s:c[@r='B5']/s:v",namespaces=ns)=='23'
            assert sheet.findtext(".//s:c[@r='A4']/s:is/s:t",namespaces=ns)=='=2+2'
        report=bundle.read(names[2]).decode()
        assert 'Ink' in report and 'Paper' in report and '<table' in report
    # Reproduce a file save after the parent checked its inputs but before a child reads them.
    race=r'''
import json,sys,time
from pathlib import Path
sys.path.insert(0,sys.argv[1])
from cobble.project_bundle import ProjectBundle
from cobble.state import State
from cobble.web_report import WebReportWorker
root=Path(sys.argv[2])
project=str(root)
store=State(root/'state.sqlite')
reports=WebReportWorker(store,project,'main',root)
bundle=ProjectBundle(store,project,'main',root,report=reports)
source=root/'reviewed.csv'
source.write_text('Item,Price\nInk,17\n',encoding='utf-8')
(root/'independent.csv').write_text('Item,Price\nPaper,42\n',encoding='utf-8')
(root/'dependent.csv').write_text('Item,Price\nBinder,55\n',encoding='utf-8')
def step(label,name,after=()):
    return dict(id=label,kind='report',input=name,after=list(after))
(root/'review.json').write_text(json.dumps(dict(bundle='review.zip',tasks=[
    step('changed','reviewed.csv'),step('healthy','independent.csv'),
    step('blocked','dependent.csv',['changed'])])),encoding='utf-8')
enqueue=reports.enqueue
def replace_inside_handoff(request,**kwargs):
    if 'reviewed.csv' in request:
        source.write_text('Item,Price\nInk,999\n',encoding='utf-8')
    return enqueue(request,**kwargs)
reports.enqueue=replace_inside_handoff
try:
    assert bundle.enqueue('Build a local project bundle from review.json.').work_id==1
    end=time.monotonic()+12
    while time.monotonic()<end:
        row=store.latest_work(project,'main',1)
        if row['state'] in ('complete','failed'):
            break
        time.sleep(.05)
    assert row['state']=='failed' and 'changed after the bundle review' in row['detail'],row['detail']
    assert set(store.bundle_children(project,'main',1))=={'healthy'}
    assert '<td>42</td>' in (root/'independent-report.html').read_text(encoding='utf-8')
    assert '999' in source.read_text(encoding='utf-8')
    assert not any((root/f).exists() for f in ('reviewed-report.html','dependent-report.html','review.zip'))
finally:
    bundle.close()
    reports.close()
'''
    race_root=root/'race'
    race_root.mkdir()
    subprocess.run([sys.executable,'-I','-c',race,str(archive),str(race_root)],check=True,timeout=30)
    proof=dict(platform=sys.platform,app_archive_sha256=digest(archive.read_bytes()),
               one_ordinary_request_queued_all_three_workers=True,verified_same_project_zip=True,
               included_editable_workbook_with_checked_formula=True,formula_like_data_kept_literal=True,
               rendered_title_card_and_data_report_reopened=True,checked_children_reopened_after_restart=True,
               refused_replaced_csv_at_child_handoff=True, unaffected_report_reopened=True,
               only_local_files_used=True,native_desktop_clicked=False,model_inference_measured=False)
    args.receipt.write_text(json.dumps(proof,indent=2)+'\n',encoding='utf-8')
    print(json.dumps(proof))
