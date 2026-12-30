import csv,hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from deepthort_local import translation_reference_apics as a,translation_reference_db as ref,translation_reference_inventory as inv

class APiCSTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);base=self.root/'apics'/'cldf';base.mkdir(parents=True)
        tables={
            'languages':[['ID','Name','ISO639P3code','Glottocode','Default_Lect_ID'],['22','Tok Pisin','tpi','tokp1240',''],['16','Ghanaian Pidgin English','','ghan1244',''],['1161','Ghanaian Pidgin English (Student Pidgin)','','','16']],
            'parameters':[['ID','Name'],['1','Order of subject, object, and verb']],
            'codes':[['ID','Parameter_ID','Name'],['1-1','1','Subject-verb-object (SVO)']],
            'values':[['ID','Language_ID','Parameter_ID','Code_ID','Comment','Source','Frequency'],['1','16','1','1-1','','example-source','100']],
            'examples':[['ID','Language_ID','Primary_Text','Translated_Text','Gloss','Source'],['1','22','Mi go.','I go.','1SG go','ref'],['2','16','I dey.','I am here.','1SG be','ref'],['3','16','Incomplete.','','','ref']],
        }
        pins={}
        for name,rows in tables.items():
            p=base/(name+'.csv')
            with p.open('w',encoding='utf8',newline='') as f:csv.writer(f).writerows(rows)
            b=p.read_bytes();pins['cldf/'+p.name]={'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()}
        for obj in (patch.object(a,'FILES',pins),patch.object(a,'META',json.dumps(pins,sort_keys=True)),patch.object(a,'COUNTS',(3,1,1,1,3,2,2))):
            obj.start();self.addCleanup(obj.stop)
    def test_complete_reverse_and_forward(self):
        self.assertEqual(a.build(self.root)['paired_examples'],2);self.assertTrue(a.ready(self.root))
        self.assertEqual(a.exact_examples('tpi','Mi go.',self.root)[0]['publisher_translation'],'I go.')
        self.assertEqual(a.exact_examples('Tok Pisin','I go.',self.root,reverse=True)[0]['source_text'],'Mi go.')
        self.assertFalse(a.exact_examples('tpi','Mi go',self.root))
        self.assertFalse(a.exact_examples('tpi','mi go.',self.root))
        self.assertFalse(a.exact_examples('22','Mi go.',self.root))
        self.assertTrue(a.exact_examples('apics:22','Mi go.',self.root))
        self.assertFalse(a.exact_examples('Ghanaian Pidgin English','Incomplete.',self.root))
        self.assertIn('APiCS',ref.target_translation_hint('tpi','English','Mi go.',self.root))
        self.assertIn('APiCS',ref.target_translation_hint('en','Tok Pisin','I go.',self.root))
    def test_distinct_varieties_and_feature_lookup(self):
        a.build(self.root)
        self.assertFalse(a.lookup('Pidgin','order',self.root))
        self.assertFalse(a.lookup('apics:1161','order',self.root))
        self.assertEqual(a.lookup('ghan1244','order',self.root)[0]['value'],'Subject-verb-object (SVO)')
        self.assertIn('Ghanaian Pidgin English',ref.reference_question('Ghanaian Pidgin English word order?',self.root))
        rows=inv.coverage(self.root)['apics']['rows'];self.assertEqual(len(rows),3)
        self.assertEqual(next(x for x in rows if x['variety']=='1161')['parent_variety'],'16')
    def test_corrupt_input_rejected(self):
        a.build(self.root)
        with (self.root/'apics/cldf/examples.csv').open('ab') as f:f.write(b'x')
        with self.assertRaises(ValueError):a.verify(self.root)
