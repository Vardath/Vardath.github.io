import hashlib,zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from deepthort_local import translation_reference_cldr as c

class FullCldr(TestCase):
    def test_full_locale_union_and_semantic_label_matching(self):
        with TemporaryDirectory() as folder:
            root=Path(folder);base=c._base(root);base.mkdir()
            english='<ldml><dates><calendars><calendar type="gregorian"><days><day type="mon">Monday</day><day type="tue">Tuesday</day></days></calendar></calendars></dates><localeDisplayNames><territories><territory type="NZ">New Zealand</territory></territories></localeDisplayNames><misc><word>ordinary</word></misc></ldml>'
            swahili='<ldml><dates><calendars><calendar type="gregorian"><days><day type="mon">Jumatatu</day><day type="tue" draft="unconfirmed">Jumanne</day></days></calendar></calendars></dates><localeDisplayNames><territories><territory type="NZ">Nyuzilandi</territory></territories></localeDisplayNames><misc><word>kawaida</word></misc></ldml>'
            manifest={}
            for name,items in [('a.zip',{'common/main/en.xml':english}),('b.zip',{'common/main/en.xml':english,'common/main/sw.xml':swahili,'common/supplemental/plurals.xml':'<supplementalData><plurals><pluralRules locales="sw"><pluralRule count="one">i = 1 @integer 1</pluralRule></pluralRules></plurals></supplementalData>'})]:
                p=base/name
                with zipfile.ZipFile(p,"w") as z:
                    z.writestr("LICENSE","Unicode-3.0 fixture")
                    for k,v in items.items():z.writestr(k,v)
                blob=p.read_bytes();manifest[name]={"bytes":len(blob),"sha256":hashlib.sha256(blob).hexdigest(),"sha512":hashlib.sha512(blob).hexdigest()}
            with patch.object(c,"MANIFEST",manifest),patch.object(c,"EXPECTED_LOCALES",2),patch.object(c,"EXPECTED_COUNTS",{}):
                self.assertFalse(c.ready(root))
                self.assertEqual(c.build(root,0)["locales"],2)
                self.assertTrue(c.ready(root))
                hits=c.candidates("sw","en",["Jumatatu","Nyuzilandi","Jumanne","kawaida"],root)
                self.assertEqual(hits["Jumatatu"][0]["target"],"Monday")
                self.assertEqual(hits["Nyuzilandi"][0]["target"],"New Zealand")
                self.assertNotIn("Jumanne",hits);self.assertNotIn("kawaida",hits)
                self.assertIn("Monday",c.translation_hint("sw","en","Jumatatu",root))
                self.assertEqual(c.locale_rules("sw",root,"pluralRules")[0]["kind"],"pluralRules")
                self.assertIn("cardinal",c.grammatical_hint("sw",root))
                self.assertFalse(c.candidates("sw","de",["Jumatatu"],root))
                (base/"b.zip").write_bytes(b"corrupt")
                with self.assertRaises(ValueError):c.verify(root)
