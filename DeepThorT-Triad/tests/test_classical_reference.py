from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from deepthort_local import classical_reference as c
import hashlib,io,zipfile

class ClassicalReferenceTests(TestCase):
    def test_request_routing(self):
        for prompt in ['What would happen if I translate Sanskrit?', 'Can I translate Biblical Hebrew?', 'Summarise these texts', 'Translate into Spanish']:
            self.assertIsNone(c.requested(prompt))
        self.assertEqual(c.requested('What is the English translation of the attached Sanskrit verse?'),'sanskrit')
        self.assertEqual(c.requested('Translate the attached Biblical Hebrew phrase into English.'),'hebrew')
    def test_download_is_fixed_and_reused(self):
        with TemporaryDirectory() as t:
            root=Path(t);payload=b'public reference';record=('https://example.invalid/file',len(payload),hashlib.sha256(payload).hexdigest())
            with patch.dict(c.PACKS,{'rigveda.csv':record,'rigveda-griffith.txt':record}),patch.object(c.urllib.request,'urlopen',side_effect=lambda *args,**kwargs:io.BytesIO(payload)) as fetch:
                c.prepare('Translate the attached Sanskrit verse',root);c.prepare('Translate the attached Sanskrit verse',root)
                self.assertEqual(fetch.call_count,2)
                self.assertEqual(fetch.call_args.args[0].full_url,record[0])
                self.assertEqual((root/'rigveda.csv').read_bytes(),payload)
                (root/'rigveda.csv').write_bytes(b'invalid')
                with self.assertRaises(ValueError):c.prepare('Translate the attached Sanskrit verse',root)
    def test_unknown_or_duplicate_sanskrit_source_does_not_match(self):
        columns='book#chapter#strophe#verse#position#word#substring_position#surface_form#lemma#coarse_pos#case#number#gender#person#tense_mode#synsets\n'
        row='1#2#3#1#1#deva#1#deva#deva#NOUN#2#1#1#_#_#deity~1~2\n'
        with TemporaryDirectory() as t:
            p=Path(t)/'ref.csv';p.write_text(columns+row,encoding='utf8')
            self.assertEqual(c.sanskrit('देव',p)['edition'],'Ṛgveda 1.2.3')
            self.assertIsNone(c.sanskrit('अग्नि',p))
            p.write_text(columns+row+row.replace('1#2#3#','1#2#4#'),encoding='utf8')
            self.assertIsNone(c.sanskrit('देव',p))
    def test_published_edition_numbers_must_match_and_credit_remains_distinct(self):
        with TemporaryDirectory() as t:
            p=Path(t)/'griffith.txt'
            p.write_text('MANDALA 1\nHYMN 2\n1. first\n2. next\nHYMN 3\n1. other',encoding='utf8')
            out=c.griffith_stanza(p,'1.2.2',{1,2})
            self.assertEqual(out['quoted_published_translation'],'next')
            self.assertTrue(out['reference_only'])
            self.assertIn('Griffith',out['credit'])
            self.assertIsNone(c.griffith_stanza(p,'1.2.2',{1,2,3}))
            self.assertIsNone(c.griffith_stanza(p,'1.2.3',{1,2}))
    def test_hebrew_exact_consonants_and_lexical_evidence(self):
        with TemporaryDirectory() as t:
            p=Path(t);archive=p/'b.zip';lex=p/'lex.xml'
            with zipfile.ZipFile(archive,'w') as z:
                z.writestr('morphhb-'+'a'*40+'/wlc/Test.xml','<osis><verse osisID="Test.1.1"><w lemma="123" morph="HN">שָלוֹם</w></verse></osis>')
            lex.write_text('<lexicon><entry id="H123"><meaning>peace</meaning></entry></lexicon>',encoding='utf8')
            self.assertEqual(c.hebrew('שלום',archive,lex)['terms'][0][-1],'peace')
            self.assertIsNone(c.hebrew('מלך',archive,lex))
