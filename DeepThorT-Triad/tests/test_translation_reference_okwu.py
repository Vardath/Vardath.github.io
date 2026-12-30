import csv,hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from deepthort_local import translation_reference_okwu as o,translation_reference_db as ref,translation_reference_inventory as inv

class OkwuTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);base=self.root/'okwu';base.mkdir()
        fields='record_id source_lang source_text source_text_normalized english_translation verified source source_url created_at'.split()
        rows=[['1','yor','Àpẹẹrẹ','Àpẹẹrẹ','Example','true','Fixture','','2026-01-01'],
              ['2','yor','Àpẹẹrẹ','Àpẹẹrẹ','Illustration','true','Fixture','','2026-01-01']]
        p=base/'yor-eng.csv'
        with p.open('w',encoding='utf8',newline='') as f:
            w=csv.writer(f);w.writerow(fields);w.writerows(rows)
        b=p.read_bytes();spec={p.name:(len(b),hashlib.sha256(b).hexdigest(),'https://example.invalid')}
        for obj in (patch.object(o,'FILES',spec),patch.object(o,'COUNTS',{'yor':2}),patch.object(o,'META',json.dumps(spec))):
            obj.start();self.addCleanup(obj.stop)
    def test_exact_preserves_ambiguity_and_tone(self):
        self.assertEqual(o.build(self.root),{'yor':2})
        self.assertEqual({x['target_text'] for x in o.exact_examples('yo','en','Àpẹẹrẹ',self.root)},{'Example','Illustration'})
        self.assertEqual(o.exact_examples('en','yor','Example',self.root)[0]['target_text'],'Àpẹẹrẹ')
        self.assertFalse(o.exact_examples('yo','en','apere',self.root))
        self.assertFalse(o.exact_examples('sw','en','Àpẹẹrẹ',self.root))
        self.assertIn('Okwu bilingual examples',ref.target_translation_hint('yo','English','Àpẹẹrẹ',self.root,3000))
        self.assertEqual(inv.coverage(self.root)['okwu']['rows'][0]['paired_examples'],2)
    def test_corrupt_source_and_missing_install(self):
        self.assertFalse(o.ready(self.root));o.build(self.root)
        with (self.root/'okwu/yor-eng.csv').open('ab') as f:f.write(b'X')
        with self.assertRaises(ValueError):o.verify(self.root)
