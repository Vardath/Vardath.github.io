import csv,hashlib,json,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from deepthort_local import translation_reference_dictionaria as d
from deepthort_local import translation_reference_db as ref
from deepthort_local import translation_reference_inventory as inventory

class DictionariaTests(unittest.TestCase):
    def fixture(self,root,language='en',bad=False):
        base=root/'dictionaria'/'fixture';folder=base/'cldf';folder.mkdir(parents=True)
        tables={
            'languages':[{'ID':'l','ISO639P3code':'tgc','Name':'Tigak','Glottocode':'tiga1246'}],
            'entries':[{'ID':'e','Language_ID':'l','Headword':'asi','Part_Of_Speech':'noun','Phonetic':'asi','Etymology':'historical form','Grammar':'possessive'}],
            'senses':[{'ID':'s','Entry_ID':'e','Description':'sea' if language=='en' else 'mar','Comment':'example sense'}],
            'examples':[{'ID':'x','Sense_IDs':'missing' if bad else 's','Primary_Text':'asi','Translated_Text':'sea'}]
        }
        for name,rows in tables.items():
            with (folder/f'{name}.csv').open('w',encoding='utf8',newline='') as f:
                w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
        (folder/'cldf-metadata.json').write_text(json.dumps({'dc:license':'https://creativecommons.org/licenses/by/4.0/'}))
        files={p.relative_to(base).as_posix():{'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()} for p in folder.iterdir()}
        spec={'name':'fixture','revision':'a'*40,'license':'https://creativecommons.org/licenses/by/4.0/','definition_language':language,'languages':tables['languages'],'counts':{n:len(v) for n,v in tables.items()},'files':files,'citation':'Example Dictionary'}
        return base,{'fixture':spec}
    def test_complete_lookup_and_provenance(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);base,source=self.fixture(root)
            with patch.object(d,'sources',return_value=source):
                self.assertEqual(d.build('fixture',root),source['fixture']['counts'])
                self.assertTrue(d.ready(root))
                entry=d.lookup('Tigak','asi',root)[0]
                self.assertEqual(entry['data']['senses'][0]['glosses'],['sea'])
                self.assertEqual(entry['data']['senses'][0]['examples'][0]['text'],'asi')
                self.assertEqual(d.exact_examples('tgc','en','asi',root)[0]['target_text'],'sea')
                self.assertEqual(d.exact_examples('eng','tgc','sea',root)[0]['target_text'],'asi')
                self.assertFalse(d.exact_examples('tgc','en','another text',root))
                self.assertIn('Local exact publisher bilingual examples',ref.target_translation_hint('tgc','English','asi',root))
                self.assertEqual(entry['data']['publisher_fields']['Grammar'],'possessive')
                self.assertEqual(entry['data']['etymology_text'],'historical form')
                self.assertEqual(entry['license'],'CC BY 4.0')
                self.assertEqual(d.reverse_lookup_many('tgc',['sea'],root)['sea'][0]['target_form'],'asi')
                self.assertFalse(d.lookup('fr','asi',root))
                self.assertTrue(any('dictionaria' in r['source'] for r in ref.lookup('tgc','asi',root)))
                self.assertEqual(inventory.coverage(root)['dictionaria']['fixture']['rows'][0]['entries'],1)
                with (base/'cldf/entries.csv').open('ab') as f:f.write(b'x')
                with self.assertRaises(ValueError):d.verify('fixture',root)
    def test_nonenglish_gloss_never_emitted_as_english(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);_,source=self.fixture(root,language='es')
            with patch.object(d,'sources',return_value=source):
                d.build('fixture',root)
                self.assertEqual(d.lookup('tgc','asi',root)[0]['definition_language'],'es')
                self.assertFalse(d.reverse_lookup_many('tgc',['mar','sea'],root))
                hit=d.reverse_lookup_many('tgc',['mar'],root,source_language='es')['mar'][0]
                self.assertEqual(hit['target_form'],'asi')
                self.assertEqual(hit['source_gloss'],'mar')
                self.assertNotIn('english_gloss',hit)
                self.assertIn('asi',ref.bilingual_translation_hint('es','tgc','mar',root))
                self.assertIn('mar',ref.bilingual_translation_hint('tgc','es','asi',root))
    def test_multilingual_index_and_old_cache_preserved(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);base,source=self.fixture(root)
            legacy=base/'reference.sqlite';legacy.write_bytes(b'old index')
            old_v2=base/'reference-v2.sqlite';old_v2.write_bytes(b'old v2 index')
            p=base/'cldf/senses.csv'
            rows=list(csv.DictReader(p.read_text().splitlines()))
            rows[0]['alt_translation1']='mar, océano.'
            with p.open('w',encoding='utf8',newline='') as f:
                w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
            source['fixture']['files']['cldf/senses.csv']={'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
            source['fixture']['additional_definition_fields']={'alt_translation1':'es'}
            with patch.object(d,'sources',return_value=source):
                d.build('fixture',root)
                self.assertEqual(legacy.read_bytes(),b'old index')
                self.assertEqual(old_v2.read_bytes(),b'old v2 index')
                self.assertTrue(d._index(base,source['fixture']).is_file())
                self.assertEqual(d.reverse_lookup_many('tgc',['sea'],root)['sea'][0]['english_gloss'],'sea')
                self.assertEqual(d.reverse_lookup_many('tgc',['mar'],root,source_language='es')['mar'][0]['source_gloss'],'mar, océano.')
                self.assertFalse(d.reverse_lookup_many('tgc',['mar'],root))
                self.assertEqual(d.reverse_lookup_many('tgc',['océano'],root,source_language='es')['océano'][0]['target_form'],'asi')
                self.assertIn('mar',ref.bilingual_translation_hint('tgc','es','asi',root))
    def test_unicode_gloss_alias_and_version_identity(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);base,source=self.fixture(root)
            spec=source['fixture'];previous=d._index(base,spec)
            p=base/'cldf/senses.csv';rows=list(csv.DictReader(p.read_text().splitlines()))
            rows[0]['alt_translation1']='पानी, समुद्र'
            with p.open('w',encoding='utf8',newline='') as f:
                w=csv.DictWriter(f,fieldnames=list(rows[0]));w.writeheader();w.writerows(rows)
            spec['files']['cldf/senses.csv']={'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
            spec['additional_definition_fields']={'alt_translation1':'ne'}
            self.assertNotEqual(previous,d._index(base,spec))
            with patch.object(d,'sources',return_value=source):
                d.build('fixture',root)
                self.assertEqual(d.reverse_lookup_many('tgc',['पानी'],root,source_language='nep')['पानी'][0]['target_form'],'asi')
                self.assertIn('asi',ref.bilingual_translation_hint('nep','tgc','समुद्र',root))
                self.assertIn('पानी',ref.bilingual_translation_hint('tgc','nep','asi',root))
                self.assertFalse(d.reverse_lookup_many('tgc',['पानी'],root,source_language='en'))
    def test_invalid_foreign_key_fails_build(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);base,source=self.fixture(root,bad=True)
            with patch.object(d,'sources',return_value=source):
                with self.assertRaises(Exception):d.build('fixture',root)
                self.assertFalse(d._index(base,source['fixture']).exists())
    def test_manifest_catalogue_and_uninstalled(self):
        self.assertEqual(len(d.sources()),18)
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            self.assertFalse(d.ready(root))
            self.assertEqual(d.lookup('tgc','asi',root),[])
            self.assertFalse(list(root.iterdir()))

if __name__=='__main__':unittest.main()
