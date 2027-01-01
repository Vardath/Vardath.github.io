"""Online-first route safety and truthful reconciliation; no live network."""
import unittest
from unittest.mock import patch
from deepthort_local import book_translation as books
from deepthort_local import translation_online_verification as online
from deepthort_local import translation_specialist as specialist

class InternetFirst(unittest.TestCase):
    policy={'mode':'internet-first','host':online.MYMEMORY}
    request=('English','Bonjour, quatre livres.','French')
    def run_route(self,remote,local):
        order=[]
        def fetch(*a,**kw):
            order.append('online')
            self.assertEqual(kw['explicit_source'],'French')
            self.assertEqual(kw['policy']['mode'],'internet-only')
            return remote
        def translate(*a,**kw):
            order.append('local')
            self.assertEqual(a[4],self.request[1])
            return local
        with patch.object(online,'current',return_value=self.policy),patch.object(online,'internet_only',side_effect=fetch),patch.object(books,'_translate_fragment_local',side_effect=translate):
            self.assertEqual(books.inline_request('Translate from French to English: Bonjour, quatre livres.'),self.request)
            result=books.translate_inline(None,'test',self.request,lambda:False)
        self.assertEqual(order,['online','local'])
        return result
    def test_exact_agreement_not_human_verified(self):
        r=self.run_route(('draft','Hello, four books.','remote'),('draft','Hello, four books.','local'))
        self.assertIn('agree exactly',r);self.assertIn('not independently human-verified',r)
    def test_conflict_no_winner(self):
        r=self.run_route(('draft','Hello, five books.','remote'),('draft','Hello, four books.','local'))
        self.assertIn('No automatic winner',r);self.assertIn('five books',r);self.assertIn('four books',r)
    def test_quota_falls_back(self):
        r=self.run_route(('uncertain','','quota'),('draft','Hello, four books.','local'))
        self.assertIn('Local fallback',r);self.assertIn('four books',r)
    def test_local_unavailable_online_not_certified(self):
        r=self.run_route(('draft','Hello, four books.','remote'),('untranslated','','local failed'))
        self.assertIn('Translation uncertain',r);self.assertIn('four books',r)
    def test_sensitive_long_and_gap_kept_local(self):
        for source in ('Bonjour, mon password est privé.', 'Bonjour. '*80, 'Bonjour [illegible] ici.'):
            with self.subTest(source=source[:30]),patch.object(online,'current',return_value=self.policy),patch.object(online,'internet_only',side_effect=AssertionError('Source transmitted')),patch.object(specialist,'available_for_app',return_value=[]),patch.object(books,'_translate_fragment_local',return_value=('draft','Local output.','local')):
                r=books.translate_inline(None,'test',('English',source,'French'),lambda:False)
                self.assertIn('Local output.',r)
    def test_document_fragment_uses_local_without_network(self):
        with patch.object(online,'current',return_value=self.policy),patch.object(online,'verify',side_effect=AssertionError('Document transmitted')),patch.object(online,'internet_only',side_effect=AssertionError('Document transmitted')),patch.object(books,'_translate_fragment_local',return_value=('draft','Local output.','local')):
            r=books._translate_fragment(None,'test','English','document','Bonjour',lambda:False)
            self.assertEqual(r,('draft','Local output.','local'))
    def test_cancel_no_local_after_remote_stop(self):
        with patch.object(online,'current',return_value=self.policy),patch.object(online,'internet_only',side_effect=InterruptedError),patch.object(books,'_translate_fragment_local',side_effect=AssertionError('Started local after cancellation')):
            with self.assertRaises(InterruptedError):books.translate_inline(None,'test',self.request,lambda:False)

if __name__=='__main__':unittest.main()
