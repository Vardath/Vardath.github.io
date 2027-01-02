"""Synthetic alternate desktop artifact cases; retain all baseline tests."""
import json,tempfile,unittest,zipfile
from pathlib import Path
from xml.etree import ElementTree as ET
from deepthort_local import word_document as word,spreadsheet_create as sheet
from deepthort_local import presentation_create as deck,pdf_document as pdf
class VariedDesktopTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory();self.addCleanup(tmp.cleanup);self.root=Path(tmp.name).resolve()
    def write(self,name,data):
        p=self.root/name;p.write_text(json.dumps(data,ensure_ascii=False),encoding='utf8');return p
    def apply(self,tool,spec,dest,data):
        src=self.write(spec,data);before=src.read_bytes();plan,_=tool.review(self.root,spec,dest);result=tool.execute(self.root,plan)
        self.assertEqual(src.read_bytes(),before)
        return result,src,plan
    def test_editable_word_packet(self):
        data=dict(title='Night garden field guide',subtitle='Seasonal monitoring',theme='forest',page_size='Letter',blocks=[
            {'type':'heading','level':1,'text':'Survey method'},
            {'type':'paragraph','text':'Relevé: observe <leaves> & flowers at dusk.'},
            {'type':'heading','level':2,'text':'Site checklist'},
            {'type':'bullets','items':['Label meter','Record light','Count moths']},
            {'type':'table','headers':['Plot','Count','Temperature'],'rows':[['West','12','19.5'],['East','4','18.2']]},
            {'type':'table','headers':['Follow-up','Owner'],'rows':[['Revisit','Mira']]}])
        r,src,plan=self.apply(word,'guide.json','field-guide.docx',data)
        self.assertEqual(r['tables'],2);self.assertEqual(r['bullet_items'],3)
        with zipfile.ZipFile(self.root/'field-guide.docx') as z:
            self.assertIsNone(z.testzip());body=ET.fromstring(z.read('word/document.xml')).find(word.W+'body')
            self.assertIn('Relevé: observe <leaves> & flowers at dusk.',[t.text for t in body.iter(word.W+'t')])
            self.assertEqual(len(list(body.iter(word.W+'tc'))),13)
            self.assertEqual(len(list(body.iter(word.W+'numId'))),3)
            self.assertEqual(body.find(word.W+'sectPr/'+word.W+'pgSz').get(word.W+'w'),'12240')
            self.assertIn(b'315C48',z.read('word/styles.xml'))
        with self.assertRaises(ValueError):word.execute(self.root,plan)
        data['title']='Changed field guide';src.write_text(json.dumps(data))
        with self.assertRaises(ValueError):word.execute(self.root,plan)
    def test_three_sheet_inventory(self):
        from openpyxl import load_workbook
        data={'sheets':[{'name':'Species','headers':['Taxon','Count','Alive'],'rows':[['Moth',12,True],['=UNSAFE()',-2,False]],'formats':['text','integer','general']},
            {'name':'Observations','headers':['Temperature','Humidity'],'rows':[[19.5,.73],[18.2,None]],'formats':['decimal','percent']},
            {'name':'Blank log','headers':['Note'],'rows':[],'formats':['text']}]}
        r,src,plan=self.apply(sheet,'inventory.json','night-inventory.xlsx',data);self.assertEqual(r['sheets'],3)
        wb=load_workbook(self.root/'night-inventory.xlsx')
        try:
            self.assertEqual(wb.sheetnames,['Species','Observations','Blank log'])
            self.assertEqual(wb['Species']['B3'].value,-2);self.assertEqual(wb['Species']['B2'].number_format,'0')
            self.assertIs(wb['Species']['C2'].value,True)
            self.assertEqual(wb['Species']['A3'].value,'=UNSAFE()');self.assertEqual(wb['Species']['A3'].data_type,'s')
            self.assertEqual(wb['Observations']['B2'].number_format,'0.0%');self.assertIsNone(wb['Observations']['B3'].value)
            self.assertEqual(wb['Blank log'].max_row,1)
        finally:wb.close()
        data['sheets'][2]['name']='species'
        with self.assertRaises(ValueError):sheet.checked(data)
        with self.assertRaises(ValueError):sheet.review(self.root,'inventory.json','../outside.xlsx')
    def test_four_slide_briefing(self):
        from pptx import Presentation
        data={'theme':'graphite','slides':[{'layout':'title','title':'Night garden survey','body':['Autumn results']},
            {'layout':'two_columns','title':'Habitat comparison','body':[{'heading':'West','points':['More moths','Native flowers']},{'heading':'East','points':['Fewer moths','More lighting']}]},
            {'layout':'bullets','title':'Interventions','body':['Reduce brightness','Plant host grasses','Monitor weekly']},
            {'layout':'title','title':'Next survey','body':['Return in April']}]}
        r,src,plan=self.apply(deck,'briefing.json','survey.pptx',data);self.assertEqual(r['slides'],4);self.assertTrue(r['editable_text'])
        prs=Presentation(self.root/'survey.pptx')
        self.assertEqual(len(prs.slides),4)
        texts=lambda i:[s.text for s in prs.slides[i].shapes if s.has_text_frame]
        self.assertIn('More moths',texts(1));self.assertIn('More lighting',texts(1))
        self.assertIn('Monitor weekly',texts(2));self.assertIn('Return in April',texts(3))
        data['slides'][2]['body']=['X'*111]
        with self.assertRaises(ValueError):deck.checked(data)
        with self.assertRaises(ValueError):deck.execute(self.root,plan)
    def test_pdf_field_log_pagination(self):
        from pypdf import PdfReader
        data=dict(title='Moth survey notebook',subtitle='Autumn field data',theme='graphite',page_size='Letter',blocks=[
            {'type':'heading','text':'Survey results'},{'type':'paragraph','text':'Light < 15 lux & humidity > 70%.'},
            {'type':'table','headers':['Plot','Count','Temperature'],'rows':[['West','12','19.5'],['East','4','18.2']]}]+
            [{'type':'paragraph','text':('Observation '+str(i)+': moth activity recorded at dusk. ')*11} for i in range(36)])
        r,src,plan=self.apply(pdf,'field-log.json','field-log.pdf',data)
        self.assertGreater(r['pages'],1);self.assertTrue(r['text_presence_verified'])
        with (self.root/'field-log.pdf').open('rb') as f:
            doc=PdfReader(f);text=' '.join(p.extract_text() for p in doc.pages)
            self.assertIn('Light < 15 lux & humidity > 70%.',text);self.assertIn('West',text);self.assertIn('Observation 35',text)
            self.assertEqual(float(doc.pages[0].mediabox.width),612.0)
        with self.assertRaises(ValueError):pdf.execute(self.root,plan)
        data['blocks'].append({'type':'script','text':'not executable'})
        with self.assertRaises(ValueError):pdf.checked(data)
