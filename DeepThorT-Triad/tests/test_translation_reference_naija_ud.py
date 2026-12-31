import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from deepthort_local import translation_reference_syntax as syntax
from deepthort_local import translation_reference_naija_ud as naija

DATA=("# sent_id = synthetic-a\n# speaker_age = not-indexed\n# sound_url = https://example.invalid/private-metadata\n"
      "# text_orthographic = I dey read book.\n# text_en = I am reading a book.\n\n"
      "# sent_id = synthetic-b\n# text_en = This missing source cannot be indexed.\n\n").encode()
class NaijaAlignedTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.pack='pcm-fixture'
        spec={'sha256':hashlib.sha256(DATA).hexdigest(),'bytes':len(DATA)}
        for p in (patch.dict(syntax.SOURCES,{self.pack:spec},clear=True),patch.dict(naija.PACKS,{self.pack:(2,1)},clear=True)):
            p.start();self.addCleanup(p.stop)
        syntax._paths(self.pack,self.root)[0].write_bytes(DATA)
    def test_full_count_bidirectional_and_metadata_excluded(self):
        self.assertEqual(naija.build(self.root),{self.pack:1})
        self.assertTrue(naija.ready(self.root))
        a=naija.exact_examples('pcm','en','I dey read book.',self.root)
        self.assertEqual(a[0]['translation'],'I am reading a book.')
        b=naija.exact_examples('en','pcm','I am reading a book.',self.root)
        self.assertEqual(b[0]['translation'],'I dey read book.')
        self.assertNotIn('speaker',str(a));self.assertNotIn('sound_url',str(a))
        self.assertEqual(naija.exact_examples('pcm','en','I dey read book. Extra.',self.root),[])
        self.assertEqual(naija.exact_examples('sw','en','I dey read book.',self.root),[])
        self.assertEqual(naija.translation_hint('pcm','en','I dey read book.',self.root,max_chars=10),'')
        self.assertIn('quoted evidence',naija.translation_hint('pcm','en','I dey read book.',self.root))
    def test_no_source_or_changed_source(self):
        self.assertFalse(naija.ready(self.root))
        self.assertEqual(naija.exact_examples('pcm','en','I dey read book.',self.root),[])
        naija.build(self.root)
        syntax._paths(self.pack,self.root)[0].write_bytes(DATA+b'x')
        with self.assertRaisesRegex(ValueError,'integrity'):naija.verify(self.root)
