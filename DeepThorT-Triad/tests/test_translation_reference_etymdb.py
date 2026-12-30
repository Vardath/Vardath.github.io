import hashlib,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from deepthort_local import translation_reference_etymdb as e
from deepthort_local import translation_reference_db as d
from deepthort_local import translation_reference_inventory as inv

class EtymDBTests(unittest.TestCase):
    def fixture(self,root):
        base=root/'etymdb';(base/'data/split_etymdb').mkdir(parents=True)
        records={'values':'1\ten\t0\thouseboat\tboat\n2\ten\t0\thouse\thouse\n3\ten\t0\tboat\tboat\n4\tfr\t0\t\tbad\n',
                 'links_index':'-1\t2\t3\n-2\n','links_info':'der\t1\t-1\n'}
        files={}
        for n,raw in records.items():
            rel=e.BASE+n+'.csv';p=base/rel;p.write_bytes(raw.encode())
            files[rel]={'bytes':p.stat().st_size,'sha256':hashlib.sha256(p.read_bytes()).hexdigest()}
        return base,{'revision':e.REVISION,'files':files}
    def test_grouped_parents_and_language_identity(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);_,source=self.fixture(root)
            counts={'lexemes':4,'searchable':3,'languages':2,'relations':1,'groups':2,'empty_groups':1}
            with patch.multiple(e,SOURCE=source,COUNTS=counts):
                self.assertEqual(e.build(root),counts)
                self.assertTrue(e.ready(root))
                edge=e.lookup('en','houseboat',root)[0]['data']['etymology_links'][0]
                self.assertEqual([p['word'] for p in edge['parent_group']],['house','boat'])
                self.assertEqual(e.lookup('en','boat',root)[0]['data']['etymology_links'][0],edge)
                self.assertFalse(e.lookup('fr','boat',root))
                self.assertIn('not proof',e.hint('en','boat',root))
                self.assertTrue(any('EtymDB' in row['source'] for row in d.lookup('en','boat',root,category='etymology_text')))
                self.assertEqual(inv.coverage(root)['etymdb']['rows'][0]['searchable_lexemes'],3)
    def test_refuses_modified_source(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);base,source=self.fixture(root)
            with patch.object(e,'SOURCE',source):
                (base/(e.BASE+'values.csv')).write_text('tampered')
                with self.assertRaises(ValueError):e.build(root)
                self.assertFalse((base/e.INDEX).exists())
    def test_uninstalled(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            self.assertFalse(e.ready(root))
            self.assertEqual(e.hint('en','house',root),'')
            self.assertFalse(list(root.iterdir()))

if __name__=='__main__':unittest.main()
