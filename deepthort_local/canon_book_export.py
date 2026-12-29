"""Source-bound EPUB and editable Word editions of an assembled canon volume.

The publisher metadata is explicitly reviewed. No wording changes, automatic
ISBN assignment, distribution, upload, print-ready or literary-quality claim.
"""
from __future__ import annotations
from datetime import datetime,timezone
import hashlib,io,json,re,uuid,zipfile
from pathlib import Path
from xml.sax.saxutils import escape,quoteattr
import xml.etree.ElementTree as ET
from . import typed_project_tool as guard,canon_series_plan as series,long_form_writing as writing,word_document
from .book_formats import extracted_rows
from .action_guards import snapshot_file

MAX_TEXT=1200000
EXTRA=('manuscript','.txt')
FORMATS=('.epub','.docx')
def checked(s):
    if not isinstance(s,dict) or set(s)!={'series_plan','manuscript','author','language','page_size'}:
        raise ValueError('Expected exact volume plan, manuscript, reviewed author, language and page size')
    for name in ('series_plan','manuscript'):writing.literal(s[name],300)
    writing.literal(s['author'],200)
    if not isinstance(s['language'],str) or not re.fullmatch(r'[A-Za-z]{2,8}(?:-[A-Za-z0-9]{1,8}){0,5}',s['language']):
        raise ValueError('Expected an explicit language tag such as en or en-AU')
    if s['page_size'] not in word_document.PAGES:raise ValueError('Select A4 or Letter for editable Word layout')
    return s

def paths(root,s,exclude):
    root=Path(root).resolve(strict=True)
    return [guard.path_for(root,s['manuscript'],exclude,{'.txt'},exists=True),
            guard.path_for(root,s['series_plan'],exclude,{'.json'},exists=True)]

def source_sections(raw_plan,raw_text):
    plan=series.checked(guard.inspect_spec(raw_plan,series.checked))
    text=raw_text.decode('utf-8')
    if len(text)>MAX_TEXT+30000:raise ValueError('Volume text exceeds source bound')
    lines=text.splitlines()
    if len(lines)<4 or lines[:2]!=[plan['title'],'']:raise ValueError('Manuscript title or structure differs from selected plan')
    outline=[];drafts={};heads=[]
    for i,c in enumerate(plan['chapters'],1):
        heading=f"{i} {c['heading']}"
        matches=[j for j,line in enumerate(lines) if line==heading]
        if len(matches)!=1:raise ValueError('Missing or ambiguous manuscript chapter heading')
        heads.append(matches[0]);outline.append(dict(id=c['id'],heading=c['heading'],level=1,min_words=c['min_words']))
    if heads[0]!=2 or heads!=sorted(heads):raise ValueError('Manuscript chapter order changed')
    for i,entry in enumerate(outline):
        block=lines[heads[i]:(heads[i+1] if i+1<len(heads) else len(lines))]
        if len(block)<4 or len(block)%2 or any(block[k] for k in range(1,len(block),2)):
            raise ValueError('Manuscript chapter paragraph boundaries changed')
        drafts[entry['id']]=block[2::2]
    assembled=dict(title=plan['title'],outline=outline,drafts=drafts)
    writing.checked_volume(assembled);again,receipts=writing.assemble(assembled)
    if again!=raw_text:raise ValueError('Source volume cannot be reopened byte-for-byte')
    chapters=[(f"{i} {entry['heading']}",drafts[entry['id']]) for i,entry in enumerate(outline,1)]
    return plan['title'],chapters,receipts

def expected_rows(title,chapters,author):
    return [title,author]+[value for heading,paras in chapters for value in [heading,*paras]]

def render_epub(title,chapters,s,raw_text):
    author=s['author'];lang=s['language'];esc=escape;attr=quoteattr
    uid='urn:uuid:'+str(uuid.uuid5(uuid.NAMESPACE_URL,'cobble-manuscript-sha256:'+hashlib.sha256(raw_text).hexdigest()))
    stamp=datetime.now(timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
    css='body { margin: 5%; font-family: serif; line-height: 1.45; } h1 { font-size: 1.6em; } p { margin: .75em 0; }'
    def page(heading,body):
        return ('<?xml version="1.0" encoding="UTF-8"?>\n'
            '<html xmlns="http://www.w3.org/1999/xhtml" xmlns:epub="http://www.idpf.org/2007/ops" lang='+attr(lang)+' xml:lang='+attr(lang)+
            '><head><title>'+esc(heading)+'</title><link rel="stylesheet" type="text/css" href="style.css"/></head><body>'+body+'</body></html>')
    parts={'META-INF/container.xml':'<?xml version="1.0" encoding="UTF-8"?><container version="1.0" xmlns="urn:oasis:names:tc:opendocument:xmlns:container"><rootfiles><rootfile full-path="EPUB/package.opf" media-type="application/oebps-package+xml"/></rootfiles></container>',
           'EPUB/style.css':css,'EPUB/title.xhtml':page(title,'<h1>'+esc(title)+'</h1><p>'+esc(author)+'</p>')}
    manifest=['<item id="nav" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/>',
              '<item id="style" href="style.css" media-type="text/css"/>','<item id="title" href="title.xhtml" media-type="application/xhtml+xml"/>']
    spine=['<itemref idref="title"/>'];nav=['<li><a href="title.xhtml">'+esc(title)+'</a></li>']
    for i,(head,paras) in enumerate(chapters,1):
        id=f'chapter-{i:03}';href=id+'.xhtml'
        parts['EPUB/'+href]=page(head,'<h1>'+esc(head)+'</h1>'+''.join('<p>'+esc(p)+'</p>' for p in paras))
        manifest.append('<item id="'+id+'" href="'+href+'" media-type="application/xhtml+xml"/>')
        spine.append('<itemref idref="'+id+'"/>');nav.append('<li><a href="'+href+'">'+esc(head)+'</a></li>')
    parts['EPUB/nav.xhtml']=page('Contents','<nav epub:type="toc" id="toc"><h1>Contents</h1><ol>'+''.join(nav)+'</ol></nav>')
    parts['EPUB/package.opf']=('<?xml version="1.0" encoding="UTF-8"?><package xmlns="http://www.idpf.org/2007/opf" version="3.0" unique-identifier="pub-id" xml:lang='+attr(lang)+'><metadata xmlns:dc="http://purl.org/dc/elements/1.1/">'
        '<dc:identifier id="pub-id">'+esc(uid)+'</dc:identifier><dc:title>'+esc(title)+'</dc:title><dc:creator>'+esc(author)+'</dc:creator><dc:language>'+esc(lang)+'</dc:language><meta property="dcterms:modified">'+stamp+'</meta></metadata><manifest>'+''.join(manifest)+'</manifest><spine>'+''.join(spine)+'</spine></package>')
    stream=io.BytesIO()
    with zipfile.ZipFile(stream,'w',compression=zipfile.ZIP_DEFLATED) as z:
        z.writestr('mimetype','application/epub+zip',compress_type=zipfile.ZIP_STORED)
        for name,data in parts.items():z.writestr(name,data.encode('utf-8'))
    payload=stream.getvalue()
    with zipfile.ZipFile(io.BytesIO(payload)) as z:
        if z.testzip() is not None or z.namelist()[0]!='mimetype' or z.getinfo('mimetype').compress_type!=zipfile.ZIP_STORED or z.read('mimetype')!=b'application/epub+zip':
            raise ValueError('Invalid local EPUB container')
        opf=ET.fromstring(z.read('EPUB/package.opf'));navigation=ET.fromstring(z.read('EPUB/nav.xhtml'))
        order=[node.get('idref') for node in opf.findall('./{*}spine/{*}itemref')]
        hrefs=[node.get('href') for node in navigation.findall('.//{*}nav/{*}ol/{*}li/{*}a')]
        if order!=['title']+[f'chapter-{i:03}' for i in range(1,len(chapters)+1)] or hrefs!=[x+'.xhtml' for x in order]:
            raise ValueError('EPUB chapter navigation and spine differ')
    return payload

def render(title,chapters,s,raw_text,suffix):
    if suffix=='.epub':data=render_epub(title,chapters,s,raw_text)
    elif suffix=='.docx':
        blocks=[block for heading,paras in chapters for block in
                [dict(type='heading',level=1,text=heading),*[dict(type='paragraph',text=p) for p in paras]]]
        # Exact already-bounded source-derived blocks, not arbitrary model
        # blocks. Reuse existing native Word layout and structural validator.
        data,_=word_document.render(dict(title=title,subtitle=s['author'],theme='graphite',page_size=s['page_size'],blocks=blocks))
    else:raise ValueError('Unsupported reviewed book edition')
    actual=[text for _,text in extracted_rows(data,suffix)]
    if actual!=expected_rows(title,chapters,s['author']):raise ValueError('Edition round-trip changed source prose or reading order')
    return data

def review(root,source,output,exclude,*,suffix):
    plan,s=guard.review(root,source,output,exclude,schema='cobble-canon-book-export-'+suffix[1:]+'-v1',checked=checked,output_suffix=suffix,extra=EXTRA)
    plan['guards'].append(snapshot_file(paths(Path(plan['root']),s,plan['exclude'])[1]))
    _,_,title,chapters,receipts,raw=validate(root,plan,suffix=suffix)
    render(title,chapters,s,raw,suffix)
    return plan,dict(s,title=title,chapters=len(chapters),words=sum(x['words'] for x in receipts),scope='Exact local manuscript edition, no publishing or print-ready claim.')

def validate(root,plan,*,suffix):
    if not isinstance(plan,dict) or not isinstance(plan.get('guards'),list) or len(plan['guards'])!=3:
        raise ValueError('Missing reviewed edition input guards')
    s,dst,manuscript=guard.validate(root,dict(plan,guards=plan['guards'][:2]),schema='cobble-canon-book-export-'+suffix[1:]+'-v1',checked=checked,output_suffix=suffix,extra=EXTRA)
    p=paths(Path(plan['root']),s,plan['exclude'])[1]
    if snapshot_file(p)!=plan['guards'][2]:raise ValueError('Reviewed volume plan changed')
    raw=guard.exact(manuscript,plan['guards'][1],guard.MAX_INPUT)
    title,chapters,receipts=source_sections(guard.exact(p,plan['guards'][2],guard.MAX_SPEC),raw)
    return s,dst,title,chapters,receipts,raw

def execute(root,plan,*,suffix):
    s,dst,title,chapters,sections,raw=validate(root,plan,suffix=suffix)
    data=render(title,chapters,s,raw,suffix)
    digest=guard.publish(data,dst,lambda:validate(root,plan,suffix=suffix))
    return dict(status='canon_edition_exported',output=plan['output'],format=suffix[1:],sha256=digest,
        source_sha256=hashlib.sha256(raw).hexdigest(),chapters=len(chapters),words=sum(x['words'] for x in sections),
        source_text_verified=True,reading_order_verified=True,source_claims_reverified=False,print_layout_verified=False,
        literary_quality_verified=False,published=False)
