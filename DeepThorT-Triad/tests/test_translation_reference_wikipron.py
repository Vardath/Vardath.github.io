import hashlib,io,tarfile,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from deepthort_local import translation_reference_wikipron as w
from deepthort_local import translation_reference_db as ref
from deepthort_local import translation_reference_inventory as inv

class WikiPronTests(unittest.TestCase):
    def test_full_source_shape_and_context_lookup(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); path=root/w.ARCHIVE
            records={'eng_latn_uk_broad.tsv':'lead\tl iː d\nlead\tl ɛ d\nLead\tl iː d\n','eng_latn_uk_broad_filtered.tsv':'lead\tl iː d\n','swa_latn_broad.tsv':'abiri\tɑ ɓ i ɾ i\n'}
            with tarfile.open(path,'w:gz') as t:
                for name,value in records.items():
                    b=value.encode();m=tarfile.TarInfo(f'wikipron-{w.REVISION}/data/scrape/tsv/{name}');m.size=len(b);t.addfile(m,io.BytesIO(b))
            source={'bytes':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
            with patch.multiple(w,SOURCE=source,PACK_COUNT=3,ROW_COUNT=5,UNFILTERED_COUNT=4,LANGUAGE_COUNT=2):
                self.assertEqual(w.build(path,root),{'packs':3,'languages':2,'records':5,'unfiltered_records':4})
                self.assertTrue(w.ready(root))
                rows=w.lookup('en','lead',root)
                self.assertEqual({r['data']['sounds'][0]['ipa'] for r in rows},{'l iː d','l ɛ d'})
                self.assertTrue(rows[0]['data']['sounds'][0]['exact_spelling'])
                self.assertEqual(w.lookup('sw','abiri',root)[0]['data']['sounds'][0]['language'],'swa')
                self.assertFalse(w.lookup('swh','abiri',root))
                self.assertFalse(w.lookup('fr','lead',root))
                self.assertTrue(any('wikipron' in r['source'] for r in ref.lookup('en','lead',root,category='sounds')))
                self.assertEqual(len(inv.coverage(root)['word_pronunciations']['rows']),3)
                with path.open('ab') as f:f.write(b'x')
                with self.assertRaises(ValueError):w.verify(root)
    def test_uninstalled_does_not_create_data(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            self.assertEqual(w.lookup('en','lead',root),[])
            self.assertFalse(w.ready(root))
            self.assertFalse(list(root.iterdir()))

if __name__=='__main__':unittest.main()
