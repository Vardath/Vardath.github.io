import json,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import Mock
from ci_canon_series_evidence import fixture
from deepthort_local import canon_series_plan as series,canon_chapter as chapter,canon_series_assemble as assembly
from deepthort_local import canon_epub_export as epub,canon_docx_export as docx,canon_book_export as edition
from deepthort_local.book_formats import extracted_rows
from deepthort_local.chat_action_router import resolve,prepare_typed,typed_generation_schema

class BookEditionTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name).resolve()
        ledger,plan=fixture();self.raw=ledger;self.plan=plan;self.write('chronicle.json',ledger);self.write('plan.json',plan)
        p=json.loads(plan);files=[]
        for c in p['chapters']:
            events=series.resolve(p,ledger)[c['id']]
            intro=('I recall my life. I speak. ' if c['viewpoint'].startswith('first') else 'Mera remembered a note by the river. ')+' '.join(e['value'] for e in events)
            prose=[intro,'The <river> carried & held the memory. '+' '.join(['quiet memory']*60)]
            spec=dict(series_plan='plan.json',chapter_id=c['id'],paragraphs=prose,claims=[dict(event=e['id'],quote=e['value'],value=e['value']) for e in events])
            name=c['id']+'.json';self.write(name,chapter.verified(spec,plan,ledger));files.append(name)
        self.write('assembly.json',dict(series_plan='plan.json',chapters=files))
        reviewed,_=assembly.review(self.root,'assembly.json','manuscript.txt');assembly.execute(self.root,reviewed)
        self.manuscript=(self.root/'manuscript.txt').read_bytes()
        self.spec=dict(series_plan='plan.json',manuscript='manuscript.txt',author='Fixture Author',language='en-AU',page_size='A4')
        self.write('edition.json',self.spec)
    def write(self,p,v):
        (self.root/p).write_bytes(v if isinstance(v,bytes) else json.dumps(v).encode())
    def test_editions_reopen_exact_prose_and_order(self):
        title,chapters,sections=edition.source_sections(self.plan,self.manuscript)
        for tool,suffix in [(epub,'.epub'),(docx,'.docx')]:
            output='volume'+suffix;reviewed,preview=tool.review(self.root,'edition.json',output)
            self.assertEqual(preview['chapters'],2)
            receipt=tool.execute(self.root,reviewed)
            self.assertTrue(receipt['source_text_verified'])
            self.assertFalse(receipt['source_claims_reverified']);self.assertFalse(receipt['published'])
            raw=(self.root/output).read_bytes()
            self.assertEqual([s for _,s in extracted_rows(raw,suffix)],edition.expected_rows(title,chapters,self.spec['author']))
            self.assertEqual((self.root/'manuscript.txt').read_bytes(),self.manuscript)
            if suffix=='.epub':
                with zipfile.ZipFile(self.root/output) as z:
                    self.assertEqual(z.namelist()[0],'mimetype');self.assertEqual(z.getinfo('mimetype').compress_type,zipfile.ZIP_STORED)
                    self.assertIn(b'properties="nav"',z.read('EPUB/package.opf'))
            with self.assertRaises(ValueError):tool.execute(self.root,reviewed)
    def test_exact_source_and_heading_structure_reject_changed_content(self):
        reviewed,_=epub.review(self.root,'edition.json','volume.epub')
        self.write('manuscript.txt',self.manuscript.replace(b'1 The courier',b'9 Different title'))
        with self.assertRaises(ValueError):epub.execute(self.root,reviewed)
        self.assertFalse((self.root/'volume.epub').exists())
        with self.assertRaises(ValueError):epub.review(self.root,'edition.json','volume.epub')
        self.write('manuscript.txt',self.manuscript)
        reviewed,_=docx.review(self.root,'edition.json','volume.docx')
        self.write('plan.json',self.plan+b' ')
        with self.assertRaises(ValueError):docx.execute(self.root,reviewed)
    def test_bound_model_chat_and_metadata(self):
        for ext in ['epub','docx']:
            req=f'Export canon {ext.upper()} from plan.json and manuscript.txt, author "Fixture Author", language en-AU. Save novel.{ext}.'
            row=resolve(req);self.assertEqual(row['id'],'tool.canon_'+ext+'_export')
            client=Mock();client.chat_as.return_value=json.dumps(dict(spec=self.spec,output='novel.'+ext))
            result=prepare_typed(client,'edition',row,req,self.root,paths=['manuscript.txt','plan.json'])
            self.assertEqual(result['spec'],self.spec)
            self.assertIsNotNone(typed_generation_schema([dict(role='user',content=client.chat_as.call_args.args[2])]))
            client.chat_as.return_value=json.dumps(dict(spec=dict(self.spec,author='Wrong Author'),output='wrong.'+ext))
            with self.assertRaisesRegex(ValueError,'metadata'):prepare_typed(client,'wrong',row,req,self.root,paths=['manuscript.txt','plan.json'])
            incomplete=req.replace('author "Fixture Author", ','')
            self.assertIn('missing',prepare_typed(client,'missing',row,incomplete,self.root,paths=['manuscript.txt','plan.json']))

if __name__=='__main__':unittest.main()
