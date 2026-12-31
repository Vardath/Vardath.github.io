import hashlib, struct, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from deepthort_local import translation_reference_ido as m, translation_reference_db as db

class IdoDyerReference(unittest.TestCase):
    def setUp(self):
        t=tempfile.TemporaryDirectory();self.addCleanup(t.cleanup);self.root=Path(t.name);base=m._base(self.root);base.mkdir()
        source={"LICENSE":b"Synthetic test source only."}
        expected={}
        for d,word,target in (("en-io","whole","tota"),("io-en","tota","whole")):
            a=f'<b dict-key="{word}">{word}:</b> {target}.'.encode()
            b=b'<b dict-key="Capital">Capital:</b> recovered.'
            data=a+b
            idx=b''.join(k.encode()+b'\0'+struct.pack('>II',0,len(a)) for k in (word,word,""))
            expected[d]=(3,2,1,1)
            source[f'{d}/{d}.dict']=data;source[f'{d}/{d}.idx']=idx
            source[f'{d}/{d}.ifo']=f'wordcount=2\nidxfilesize={len(idx)}\n'.encode()
        specs={name:{"path":name,"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest()} for name,data in source.items()}
        for name,data in source.items():
            path=base/name;path.parent.mkdir(exist_ok=True);path.write_bytes(data)
        for attr,val in (("FILES",specs),("EXPECTED",expected),("META",{"schema":1,"synthetic":True})):
            p=patch.object(m,attr,val);p.start();self.addCleanup(p.stop)
    def test_complete_aliases_and_unindexed_article(self):
        self.assertEqual(m.build(self.root,0),m.EXPECTED)
        self.assertEqual(m.verify(self.root),m.EXPECTED)
        self.assertTrue(m.ready(self.root))
        self.assertEqual(m.lookup('io','tota',self.root)[0]['definition'],'tota: whole.')
        self.assertEqual(m.lookup('io','whole',self.root,reverse=True)[0]['definition'],'whole: tota.')
        self.assertTrue(m.lookup('io','Capital',self.root,reverse=True)[0]['recovered'])
        self.assertEqual(m.lookup('io','',self.root),[])
    def test_app_routes_hints_and_question_without_general_model(self):
        m.build(self.root,0)
        self.assertIn('tota',db.target_translation_hint('en','Ido','whole',self.root,1000))
        self.assertIn('whole',db.target_translation_hint('io','English','tota',self.root,1000))
        self.assertIn('whole',db.reference_question('What does "tota" mean in Ido?',self.root,1200))
        self.assertIn('tota',db.reference_question('What is the Ido word for "whole"?',self.root,1200))
        self.assertEqual(m.translation_hint('io','de','whole',self.root), '')
    def test_tamper(self):
        m.build(self.root,0);p=m._base(self.root)/'en-io/en-io.dict';p.write_bytes(p.read_bytes()+b'x')
        with self.assertRaises(ValueError):m.verify(self.root)
    def test_reject_overlap(self):
        idx=b'a\0'+struct.pack('>II',0,4)+b'b\0'+struct.pack('>II',2,4)
        with self.assertRaises(ValueError):m._parse(idx,b'abcdef')

class IdoGrammarTest(unittest.TestCase):
    def test_complete_historical_ocr(self):
        from deepthort_local import translation_reference_ido_grammar as g
        c=g.coverage()
        self.assertEqual(c["bytes"],358574)
        self.assertEqual(c["characters"],356324)
        self.assertIn("not proofread",c["scope"])
        self.assertIn("personal pronouns",g.question("Explain Ido grammar and pronouns").lower())
        self.assertIn("gender is unnecessary",g.translation_hint("io","en","Lu venis.",600))
        self.assertEqual(g.translation_hint("en","io","Lu venis.",600),"")
        self.assertEqual(g.question("Explain German pronouns"),"")
