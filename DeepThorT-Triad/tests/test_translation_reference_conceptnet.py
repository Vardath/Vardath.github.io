import gzip,hashlib,json
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from deepthort_local import translation_reference_conceptnet as c

class ConceptNetReference(TestCase):
    def test_scoped_candidates_and_source_relations(self):
        with TemporaryDirectory() as temp:
            root=Path(temp);source=root/c.ARCHIVE
            records=[('Synonym','/c/en/dog/n','/c/fr/chien/n'),('Antonym','/c/en/dog/n','/c/en/cat'),('EtymologicallyDerivedFrom','/c/en/dog/n','/c/ang/docga'),('RelatedTo','/c/en/dog','/c/es/perro')]
            with gzip.open(source,'wt',encoding='utf8') as f:
                for r,a,b in records:f.write('\t'.join(('assertion','/r/'+r,a,b,json.dumps({'dataset':'fixture','license':'cc:by-sa/4.0','weight':1.0})))+'\n')
            data=source.read_bytes()
            with patch.object(c,'SOURCE',{'bytes':len(data),'sha256':hashlib.sha256(data).hexdigest()}),patch.object(c,'TOTAL_RECORDS',len(records)),patch.object(c,'META','fixture'):
                self.assertEqual(c.build(source,root),{'scanned':4,'indexed':3})
                self.assertIn('chien',c.translation_hint('en','fr','dog',root))
                self.assertIn('dog',c.translation_hint('fr','en','chien',root))
                self.assertEqual(c.translation_hint('en','es','dog',root),'')
                self.assertEqual(c.lookup('es','dog',root),[])
                self.assertEqual(c.lookup('en','dog',root)[0]['data']['antonyms'][0]['word'],'cat')
                self.assertIn('docga',c.lookup('en','dog',root)[0]['data']['etymology_text'])
                self.assertTrue(c.ready(root))
                source.write_bytes(b'bad')
                with self.assertRaises(ValueError):c.verify(root,source)
