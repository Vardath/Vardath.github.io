"""Test SLQ lexical source shape, isolated lookup and complete integrity."""
import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from deepthort_local import translation_reference_slq as slq
from deepthort_local import translation_reference_db as db

class SLQTest(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name);self.base=self.root/"slq-wordlists";self.base.mkdir()
        csvs={
            "nggerikudi.csv":"English,Example Language\nArm,Dapa\n",
            "nggerrikwidhi.csv":"English,Example Language\nArm,Dapa\n",
            "numbers.csv":"Language and location,1 (One),2 (Two),3 (Three),4 (Four),5 (Five/hand),Many\nExample Language (North),Aba,Baba,-,-,,\n",
            "say-gday.csv":"Language and Location,Greeting word,Pronunciation\nExample Language [North],Huru = good day,Hoo-roo\n",
            "tsi-words.csv":"English,Example Language,Other Language\nBook,Buku,Buku\n"
        }
        data={"source":"https://www.data.qld.gov.au/dataset/3fa7a159-f280-48f9-9a83-9209f73942ef","license":"CC-BY-4.0","files":{}}
        for name,text in csvs.items():
            payload=text.encode();(self.base/name).write_bytes(payload)
            data["files"][name]={"bytes":len(payload),"sha256":hashlib.sha256(payload).hexdigest(),"url":data["source"]+"/resource/00000000-0000-0000-0000-000000000000/download/"+name}
        m=patch.object(slq,"manifest",return_value=data);m.start();self.addCleanup(m.stop)
        e=patch.object(slq,"EXPECTED",{"nggerikudi.csv":1,"numbers.csv":2,"say-gday.csv":1,"tsi-words.csv":2});e.start();self.addCleanup(e.stop)
    def test_complete_and_duplicate(self):
        self.assertTrue(slq.ready(self.root))
        self.assertEqual(slq.verify(self.root)["records"],6)
        self.assertEqual(slq.acquire(self.root,reserve_bytes=0),self.base)
        rows=slq._installed_rows(self.root)
        self.assertEqual(len(slq.lookup(rows,"Example Language","Dapa")),1)
        self.assertEqual(slq.lookup(rows,"Example Language","Book",reverse=True)[0]["form"],"Buku")
        self.assertFalse(slq.lookup(rows,"Example Language","-"))
        self.assertFalse(slq.lookup(rows,"Unrelated Language","Buku"))
        self.assertEqual(slq.lookup(rows,"Example Language","Huru")[0]["gloss"],"good day")
        self.assertEqual(slq.lookup(rows,"Example Language (North)","Aba")[0]["gloss"],"1 (One)")
    def test_ordinary_reference_route_present(self):
        r=db.reference_question('What is the meaning of "Dapa" in Example Language?',self.root)
        self.assertIn('"gloss": "Arm"',r);self.assertIn("CC BY 4.0",r)
        self.assertIn('Buku',slq.question('Example Language word for "Book"',self.root))
        self.assertIn("untrusted quoted",r)
        self.assertNotIn("Other Language",r)
        self.assertEqual(slq.question('Meaning of "Buku" in Example Language and Other Language',self.root),"")
        self.assertEqual(slq.question('write a story using Example Language',self.root),"")
    def test_changed_source_refused(self):
        (self.base/"nggerikudi.csv").write_bytes(b"bad")
        self.assertFalse(slq.ready(self.root))
        self.assertEqual(slq.question('Example Language word for "Arm"',self.root),"")
        with self.assertRaises(ValueError):slq.acquire(self.root,reserve_bytes=0)
