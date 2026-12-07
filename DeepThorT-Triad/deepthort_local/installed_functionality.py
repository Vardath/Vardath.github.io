"""Fixed, disposable installed probes for entry points outside the model suite."""
from pathlib import Path
import json
import tempfile


def _require(condition, expectation):
    if not condition:
        raise ValueError(expectation)


def documents():
    """Exercise actual writers and independent readers, not routes or extensions."""
    from .pdf_document import PARSER_VERSION,REPORTLAB_VERSION
    from .spreadsheet_edit import VERSION as XLSX_VERSION
    from importlib import metadata
    pins={'pypdf':PARSER_VERSION,'reportlab':REPORTLAB_VERSION,
          'openpyxl':XLSX_VERSION,'python-pptx':'1.0.2'}
    missing=[]
    for package,version in pins.items():
        try:found=metadata.version(package)
        except metadata.PackageNotFoundError:found=None
        if found!=version:missing.append(package)
    if missing:
        return {'status':'blocked','detail':'Pinned document dependencies missing or incompatible: '+
                ', '.join(missing)+'; use Install Dependencies'}
    from openpyxl import load_workbook
    from pptx import Presentation
    from pypdf import PdfReader
    from . import document_conversion as convert, presentation_create as slides, spreadsheet_create as sheets
    with tempfile.TemporaryDirectory(prefix='cobble-artifact-fixture-') as td:
        root=Path(td)
        sample='Cobble verification marker\n\nReadable artifact text\n'
        source=root/'original.txt'
        source.write_text(sample,encoding='utf-8')
        for name in ('fixture.docx','fixture.pdf'):
            convert.execute(root,convert.review(root,'original.txt',name))
            if name.endswith('.pdf'):
                reader=PdfReader(root/name)
                _require(len(reader.pages)==1 and 'Readable artifact text' in reader.pages[0].extract_text(),
                         'PDF content did not survive independent readback')
            else:
                convert.execute(root,convert.review(root,name,'restored.txt'))
                _require((root/'restored.txt').read_text('utf-8')==sample,'DOCX round trip changed text')
        (root/'sheet.json').write_text(json.dumps({'sheets':[{'name':'Results','headers':['Label','Count'],
            'rows':[['=Keep as text',7]],'formats':['text','integer']}]}),encoding='utf-8')
        plan,_=sheets.review(root,'sheet.json','fixture.xlsx')
        sheets.execute(root,plan)
        wb=load_workbook(root/'fixture.xlsx')
        try:
            sheet=wb['Results']
            _require(sheet['A2'].data_type=='s' and sheet['A2'].value=='=Keep as text' and sheet['B2'].value==7,
                     'XLSX values or literal text type changed')
        finally:wb.close()
        (root/'deck.json').write_text(json.dumps({'theme':'navy','slides':[
            {'layout':'title','title':'Cobble fixture','body':['Editable presentation']}]}),encoding='utf-8')
        plan,_=slides.review(root,'deck.json','fixture.pptx')
        slides.execute(root,plan)
        pres=Presentation(root/'fixture.pptx')
        _require(len(pres.slides)==1 and 'Editable presentation' in
                 [shape.text for shape in pres.slides[0].shapes if shape.has_text_frame],
                 'PPTX content did not survive as editable text')
        _require(source.read_text('utf-8')==sample,'Fixture source unexpectedly changed')
    return {'status':'passed','detail':'Actual PDF, DOCX, XLSX and PPTX files written and independently read back; source unchanged. Visual rendering and every editing tool are separate.'}


def scheduled_recovery():
    """Use a fresh state store rather than real calendars, accounts, or tasks."""
    from concurrent.futures import ThreadPoolExecutor
    from .conversation_workflow import ConversationStore
    from .scheduled_tasks import ScheduledTasks
    with tempfile.TemporaryDirectory(prefix='cobble-scheduler-fixture-') as td:
        path=Path(td)/'conversations.sqlite3'
        phrase='Check this disposable report.'
        first=ScheduledTasks(ConversationStore(path))
        ident=first.create('fixture','chat',phrase,110,now=100,user_approved=True)
        stop=first.create('fixture','stopped',phrase,110,now=100,user_approved=True)
        _require(first.cancel(stop,'fixture','stopped',now=105),'Scheduled cancellation not persisted')
        reopened=ConversationStore(path)
        sched=ScheduledTasks(reopened)
        _require(sched.release_due('fixture',['chat'],now=109,enabled=True) is None,'Schedule released too early')
        _require(sched.release_due('fixture',['chat'],now=110,enabled=False) is None,'Paused scheduler released work')
        with ThreadPoolExecutor(max_workers=2) as pool:
            trials=list(pool.map(lambda _:sched.release_due('fixture',['chat','stopped'],now=111,enabled=True),range(2)))
        receipts=[x for x in trials if x is not None]
        _require(len(receipts)==1 and receipts[0]['schedule_id']==ident,'Schedule released wrong or duplicate work')
        requested=reopened.get(receipts[0]['request_id'])
        _require(requested['prompt']==phrase and requested['state']=='pending' and
                 not reopened.thread('stopped'),'Restart lost the prompt or released cancelled work')
    return {'status':'passed','detail':'Actual SQLite task schedule survived reopening, obeyed due time, pause and cancellation, and queued exactly once.'}


def diagnostics_archive():
    """Test the real export and validator on synthetic log and state only."""
    from .flight_recorder import export_diagnostics, verify_diagnostics_archive, record
    import zipfile
    with tempfile.TemporaryDirectory(prefix='cobble-diagnostic-fixture-') as td:
        root=Path(td)
        state=root/'state'
        state.mkdir()
        record(state,'desktop','installed_diagnostics_fixture',round_trip=True)
        zip_path=root/'diagnostics.zip'
        export_diagnostics(state,zip_path,app_root=root)
        verify_diagnostics_archive(zip_path)
        with zipfile.ZipFile(zip_path) as archive:
            entries=archive.namelist()
            _require('summary.json' in entries and 'logs/desktop.jsonl' in entries,
                     'Diagnostics archive omitted its summary or fixture log')
            _require('installed_diagnostics_fixture' in archive.read('logs/desktop.jsonl').decode('utf-8'),
                     'Diagnostics omitted the recorded fixture event')
    return {'status':'passed','detail':'Actual diagnostic event exported to ZIP and verified with the application validator. This does not read a user trace.'}
