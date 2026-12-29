from pathlib import Path
from tempfile import TemporaryDirectory
import unittest,zipfile
from deepthort_local import translation_reference_geonames as g

class GeoNamesTests(unittest.TestCase):
    def setUp(self):
        self.tmp=TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);base=g._base(self.root);base.mkdir()
        rows=["11\tMünchen\tMunchen\t\t0\t0\tP\tPPL\tDE\t\t\t\t\t\t1000000\t\t\t\t2000-01-01",
              "12\tSpringfield\tSpringfield\t\t0\t0\tP\tPPL\tUS\t\t\t\t\t\t1000\t\t\t\t2000-01-01"]
        aliases=["1\t11\ten\tMunich\t1\t\t\t\t\t",
                 "2\t11\tde\tMünchen\t1\t\t\t\t\t",
                 "3\t11\tfr\tMunich\t1\t\t\t\t\t",
                 "4\t11\tde\tMinga\t\t\t1\t1\t1900\t1950",
                 "5\t11\twkdt\tQ1726\t\t\t\t\t\t",
                 "6\t12\ten\tSpringfield\t1\t\t\t\t\t"]
        for n,items in (("allCountries.zip",rows),("alternateNamesV2.zip",aliases)):
            p=base/n
            with zipfile.ZipFile(p,"w") as z:
                z.writestr(g.FILES[n][0],"\n".join(items)+"\n")
                if n=="alternateNamesV2.zip":z.writestr("iso-languagecodes.txt","en\teng\n")
            g._write_json(p.with_suffix(p.suffix+".json"),dict(url=g.BASE+n,bytes=p.stat().st_size,sha256=g._hash(p),license=g.LICENSE,modified="test fixture"))
    def test_full_lookup_and_receipt(self):
        r=g.build(self.root,reserve_bytes=0)
        self.assertEqual((2,6,4),(r["places"],r["alternate_names"],r["raw_codes"]))
        self.assertTrue(g.ready(self.root))
        x=g.lookup("Munich","en","de",self.root)
        self.assertEqual(x[0]["variants"][0]["name"],"München")
        self.assertTrue(x[0]["variants"][1]["historic"])
        self.assertEqual(x[0]["license"],"CC BY 4.0")
        self.assertEqual(g.lookup("München","de","fr",self.root)[0]["variants"][0]["name"],"Munich")
        self.assertEqual(g.lookup("Munich","","de",self.root)[0]["id"],11)
        self.assertFalse(g.lookup("Munich","en","wkdt",self.root))
        self.assertFalse(g.lookup("unrelated","en","de",self.root))
        self.assertIn("München",g.translation_hint("en","de","I live in Munich.",self.root))
        self.assertFalse(g.translation_hint("en","en","Munich",self.root))
        from deepthort_local.translation_reference_db import reference_question
        self.assertIn("München",reference_question('What is the geographic name "Munich" in German?',self.root))
    def test_corrupted_archive_rejected(self):
        p=g._base(self.root)/"allCountries.zip"
        with p.open("ab") as f:f.write(b"damage")
        with self.assertRaises(ValueError):g.build(self.root,reserve_bytes=0)
        self.assertFalse(g.ready(self.root))
    def test_index_preserves_snapshot_and_not_eager_network(self):
        g.build(self.root,reserve_bytes=0)
        self.assertEqual(g.acquire("allCountries.zip",self.root,reserve_bytes=0),g._base(self.root)/"allCountries.zip")
        self.assertEqual(g.verify(self.root)["alternate_names"],6)

if __name__=="__main__":unittest.main()
