import csv
import hashlib
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from deepthort_local import translation_reference_phonology as p
from deepthort_local.translation_reference_db import reference_question

class PhonologyReference(TestCase):
    def test_pinned_distinct_inventory_sources_and_dialect_labels(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp); source=root/'phonology-phoible';source.mkdir()
            columns=['InventoryID','LanguageName','ISO6393','Glottocode','SpecificDialect','Source','GlyphID','Phoneme','Allophones','Marginal','SegmentClass','voice']
            with (source/'phoible.csv').open('w',encoding='utf8',newline='') as f:
                w=csv.writer(f);w.writerow(columns)
                w.writerows([
                    [1,'Testish','tst','test1234','North','SRC1','1','a','a','False','vowel','+'],
                    [1,'Testish','tst','test1234','Other','SRC1','2','k','kʰ','True','consonant','-'],
                    [2,'Testish','tst','test1234','South','SRC2','3','a','ɑ','False','vowel','+'],
                    [3,'Ambiguous','amb','ambi1234','North','SRC3','4','a','','False','vowel','+'],
                    [4,'Ambiguous','abm','ambi1235','South','SRC4','5','i','','False','vowel','+'],
                ])
            (source/'phoible-references.bib').write_text('fixture references')
            (source/'LICENSE').write_text('fixture licence')
            files={f.name:(f.stat().st_size,hashlib.sha256(f.read_bytes()).hexdigest()) for f in source.iterdir()}
            with patch.object(p,'FILES',files),patch.object(p,'META',{'fixture':True}):
                self.assertEqual(p.build(source,root),{'inventories':4,'language_varieties':3,'segment_observations':5})
                self.assertEqual(p.verify(root)['inventories'],4)
                a,b=p.lookup('Testish',root,phoneme='a')
                self.assertEqual([a['reference_code'],b['reference_code']],['SRC1','SRC2'])
                self.assertEqual(a['dialect_labels'],['North','Other'])
                self.assertEqual(a['segments'][0]['source_dialect'],'North')
                self.assertEqual(b['segments'][0]['allophones'],'ɑ')
                self.assertEqual(a['segments'][0]['features']['voice'],'+')
                self.assertEqual(p.lookup('Ambiguous',root),[])
                self.assertEqual(p.lookup('test1234',root,segment_class='consonant')[0]['segments']['consonant'][0]['ipa'],'k')
                answer=reference_question('What vowels does Testish have?',root)
                self.assertIn('SRC1',answer);self.assertIn('SRC2',answer)
                self.assertIn('not orthography',answer)
                self.assertEqual(p.question('Translate Testish to English',root),'')
                self.assertEqual(p.lookup('unknown',root),[])
                (source/'LICENSE').write_text('tampered')
                with self.assertRaises(ValueError):p.verify(root)
    def test_missing_or_corrupt_index_ignored_in_chat(self):
        with TemporaryDirectory() as tmp:
            root=Path(tmp)
            self.assertEqual(p.lookup('Icelandic',root),[])
            (root/'phonology-phoible.sqlite').write_bytes(b'not sqlite')
            self.assertEqual(p.lookup('Icelandic',root),[])
            self.assertEqual(p.question('List Icelandic vowels',root),'')
