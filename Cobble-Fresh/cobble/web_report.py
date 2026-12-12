"""A local static web report from one explicitly selected CSV source."""
from .work_receipt import Submitted
from concurrent.futures import ThreadPoolExecutor
import csv
from hashlib import sha256
from html import escape
from html.parser import HTMLParser
from io import StringIO
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
import os

REQUEST=re.compile(r'(?i)(?:please )?(?:build|create|make) (?:a )?(?:local |static )?web report from '
                   r'["\']?([A-Za-z0-9][A-Za-z0-9_. -]{0,100}\.csv)["\']?[.!]?')


class CheckTable(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.rows=[]
        self.pending=None
        self.cell=None
        self.bad=False

    def handle_starttag(self,tag,attrs):
        if tag in ('script','iframe','object','link','img','a') or any(k.startswith('on') for k,_ in attrs):
            self.bad=True
        if tag=='tr':
            self.pending=[]
        if tag in ('td','th'):
            self.cell=[]

    def handle_data(self,data):
        if self.cell is not None:
            self.cell.append(data)

    def handle_endtag(self,tag):
        if tag in ('td','th'):
            self.pending.append(''.join(self.cell))
            self.cell=None
        if tag=='tr':
            self.rows.append(self.pending)
            self.pending=None


def report(raw,origin):
    data=list(csv.reader(StringIO(raw.decode('utf-8-sig'),newline=''),strict=True))
    if len(data)<2 or len(data)>5001 or not 1<=len(data[0])<=60:
        raise ValueError('Use a CSV with a header and up to 5,000 local rows')
    if any(len(row)!=len(data[0]) for row in data):
        raise ValueError('CSV rows have different column counts')
    page=['<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">'
          '<meta name="viewport" content="width=device-width,initial-scale=1">'
          '<title>'+escape(origin)+'</title><style>body{font:16px system-ui;background:#161824;color:#e8e9f4;'
          'max-width:80rem;margin:auto;padding:1.25rem}section{overflow:auto}table{border-collapse:collapse;width:100%}'
          'th,td{padding:.5rem;text-align:left;border-bottom:1px solid #5e6682;white-space:pre-wrap}'
          'th{background:#292c42;color:#e7edff}h1{overflow-wrap:anywhere}</style></head><body>'
          '<h1>'+escape(origin)+'</h1><p>'+str(len(data)-1)+' data rows</p><section><table><thead><tr>']
    for value in data[0]:
        page.append('<th scope="col">'+escape(value)+'</th>')
    page.append('</tr></thead><tbody>')
    for row in data[1:]:
        page.append('<tr>'+''.join('<td>'+escape(value)+'</td>' for value in row)+'</tr>')
    page.append('</tbody></table></section></body></html>')
    html=''.join(page)
    checker=CheckTable()
    checker.feed(html)
    if checker.bad or checker.rows!=data:
        raise ValueError('Static report verification did not preserve the source CSV cells')
    return html.encode('utf-8'),len(data)-1


class WebReportWorker:
    def __init__(self,store,project,chat,root):
        self.store,self.project,self.chat,self.root=store,project,chat,Path(root).resolve(strict=True)
        self.pool=ThreadPoolExecutor(max_workers=1,thread_name_prefix='cobble-web-report')

    def enqueue(self,question,*,bundle_parent=None):
        match=REQUEST.fullmatch(question.strip())
        if not match:
            return None
        source=self.root/match[1]
        target=self.root/(source.stem+'-report.html')
        if not source.is_file() or source.is_symlink():
            return 'I did not queue a report. Choose a real CSV file in the selected workspace.'
        if target.exists() or target.is_symlink():
            return 'I did not overwrite the existing local HTML report.'
        key=self.store.register_work(self.project,self.chat,question,1,bundle_parent=bundle_parent)
        self.pool.submit(self.build,key,source,target)
        return Submitted(f'Job #{key} will build a local static HTML report. It will not publish a website.',key)

    def build(self,key,source,target):
        lease=self.store.claim_work(key)
        if not lease:
            return
        temp=None
        saved=0
        try:
            if source.is_symlink() or not source.resolve(strict=True).is_relative_to(self.root):
                raise ValueError('Report source moved outside the selected project')
            with source.open('rb') as f:
                data=f.read(2*1024*1024+1)
            if len(data)>2*1024*1024:
                raise ValueError('Split very large CSVs before building this report')
            html,total=report(data,source.name)
            with NamedTemporaryFile(prefix='.cobble-report-',suffix='.html',dir=self.root,delete=False) as f:
                temp=Path(f.name)
                f.write(html)
            if not self.store.heartbeat(key,lease):
                return
            if not self.store.publish_work(key,lease,lambda:os.link(temp,target)):
                return
            if sha256(target.read_bytes()).digest()!=sha256(html).digest():
                raise ValueError('Saved HTML does not match the checked report')
            saved=1
            self.store.progress(key,'running','waiting_verification',
                 f'Local HTML report saved and structurally checked against {total} source data rows.',saved,lease=lease)
            self.store.progress(key,'waiting_verification','complete',
                 f'Local HTML report saved and structurally checked against {total} source data rows. Nothing was published.',saved)
        except Exception as error:
            try:
                self.store.progress(key,'running','failed',str(error)[:260],saved,lease=lease)
            except RuntimeError:
                pass
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)

    def close(self):
        self.pool.shutdown(wait=False)
