"""Focused routing and safety tests; not semantic acceptance or live API calls."""
import unittest
from unittest.mock import patch
from urllib.parse import urlsplit, parse_qs
from deepthort_local import translation_online_verification as online
from deepthort_local import book_translation as books
from deepthort_local import translation_specialist as specialist

class InternetOnly(unittest.TestCase):
    def policy(self,host=online.MYMEMORY):
        return {'mode':'internet-only','host':host}

    def test_actual_chat_bypasses_local(self):
        response={'responseStatus':200,'responseData':{'translatedText':'Hello there.'}}
        with patch.object(online,'current',return_value=self.policy()),patch.object(online,'_request',return_value=response) as wire,patch.object(books,'_translate_fragment_local',side_effect=AssertionError('Local translation called')),patch.object(specialist,'available_for_app',side_effect=AssertionError('Local specialists discovered')):
            req=books.inline_request('Translate from Haitian Creole to English: Bonjou la.')
            self.assertEqual(req,('English','Bonjou la.','Haitian'))
            output=books.translate_inline(None,'test',req,lambda:False)
            self.assertIn('Hello there.',output)
            self.assertIn('not independently human-verified',output)
            self.assertEqual(wire.call_count,1)
            self.assertEqual(parse_qs(urlsplit(wire.call_args.args[1]).query)['langpair'],['ht|en'])

    def test_overlong_and_sensitive_never_sent(self):
        for source in ('a'*501,'Contact test@example.com','my password is private'):
            with self.subTest(source=source),patch.object(online,'_request',side_effect=AssertionError('Sensitive source sent')):
                status,draft,_=online.internet_only(source,'English',lambda:False,explicit_source='French',policy=self.policy())
                self.assertEqual((status,draft),('uncertain',''))

    def test_sensitive_later_fragment_prevents_entire_upload(self):
        source=('Bonjour, voici quatre livres. '*40)+'Mon password est confidentiel.'
        with patch.object(online,'current',return_value=self.policy()),patch.object(online,'_request',side_effect=AssertionError('Source fragment sent')):
            req=books.inline_request('Translate from French to English: '+source)
            self.assertIn('no fragments sent',books.translate_inline(None,'test',req,lambda:False))

    def test_lexical_cancel_propagates(self):
        with patch.object(online,'_request',side_effect=InterruptedError('stopped')):
            with self.assertRaises(InterruptedError):
                online.verify('Bonjour, plusieurs livres.','Hello, several books.','English',lambda:False,explicit_source='French',policy={'mode':'lexical','host':''})

    def test_missing_pair_never_sent(self):
        with patch.object(online,'_request',side_effect=AssertionError('Invalid pair sent')):
            status,draft,_=online.internet_only('Hello','English',lambda:False,explicit_source='English',policy=self.policy())
            self.assertEqual((status,draft),('uncertain',''))

    def test_quota_no_translation(self):
        with patch.object(online,'_request',return_value={'responseStatus':429,'quotaFinished':True}):
            status,draft,note=online.internet_only('Bonjour','English',lambda:False,explicit_source='French',policy=self.policy())
            self.assertEqual((status,draft),('uncertain',''))
            self.assertIn('quota limited',note)

    def test_unchanged_source_uncertain(self):
        with patch.object(online,'_request',return_value={'responseStatus':200,'responseData':{'translatedText':'Bonjour'}}):
            result=online.internet_only('Bonjour','English',lambda:False,explicit_source='French',policy=self.policy())
            self.assertEqual(result[0],'uncertain')

    def test_apertium_unknown_markers(self):
        with patch.object(online,'_request',return_value={'responseStatus':200,'responseData':{'translatedText':'I saw *petit.'}}):
            result=online.internet_only('Je vois le petit.','English',lambda:False,explicit_source='French',policy=self.policy(online.APERTIUM))
            self.assertEqual(result[0],'uncertain')

    def test_network_failure_no_local_fallback(self):
        with patch.object(online,'current',return_value=self.policy()),patch.object(online,'_request',side_effect=OSError('offline')),patch.object(books,'_translate_fragment_local',side_effect=AssertionError('Local fallback called')):
            req=books.inline_request('Translate from French to English: Bonjour.')
            result=books.translate_inline(None,'case',req,lambda:False)
            self.assertIn('untranslated fragment',result)
            self.assertIn('no local fallback used',result)

    def test_softcatala_direct_pair(self):
        with patch.object(online,'_request',return_value={'responseStatus':200,'responseData':{'translatedText':'Good morning.'}}) as wire:
            status,draft,_=online.internet_only('Bon dia','English',lambda:False,explicit_source='Catalan',policy=self.policy(online.SOFTCATALA))
            self.assertEqual((status,draft),('draft','Good morning.'))
            self.assertEqual(parse_qs(urlsplit(wire.call_args.args[1]).query)['langpair'],['cat|eng'])
            self.assertEqual(parse_qs(urlsplit(wire.call_args.args[1]).query)['savetext'],['false'])

    def test_softcatala_unsupported_never_sent(self):
        with patch.object(online,'_request',side_effect=AssertionError('Unsupported pair sent')):
            status,draft,_=online.internet_only('Bonjour','English',lambda:False,explicit_source='French',policy=self.policy(online.SOFTCATALA))
            self.assertEqual((status,draft),('uncertain',''))


    def test_multibyte_fragments_preserve_all_source(self):
        source='你好，今天我买了三本书。'*55
        chunks=list(books._internet_fragments(source,500))
        self.assertGreater(len(chunks),1)
        self.assertEqual(''.join(x[2] for x in chunks),source)
        for start,end,fragment in chunks:
            self.assertEqual(source[start:end],fragment)
            self.assertLessEqual(len(fragment.encode('utf8')),500)
            self.assertTrue(fragment.endswith('。'))

    def test_chat_sends_byte_bounded_synthetic_fragments(self):
        source='你好，今天我买了三本书。'*32
        response={'responseStatus':200,'responseData':{'translatedText':'Synthetic translated fragment.'}}
        with patch.object(online,'current',return_value=self.policy()),patch.object(online,'_request',return_value=response) as wire,patch.object(books,'_translate_fragment_local',side_effect=AssertionError('Local fallback called')):
            output=books.translate_inline(None,'case',('English',source,'Chinese'),lambda:False)
            sent=[parse_qs(urlsplit(c.args[1]).query)['q'][0] for c in wire.call_args_list]
            self.assertGreater(len(sent),1)
            self.assertEqual(''.join(sent),source)
            self.assertTrue(all(len(x.encode('utf8'))<=500 for x in sent))
            self.assertIn('not independently human-verified',output)

    def test_quota_refusal_stops_remaining_fragments(self):
        source='Bonjour, voici quatre livres. '*80
        with patch.object(online,'current',return_value=self.policy()),patch.object(online,'_request',return_value={'responseStatus':429,'quotaFinished':True}) as wire:
            result=books.translate_inline(None,'case',('English',source,'French'),lambda:False)
            self.assertEqual(wire.call_count,1)
            self.assertIn('Remaining source not sent',result)
            self.assertIn('untranslated fragment',result)

    def test_comparison_agreement_is_only_unverified_draft(self):
        response={'responseStatus':200,'responseData':{'translatedText':'Good morning.'}}
        policy={'mode':'internet-compare','host':''}
        with patch.object(online,'_request',return_value=response) as wire,patch.object(online,'current',return_value=policy),patch.object(books,'_translate_fragment_local',side_effect=AssertionError('Local translator called')),patch.object(specialist,'available_for_app',side_effect=AssertionError('Local specialist discovery')):
            req=books.inline_request('Translate from Catalan to English: Bon dia.')
            result=books.translate_inline(None,'case',req,lambda:False)
            self.assertEqual([c.args[0] for c in wire.call_args_list],[online.APERTIUM,online.SOFTCATALA])
            self.assertIn('Good morning.',result)
            self.assertIn('Agreement is not evidence',result)
            self.assertIn('not independently human-verified',result)

    def test_comparison_disagreement_no_winner(self):
        policy={'mode':'internet-compare','host':''}
        responses=[{'responseStatus':200,'responseData':{'translatedText':t}} for t in ('She gave him the book.','He gave her the book.')]
        with patch.object(online,'_request',side_effect=responses),patch.object(online,'current',return_value=policy),patch.object(books,'_translate_fragment_local',side_effect=AssertionError('Local translator called')):
            result=books.translate_inline(None,'case',('English','Li va donar el llibre.','Catalan'),lambda:False)
            self.assertIn('Translation incomplete or uncertain',result)
            self.assertIn('Apertium (draft): She gave him the book.',result)
            self.assertIn('Softcatalà (draft): He gave her the book.',result)
            self.assertIn('No automatic winner selected',result)

    def test_compare_single_provider_unavailable(self):
        policy={'mode':'internet-compare','host':''}
        response={'responseStatus':200,'responseData':{'translatedText':'Good morning.'}}
        with patch.object(online,'_request',side_effect=[OSError('unavailable'),response]):
            status,draft,note=online.internet_compare('Bon dia.','English',lambda:False,explicit_source='Catalan',policy=policy)
            self.assertEqual(status,'uncertain')
            self.assertIn('Apertium (uncertain): No translation.',draft)
            self.assertIn('Good morning.',draft)
            self.assertIn('No automatic winner',note)

    def test_compare_privacy_pair_and_explicit_source(self):
        policy={'mode':'internet-compare','host':''}
        for source,lang in [('Contact test@example.com','Catalan'),('Bonjour.','French'),('Bon dia.',None)]:
            with self.subTest(source=source),patch.object(online,'_request',side_effect=AssertionError('Unexpected provider call')):
                self.assertEqual(online.internet_compare(source,'English',lambda:False,explicit_source=lang,policy=policy)[0],'uncertain')
        with self.assertRaises(ValueError):
            online.validate({'mode':'internet-compare','host':'example.org'})

    def test_compare_cancellation_after_first_provider(self):
        policy={'mode':'internet-compare','host':''}
        stopped=[False]
        def wire(*args,**kwargs):
            stopped[0]=True
            return {'responseStatus':200,'responseData':{'translatedText':'Good morning.'}}
        with patch.object(online,'_request',side_effect=wire) as req:
            with self.assertRaises(InterruptedError):
                online.internet_compare('Bon dia.','English',lambda:stopped[0],explicit_source='Catalan',policy=policy)
            self.assertEqual(req.call_count,1)

    def test_lexical_inflection_follows_author_attested_lemma(self):
        with patch.object(online,'_wiki_entry',side_effect=[(41,'# {{inflection of|is|borð||def|dat|s}}'),(42,'# [[table]]')]) as fetch:
            revisions,terms=online._wiki_term('borðinu','is','en',lambda:False,123)
            self.assertEqual(revisions,[41,42])
            self.assertEqual(terms,{'table'})
            self.assertEqual(fetch.call_count,2)
            self.assertEqual(fetch.call_args.args[0],'borð')

    def test_lexical_no_guessed_or_ambiguous_lemma(self):
        sections=(
            '# {{inflection of|fr|livre||p}}\n# {{inflection of|fr|livrer||pres}}',
            '# {{inflection of|de|Baum||p}}',
            '===Etymology===\n{{inflection of|fr|livre||p}}',
            '# {{inflection of|fr|https://example.invalid||p}}',
        )
        for section in sections:
            with self.subTest(section=section),patch.object(online,'_wiki_entry',return_value=(41,section)) as fetch:
                self.assertEqual(online._wiki_term('livres','fr','en',lambda:False,123),([41],set()))
                self.assertEqual(fetch.call_count,1)

    def test_lexical_bounded_and_cites_both_revisions(self):
        with patch.object(online,'_wiki_entry',side_effect=[(41,'# {{inflection of|is|borð||def|dat|s}}'),(42,'# [[table]]')]):
            note,flag=online.verify('borðinu','table','English',lambda:False,explicit_source='Icelandic',policy={'mode':'lexical','host':''})
            self.assertIn('oldid=41',note)
            self.assertIn('oldid=42',note)
            self.assertIn('do not establish full sentence accuracy',note)
            self.assertFalse(flag)

    def test_numeric_discrepancy_flagged_not_corrected(self):
        for source,draft in (
            ('Elle a acheté 12 livres.','She bought 2 books.'),
            ('Il est arrivé à 15:30.','He arrived at 15:00.'),
            ('Il a vu 3 chats et 3 chiens.','He saw 3 cats and dogs.'),
            ('Il a acheté 2 livres.','He bought two books.'),
        ):
            with self.subTest(source=source),patch.object(online,'_request',return_value={'responseStatus':200,'responseData':{'translatedText':draft}}):
                status,result,note=online.internet_only(source,'English',lambda:False,explicit_source='French',policy=self.policy())
                self.assertEqual((status,result),('uncertain',draft))
                self.assertIn('Explicit numeric digits differ',note)
                self.assertIn('possibly number formatting or spelling',note)

    def test_unicode_decimal_digit_preservation_and_reorder(self):
        self.assertEqual(online._digit_warning('١٢ و ٣','3 and 12'),'')
        self.assertEqual(online._digit_warning('१२ और ३','12 and 3'),'')
        self.assertEqual(online._digit_warning('12, then 12','12 and 12'),'')
        self.assertTrue(online._digit_warning('012','12'))
        self.assertEqual(online._digit_warning('six heures','6:00'),'')

    def test_both_providers_agree_but_wrong_digits_still_uncertain(self):
        response={'responseStatus':200,'responseData':{'translatedText':'I bought 2 books.'}}
        with patch.object(online,'_request',return_value=response):
            status,draft,note=online.internet_compare('Vaig comprar 12 llibres.','English',lambda:False,explicit_source='Catalan',policy={'mode':'internet-compare','host':''})
            self.assertEqual(status,'uncertain')
            self.assertIn('Apertium (uncertain)',draft)
            self.assertIn('Softcatalà (uncertain)',draft)
            self.assertIn('Explicit numeric digits differ',note)

    def test_cancelled(self):
        with self.assertRaises(InterruptedError):
            online.internet_only('Bonjour','English',lambda:True,explicit_source='French',policy=self.policy())

if __name__=='__main__':unittest.main()
