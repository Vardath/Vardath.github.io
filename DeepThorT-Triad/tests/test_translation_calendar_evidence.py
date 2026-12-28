import unittest
from deepthort_local.translation_calendar_evidence import clock_mentions,conflict,review_hint
class CalendarEvidenceTests(unittest.TestCase):
    def test_half_before(self):
        for source,code,want in [('um halb neun','de','8:30'),('klokken halv fem','nb','4:30'),('klokken halv syv','da','6:30'),('klockan halv tio','sv','9:30')]:
            with self.subTest(source=source):self.assertEqual(clock_mentions(source,code)[0]['clock_modulo_12'],want)
    def test_explicit_minutes_and_wrong_clock(self):
        source='Treffen Sie uns um halb sechs, nicht um sechs Uhr zwanzig.'
        receipt={'pair':'de-en'}
        self.assertFalse(conflict(source,'Meet us at 5:30, not at 6:20.','English',receipt))
        self.assertTrue(conflict(source,'Meet us at half past six, not at six twenty.','English',receipt))
        self.assertIn('5:30',review_hint(source,'English',receipt))
    def test_date_omission_in_clear_context(self):
        receipt={'pair':'en-fr'}
        self.assertTrue(conflict('Return it by Tuesday.','Veuillez le rendre.','French',receipt))
        self.assertFalse(conflict('Return it by Tuesday.','Rendez-le avant mardi.','French',receipt))
        self.assertFalse(conflict('Tuesday is my cat.','Mon chat est ici.','French',receipt))
    def test_no_identifier_or_bare_number(self):
        self.assertEqual(clock_mentions('Invoice 18.30, model twelve, number 6','en'),[])
        self.assertEqual(clock_mentions('halb zehn','de'),[])
    def test_only_after_qualifier_hint(self):
        hint=review_hint('Beginnen Sie erst wenn der Motor stillsteht.','English',{'pair':'de-en'})
        self.assertIn('only after/not until',hint)
        self.assertIn('"restrictive_temporal_qualifier": true',hint)
