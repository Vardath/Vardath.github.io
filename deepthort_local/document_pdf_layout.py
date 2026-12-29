"""Text-only PDF translation layout; complex or active PDFs are refused.

Inspect in the isolated child without launching viewers or following links.
Accept only simple axis-aligned horizontal text, preserving page boundaries,
baseline coordinates and fonts. No claim about arbitrary PDF reflow.
"""
from __future__ import annotations
import io,json,math,sys
from pathlib import Path

FONTS=frozenset(('Helvetica','Helvetica-Bold','Helvetica-Oblique','Helvetica-BoldOblique','Times-Roman','Times-Bold','Times-Italic','Times-BoldItalic','Courier','Courier-Bold','Courier-Oblique','Courier-BoldOblique'))
OPS=frozenset((b'cm',b'BT',b'ET',b'Tf',b'TL',b'Tm',b'Tj',b'T*'))

def inspect_pdf(raw):
    from pypdf import PdfReader
    from pypdf.generic import ContentStream
    if not raw.startswith(b'%PDF-') or len(raw)>24*1024*1024:raise ValueError('Invalid PDF')
    reader=PdfReader(io.BytesIO(raw),strict=True)
    if reader.is_encrypted or not 1<=len(reader.pages)<=1500:raise ValueError('Unsupported PDF')
    root=reader.trailer['/Root']
    if any(k in root for k in ('/OpenAction','/AA','/AcroForm','/Names','/OCProperties')):raise ValueError('Interactive or special PDF content')
    pages=[];total=0
    for page in reader.pages:
        w,h=map(float,(page.mediabox.width,page.mediabox.height))
        if page.rotation or float(page.mediabox.left) or float(page.mediabox.bottom) or page.cropbox!=page.mediabox or not (72<=w<=5000 and 72<=h<=5000) or any(k in page for k in ('/Annots','/AA','/Group','/Thumb')):
            raise ValueError('Unsupported page geometry or content')
        res=page['/Resources']
        if any(k in res for k in ('/XObject','/Pattern','/Shading','/ExtGState')):raise ValueError('Graphics require a visual translation workflow')
        content=page.get_contents()
        if content is None:raise ValueError('Missing page content')
        for args,op in content.operations:
            if op not in OPS:raise ValueError('Non-text PDF content or unsupported text styling')
            if op==b'cm' and tuple(map(float,args))!=(1,0,0,1,0,0):raise ValueError('Nonidentity PDF transform')
        rows=[]
        def visitor(s,cm,tm,font,size):
            s=s.strip()
            if not s:return
            if any(c in s for c in '\r\n\0') or not font:raise ValueError('Complex text run')
            if tuple(map(float,cm))!=(1,0,0,1,0,0) or tuple(map(float,tm[:4]))!=(1,0,0,1):raise ValueError('Non-horizontal text')
            x,y=map(float,tm[4:]);size=float(size);name=str(font.get('/BaseFont','')).lstrip('/')
            if not all(map(math.isfinite,(x,y,size))) or not 0<x<w or not 0<y<h or not 6<=size<=100 or name not in FONTS:
                raise ValueError('Unsupported PDF font or text geometry')
            rows.append({'source':s,'x':x,'y':y,'size':size,'font':name})
        extracted=page.extract_text(visitor_text=visitor) or ''
        if [r['source'] for r in rows]!=[s.strip() for s in extracted.splitlines() if s.strip()]:
            raise ValueError('PDF text runs do not match the complete extraction')
        total+=sum(len(r['source']) for r in rows)
        if total>8*1024*1024 or len(rows)>20000:raise ValueError('PDF extraction budget exceeded')
        if len({(r['x'],r['y']) for r in rows})!=len(rows):raise ValueError('Overlapping PDF runs require visual review')
        # Distinct lines must have a little clearance, rather than flattening
        # potentially side-by-side columns or superscripts.
        for a,b in zip(rows,rows[1:]):
            if a['y']-b['y']<max(a['size'],b['size']):raise ValueError('Complex line placement requires visual review')
        pages.append({'width':w,'height':h,'rows':rows})
    if not total:raise ValueError('No text layer')
    return pages

def isolated_inspect(raw):
    import subprocess
    from .pdf_knowledge_worker import PARSER_VERSION
    exe=Path(sys.executable).absolute()
    if exe.name.casefold()=='pythonw.exe':exe=exe.with_name('python.exe')
    p=subprocess.run([str(exe),'-I',str(Path(__file__).resolve()),'--inspect'],input=raw,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                     cwd=str(Path(__file__).parent),timeout=120,check=False,shell=False)
    if p.returncode or len(p.stdout)>48*1024*1024:raise ValueError('Complex, unsupported, or unreadable PDF; no same-layout draft was produced')
    result=json.loads(p.stdout)
    if result.get('parser')!=PARSER_VERSION:raise ValueError('Unexpected PDF inspection protocol')
    return result['pages']

def translate_pages(pages,change):
    from reportlab.pdfgen.canvas import Canvas
    from reportlab.pdfbase.pdfmetrics import stringWidth
    from pypdf import PdfReader
    stream=io.BytesIO();canvas=Canvas(stream,pageCompression=1);expected=[]
    for i,page in enumerate(pages,1):
        w,h=page['width'],page['height'];canvas.setPageSize((w,h));lines=[]
        for j,row in enumerate(page['rows'],1):
            draft=change(row['source'],f'PDF page {i}, line {j}')
            if not draft.strip() or any(c in draft for c in '\r\n\0'):raise ValueError('PDF translation must fit one line')
            try:draft.encode('cp1252')
            except UnicodeEncodeError as exc:raise ValueError('This same-layout PDF draft requires a font supporting its target script') from exc
            available=w-row['x']-min(row['x'],18)
            pt=row['size'];width=stringWidth(draft,row['font'],pt)
            if width>available:pt*=available/width
            if pt<6:raise ValueError('Translated text does not fit the original page; use document reflow')
            canvas.setFont(row['font'],pt);canvas.drawString(row['x'],row['y'],draft)
            lines.append(draft)
        expected.append(lines);canvas.showPage()
    canvas.save();raw=stream.getvalue()
    reader=PdfReader(io.BytesIO(raw),strict=True)
    if len(reader.pages)!=len(pages):raise ValueError('PDF page count changed')
    for p,src,expected_lines in zip(reader.pages,pages,expected,strict=True):
        if (abs(float(p.mediabox.width)-src['width'])>.01 or abs(float(p.mediabox.height)-src['height'])>.01
            or [s.strip() for s in (p.extract_text() or '').splitlines() if s.strip()]!=[s.strip() for s in expected_lines]):
            raise ValueError('PDF geometry or translated text verification failed')
    return raw

if __name__=='__main__':
    try:
        if sys.argv[1:]!=['--inspect']:raise ValueError('Invalid PDF task')
        sys.path.insert(0,str(Path(__file__).resolve().parent.parent))
        from deepthort_local.pdf_knowledge_worker import PARSER_VERSION
        from pypdf import __version__
        if __version__!=PARSER_VERSION:raise ValueError('Unexpected parser runtime')
        if sys.platform!='win32':
            import resource
            resource.setrlimit(resource.RLIMIT_AS,(768*1024*1024,)*2)
            resource.setrlimit(resource.RLIMIT_CPU,(100,)*2)
        raw=sys.stdin.buffer.read(24*1024*1024+1)
        out=json.dumps({'parser':PARSER_VERSION,'pages':inspect_pdf(raw)},ensure_ascii=True,separators=(',',':')).encode('ascii')
        if len(out)>48*1024*1024:raise ValueError('PDF response budget exceeded')
        sys.stdout.buffer.write(out)
    except Exception:raise SystemExit(2)
