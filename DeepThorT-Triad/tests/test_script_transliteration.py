import unittest
from deepthort_local.script_transliteration import devanagari_iast

class ScriptTransliterationTests(unittest.TestCase):
    def test_independent_vowels_marked_vowels_and_special_consonants(self):
        self.assertEqual(devanagari_iast('अ आ इ ई उ ऊ ऋ ॠ ऌ ॡ ए ऐ ओ औ'),
                         'a ā i ī u ū ṛ ṝ ḷ ḹ e ai o au')
        self.assertEqual(devanagari_iast('क का कि की कु कू कृ कॄ कॢ कॣ के कै को कौ'),
                         'ka kā ki kī ku kū kṛ kṝ kḷ kḹ ke kai ko kau')
        self.assertEqual(devanagari_iast('श ष ञ ङ ण ट ढ ळ'), 'śa ṣa ña ṅa ṇa ṭa ḍha ḷa')

    def test_clusters_layout_and_visarga(self):
        self.assertEqual(devanagari_iast('संस्कृतम् ।\nशान्तिः ॥'), 'saṃskṛtam |\nśāntiḥ ||')
        self.assertEqual(devanagari_iast('कर्म १२३।'), 'karma 123|')

    def test_unknown_or_ambiguous_source_not_lost(self):
        for source in ('क॑','क़','अि','कa','no script','क\u200d','क्ि'):
            with self.assertRaises(ValueError,msg=source):
                devanagari_iast(source)
