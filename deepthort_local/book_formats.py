"""Bounded local-only extraction for a chat-owned book collection."""
from html.parser import HTMLParser
import io
from pathlib import PurePosixPath
import posixpath
import re
from urllib.parse import unquote, urlsplit
import xml.etree.ElementTree as ET
import zipfile

SUFFIXES=frozenset({'.txt','.md','.rst','.epub','.pdf','.docx'})
MAX_BOOK_BYTES=24*1024*1024
MAX_BOOK_CHARS=12_000_000
MAX_ARCHIVE_XML=24*1024*1024
MAX_MEMBERS=8000
BLOCKS=frozenset({'p','li','blockquote','br','div','section','article','tr','h1','h2','h3','h4','h5','h6'})

class BookHTML(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.ignored=[]
        self.parts=[]
    def handle_starttag(self,tag,attrs):
        if tag in ('head','script','style','svg','math','object','iframe'):
            self.ignored.append(tag)
        elif tag in BLOCKS and not self.ignored:self.parts.append('\n')
    def handle_endtag(self,tag):
        if self.ignored and tag==self.ignored[-1]:self.ignored.pop()
        elif tag in BLOCKS and not self.ignored:self.parts.append('\n')
    def handle_data(self,data):
        if not self.ignored:self.parts.append(data)

def _xml(raw):
    source=raw.decode('utf-8-sig')
    if '\0' in source or re.search(r'<!\s*(DOCTYPE|ENTITY)',source,re.I):
        raise ValueError('XML DTD/entity declarations are not supported')
    return ET.fromstring(source)

def _member(archive, path, limit):
    info=archive.getinfo(path)
    if info.flag_bits&1 or info.file_size>limit:
        raise ValueError('Encrypted or excessively large ebook archive member')
    with archive.open(info) as handle:
        raw=handle.read(limit+1)
    if len(raw)>limit:raise ValueError('Ebook archive expansion limit reached')
    return raw

def _relative(base, raw):
    url=urlsplit(unquote(raw))
    path=url.path
    if not path or url.scheme or url.netloc or url.query or '\\' in path or path.startswith('/'):
        raise ValueError('EPUB contains a nonlocal chapter reference')
    joined=posixpath.normpath(posixpath.join(base,path))
    if joined in ('.','..') or joined.startswith('../'):
        raise ValueError('EPUB chapter reference leaves the archive')
    return joined

def _epub(archive):
    box=_xml(_member(archive,'META-INF/container.xml',256*1024))
    root=box.find('.//{*}rootfile')
    if root is None:raise ValueError('EPUB package is missing')
    package=_relative('',root.attrib['full-path'])
    opf=_xml(_member(archive,package,2*1024*1024))
    manifest={n.attrib['id']:n.attrib for n in opf.findall('./{*}manifest/{*}item')}
    spine=opf.findall('./{*}spine/{*}itemref')
    if not spine:raise ValueError('EPUB reading order is missing')
    remaining=MAX_ARCHIVE_XML
    for number,ref in enumerate(spine,1):
        item=manifest[ref.attrib['idref']]
        if item.get('media-type') not in ('application/xhtml+xml','text/html'):
            raise ValueError(f'EPUB spine item {number} is not readable local HTML')
        path=_relative(posixpath.dirname(package),item['href'])
        raw=_member(archive,path,min(2*1024*1024,remaining))
        remaining-=len(raw)
        html=BookHTML()
        html.feed(raw.decode('utf-8-sig'));html.close()
        for line,value in enumerate(''.join(html.parts).splitlines(),1):
            if value.strip():yield f'EPUB section {number} ({PurePosixPath(path).name}), line {line}',value

def extracted_rows(raw,suffix):
    """Yield physical source locators and text; never follow external references."""
    if suffix in ('.txt','.md','.rst'):
        if b'\0' in raw:raise ValueError('Expected a UTF-8 text book')
        for i,line in enumerate(raw.decode('utf-8-sig').splitlines(),1):
            if line.strip():yield f'line {i}',line
        return
    if suffix=='.pdf':
        from .pdf_knowledge import pdf_lines
        for page,line,value in pdf_lines(raw,book=True):
            yield f'page {page}, line {line}',value
        return
    if suffix not in ('.epub','.docx'):raise ValueError('Unsupported book format')
    try:
        with zipfile.ZipFile(io.BytesIO(raw)) as archive:
            names=archive.namelist()
            if len(names)>MAX_MEMBERS or len(names)!=len(set(names)):
                raise ValueError('Too many or ambiguous ebook archive members')
            if suffix=='.epub':
                yield from _epub(archive)
            else:
                document=_xml(_member(archive,'word/document.xml',MAX_ARCHIVE_XML))
                namespace='{http://schemas.openxmlformats.org/wordprocessingml/2006/main}'
                body=document.find(namespace+'body')
                if document.tag!=namespace+'document' or body is None:
                    raise ValueError('DOCX has no main document')
                for i,paragraph in enumerate(body.iter(namespace+'p'),1):
                    text=''.join(n.text or '' for n in paragraph.iter(namespace+'t'))
                    if text.strip():yield f'paragraph {i}',text
    except (KeyError,ET.ParseError,zipfile.BadZipFile,RuntimeError,NotImplementedError) as exc:
        raise ValueError(f'Damaged or unsupported {suffix[1:].upper()} book') from exc
