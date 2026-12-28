"""Structure-aware local translation of selected documents, not source-code editing.

The existing passage translator performs inference. This module only extracts
explicit text slots, preserves the container, and publishes a new draft after
every slot is complete. No uploaded bytes are executed or sent off device.
"""
from __future__ import annotations
import csv,hashlib,io,json,posixpath,re,zipfile
from collections import Counter
from pathlib import Path, PurePosixPath
from uuid import uuid4
from xml.dom import minidom, Node
from .book_translation import requested,target_language,_translate_fragment,_fragments,_owned_dir,_check
from .book_formats import MAX_BOOK_BYTES,MAX_BOOK_CHARS
from .source_security import linked

STRUCTURED=frozenset(('.csv','.json','.xml','.srt'))
CONTAINERS=frozenset(('.md','.docx','.epub','.pdf'))
PRESERVE=re.compile(r'\b(?:same format|preserv(?:e|ing) (?:the |its |original )?(?:format|formatting|structure|styles?|layout)|retain (?:the |its )?(?:format|structure)|keep (?:the |its )?(?:format|structure|formatting))\b',re.I)
PLACEHOLDER=re.compile(r'\{\{[^{}]+\}\}|\{[^{}]+\}|%\([A-Za-z0-9_]+\)[sdif]|%[sdif]|\$\{[^{}]+\}|https?://[^\s<>]+|[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}|\x60+[^\x60]+\x60+')
NS_W='http://schemas.openxmlformats.org/wordprocessingml/2006/main'
NS_DC='http://purl.org/dc/elements/1.1/'
NS_XML='http://www.w3.org/XML/1998/namespace'
NO_TRANSLATE=frozenset(('script','style','svg','math','code','pre','object','iframe'))

def intent(question,paths):
    if len(paths)!=1 or not requested(question):return False
    ext=Path(paths[0]).suffix.lower()
    return ext in STRUCTURED or (ext in CONTAINERS and PRESERVE.search(question) is not None)

def _read(path):
    from .action_guards import confirm_open_file
    if linked(path):raise ValueError('Select a regular local document')
    before=path.stat()
    if not 0<before.st_size<=MAX_BOOK_BYTES:raise ValueError('Document is empty or exceeds local extraction budget')
    with path.open('rb') as f:
        handle=confirm_open_file(path,f,before)
        data=f.read(before.st_size+1)
        confirm_open_file(path,f,before,expected=handle)
    if len(data)!=before.st_size:raise ValueError('Document changed while reading')
    return data

def _text(raw):
    value=raw.decode('utf-8-sig')
    if '\0' in value:raise ValueError('Unexpected binary content')
    return value

def _xml(raw):
    s=_text(raw)
    if re.search(r'<!\s*(DOCTYPE|ENTITY)\b',s,re.I):raise ValueError('XML external entities and DTDs are unsupported')
    return minidom.parseString(s)

def _xml_bytes(doc):return doc.toxml(encoding='utf-8')

def _walk_text(node,change,locator='',blocked=False):
    if node.nodeType==Node.ELEMENT_NODE:
        if node.localName in NO_TRANSLATE or node.getAttribute('translate').casefold()=='no':blocked=True
        locator=locator+'/'+node.tagName
    if blocked:return
    if node.nodeType in (Node.TEXT_NODE,Node.CDATA_SECTION_NODE):
        if node.data.strip():node.data=change(node.data,locator)
        return
    for c in node.childNodes:_walk_text(c,change,locator,blocked)

def _json(raw,change):
    from .structured_source import strict_json
    def walk(v,loc):
        if isinstance(v,str):return change(v,loc)
        if isinstance(v,list):return [walk(x,loc+'/'+str(i)) for i,x in enumerate(v)]
        if isinstance(v,dict):return {k:walk(x,loc+'/'+k) for k,x in v.items()}
        return v
    return (json.dumps(walk(strict_json(_text(raw)),'json'),ensure_ascii=False,indent=2)+'\n').encode('utf8')

def _csv(raw,change,question):
    s=_text(raw);stream=io.StringIO(s,newline='')
    try:dialect=csv.Sniffer().sniff(s[:8192],delimiters=',;\t')
    except csv.Error:dialect=csv.excel
    rows=list(csv.reader(stream,dialect));out=io.StringIO(newline='')
    if not rows or len(set(rows[0]))!=len(rows[0]) or any(len(row)!=len(rows[0]) for row in rows):raise ValueError('CSV needs an unambiguous header and consistent rows')
    headers=rows[0]
    match=re.search(r'\b(?:only|just) (?:the )?["\']?([\w -]+?)["\']? column\b',question,re.I)
    if match:
        selected=[i for i,h in enumerate(headers) if h.casefold()==match[1].strip().casefold()]
        if len(selected)!=1:raise ValueError('Requested column does not match a unique header')
    else:
        # Preserve IDs, numbers and header names by default. Only explicitly
        # human-facing textual cells are candidates for translation.
        selected=[i for i,h in enumerate(headers) if not re.search(r'(^|[_ -])(?:id|sku|code|url|uri|price|date|time|quantity|count|isbn)(?:$|[_ -])',h,re.I)]
    writer=csv.writer(out,dialect);writer.writerow(headers)
    for r,row in enumerate(rows[1:],2):
        writer.writerow([change(v,f'row {r}, {headers[i]}') if i in selected else v for i,v in enumerate(row)])
    return out.getvalue().encode('utf8')

def _srt(raw,change):
    s=_text(raw);out=[]
    pattern=r'(\d+\r?\n\d{2}:\d{2}:\d{2},\d{3} --> \d{2}:\d{2}:\d{2},\d{3}[^\r\n]*\r?\n)([\s\S]*?)(\r?\n\r?\n|\r?\n?\Z)'
    pos=0
    for m in re.finditer(pattern,s):
        if m.start()!=pos:raise ValueError('Unrecognised or damaged subtitle cues')
        # Keep timing and cue identifiers byte-for-byte. Keep embedded tags
        # untouched by handling marked-up visible spans individually.
        content=re.split(r'(</?[^>\r\n]+>)',m[2])
        out.append(m[1]+''.join(part if i%2 else change(part,'subtitle '+m[1].splitlines()[0]) for i,part in enumerate(content))+m[3]);pos=m.end()
    if not out or pos!=len(s):raise ValueError('Incomplete SRT')
    return ''.join(out).encode('utf8')

def _markdown(raw,change):
    s=_text(raw);out=[];fence=None;frontmatter=False
    for i,line in enumerate(s.splitlines(keepends=True),1):
        if i==1 and line.strip()=='---':frontmatter=True;out.append(line);continue
        if frontmatter:
            out.append(line)
            if line.strip() in ('---','...'):frontmatter=False
            continue
        m=re.match(r'^\s*(```+|~~~+)',line)
        if m:
            char=m[1][0]
            if fence is None:fence=char
            elif fence==char:fence=None
            out.append(line);continue
        if fence or line.startswith(('    ','\t')) or re.match(r'^\s*(?:---+|\*\*\*+|\|?\s*:?-{3,})\s*(?:\r?\n)?$',line):out.append(line);continue
        m=re.match(r'^(\s*(?:(?:#{1,6}|>|[-+*]|\d+[.)])\s+)?)(.*?)(\r?\n|$)',line)
        if not m:raise ValueError('Unrecognised Markdown line')
        # Preserve actual markup tokens around text and link destinations.
        parts=re.split(r'(``+[^`]+``+|`[^`]+`|!?(?=\[)\[|\]\([^\r\n)]*\)|\*\*|__|\*|_|~~|<[^>]+>)',m[2])
        converted=''.join(part if j%2 else change(part,f'Markdown line {i}') for j,part in enumerate(parts))
        out.append(m[1]+converted+m[3])
    if fence or frontmatter:raise ValueError('Unclosed fenced code block or front matter')
    return ''.join(out).encode('utf8')

def _safe_archive(raw):
    src=zipfile.ZipFile(io.BytesIO(raw));entries=src.infolist()
    if len(entries)>8000 or len({x.filename for x in entries})!=len(entries):raise ValueError('Ambiguous package members')
    total=0
    for e in entries:
        p=PurePosixPath(e.filename)
        if p.is_absolute() or '..' in p.parts or '\\' in e.filename or e.flag_bits&1 or (e.external_attr>>16)&0o170000==0o120000:
            raise ValueError('Unsafe or encrypted package member')
        if re.search(r'(?:^|/)(?:vbaProject\.bin|activeX|embeddings)(?:/|$)',e.filename,re.I):raise ValueError('Active embedded content requires separate handling')
        total+=e.file_size
        if total>MAX_BOOK_CHARS*8:raise ValueError('Package expansion budget exceeded')
    return src

def _package(raw,change,extension,language):
    output=io.BytesIO()
    with _safe_archive(raw) as src,zipfile.ZipFile(output,'w') as dst:
        names=set(src.namelist())
        updates={}
        if extension=='.docx':
            if 'word/document.xml' not in names:raise ValueError('Missing Word document')
            parts=[n for n in src.namelist() if re.fullmatch(r'word/(?:document|header\d+|footer\d+|footnotes|endnotes)\.xml',n)]
            for p in parts:
                doc=_xml(src.read(p))
                # Preserve each original styled run, table cell and paragraph.
                # Adjacent independently styled runs remain separate text slots.
                for i,t in enumerate(doc.getElementsByTagNameNS(NS_W,'t'),1):
                    _walk_text(t,change,f'{p}, text run {i}')
                updates[p]=_xml_bytes(doc)
        else:
            if src.read('mimetype')!=b'application/epub+zip' or 'META-INF/container.xml' not in names:
                raise ValueError('Invalid EPUB package')
            if 'META-INF/encryption.xml' in names:raise ValueError('Encrypted EPUB is unsupported')
            from .book_formats import _relative
            from .translation_multilingual import CODES
            code=CODES.get(language)
            if not code:raise ValueError('EPUB output requires an explicit supported language tag')
            box=_xml(src.read('META-INF/container.xml'))
            roots=box.getElementsByTagNameNS('*','rootfile')
            if len(roots)!=1:raise ValueError('Expected one EPUB rootfile')
            opf=_relative('',roots[0].getAttribute('full-path'))
            doc=_xml(src.read(opf))
            for title in doc.getElementsByTagNameNS(NS_DC,'title'):_walk_text(title,change,'EPUB title')
            for lang in doc.getElementsByTagNameNS(NS_DC,'language'):
                for child in list(lang.childNodes):lang.removeChild(child)
                lang.appendChild(doc.createTextNode(code))
            updates[opf]=_xml_bytes(doc)
            manifest=doc.getElementsByTagNameNS('*','item')
            if not manifest:raise ValueError('Missing EPUB manifest')
            for item in manifest:
                if item.getAttribute('media-type')!='application/xhtml+xml':continue
                path=_relative(posixpath.dirname(opf),item.getAttribute('href'))
                chapter=_xml(src.read(path));root=chapter.documentElement
                if root.localName!='html':raise ValueError('Invalid EPUB XHTML chapter')
                root.setAttribute('lang',code);root.setAttributeNS(NS_XML,'xml:lang',code)
                for heading in root.getElementsByTagNameNS('*','title'):_walk_text(heading,change,path+' title')
                for body in root.getElementsByTagNameNS('*','body'):_walk_text(body,change,path)
                updates[path]=_xml_bytes(chapter)
        for info in src.infolist():
            dst.writestr(info,updates.get(info.filename,src.read(info)))
    return output.getvalue()

def transform(raw,extension,change,question,language):
    if extension=='.json':return _json(raw,change)
    if extension=='.csv':return _csv(raw,change,question)
    if extension=='.xml':
        doc=_xml(raw);_walk_text(doc.documentElement,change,'XML');return _xml_bytes(doc)
    if extension=='.srt':return _srt(raw,change)
    if extension=='.md':return _markdown(raw,change)
    if extension in ('.docx','.epub'):return _package(raw,change,extension,language)
    if extension=='.pdf':
        from .document_pdf_layout import isolated_inspect,translate_pages
        return translate_pages(isolated_inspect(raw),change)
    raise ValueError('No same-format document translator for this file')

def _short_document_context(raw,extension,question,language,cancelled,*,pdf_pages=None):
    """Gather actual translatable slots only; abstain on longer/mixed documents."""
    if extension=='.pdf' and pdf_pages is None:
        return None  # PDF extraction is performed once by run_turn.
    slots=[];size=0
    def collect(value,locator):
        nonlocal size
        _check(cancelled)
        if isinstance(value,str):
            body=value.strip()
            if body and any(c.isalpha() for c in body) and not PLACEHOLDER.fullmatch(body):
                size+=len(body)+1
                if size<=420:slots.append(body)
        return value
    if extension=='.pdf':
        for page in pdf_pages:
            for row in page['rows']:
                collect(row['source'],'PDF language context')
    else:transform(raw,extension,collect,question,language)
    return '\n'.join(slots) if 0<size<=420 else None


def _epub_title_location(locator):
    return (locator.startswith('EPUB title/') or ' title/' in locator
            or bool(re.search(r'/(?:h[1-6])(?:/|$)',locator))
            or bool(re.search(r'/nav/.*?/a(?:/|$)',locator)))

def _epub_title_contexts(raw,question,language,cancelled):
    # Use only the actual XHTML chapter title/headings and visible prose. A
    # unique exact heading shared by metadata/navigation/chapter can be
    # translated consistently; conflicting chapter contexts stay independent.
    titles={};prose={}
    def collect(value,locator):
        _check(cancelled)
        # Package members include directories; locator begins with full XHTML path.
        m=re.match(r'^(.*?\.xhtml)(?: title)?/',locator,re.I)
        if not m:return value
        path=m[1];body=value.strip()
        if not body:return value
        if ' title/' in locator or re.search(r'/h[1-6](?:/|$)',locator):
            titles.setdefault(body,set()).add(path)
        elif '/body/' in locator and '/nav/' not in locator:
            rows=prose.setdefault(path,[])
            if sum(len(x)+1 for x in rows)<390:rows.append(body)
        return value
    transform(raw,'.epub',collect,question,language)
    contexts={}
    for title,paths in titles.items():
        if len(paths)!=1 or len(title)>100:continue
        sentences=prose.get(next(iter(paths)),[])
        if not sentences:continue
        context=title+'\n'+'\n'.join(sentences)
        contexts[title]=context[:420]
    return contexts

def run_turn(db,client,chat,question,paths,cancelled,stage):
    # Local output only, never replace the source. Model exchanges use stable
    # source/slot keys so interrupted work can resume without repeating inference.
    if not intent(question,paths):raise ValueError('Explicit structured translation request required')
    path=Path(paths[0]).absolute()
    language=target_language(question);raw=_read(path)
    extension=path.suffix.lower()
    pdf_pages=None
    if extension=='.pdf':
        from .document_pdf_layout import isolated_inspect,translate_pages
        _check(cancelled)
        pdf_pages=isolated_inspect(raw)
    source_context=_short_document_context(raw,extension,question,language,cancelled,pdf_pages=pdf_pages)
    title_contexts=_epub_title_contexts(raw,question,language,cancelled) if extension=='.epub' else {}
    title_drafts={}
    key=hashlib.sha256(json.dumps([chat,path.name,hashlib.sha256(raw).hexdigest(),language,question],ensure_ascii=True).encode()).hexdigest()[:24]
    issues=[];count=0;seen_chars=0
    def change(value,locator):
        nonlocal count,seen_chars
        _check(cancelled)
        if not isinstance(value,str) or not any(c.isalpha() for c in value):return value
        head=value[:len(value)-len(value.lstrip())];tail=value[len(value.rstrip()):]
        body=value.strip()
        if PLACEHOLDER.fullmatch(body):return value
        count+=1;seen_chars+=len(body)
        if seen_chars>MAX_BOOK_CHARS:raise ValueError('Document text exceeds the local translation budget')
        stage(f'Translating {path.name}: text slot {count:,}')
        title_context=title_contexts.get(body) if _epub_title_location(locator) and extension=='.epub' else None
        if title_context and body in title_drafts:return head+title_drafts[body]+tail
        pieces=[]
        previous_issues=len(issues)
        for start,end,fragment in _fragments(body):
            status,draft,note=_translate_fragment(client,f'doc-{key}-{count}-{start}',language,locator,fragment,cancelled,source_context=title_context or source_context)
            if status!='draft' or not draft.strip() or Counter(PLACEHOLDER.findall(fragment))!=Counter(PLACEHOLDER.findall(draft)):
                issues.append((locator,status,note))
                pieces.append(fragment)
            else:
                # Preserve whitespace between fragments instead of merging words.
                pieces.append(draft.strip()+fragment[len(fragment.rstrip()):])
        result=''.join(pieces)
        if title_context and len(issues)==previous_issues:title_drafts[body]=result
        return head+result+tail
    translated=translate_pages(pdf_pages,change) if pdf_pages is not None else transform(raw,extension,change,question,language)
    _check(cancelled)
    if _read(path)!=raw:raise ValueError('Document changed during translation; no output saved')
    if not count:raise ValueError('No translatable text found')
    if issues:
        return f'No complete same-format draft was published: {len(issues)} uncertain, untranslated or structurally altered text slots. Original unchanged. Completed model exchanges are retained; review: '+ '; '.join(f'{a}: {b} ({c})' for a,b,c in issues[:10])
    directory=_owned_dir(Path(db).parent,'document-translation-drafts')
    dest=directory/(path.stem[:80]+'-translated-'+uuid4().hex+path.suffix.lower())
    # New file only. A local draft is not independently verified.
    temp=directory/('.'+uuid4().hex+'.tmp')
    try:
        with temp.open('xb') as f:f.write(translated)
        _check(cancelled)
        if dest.exists():raise ValueError('Unexpected output collision')
        temp.rename(dest)
    finally:temp.unlink(missing_ok=True)
    return f'Local same-format translation draft ({language}): {dest}\nTranslated {count:,} text slots. Source unchanged. Machine translation, not independently verified.'

