from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
import sqlite3
from deepthort_local import translation_reference_inventory as inv
from deepthort_local import translation_reference_conceptnet as cn

class InventoryTest(TestCase):
    def test_missing_indexes_not_listed_as_installed(self):
        with TemporaryDirectory() as t:
            result=inv.coverage(Path(t))
            self.assertFalse(result['wordnet']['installed'])
            self.assertFalse(result['conceptnet']['source_endpoint']['installed'])
            self.assertTrue(all(not x['installed'] for x in result['freedict'].values()))
            self.assertTrue(all(not x['installed'] for x in result['giellalt'].values()))
    def test_graph_direction_and_categories(self):
        with TemporaryDirectory() as t:
            def graph(root):
                d=sqlite3.connect(':memory:');d.execute('CREATE TABLE edge(a TEXT,b TEXT,r INTEGER)')
                d.execute('INSERT INTO edge VALUES(?,?,?)',('/c/af/hond','/c/en/dog',cn.RELATIONS.index('Synonym')));return d
            with patch.object(cn,'_open',side_effect=graph):
                result=inv.coverage(Path(t))['conceptnet']
            self.assertEqual(result['source_endpoint']['rows'],[{'language':'af','relation':'Synonym','assertions':1}])
            self.assertEqual(result['target_endpoint']['rows'],[{'language':'en','relation':'Synonym','assertions':1}])
