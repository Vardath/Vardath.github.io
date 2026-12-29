import csv,hashlib,json,unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from deepthort_local import translation_reference_grambank as g
class GrambankTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);base=g._dir(self.root);base.mkdir()
        files={
        "languages.csv":[["ID","Name","ISO639P3code","Glottocode"],["engl1234","English","eng","engl1234"]],
        "parameters.csv":[["ID","Name"],["GB132","Is verb medial order unmarked?"],["GB030","Is there a gender distinction in pronouns?"]],
        "codes.csv":[["ID","Parameter_ID","Description"],["GB132-1","GB132","present"]],
        "values.csv":[["ID","Language_ID","Parameter_ID","Value","Code_ID","Comment","Source","Source_comment","Coders"],["one","engl1234","GB132","1","GB132-1","","ref","p1","X"],["two","engl1234","GB030","?","","unknown","","","X"]],
        }
        spec={}
        for n,rows in files.items():
            p=base/n
            with p.open("w",encoding="utf8",newline="") as f:csv.writer(f).writerows(rows)
            b=p.read_bytes();spec[n]=(len(b),hashlib.sha256(b).hexdigest())
        for obj in (patch.object(g,"FILES",spec),patch.object(g,"COUNTS",(1,2,2,1)),patch.object(g,"META",json.dumps(spec,sort_keys=True))):
            obj.start();self.addCleanup(obj.stop)
    def test_unknown_distinct_from_absence(self):
        self.assertEqual(g.build(self.root),{"varieties":1,"features":2,"observations":2,"unknown":1})
        self.assertTrue(g.ready(self.root))
        self.assertEqual(g.lookup("English","gender",self.root)[0]["meaning"],"unknown")
        self.assertFalse(g.lookup("English","gender",self.root,known_only=True))
        self.assertEqual(g.lookup("en","GB132",self.root)[0]["meaning"],"present")
        self.assertIn("GB132",g.translation_hint("en",self.root))
        self.assertIn("English",g.question("What is English grammar?",self.root))
    def test_missing_source(self):
        (g._dir(self.root)/"values.csv").unlink()
        with self.assertRaises(ValueError):g.build(self.root)
        self.assertFalse(g.ready(self.root))
if __name__=="__main__":unittest.main()
