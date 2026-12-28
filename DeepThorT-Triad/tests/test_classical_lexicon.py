import unittest,tempfile
from pathlib import Path
from deepthort_local.classical_lexicon import lookup,language,gloss,words,valid,PACKS

class OfflineLexiconTests(unittest.TestCase):
    def test_language_and_noncommand(self):
        for question,k in [('Translate this Old English text','old english'),('Translate Biblical Aramaic literally','aramaic'),('Translate Koine Greek','ancient greek'),('Translate Gothic text','gothic'),('Translate Vedic Sanskrit','sanskrit')]:
            self.assertEqual(language(question),k)
        for question in ['What if I translate Greek?','Compare the undeciphered Voynich to Latin','Translate Rongorongo into Latin','What is Latin grammar?','Translate this English text into Latin']:
            self.assertIsNone(language(question))
    def test_word_boundaries(self):
        self.assertEqual(words('Hǣlend, Hǣlend; ἔστιν, 𐌰𐌱𐌰.'),['Hǣlend','ἔστιν','𐌰𐌱𐌰'])
    def test_aliases_and_ambiguous_accents(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'dictionary.tsv'
            path.write_text('λόγος|λόγου\t<i>noun</i><br><ol><li>word; account</li></ol>\n'
                            'λόγος\t<i>noun</i> alternative sense\n',encoding='utf8')
            rows=lookup('λόγου λογος ἀβγ',path,'ancient greek')
            self.assertEqual(rows[0]['match'],'exact form/alias')
            self.assertIn('word',rows[0]['candidates'][0]['meaning_options'])
            self.assertEqual(rows[1]['match'],'accent-folded, ambiguous')
            self.assertEqual(rows[2]['match'],'no entry found')
    def test_no_markup(self):
        self.assertEqual(gloss('<i>noun</i><br><li>river</li>'),'noun; river')
    def test_pinned_data_manifest(self):
        self.assertEqual(len(PACKS),18)
        self.assertTrue(all(len(i['sha256'])==64 and i['bytes']>0 for i in PACKS.values()))
class LexiconPacketContractTests(unittest.TestCase):
    def test_ordinary_attachment_routes_lexical_evidence(self):
        from unittest.mock import patch
        from deepthort_local.chat_capabilities import interactive_attachment_packet
        with tempfile.TemporaryDirectory() as folder:
            source=Path(folder)/'source.txt';source.write_text('Agricola aquam portat.',encoding='utf8')
            q='Translate this Latin text literally and provide word meanings.'
            entries=[{'filename':'source.txt','language':'Latin','credit':'test fixture only','terms':[{
                'form':'aquam','match':'exact form/alias','candidates':[{'lemma_or_headword':'aqua','meaning_options':'water'}]}]}]
            with patch('deepthort_local.classical_lexicon.evidence',return_value=entries) as aid:
                packet=interactive_attachment_packet(q,[str(source)])
            aid.assert_called_once()
            self.assertIn('Source-form dictionary candidates, not a verified translation',packet)
            self.assertIn('Agricola aquam portat.',packet)
            self.assertIn('aquam',packet)
            self.assertIn('water',packet)
            self.assertTrue(packet.endswith(q))
if __name__=='__main__':unittest.main()
