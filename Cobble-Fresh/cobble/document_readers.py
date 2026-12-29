"""Scoped local document readers; encrypted and scan-only text is not invented."""
from io import BytesIO
import posixpath
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryFile
from urllib.parse import unquote, urlsplit
from xml.etree import ElementTree as ET
from zipfile import ZipFile, BadZipFile
from html.parser import HTMLParser

MAX_TEXT=12_000_000
MAX_MEMBER=16*1024*1024
TEXT={'.txt','.md','.rst'}
SUPPORTED=TEXT|{'.docx','.epub','.pdf'}


def xml(payload):
    if re.search(rb'<!\s*(?:DOCTYPE|ENTITY)',payload,re.I):
        raise ValueError('External XML declarations are not supported')
    try:
        return ET.fromstring(payload)
    except ET.ParseError as error:
        raise ValueError(f'Invalid document XML: {error}') from error


def entry(archive, name):
    if not name or name.startswith('/') or '..' in name.split('/') or '\\' in name:
        raise ValueError('Document entry is not relative to the archive')
    try:
        item=archive.getinfo(name)
    except KeyError as error:
        raise ValueError('A declared document entry is missing') from error
    if item.flag_bits&1 or item.file_size>MAX_MEMBER:
        raise ValueError('Encrypted or oversized embedded document entry')
    with archive.open(item) as handle:
        data=handle.read(MAX_MEMBER+1)
    if len(data)>MAX_MEMBER:
        raise ValueError('Embedded document entry exceeds text extraction limits')
    return data


def docx(archive):
    base='{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
    doc=xml(entry(archive,'word/document.xml'))
    paragraphs=[]
    for node in doc.iter(base+'p'):
        line=''.join(child.text or '' for child in node.iter(base+'t')).strip()
        if not line:
            continue
        style=node.find(base+'pPr/'+base+'pStyle')
        selected=style.get(base+'val','').lower() if style is not None else ''
        heading=re.fullmatch('heading([1-6])',selected)
        paragraphs.append(('#'*int(heading[1])+' ' if heading else '')+line)
    return '\n\n'.join(paragraphs)


class BookText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.output=[]
        self.hidden=0

    def handle_starttag(self,tag,attrs):
        if tag in ('script','style','head'):
            self.hidden+=1
        elif not self.hidden and re.fullmatch(r'h[1-6]',tag):
            self.output.append('\n'+'#'*int(tag[1])+' ')
        elif not self.hidden and tag in ('p','li','br','blockquote','div'):
            self.output.append('\n')

    def handle_endtag(self,tag):
        if tag in ('script','style','head'):
            self.hidden=max(0,self.hidden-1)
        elif not self.hidden and (tag in ('p','li','div') or re.fullmatch(r'h[1-6]',tag)):
            self.output.append('\n')

    def handle_data(self,text):
        if not self.hidden:
            self.output.append(text)


def epub(archive):
    if 'META-INF/encryption.xml' in archive.namelist():
        raise ValueError('Encrypted EPUB documents are not supported by this reader')
    package=xml(entry(archive,'META-INF/container.xml')).find('.//{*}rootfile')
    if package is None:
        raise ValueError('EPUB package manifest missing')
    name=package.get('full-path','')
    manifest=xml(entry(archive,name))
    relative=posixpath.dirname(name)
    resources={n.get('id'):n.get('href') for n in manifest.findall('./{*}manifest/{*}item')
               if n.get('media-type') in ('application/xhtml+xml','text/html')}
    fragments=[]
    total=0
    for item in manifest.findall('./{*}spine/{*}itemref'):
        href=resources.get(item.get('idref'))
        if not href:
            continue
        uri=urlsplit(href)
        if uri.scheme or uri.netloc or uri.path.startswith('/'):
            raise ValueError('EPUB chapters must refer to embedded document content')
        path=posixpath.normpath(posixpath.join(relative,unquote(uri.path)))
        chapter=entry(archive,path).decode('utf-8','strict')
        parser=BookText()
        parser.feed(chapter)
        fragment=''.join(parser.output)
        total+=len(fragment)
        if total>MAX_TEXT:
            raise ValueError('Extracted EPUB text exceeds the document limit')
        fragments.append(fragment)
    return '\n\n'.join(fragments)


def builtin_pdf(data):
    from pypdf import PdfReader
    from pypdf.errors import PyPdfError
    output=[]
    total=0
    try:
        with PdfReader(BytesIO(data)) as reader:
            if reader.is_encrypted:
                raise ValueError('Encrypted local PDFs are not supported')
            if len(reader.pages)>1500:
                raise ValueError('PDF is above the current 1,500-page extraction boundary; split explicitly')
            for number,page in enumerate(reader.pages,1):
                content=page.get_contents()
                if content is not None and len(content.get_data())>MAX_MEMBER:
                    raise ValueError('A PDF page exceeds the local text extraction budget')
                text=page.extract_text()
                if not text or not text.strip():
                    continue
                fragment=f'## PDF page {number}\n{text}'
                total+=len(fragment)+2
                if total>MAX_TEXT:
                    raise ValueError('Extracted PDF text exceeds the document limit')
                output.append(fragment)
    except (PyPdfError,RecursionError) as error:
        raise ValueError('PDF could not be read as local text; it may be damaged or unsupported') from error
    if not output:
        raise ValueError('No searchable PDF text; scanned pages require OCR')
    return '\n\n'.join(output)


def pdf(data):
    try:
        return builtin_pdf(data)
    except ModuleNotFoundError as error:
        if error.name!='pypdf':
            raise
    tool=shutil.which('pdftotext')
    if not tool:
        raise ValueError('Configure the local PDF text extraction tool')
    pdf_info=shutil.which('pdfinfo')
    if pdf_info:
        info=subprocess.run([pdf_info,'-'],input=data,capture_output=True)
        found=re.search(rb'(?m)^Pages:\s+(\d+)\s*$',info.stdout)
        if found and int(found[1])>1500:
            raise ValueError('PDF is above the current 1,500-page extraction boundary; split explicitly')
    with TemporaryFile() as output:
        result=subprocess.run([tool,'-layout','-','-'],input=data,stdout=output,stderr=subprocess.PIPE)
        if result.returncode:
            raise ValueError('PDF could not be read as local text; it may be encrypted or invalid')
        output.seek(0)
        body=output.read(MAX_TEXT+1)
    if len(body)>MAX_TEXT:
        raise ValueError('Extracted PDF text exceeds the document limit')
    parts=body.decode('utf-8','strict').split('\f')
    fragments=[f'## PDF page {number}\n{text}' for number,text in enumerate(parts,1) if text.strip()]
    if not fragments:
        raise ValueError('No searchable PDF text; scanned pages require OCR')
    return '\n\n'.join(fragments)


def extract(data, source:Path):
    suffix=source.suffix.lower()
    if suffix in TEXT:
        result=data.decode('utf-8-sig','strict')
    elif suffix in ('.docx','.epub'):
        try:
            with ZipFile(BytesIO(data)) as archive:
                result=docx(archive) if suffix=='.docx' else epub(archive)
        except BadZipFile as error:
            raise ValueError('Invalid document container') from error
    elif suffix=='.pdf':
        result=pdf(data)
    else:
        raise ValueError('This document format is not supported')
    if len(result)>MAX_TEXT:
        raise ValueError('Extracted text exceeds the document limit')
    return result
