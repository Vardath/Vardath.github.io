import bz2, json, unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from deepthort_local import translation_reference_lexemes as w

def entity(id,lang,code,lemma,forms=(),senses=(),claims=None):
    return {"type":"lexeme","id":id,"language":lang,"lexicalCategory":"Q1084",
            "lemmas":{code:{"language":code,"value":lemma}},
            "forms":[{"id":id+"-F"+str(i),"representations":{code:{"language":code,"value":f}},"grammaticalFeatures":["Q146786"],"claims":{}} for i,f in enumerate(forms,1)],
            "senses":[{"id":id+"-S"+str(i),"glosses":{"en":{"language":"en","value":s}},"claims":{}} for i,s in enumerate(senses,1)],
            "claims":claims or {}}

class WikidataLexemesTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.base=w._base(self.root);self.base.mkdir()
        self.p=self.base/w.NAME
        self.rows=[entity("L1","Q1860","en","water",["waters"],["a liquid","a river"]),
                   entity("L2","Q150","fr","eau",["eaux"],["water"],{"P5191":[{"rank":"normal","references":[{"hash":"test-data"}]}]}),
                   entity("L3","Q1860","en","water",[],["to supply water"])]
        self.make()
    def make(self,ending="]"):
        self.p.write_bytes(bz2.compress(("[\n"+",\n".join(json.dumps(r) for r in self.rows)+"\n"+ending+"\n").encode()))
        w._write(self.base/"source.json",dict(url=w.URL,license=w.LICENSE,bytes=self.p.stat().st_size,sha256=w._hash(self.p),modified="fixture"))
    def test_all_and_exact(self):
        r=w.build(self.root,reserve_bytes=0)
        self.assertEqual((r["lexemes"],r["language_entities"],r["forms"],r["senses"]),(3,2,5,4))
        self.assertEqual(len(w.lookup("en","water",self.root)),2)
        self.assertFalse(w.lookup("fr","water",self.root))
        r=w.lookup("fr","eaux",self.root)[0]
        self.assertEqual(r["entity"]["id"],"L2")
        self.assertEqual(r["entity"]["claims"]["P5191"][0]["references"][0]["hash"],"test-data")
        self.assertEqual(r["license"],"CC0 1.0")
        self.assertIn("water",w.translation_hint("fr","les eaux",self.root))
        self.assertTrue(w.ready(self.root))
    def test_incomplete_input_is_not_ready(self):
        self.make(ending="")
        with self.assertRaises(ValueError):w.build(self.root,reserve_bytes=0)
        self.assertFalse(w.ready(self.root))
    def test_bad_hash(self):
        self.p.write_bytes(self.p.read_bytes()+b"bad")
        with self.assertRaises(ValueError):w.build(self.root,reserve_bytes=0)
        self.assertFalse(w.ready(self.root))

if __name__=="__main__":unittest.main()
