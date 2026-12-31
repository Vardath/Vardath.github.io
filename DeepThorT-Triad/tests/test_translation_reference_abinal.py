import hashlib
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from deepthort_local import translation_reference_abinal as a, translation_reference_classical as c

FIXTURE=b'''<DjVuXML><BODY><OBJECT usemap="dictionnairemalg00abin_0001.djvu"><HIDDENTEXT><PARAGRAPH><LINE><WORD>R&#226;n&#244;,</WORD><WORD>s.</WORD><WORD>Eau.</WORD></LINE><LINE><WORD>Rano</WORD><WORD>madio.</WORD></LINE></PARAGRAPH></HIDDENTEXT></OBJECT><OBJECT usemap="dictionnairemalg00abin_0002.djvu"><HIDDENTEXT/></OBJECT></BODY></DjVuXML>'''

class AbinalReferenceTests(unittest.TestCase):
    def test_pinned_full_source(self):
        s=c.sources()[a.NAME]
        self.assertEqual(s['counts'],{'dictionnairemalg00abin_djvu.xml':844})
        self.assertEqual(s['expected_word_count'],535671)
        self.assertEqual(set(s['files']),set(a.URLS))
        for f in s['files']:
            self.assertEqual(s['files'][f]['url'],a.URLS[f])

    def test_index_and_cautious_bilingual_lookup(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);base=root/'classical-lexica'/a.NAME;base.mkdir(parents=True)
            file='dictionnairemalg00abin_djvu.xml';(base/file).write_bytes(FIXTURE)
            spec=dict(c.sources()[a.NAME],files={file:{'bytes':len(FIXTURE),'sha256':hashlib.sha256(FIXTURE).hexdigest()}},counts={file:2},expected_word_count=5,expected_ocr_lines=2,expected_blank_pages=1,expected_headword_candidates=1)
            with patch.object(c,'sources',return_value={a.NAME:spec}):
                v=c.build(a.NAME,root,reserve_bytes=0)
                self.assertEqual(v['headword_candidates'],1)
                self.assertEqual(v['blank_pages'],1)
                mg=a.lookup('mg','rano',root)
                self.assertEqual(mg[0]['match_kind'],'possible_headword')
                self.assertIn('Eau',mg[0]['excerpt'])
                self.assertEqual(mg[0]['ocr_nonempty_line'],1)
                self.assertTrue(mg[0]['ocr_unverified'])
                self.assertEqual(a.lookup('fr','eau',root)[0]['match_kind'],'word_occurrence')
                self.assertEqual(a.lookup('en','water',root),[])
                self.assertEqual(c.lookup('mg','rano',root),[])
                self.assertIn('verify scan',a.hint('mg','rano',root))
                self.assertEqual(a.hint('mg','rano',root,max_chars=10),'')
                from deepthort_local.translation_neural import contextual_reference_candidates
                candidates=contextual_reference_candidates('Rano madio.', 'mg','en',root=root)
                historical=[row for row in candidates if row[0]=='historical-fr-ocr']
                self.assertEqual(len(historical),1)
                self.assertEqual(historical[0][1],'rano')
                self.assertIn('Eau',historical[0][2])
