import unittest
from deepthort_local import translation_reference_wiki_appendix as data, translation_reference_conlangs as route
from deepthort_local.translation_reference_db import reference_question
class WikiAppendixTests(unittest.TestCase):
    def test_source_coverage(self):
        self.assertEqual(data.verify()['conlang:dothraki']['lexical_records'],58)
        self.assertEqual(data.verify()['conlang:high-valyrian']['lexical_records'],281)
        self.assertEqual(data.verify()['conlang:high-valyrian']['senses'],373)
    def test_actual_lookup(self):
        self.assertEqual(data.lookup('Dothraki','anha')[0]['senses'][0]['text'],'I (first person singular pronoun)')
        self.assertEqual(data.lookup('Dothraki','horse',reverse=True)[0]['word'],'hrazef')
        r=data.lookup('High Valyrian','dragon',reverse=True)[0]
        self.assertEqual(r['word'],'zaldrīzes')
        self.assertIn('PermanentLink',r['source'])
        self.assertFalse(data.lookup('High Valyrian','zaldrizes')) # diacritics not silently removed
    def test_product_routing(self):
        self.assertEqual(route.named_language('High Valyrian'),('High Valyrian','conlang:high-valyrian'))
        self.assertIn('zaldrīzes',route.hint('conlang:high-valyrian','zaldrīzes'))
        self.assertIn('anha',reference_question('What does "anha" mean in Dothraki?'))
        self.assertIn('No matching lexical entry',data.question('What does "unattested-word" mean in Dothraki?'))
        self.assertFalse(data.question('Dothraki is interesting.'))
