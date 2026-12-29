from io import BytesIO
from pathlib import Path
import shutil
import unittest
from zipfile import ZipFile
from cobble.document_readers import extract

def archive(files):
    buffer=BytesIO()
    with ZipFile(buffer,'w') as zip:
        for name,body in files.items():
            zip.writestr(name,body)
    return buffer.getvalue()

class Readers(unittest.TestCase):
    def test_docx_heading_and_epub_spine_preserved(self):
        data=archive({'word/document.xml':'''
          <w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">
           <w:body><w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Title</w:t></w:r></w:p>
           <w:p><w:r><w:t>Local source text.</w:t></w:r></w:p></w:body></w:document>'''})
        self.assertEqual(extract(data,Path('book.docx')),'# Title\n\nLocal source text.')
        data=archive({
            'META-INF/container.xml':'<container><rootfiles><rootfile full-path="book.opf"/></rootfiles></container>',
            'book.opf':'''<package><manifest>
               <item id="one" href="first.html" media-type="text/html"/><item id="two" href="second.html" media-type="text/html"/>
               </manifest><spine><itemref idref="two"/><itemref idref="one"/></spine></package>''',
            'first.html':'<html><body><h1>First</h1><p>First chapter</p></body></html>',
            'second.html':'<html><body><script>Hidden script</script><h1>Second</h1><p>Second chapter</p></body></html>',
        })
        text=extract(data,Path('book.epub'))
        self.assertLess(text.index('# Second'),text.index('# First'))
        self.assertNotIn('Hidden script',text)

    def test_invalid_external_archive_decl_does_not_get_loaded(self):
        with self.assertRaises(ValueError):
            extract(archive({'word/document.xml':'<!DOCTYPE external SYSTEM "http://invalid"><doc/>'}),Path('x.docx'))

    @unittest.skipUnless(shutil.which('pdftotext'),'system PDF text reader missing')
    def test_local_text_pdf_has_numbered_page(self):
        try:
            from reportlab.pdfgen.canvas import Canvas
        except ImportError:
            self.skipTest('test PDF writer missing')
        sink=BytesIO()
        c=Canvas(sink)
        c.drawString(100,700,'The build already has an exact proof.')
        c.showPage()
        c.save()
        text=extract(sink.getvalue(),Path('proof.pdf'))
        self.assertIn('PDF page 1',text)
        self.assertIn('The build already has an exact proof.',text)
