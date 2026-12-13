"""Verify editable Excel output and interrupted work against the actual app."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
import time
from xml.etree import ElementTree as ET
from zipfile import ZipFile

archive,receipt=(Path(arg).resolve() for arg in sys.argv[1:])
sys.path.insert(0,str(archive))
from cobble.state import State

bootstrap=r"""
import sys,time
from pathlib import Path
archive,root,state,request=sys.argv[1:]
sys.path.insert(0,archive)
from cobble.state import State
from cobble.__main__ import main
original=State.publish_work
def pause(self,key,lease,write):
    Path(root,'ready').touch()
    time.sleep(90)
    return original(self,key,lease,write)
State.publish_work=pause
raise SystemExit(main(['--state',state,'--workspace',root,'--ask',request]))
"""
NS={'s':'http://schemas.openxmlformats.org/spreadsheetml/2006/main'}
with TemporaryDirectory(prefix='cobble-xlsx-') as raw:
    root=Path(raw).resolve()
    state_path=root/'jobs.sqlite'
    state=State(state_path)
    csv=root/'sales.csv'
    csv.write_text('Item,Amount,ID\n=harmless literal,18.25,0004\nBracket,4.75,0173\n',encoding='utf-8')
    baseline=sha256(csv.read_bytes()).hexdigest()
    request='Create an Excel spreadsheet from "sales.csv" as "sales.xlsx" and total the "Amount" column.'
    def ask(q,chat='main'):
        cp=subprocess.run([sys.executable,'-I',archive,'--state',state_path,'--workspace',root,'--chat',chat,
                           '--ask',q],capture_output=True,encoding='utf-8',check=True,timeout=25)
        return json.loads(cp.stdout)['response']

    started=subprocess.Popen([sys.executable,'-I','-c',bootstrap,str(archive),str(root),str(state_path),request],
                             stdout=subprocess.PIPE,stderr=subprocess.PIPE,encoding='utf-8')
    try:
        deadline=time.monotonic()+12
        while started.poll() is None and not (root/'ready').exists() and time.monotonic()<deadline:
            time.sleep(.05)
        assert (root/'ready').is_file() and started.poll() is None
        assert 'already reserves that filename' in ask(request,'different-chat')
        assert not (root/'sales.xlsx').exists()
    finally:
        if started.poll() is None:
            started.kill()
        started.communicate(timeout=8)
    assert state.detect_expired(str(root),'main',clock=lambda:time.time()+7200)==(1,)
    assert 'Continued the same job #1' in ask('Continue job #1.')
    assert state.latest_work(str(root),'main',1)['state']=='complete'
    assert len(state.list_work(str(root),'main'))==1

    with ZipFile(root/'sales.xlsx') as saved:
        sheet=ET.fromstring(saved.read('xl/worksheets/sheet1.xml'))
        cell=lambda addr:sheet.find(f".//s:c[@r='{addr}']",NS)
        assert cell('B4').find('s:f',NS).text=='SUM(B2:B3)'
        assert cell('B4').find('s:v',NS).text=='23.00'
        assert cell('A2').attrib['t']=='inlineStr' and cell('A2').find('s:is/s:t',NS).text=='=harmless literal'
        assert cell('C2').find('s:is/s:t',NS).text=='0004'
        assert sheet.find('.//s:pane',NS).attrib['state']=='frozen'
        assert sheet.find('s:autoFilter',NS).attrib['ref']=='A1:C3'
    assert sha256(csv.read_bytes()).hexdigest()==baseline
    assert 'existing workbook files are not overwritten' in ask(request)
    (root/'bad.csv').write_text('Item,Amount\nPlant,unknown\n',encoding='utf-8')
    assert 'Job #2' in ask(request.replace('sales.csv','bad.csv').replace('sales.xlsx','bad.xlsx'))
    assert not (root/'bad.xlsx').exists()
    assert 'no guessed total' in state.latest_work(str(root),'main',2)['detail']

proof=dict(platform=sys.platform, genuine_open_xml_workbook_saved=True, live_formula_and_cached_total_reopened=True,
           plain_input_text_not_executed_as_formulas=True, numeric_validation_preserved_source_bytes=True,
           same_interrupted_job_continued_after_process_kill=True, competing_and_existing_files_protected=True,
           app_archive_sha256=sha256(archive.read_bytes()).hexdigest())
receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
print(json.dumps(proof))
