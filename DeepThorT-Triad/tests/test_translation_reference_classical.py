import hashlib,unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from deepthort_local import translation_reference_classical as c

class ClassicalReferenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.spec={}
        p=patch.object(c,"sources",return_value=self.spec);p.start();self.addCleanup(p.stop)
        self.make("greek","grc","tei",'<root><entryFree key="lo/gos"><orth>lo/gos</orth><sense><tr>word, account</tr></sense></entryFree><entryFree key="a)/lfa"><orth>a)/lfa</orth><sense>alpha</sense></entryFree></root>',2)
        self.make("sanskrit","sa","slp1",'<L>1<k1>agni<k2>agni\nfire\n<LEND>\n<L>2<k1>kAla<k2>kAla\ntime\n<LEND>\n<L>3<k1>kala<k2>kala\npart\n<LEND>\n',3)
    def make(self,name,code,fmt,raw,count):
        data=raw.encode()
        self.spec[name]={"repo":"test/reference","revision":"test","language":code,"format":fmt,"license":"CC BY 4.0","citation":"Test dictionary","files":{"data":{"bytes":len(data),"sha256":hashlib.sha256(data).hexdigest()}},"counts":{"data":count}}
        d=c._dir(name,self.root);d.mkdir(parents=True);(d/"data").write_bytes(data)
    def test_full_original_and_lookup(self):
        self.assertEqual(c.build("greek",self.root,0)["entries"],2)
        self.assertEqual(c.build("sanskrit",self.root,0)["entries"],3)
        self.assertTrue(c.ready(self.root))
        self.assertIn("word",c.lookup("Ancient Greek","λόγος",self.root)[0]["glosses"][0])
        self.assertIn("fire",c.lookup("Sanskrit","अग्नि",self.root)[0]["glosses"][0])
        self.assertEqual(c.lookup("Sanskrit","kāla",self.root)[0]["glosses"],["time"])
        self.assertEqual(c.lookup("Sanskrit","kala",self.root)[0]["glosses"],["part"])
        self.assertFalse(c.lookup("Latin","λόγος",self.root))
        self.assertIn("not contextual translation",c.hint("grc","λόγος",self.root))
        self.assertEqual(c.verify_all(self.root)["greek"]["entries"],2)
    def test_corrupt_source_refused(self):
        path=c._dir("greek",self.root)/"data";path.write_bytes(path.read_bytes()+b"corrupt")
        with self.assertRaises(ValueError):c.build("greek",self.root,0)
        self.assertFalse(c.ready(self.root))

if __name__=="__main__":unittest.main()
