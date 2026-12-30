import csv,hashlib,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from deepthort_local import translation_reference_glottolog as g,translation_reference_inventory as inv,translation_reference_db as d
class GlottologTests(unittest.TestCase):
    def fixture(self,root):
        base=root/'glottolog'/'cldf';base.mkdir(parents=True)
        records={
            'languages':[['ID','Name','ISO639P3code','Level'],['abca1234','Example','abc','language'],['abcb1234','Mountain Example','','dialect']],
            'names':[['ID','Language_ID','Name','Provider','lang'],['1','abca1234','Other Name','test','en']],
            'values':[['ID','Language_ID','Parameter_ID','Value'],['v1','abca1234','p1','language']],
            'parameters':[['ID','Name'],['p1','Level']],
            'codes':[['ID','Name'],['c1','Language']],
            'trees':[['ID','Name'],['t1','Family']],
            'media':[['ID','Name'],['m1','Tree']]}
        files={}
        for table,rows in records.items():
            p=base/(table+'.csv')
            with p.open('w',encoding='utf8',newline='') as f:csv.writer(f).writerows(rows)
            files['cldf/'+p.name]={'sha256':hashlib.sha256(p.read_bytes()).hexdigest(),'bytes':p.stat().st_size}
        return {'revision':'0'*40,'files':files},{t:len(records[n])-1 for t,n in [('language','languages'),('alias','names'),('observation','values'),('parameter','parameters'),('code','codes'),('tree','trees'),('media','media')]}
    def test_lookup_preserves_language_dialect_and_alias(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);source,counts=self.fixture(root)
            with patch.multiple(g,SOURCE=source,COUNTS=counts):
                self.assertEqual(g.build(root),counts)
                self.assertTrue(g.ready(root))
                self.assertEqual(g.lookup('Other Name',root)[0]['languoid']['ID'],'abca1234')
                self.assertEqual(g.lookup('abc',root)[0]['languoid']['Name'],'Example')
                self.assertEqual(g.lookup('Mountain Example',root)[0]['languoid']['Level'],'dialect')
                self.assertFalse(g.lookup('unrelated',root))
                self.assertIn('not translation coverage',g.question('What is the glottocode of "Other Name"?',root))
                self.assertIn('abca1234',d.reference_question('What is the glottocode of "Other Name"?',root))
                self.assertEqual(len(inv.coverage(root)['glottolog_catalogue']['rows']),2)
    def test_missing_and_modified(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);self.assertFalse(g.ready(root));self.assertFalse(g.lookup('en',root))
            source,counts=self.fixture(root)
            (root/'glottolog/cldf/languages.csv').write_text('tampered')
            with patch.multiple(g,SOURCE=source,COUNTS=counts):
                with self.assertRaises(ValueError):g.build(root)
                self.assertFalse((root/'glottolog'/g.INDEX).exists())
if __name__=='__main__':unittest.main()
