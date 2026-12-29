import csv,io,json,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
from xml.dom import minidom
from deepthort_local import document_translation as d
from deepthort_local import book_library as b

def fake(text,locator):return text.replace('bonjour','hello').replace('rouge','red')
class DocumentTranslationTests(unittest.TestCase):
    def test_format_intent_preserves_existing_book_lane(self):
        for ext in ('.csv','.json','.xml','.srt'):
            self.assertTrue(b.intent('Translate the attached file into English',['a'+ext]))
            self.assertFalse(d.intent('What happens if I translate this into English?',['a'+ext]))
        for ext in ('.md','.docx','.epub'):
            self.assertTrue(d.intent('Translate the attached file preserving its format into English',['a'+ext]))
            self.assertFalse(d.intent('Translate this book into English',['a'+ext]))
        self.assertFalse(d.intent('Translate both files into English',['a.xml','a.jpg']))
    def test_json_csv_and_xml_preserve_structure(self):
        raw=b'{"x":"bonjour {name}","n":5,"nested":[true,{"name":"rouge"}]}'
        self.assertEqual(json.loads(d.transform(raw,'.json',fake,'','English')),
                         {'x':'hello {name}','n':5,'nested':[True,{'name':'red'}]})
        raw=b'id,description,price\r\n13,"bonjour, rouge",1.5\r\n'
        result=d.transform(raw,'.csv',fake,'Translate only the description column into English','English')
        self.assertEqual(list(csv.reader(io.StringIO(result.decode()))),[['id','description','price'],['13','hello, red','1.5']])
        raw=b'<root id="bonjour"><p>bonjour<b>rouge</b></p><!--bonjour--></root>'
        result=minidom.parseString(d.transform(raw,'.xml',fake,'','English'))
        self.assertEqual(result.documentElement.getAttribute('id'),'bonjour')
        self.assertEqual(result.getElementsByTagName('b')[0].firstChild.data,'red')
        self.assertIn('<!--bonjour-->',result.toxml())
    def test_selected_csv_column_with_trailing_format_constraint(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder);path=root/'fixture.csv'
            raw=b'id,description,price\nA1,bonjour,12.50\n';path.write_bytes(raw)
            question='Translate only the description column of the attached CSV into English, preserving all other columns and CSV structure'
            def translate(client,session,language,locator,source,cancelled,**kwargs):
                self.assertEqual(language,'English')
                self.assertEqual(source,'bonjour')
                return 'draft','hello',''
            with patch.object(d,'_translate_fragment',side_effect=translate):
                reply=b.run_turn(root/'local.db',None,'chat',question,[str(path)],lambda:False,lambda *x:None)
            self.assertIn('same-format translation draft',reply)
            out=next((root/'document-translation-drafts').glob('*.csv'))
            self.assertEqual(list(csv.reader(io.StringIO(out.read_text()))),[['id','description','price'],['A1','hello','12.50']])
            self.assertEqual(path.read_bytes(),raw)
            from deepthort_local.book_translation import target_language
            for request in (question+' and upload it',question+', then send it to German'):
                with self.assertRaises(ValueError):target_language(request)

    def test_xml_external_entities_refused(self):
        with self.assertRaisesRegex(ValueError,'DTD'):
            d.transform(b'<!DOCTYPE x [<!ENTITY a SYSTEM "file:///private">]><x>&a;</x>', '.xml',fake,'','English')
    def test_subtitle_timing_markdown_code_and_links(self):
        raw=b'1\r\n00:00:00,000 --> 00:00:01,000\r\n<i>bonjour</i>\r\n\r\n2\r\n00:00:02,000 --> 00:00:03,000\r\nrouge\r\n'
        self.assertEqual(d.transform(raw,'.srt',fake,'','English'),raw.replace(b'bonjour',b'hello').replace(b'rouge',b'red'))
        raw=b'# bonjour\n- **rouge** [bonjour](https://example.com/bonjour)\n```\nbonjour\n```\n'
        self.assertEqual(d.transform(raw,'.md',fake,'','English'),b'# hello\n- **red** [hello](https://example.com/bonjour)\n```\nbonjour\n```\n')
    def test_docx_preserves_runs_and_unrelated_package_members(self):
        x=b'<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:rPr><w:b/></w:rPr><w:t>bonjour</w:t></w:r><w:r><w:t>rouge</w:t></w:r></w:p></w:body></w:document>'
        data=io.BytesIO()
        with zipfile.ZipFile(data,'w') as z:
            z.writestr('word/document.xml',x);z.writestr('word/styles.xml','original style')
        result=d.transform(data.getvalue(),'.docx',fake,'','English')
        with zipfile.ZipFile(io.BytesIO(result)) as z:
            self.assertEqual(z.read('word/styles.xml'),b'original style')
            doc=minidom.parseString(z.read('word/document.xml'))
            self.assertEqual([n.firstChild.data for n in doc.getElementsByTagNameNS(d.NS_W,'t')],['hello','red'])
            self.assertEqual(len(doc.getElementsByTagNameNS(d.NS_W,'b')),1)
    def test_output_only_after_all_slots_and_source_unchanged(self):
        with tempfile.TemporaryDirectory() as dir:
            p=Path(dir)/'file.json';raw=b'{"test":"bonjour {name}","other":"rouge"}';p.write_bytes(raw)
            q='Translate the attached file into English'
            def translate(client,session,language,locator,source,cancelled,**kwargs):return 'draft',fake(source,locator),''
            with patch.object(d,'_translate_fragment',side_effect=translate):
                result=b.run_turn(Path(dir)/'local.db',None,'chat',q,[str(p)],lambda:False,lambda *x:None)
            self.assertIn('same-format translation draft',result)
            out=list((Path(dir)/'document-translation-drafts').glob('*.json'))
            self.assertEqual(len(out),1);self.assertEqual(json.loads(out[0].read_text()),{'test':'hello {name}','other':'red'})
            self.assertEqual(p.read_bytes(),raw)
            with patch.object(d,'_translate_fragment',return_value=('draft','dropped placeholder','')):
                result=b.run_turn(Path(dir)/'local.db',None,'chat',q,[str(p)],lambda:False,lambda *x:None)
            self.assertIn('No complete same-format draft',result)
            self.assertEqual(len(list(out[0].parent.glob('*.json'))),1)
            self.assertEqual(p.read_bytes(),raw)
    def test_epub_preserves_manifest_spine_nav_and_assets(self):
        data=io.BytesIO()
        with zipfile.ZipFile(data,'w') as z:
            z.writestr('mimetype','application/epub+zip')
            z.writestr('META-INF/container.xml','<container><rootfiles><rootfile full-path="OEBPS/book.opf"/></rootfiles></container>')
            z.writestr('OEBPS/book.opf','<package xmlns:dc="http://purl.org/dc/elements/1.1/"><metadata><dc:title>bonjour</dc:title><dc:language>fr</dc:language></metadata><manifest><item id="c" href="chapter.xhtml" media-type="application/xhtml+xml"/><item id="n" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/></manifest><spine><itemref idref="c"/></spine></package>')
            z.writestr('OEBPS/chapter.xhtml','<html xmlns="http://www.w3.org/1999/xhtml" lang="fr"><head><title>bonjour</title></head><body><p>rouge</p><code>bonjour</code><a href="#x">bonjour</a></body></html>')
            z.writestr('OEBPS/nav.xhtml','<html xmlns="http://www.w3.org/1999/xhtml"><body><nav><a href="chapter.xhtml">bonjour</a></nav></body></html>')
            z.writestr('OEBPS/style.css','p{color:red}')
        result=d.transform(data.getvalue(),'.epub',fake,'','English')
        with zipfile.ZipFile(io.BytesIO(result)) as z:
            opf=minidom.parseString(z.read('OEBPS/book.opf'))
            self.assertEqual(opf.getElementsByTagNameNS(d.NS_DC,'language')[0].firstChild.data,'en')
            self.assertEqual(opf.getElementsByTagName('itemref')[0].getAttribute('idref'),'c')
            self.assertEqual(z.read('OEBPS/style.css'),b'p{color:red}')
            chapter=minidom.parseString(z.read('OEBPS/chapter.xhtml'))
            self.assertEqual(chapter.documentElement.getAttribute('lang'),'en')
            self.assertEqual(chapter.getElementsByTagName('code')[0].firstChild.data,'bonjour')
            self.assertEqual(chapter.getElementsByTagName('a')[0].getAttribute('href'),'#x')
            self.assertEqual(chapter.getElementsByTagName('a')[0].firstChild.data,'hello')
            self.assertIn(b'>hello</a>',z.read('OEBPS/nav.xhtml'))
    def test_epub_title_context_reuses_only_contextual_heading_draft(self):
        data=io.BytesIO()
        with zipfile.ZipFile(data,'w') as z:
            z.writestr('mimetype','application/epub+zip')
            z.writestr('META-INF/container.xml','<container><rootfiles><rootfile full-path="book.opf"/></rootfiles></container>')
            z.writestr('book.opf','<package xmlns:dc="http://purl.org/dc/elements/1.1/"><metadata><dc:title>Le phare</dc:title><dc:language>fr</dc:language></metadata><manifest><item id="c" href="chapter.xhtml" media-type="application/xhtml+xml"/><item id="n" href="nav.xhtml" media-type="application/xhtml+xml" properties="nav"/></manifest></package>')
            z.writestr('chapter.xhtml','<html><head><title>Le phare</title></head><body><h1>Le phare</h1><p>Le bateau approche du phare.</p><p>Le phare</p></body></html>')
            z.writestr('nav.xhtml','<html><body><nav><a href="chapter.xhtml">Le phare</a></nav></body></html>')
        raw=data.getvalue();calls=[]
        def translate(client,session,language,locator,source,cancelled,**kwargs):
            calls.append((locator,source,kwargs['source_context']))
            return 'draft',('The lighthouse' if source=='Le phare' else 'The boat approaches the lighthouse.'),''
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'source.epub';p.write_bytes(raw)
            with patch.object(d,'_translate_fragment',side_effect=translate):
                reply=d.run_turn(Path(td)/'local.db',None,'chat','Translate the attached file preserving its format into English',[str(p)],lambda:False,lambda *args:None)
            self.assertIn('same-format translation draft',reply)
            heading_calls=[x for x in calls if d._epub_title_location(x[0]) and x[1]=='Le phare']
            self.assertEqual(len(heading_calls),1)
            self.assertIn('Le bateau approche du phare.',heading_calls[0][2])
            self.assertTrue(any('/p' in x[0] and x[1]=='Le phare' for x in calls))
            with zipfile.ZipFile(next((Path(td)/'document-translation-drafts').glob('*.epub'))) as z:
                for filename in ('book.opf','chapter.xhtml','nav.xhtml'):self.assertIn(b'The lighthouse',z.read(filename))
            self.assertEqual(raw,p.read_bytes())

    def test_markdown_keeps_frontmatter_and_indented_code(self):
        raw=b'---\ntitle: bonjour\n---\n# bonjour\n\n    bonjour\n'
        self.assertEqual(d.transform(raw,'.md',fake,'','English'),raw.replace(b'# bonjour',b'# hello'))
    def test_short_document_language_context_uses_only_selected_text(self):
        raw=b'id,description,code\n12,Bonjour le monde,FOREIGN-CODE\n13,Le dossier est sur la table,OTHER-CODE\n'
        prompt='Translate only the description column into English'
        sample=d._short_document_context(raw,'.csv',prompt,'English',lambda:False)
        self.assertEqual(sample,'Bonjour le monde\nLe dossier est sur la table')
        self.assertIsNone(d._short_document_context(
            json.dumps({'body':'le monde '*60}).encode(),'.json',prompt,'English',lambda:False))
        self.assertIsNone(d._short_document_context(b'not PDF','.pdf',prompt,'English',lambda:False))

    def test_pdf_context_uses_single_isolated_extraction(self):
        try:
            from reportlab.pdfgen.canvas import Canvas
            from pypdf import PdfReader
        except ImportError:
            self.skipTest('Optional PDF dependencies are not installed')
        from deepthort_local import document_pdf_layout as layout
        source=io.BytesIO();canvas=Canvas(source,pagesize=(500,700))
        for word in ('bonjour','rouge'):
            canvas.drawString(30,655,word);canvas.showPage()
        canvas.save();raw=source.getvalue()
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'source.pdf';p.write_bytes(raw);calls=[]
            def translate(client,session,language,locator,source,cancelled,**kwargs):
                calls.append(kwargs['source_context'])
                return 'draft',fake(source,locator),''
            with patch.object(layout,'isolated_inspect',side_effect=layout.inspect_pdf) as inspect, patch.object(d,'_translate_fragment',side_effect=translate):
                result=b.run_turn(Path(td)/'local.db',None,'chat','Translate the attached file preserving its format into English',[str(p)],lambda:False,lambda *a:None)
            self.assertEqual(inspect.call_count,1)
            self.assertEqual(calls,['bonjour\nrouge','bonjour\nrouge'])
            self.assertIn('same-format translation draft',result)
            out=list((Path(td)/'document-translation-drafts').glob('*.pdf'))
            self.assertEqual(len(out),1)
            self.assertEqual([page.extract_text().strip() for page in PdfReader(out[0]).pages],['hello','red'])
            self.assertEqual(p.read_bytes(),raw)

    def test_pdf_simple_layout_and_graphics_refusal(self):
        try:
            from reportlab.pdfgen.canvas import Canvas
            from pypdf import PdfReader
        except ImportError:
            self.skipTest('Optional PDF dependencies are not installed')
        from deepthort_local.document_pdf_layout import inspect_pdf,translate_pages
        stream=io.BytesIO();c=Canvas(stream,pagesize=(500,700))
        for word in ('bonjour','rouge'):
            c.drawString(30,655,word);c.showPage()
        c.save()
        src=inspect_pdf(stream.getvalue())
        dst=PdfReader(io.BytesIO(translate_pages(src,fake)))
        self.assertEqual(len(dst.pages),2)
        self.assertEqual([p.extract_text().strip() for p in dst.pages],['hello','red'])
        self.assertEqual(float(dst.pages[0].mediabox.width),500)
        stream=io.BytesIO();c=Canvas(stream,pagesize=(500,700));c.drawString(30,655,'bonjour');c.rect(10,10,20,20);c.save()
        with self.assertRaises(ValueError):inspect_pdf(stream.getvalue())

