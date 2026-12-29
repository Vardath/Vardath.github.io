"""Build editable Excel workbooks from an explicitly named local CSV."""
from concurrent.futures import ThreadPoolExecutor
import csv
from decimal import Decimal
from hashlib import sha256
from io import BytesIO, StringIO
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from xml.etree import ElementTree as ET
from zipfile import ZipFile, ZipInfo

from .work_receipt import Submitted
from .formula_build import unique_mapping
import json

CSV_NAME=r'[A-Za-z0-9][A-Za-z0-9_. -]{0,90}\.csv'
XLSX_NAME=r'[A-Za-z][A-Za-z0-9_-]{0,60}\.xlsx'
REQUEST=re.compile(
    rf'(?i)(?:please )?(?:build|create|make) (?:an? )?(?:excel )?(?:spreadsheet|workbook) '
    rf'from "({CSV_NAME})" as "({XLSX_NAME})"(?: and total the "([A-Za-z][A-Za-z0-9 _-]{{0,39}})" column)?[.!]?')
NUM=re.compile(r'[+-]?(?:0|[1-9][0-9]{0,8})(?:\.[0-9]{1,4})?\Z')
RESERVED=re.compile(r'(?i)(?:con|prn|aux|nul|com[1-9]|lpt[1-9])\.')
NS='http://schemas.openxmlformats.org/spreadsheetml/2006/main'
PKG='http://schemas.openxmlformats.org/package/2006/relationships'
DOC='http://schemas.openxmlformats.org/officeDocument/2006/relationships'
TYPE='application/vnd.openxmlformats-officedocument.spreadsheetml.'
PRESERVE='{http://www.w3.org/XML/1998/namespace}space'
# Cells other than the named numeric column are deliberately inline strings;
# copied data is never executable as an Excel formula.
BAD_XML=re.compile(r'[\x00-\x08\x0b\x0c\x0e-\x1f\ufffe\uffff]')


def column(i):
    out=''
    while i:
        i,rem=divmod(i-1,26)
        out=chr(65+rem)+out
    return out


def parse(source,totals):
    rows=tuple(tuple(row) for row in csv.reader(StringIO(source.decode('utf-8-sig'),newline=''),strict=True))
    if not 2<=len(rows)<=5001 or not 1<=len(rows[0])<=60:
        raise ValueError('Use a CSV with a header, 1–5,000 records and at most 60 columns')
    headers=rows[0]
    folded=[item.strip().casefold() for item in headers]
    if len(set(folded))!=len(headers) or not all(folded):
        raise ValueError('Supply unique non-empty column headers')
    if any(len(row)!=len(headers) or any(len(cell)>3000 or BAD_XML.search(cell) for cell in row) for row in rows):
        raise ValueError('Every record must have valid spreadsheet text and match the header width')
    idx=None
    numbers=()
    if totals is not None:
        if totals.casefold() not in folded:
            raise ValueError(f'No column named {totals} matched the CSV header')
        idx=folded.index(totals.casefold())
        converted=[]
        for i,row in enumerate(rows[1:],2):
            value=row[idx].strip()
            if value and not NUM.fullmatch(value):
                raise ValueError(f'Row {i} of {totals} is not a supported decimal; no guessed total was written')
            converted.append(Decimal(value) if value else None)
        numbers=tuple(converted)
    return rows,idx,numbers


def sheet(rows,idx,numbers):
    root=ET.Element('worksheet',xmlns=NS)
    views=ET.SubElement(root,'sheetViews')
    view=ET.SubElement(views,'sheetView',workbookViewId='0')
    ET.SubElement(view,'pane',ySplit='1',topLeftCell='A2',activePane='bottomLeft',state='frozen')
    data=ET.SubElement(root,'sheetData')
    for i,values in enumerate(rows,1):
        row=ET.SubElement(data,'row',r=str(i))
        for j,value in enumerate(values):
            address=column(j+1)+str(i)
            number=numbers[i-2] if i>1 and j==idx else None
            if i>1 and j==idx and number is not None:
                ET.SubElement(ET.SubElement(row,'c',r=address,t='n'),'v').text=format(number,'f')
            elif i==1 or j!=idx:
                cell=ET.SubElement(row,'c',r=address,t='inlineStr')
                ET.SubElement(ET.SubElement(cell,'is'),'t',{PRESERVE:'preserve'}).text=value
    if idx is not None:
        end=len(rows)+1
        letter=column(idx+1)
        footer=ET.SubElement(data,'row',r=str(end))
        cell=ET.SubElement(footer,'c',r=letter+str(end),t='n')
        ET.SubElement(cell,'f').text=f'SUM({letter}2:{letter}{len(rows)})'
        ET.SubElement(cell,'v').text=format(sum(n for n in numbers if n is not None),'f') if any(n is not None for n in numbers) else '0'
    ET.SubElement(root,'autoFilter',ref=f'A1:{column(len(rows[0]))}{len(rows)}')
    return ET.tostring(root,encoding='utf-8',xml_declaration=True)


def workbook(rows,idx,numbers):
    manifest=f"""<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">
      <Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>
      <Default Extension="xml" ContentType="application/xml"/>
      <Override PartName="/xl/workbook.xml" ContentType="{TYPE}sheet.main+xml"/>
      <Override PartName="/xl/worksheets/sheet1.xml" ContentType="{TYPE}worksheet+xml"/>
    </Types>"""
    top=f'<Relationships xmlns="{PKG}"><Relationship Id="rId1" Type="{DOC}/officeDocument" Target="xl/workbook.xml"/></Relationships>'
    sub=f'<Relationships xmlns="{PKG}"><Relationship Id="rId1" Type="{DOC}/worksheet" Target="worksheets/sheet1.xml"/></Relationships>'
    book=f'<workbook xmlns="{NS}" xmlns:r="{DOC}"><sheets><sheet name="Data" sheetId="1" r:id="rId1"/></sheets><calcPr calcMode="auto"/></workbook>'
    stream=BytesIO()
    with ZipFile(stream,'w') as out:
        for name,payload in {'[Content_Types].xml':manifest,'_rels/.rels':top,'xl/workbook.xml':book,
                             'xl/_rels/workbook.xml.rels':sub,'xl/worksheets/sheet1.xml':sheet(rows,idx,numbers)}.items():
            out.writestr(ZipInfo(name),payload)
    return stream.getvalue()


def checked_workbook(path,original,idx,numbers):
    tag=lambda value:f'{{{NS}}}{value}'
    with ZipFile(path) as archive:
        if len(archive.namelist())!=5 or archive.testzip() is not None:
            raise ValueError('The saved workbook did not reopen as the expected offline file')
        tab=ET.fromstring(archive.read('xl/worksheets/sheet1.xml'))
        table=tab.find(tag('sheetData'))
        symbols=tab.findall('.//'+tag('f'))
        if len(table)!=len(original)+(idx is not None) or len(symbols)!=(idx is not None):
            raise ValueError('The reopened workbook did not contain the checked table and formula boundary')
        for r,source in enumerate(original,1):
            observed={cell.attrib['r']:cell for cell in table[r-1]}
            used=set()
            for c,text in enumerate(source):
                addr=column(c+1)+str(r)
                if r>1 and c==idx:
                    wanted=numbers[r-2]
                    if wanted is None:
                        continue
                    row_cell=observed.get(addr)
                    if (row_cell is None or row_cell.get('t')!='n' or
                            Decimal(row_cell.find(tag('v')).text)!=wanted):
                        raise ValueError(f'The reopened numeric cell {addr} differs from its checked input')
                else:
                    row_cell=observed.get(addr)
                    content=row_cell.find(f"{tag('is')}/{tag('t')}") if row_cell is not None else None
                    if (content is None or row_cell.get('t')!='inlineStr' or
                            (content.text or '')!=text):
                        raise ValueError(f'The reopened text cell {addr} differs from its checked input')
                used.add(addr)
            if used!=set(observed):
                raise ValueError('The reopened worksheet contained unrequested cells')
        if idx is not None:
            letter=column(idx+1)
            expected=sum((n for n in numbers if n is not None),Decimal(0))
            expected_cell=table[-1].find(tag('c'))
            if (symbols[0].text!=f'SUM({letter}2:{letter}{len(original)})' or
                    Decimal(expected_cell.find(tag('v')).text)!=expected):
                raise ValueError('The workbook did not reopen with the independently recomputed total')
    return len(original)-1


class WorkbookWorker:
    def __init__(self,store,project,chat,workspace):
        self.store,self.project,self.chat=store,project,chat
        self.root=Path(workspace).resolve(strict=True)
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='cobble-workbook')

    def source_bytes(self,name):
        item=self.root/name
        if RESERVED.match(name) or not item.is_file() or item.is_symlink() or item.resolve()!=item:
            raise ValueError('Choose an ordinary CSV file in this project')
        with item.open('rb') as stream:
            data=stream.read(2*1024*1024+1)
        if len(data)>2*1024*1024:
            raise ValueError('This local worksheet supports CSV inputs up to 2 MiB')
        return data

    def prepare_bundle(self,raw):
        descriptor=json.loads(raw,object_pairs_hook=unique_mapping)
        if type(descriptor) is not dict or set(descriptor)!={'source','destination','total_column'}:
            raise ValueError('A workbook descriptor needs source, destination, and total_column (or null)')
        source,destination,total=(descriptor[key] for key in ('source','destination','total_column'))
        if type(source) is not str or type(destination) is not str or (
                total is not None and type(total) is not str):
            raise ValueError('Invalid workbook descriptor')
        request=f'Create a workbook from "{source}" as "{destination}"'
        if total is not None:
            request+=f' and total the "{total}" column'
        match=REQUEST.fullmatch(request)
        if match is None or match.groups()!=(source,destination,total) or RESERVED.match(destination):
            raise ValueError('Use simple local CSV and Excel names with an optional named totals column')
        data=self.source_bytes(source)
        parse(data,total)
        identity=sha256(data).digest()
        fingerprint=sha256(sha256(raw).digest()+identity).hexdigest()
        return request,destination,identity.hex(),fingerprint

    def enqueue(self,question,*,bundle_parent=None,expected_csv=None):
        match=REQUEST.fullmatch(question.strip())
        if match is None:
            return None
        source,target,total=match.groups()
        dest=self.root/target
        try:
            if RESERVED.match(target) or dest.exists() or dest.is_symlink():
                raise ValueError('Choose a new filename; existing workbook files are not overwritten')
            digest=sha256(self.source_bytes(source)).hexdigest()
            if expected_csv is not None and digest!=expected_csv:
                raise ValueError('The source CSV changed after the bundle review')
            token=self.store.register_work(self.project,self.chat,question,1,workbook=(source,digest,target,total),
                                           bundle_parent=bundle_parent)
        except (OSError,ValueError) as error:
            return f'I did not queue the workbook: {error}.'
        self.pool.submit(self.run,token)
        return Submitted(f'Job #{token} will create and reopen {target}.',token)

    def order(self,token):
        with self.store.db() as db:
            return db.execute('SELECT b.*,w.state FROM workbook_work b JOIN work w ON w.id=b.work_id '
                              'WHERE w.project=? AND w.chat=? AND w.id=?',(self.project,self.chat,token)).fetchone()

    def can_continue(self,token):
        order=self.order(token)
        return order is not None and order['state']=='interrupted'

    def start_existing_queued(self,token):
        order=self.order(token)
        if order is None or order['state']!='queued':
            return False
        self.pool.submit(self.run,token)
        return True

    def continue_job(self,token):
        if not self.can_continue(token) or not self.store.resolve_interruption(self.project,self.chat,token,proceed=True):
            return False
        self.pool.submit(self.run,token)
        return True

    def run(self,token):
        lease=self.store.claim_work(token)
        if not lease:
            return
        tmp=None
        try:
            order=self.order(token)
            data=self.source_bytes(order['source_name'])
            if sha256(data).hexdigest()!=order['source_sha256']:
                raise ValueError('The source CSV changed; the earlier workbook was not replaced')
            rows,idx,numbers=parse(data,order['totals_column'])
            payload=workbook(rows,idx,numbers)
            target=self.root/order['destination']
            with NamedTemporaryFile(dir=self.root,prefix='.cobble-workbook-',delete=False) as stream:
                tmp=Path(stream.name)
                stream.write(payload)
            count=checked_workbook(tmp,rows,idx,numbers)
            def publish():
                try:
                    os.link(tmp,target)
                except FileExistsError:
                    if (target.is_symlink() or not target.is_file() or target.stat().st_size!=len(payload)
                            or target.read_bytes()!=payload):
                        raise ValueError('The existing workbook differs and was not overwritten')
                if target.is_symlink() or target.read_bytes()!=payload:
                    raise ValueError('Saved workbook bytes failed verification')
            if self.store.publish_work(token,lease,publish):
                detail=f'Saved and reopened {target.name} with {count} data rows.'+(
                    ' The requested total is a live Excel formula.' if idx is not None else '')
                self.store.progress(token,'running','waiting_verification',detail,1,lease=lease)
                self.store.progress(token,'waiting_verification','complete',detail,1)
        except Exception as error:
            try:
                self.store.progress(token,'running','failed',f'Workbook not verified: {str(error)[:260]}',0,lease=lease)
            except RuntimeError:
                pass
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)

    def close(self):
        self.pool.shutdown(wait=False)
