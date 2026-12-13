"""Index and reopen known book formats using the shipped Windows application."""
from hashlib import sha256
import json
from pathlib import Path
import subprocess
import sys
from tempfile import TemporaryDirectory
from zipfile import ZipFile

archive,receipt=(Path(x).resolve() for x in sys.argv[1:3])
assert len(sys.argv) in (3,4)
model=Path(sys.argv[3]).resolve(strict=True) if len(sys.argv)==4 else None

def pdf_fixture():
    pages=[b'Offshore Lantern: Mistral amber lens.',b'Clifftop Beacon: Juniper sextant November.']
    obj=[b'<< /Type /Catalog /Pages 2 0 R >>',
         b'<< /Type /Pages /Count 2 /Kids [3 0 R 5 0 R] >>']
    for num,line in enumerate(pages):
        ref=str(4+2*num).encode()
        obj.append(b'<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 7 0 R >> >> /Contents '+ref+b' 0 R >>')
        stream=b'BT /F1 12 Tf 40 730 Td ('+line+b') Tj ET'
        obj.append(b'<< /Length '+str(len(stream)).encode()+b' >>\nstream\n'+stream+b'\nendstream')
    obj.append(b'<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>')
    data=bytearray(b'%PDF-1.4\n')
    offsets=[0]
    for n,value in enumerate(obj,1):
        offsets.append(len(data))
        data.extend(str(n).encode()+b' 0 obj\n'+value+b'\nendobj\n')
    start=len(data)
    data.extend(f'xref\n0 {len(offsets)}\n0000000000 65535 f \n'.encode())
    for offset in offsets[1:]:
        data.extend(f'{offset:010d} 00000 n \n'.encode())
    data.extend(f'trailer\n<< /Size {len(offsets)} /Root 1 0 R >>\nstartxref\n{start}\n%%EOF\n'.encode())
    return bytes(data)

with TemporaryDirectory(prefix='cobble-native-book-formats-') as raw:
    room=Path(raw).resolve()
    state=room/'state.sqlite'
    (room/'Pilot.pdf').write_bytes(pdf_fixture())
    with ZipFile(room/'Journal.docx','w') as word:
        word.writestr('word/document.xml','''<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
        <w:body><w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Trail notes</w:t></w:r></w:p>
        <w:p><w:r><w:t>Valerian flowers stand beside the wisteria. Transport: Aster ferry.</w:t></w:r></w:p></w:body></w:document>''')
    with ZipFile(room/'Ledger.epub','w') as book:
        book.writestr('META-INF/container.xml','<container><rootfiles><rootfile full-path="OEBPS/book.opf"/></rootfiles></container>')
        book.writestr('OEBPS/book.opf','<package><manifest><item id="c" href="chapter.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="c"/></spine></package>')
        book.writestr('OEBPS/chapter.xhtml','<html><body><h1>Garden map</h1><p>Nightjars crossed the willow terrace. Transport: Cedar tram.</p></body></html>')
    def app(*args):
        result=subprocess.run([sys.executable,'-I',archive,'--state',state,'--workspace',room,*args],
                              capture_output=True,encoding='utf-8',check=False,timeout=110)
        assert result.returncode==0,(result.stdout,result.stderr)
        return json.loads(result.stdout)
    results={}
    for name,term,heading in [('Pilot.pdf','Juniper','PDF page 2'),('Journal.docx','Valerian','Trail notes'),
                              ('Ledger.epub','Nightjars','Garden map')]:
        index=app('--index-document',name)
        assert index['updated'] and index['passages']>=1,index
        reopened=app('--search-documents',term)
        assert len(reopened)==1,reopened
        found=reopened[0]
        assert found['name']==name and found['heading']==heading and term in found['body'],found
        assert found['sha256']==sha256((room/name).read_bytes()).hexdigest(),found
        again=app('--index-document',name)
        assert not again['updated'] and again['sha256']==index['sha256'],again
        results[name]=heading
    args=('--model-dir',model) if model is not None else ()
    query='Compare local books "Journal.docx" and "Ledger.epub": Which transport is named in each book?'
    compare=app(*args,'--ask',query)['response']
    for phrase in ('Aster ferry','Cedar tram','Journal.docx / Trail notes','Ledger.epub / Garden map'):
        assert phrase.casefold() in compare.casefold(),compare
    assert 'Pilot.pdf' not in compare,compare
    import sqlite3
    from contextlib import closing
    with closing(sqlite3.connect(state)) as db:
        assert db.execute('SELECT COUNT(*) FROM work').fetchone()==(0,)
    data={'platform':sys.platform,'formats_reopened_after_restart':results,
          'compared_two_distinct_named_books_with_individual_citations':True,
          'comparison_used_real_installed_model':model is not None,
          'unchanged_index_reused':True,'source_digest_verified':True,
          'app_archive_sha256':sha256(archive.read_bytes()).hexdigest()}
    print(json.dumps(data))
    receipt.write_text(json.dumps(data,indent=2),encoding='utf-8')
