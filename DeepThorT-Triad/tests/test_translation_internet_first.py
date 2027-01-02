"""Online-first route safety and truthful reconciliation; no live network."""
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from deepthort_local import book_translation as books
from deepthort_local import translation_online_verification as online
from deepthort_local import translation_specialist as specialist

class InternetFirst(unittest.TestCase):
    policy={'mode':'internet-first','host':online.MYMEMORY}
    request=('English','Bonjour, quatre livres.','French')
    def test_fresh_policy_creation_then_update_and_disable(self):
        with TemporaryDirectory() as temp,patch.object(online,'PATH',Path(temp)/'translation-online-verification.json'):
            self.assertEqual(online.current(),online.DEFAULT)
            self.assertFalse(online.PATH.exists())
            with self.assertRaises(PermissionError):online.save(self.policy)
            self.assertFalse(online.PATH.exists())
            self.assertEqual(online.save(self.policy,approval=True),self.policy)
            self.assertEqual(online.current(),self.policy)
            self.assertEqual(online.save(online.DEFAULT,approval=True),online.DEFAULT)
            self.assertEqual(online.current(),online.DEFAULT)
            self.assertEqual(list(Path(temp).iterdir()),[online.PATH])

    def test_policy_rejects_missing_parent_and_directory_leaf(self):
        with TemporaryDirectory() as temp:
            with patch.object(online,'PATH',Path(temp)/'missing'/'policy.json'):
                with self.assertRaises(PermissionError):online.save(self.policy,approval=True)
            with patch.object(online,'PATH',Path(temp)/'directory'):
                online.PATH.mkdir()
                with self.assertRaises(PermissionError):online.save(self.policy,approval=True)

    def test_policy_rejects_dangling_and_existing_links(self):
        with TemporaryDirectory() as temp,patch.object(online,'PATH',Path(temp)/'policy.json'):
            target=Path(temp)/'outside.json'
            try:online.PATH.symlink_to(target)
            except (OSError,NotImplementedError):self.skipTest('Symlinks unavailable')
            with self.assertRaises(PermissionError):online.save(self.policy,approval=True)
            self.assertFalse(target.exists())
            target.write_text('unchanged',encoding='utf8')
            with self.assertRaises(PermissionError):online.save(self.policy,approval=True)
            self.assertEqual(target.read_text(encoding='utf8'),'unchanged')

    def test_policy_rejects_linked_parent(self):
        with TemporaryDirectory() as temp:
            target=Path(temp)/'target';target.mkdir()
            parent=Path(temp)/'linked'
            try:parent.symlink_to(target,target_is_directory=True)
            except (OSError,NotImplementedError):self.skipTest('Symlinks unavailable')
            with patch.object(online,'PATH',parent/'policy.json'):
                with self.assertRaises(PermissionError):online.save(self.policy,approval=True)
            self.assertEqual(list(target.iterdir()),[])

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
            self.assertEqual(kw['explicit_source'],'French')
            return local
        with patch.object(online,'current',return_value=self.policy),patch.object(online,'internet_only',side_effect=fetch),patch.object(books,'_translate_fragment_local',side_effect=translate):
            self.assertEqual(books.inline_request('Translate from French to English: Bonjour, quatre livres.'),self.request)
            result=books.translate_inline(None,'test',self.request,lambda:False)
        self.assertEqual(order,['online','local'])
        return result
    def test_exact_agreement_not_human_verified(self):
        r=self.run_route(('draft','Hello, four books.','remote'),('draft','Hello, four books.','local'))
        self.assertIn('agree exactly',r);self.assertIn('not independently human-verified',r)
    def test_optional_calendar_intro_comma_is_not_a_disagreement(self):
        r=self.run_route(('draft','On Friday, a visitor arrived.','remote'),('draft','On Friday a visitor arrived.','local'))
        self.assertIn('agree apart from',r)
        r=self.run_route(('draft','On Friday, a visitor arrived.','remote'),('draft','On Friday a visitor left.','local'))
        self.assertIn('No automatic winner',r)
        self.assertNotEqual(books._target_agreement_key("Let's eat, children.",'English'),books._target_agreement_key("Let's eat children.",'English'))

    def test_remote_gender_guard_keeps_uncertainty_and_original_digest(self):
        source='Namaky boky i Miora, fa tsy namaky gazety.'
        request=('English',source,'Malagasy')
        remote=('draft','Miora read a book, but she did not read a newspaper.','remote')
        local=('uncertain','Miora read a book, but they did not read a newspaper.','local')
        with patch.object(online,'internet_only',return_value=remote),patch.object(books,'_translate_fragment_local',return_value=local):
            r=books.translate_inline(None,'test',request,lambda:False,online_policy=self.policy)
        self.assertIn('they did not',r)
        self.assertNotIn('she did not',r)
        self.assertIn('original SHA-256',r)
        self.assertIn('Translation uncertain',r)

    def test_remote_can_match_non_displayed_clean_specialist(self):
        from hashlib import sha256
        source='El martes, la cocinera guardó el cuchillo en el cajón.'
        request=('English',source,'Spanish')
        first='On Tuesday, the cook put the fork in the drawer.'
        second='On Tuesday the cook put the knife in the drawer.'
        remote=('draft','On Tuesday, the cook put the knife in the drawer.','remote')
        def receipt(pair,model,draft):
            return dict(pair=pair,model_sha256=model*64,source_sha256=sha256(source.encode()).hexdigest(),
                        source_language='es',declared_source='es',draft=draft,roundtrip='diagnostic '+pair)
        p=receipt('hymt3','a',first);q=receipt('multilingual','b',second)
        def local(*a,**kw):
            return books._specialist_only_review(None,'s','English',source,p,lambda:False,declared_source='es')
        with patch.object(online,'internet_only',return_value=remote),patch.object(books,'_translate_fragment_local',side_effect=local),patch.object(books,'_neural_receipt',return_value=None),patch.object(books,'_multilingual_receipt',return_value=q),patch('deepthort_local.translation_lexical_evidence.lexical_conflicts',return_value=[]),patch('deepthort_local.translation_calendar_evidence.conflict',return_value=False):
            result=books.translate_inline(None,'test',request,lambda:False,online_policy=self.policy)
            self.assertTrue(result.startswith(remote[1]))
            self.assertIn('corroborated by an independent',result)
            self.assertIn('not independently human-verified',result)
            # A receipt with an explicit discrepancy cannot corroborate.
            with patch('deepthort_local.translation_lexical_evidence.lexical_conflicts',side_effect=lambda src,draft,*a,**k:['conflict'] if draft==second else []):
                result=books.translate_inline(None,'test',request,lambda:False,online_policy=self.policy)
                self.assertIn('No automatic winner',result)
        self.assertIsNone(books._ONLINE_LOCAL_EVIDENCE.get())

    def test_source_conflict_prefers_only_screened_local_candidate(self):
        from hashlib import sha256
        source='Namaky boky i Miora, fa tsy namaky gazety.'
        request=('English',source,'Malagasy')
        remote=('draft',"Miora read a book, but she didn't read a newspaper.",'remote')
        local='Miora read a book, but not a newspaper.'
        def verify(*a,**kw):
            books._ONLINE_LOCAL_EVIDENCE.get().append(dict(source_sha256=sha256(source.encode()).hexdigest(),
                source_language='mg',target='English',pair='multilingual',draft=local,issues=(),
                participant_disagreement=False,ambiguous_source=False))
            return ('draft',local,'local')
        with patch.object(online,'internet_only',return_value=remote),patch.object(books,'_translate_fragment_local',side_effect=verify):
            result=books.translate_inline(None,'test',request,lambda:False,online_policy=self.policy)
        self.assertTrue(result.startswith(local))
        self.assertIn('Provisional local preference',result)
        self.assertIn('Independent semantic confirmation',result)
        with patch.object(online,'internet_only',return_value=remote),patch.object(books,'_translate_fragment_local',return_value=('draft',local,'no receipts')):
            result=books.translate_inline(None,'test',request,lambda:False,online_policy=self.policy)
        self.assertIn('No automatic winner',result)

    def test_repaired_online_draft_is_not_penalized_for_removed_conflict(self):
        from hashlib import sha256
        source="Tsy novidin'i Soa ilay akanjo mena fa novidiny ilay manga."
        remote=('draft','Soa did not buy the red dress, but she bought the blue one.','remote')
        local='The red dress was not bought by Soa but was bought by the blue one.'
        def verify(*a,**kw):
            books._ONLINE_LOCAL_EVIDENCE.get().append(dict(source_sha256=sha256(source.encode()).hexdigest(),
                source_language='mg',target='English',pair='hymt3',draft=local,issues=('reversed actor',),
                participant_disagreement=False,ambiguous_source=False))
            return ('uncertain',local,'local')
        with patch.object(online,'internet_only',return_value=remote),patch.object(books,'_translate_fragment_local',side_effect=verify):
            result=books.translate_inline(None,'test',('English',source,'Malagasy'),lambda:False,online_policy=self.policy)
        self.assertIn('provisional online preference',result)
        self.assertIn('Soa did not buy the red dress, but bought the blue one.',result)
        self.assertIn('Local alternative:',result)
        self.assertNotIn('Provisional local preference',result)
        self.assertNotIn('corroborated',result)

    def test_forward_cebuano_preference_requires_source_screening(self):
        from hashlib import sha256
        source='Tomorrow the baker will return.'
        remote=('draft','Ugma mobalik ang panadero.','remote')
        local='Mobalik ang panadero karon.'
        def verify(*a,**kw):
            books._ONLINE_LOCAL_EVIDENCE.get().append(dict(source_sha256=sha256(source.encode()).hexdigest(),
                source_language='en',target='Cebuano',pair='hymt3',draft=local,issues=('relative day',),
                participant_disagreement=False,ambiguous_source=False))
            return ('uncertain',local,'local')
        with patch.object(online,'internet_only',return_value=remote),patch.object(books,'_translate_fragment_local',side_effect=verify):
            result=books.translate_inline(None,'test',('Cebuano',source,'English'),lambda:False,online_policy=self.policy)
        self.assertIn('provisional online preference',result)
        self.assertNotIn('corroborated',result)
        with patch.object(online,'internet_only',return_value=('draft',local,'remote')),patch.object(books,'_translate_fragment_local',side_effect=verify):
            result=books.translate_inline(None,'test',('Cebuano',source,'English'),lambda:False,online_policy=self.policy)
        self.assertNotIn('provisional online preference',result)
        self.assertIn('relative day',result)

    def test_unresolved_online_alternative_stays_visible_with_screened_preference(self):
        from hashlib import sha256
        source='Nisotro rano izahay.'
        request=('English',source,'Malagasy')
        remote=('draft','We had water.','online')
        local='We drank water.'
        def verify(*a,**kw):
            books._ONLINE_LOCAL_EVIDENCE.get().append(dict(source_sha256=sha256(source.encode()).hexdigest(),
                source_language='mg',target='English',pair='multilingual',draft=local,issues=(),
                participant_disagreement=False,ambiguous_source=False))
            return ('draft',local,'local')
        with patch.object(online,'internet_only',return_value=remote),patch.object(books,'_translate_fragment_local',side_effect=verify):
            result=books.translate_inline(None,'test',request,lambda:False,online_policy=self.policy)
        self.assertIn('Translation uncertain: provisional local preference',result)
        self.assertIn(local,result)
        self.assertIn('Online alternative: '+remote[1],result)
        self.assertNotIn('corroborated',result)

    def test_utf8_byte_limit_keeps_multibyte_paragraph_local(self):
        source='今日も雨が降っています。' * 24
        self.assertLess(len(source),500)
        self.assertGreater(len(source.encode('utf8')),500)
        with patch.object(online,'internet_only',side_effect=AssertionError('Sent over byte limit')),patch.object(books,'_translate_fragment_local',return_value=('draft','Local paragraph.','local')):
            result=books.translate_inline(None,'test',('English',source,'Japanese'),lambda:False,online_policy=self.policy)
        self.assertIn('kept local',result)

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

    def test_declared_source_reaches_specialists_without_general_review(self):
        source='Namaky gazety roa izahay tamin’ny alatsinainy.'
        with patch.object(online,'current',return_value=online.DEFAULT):
            self.assertEqual(books.inline_request('Translate from Malagasy to English: '+source),('English',source,'Malagasy'))
        def neural(*a,**kw):
            self.assertEqual(kw['declared_source'],'mg')
            return 'draft','We read two newspapers on Monday.','source declaration'
        with patch.object(books,'_neural_receipt',side_effect=neural),patch.object(books,'_specialist_receipt',side_effect=AssertionError('Wrong auto route')):
            r=books._translate_fragment_local(None,'test','English','chat',source,lambda:False,explicit_source='Malagasy')
        self.assertEqual(r[0],'draft')

    def test_declared_source_no_general_fallback_or_untranslated_echo(self):
        source='Namaky gazety roa izahay tamin’ny alatsinainy.'
        with patch.object(books,'_neural_receipt',return_value=None),patch.object(books,'_multilingual_receipt',return_value=None),patch.object(books,'_protected_names',side_effect=AssertionError('General review')):
            r=books._translate_fragment_local(None,'test','English','chat',source,lambda:False,explicit_source='Malagasy')
        self.assertEqual(r[0],'untranslated')
        with patch.object(online,'internet_only',return_value=('draft',source,'provider echoed source')),patch.object(books,'_translate_fragment_local',return_value=('draft',source,'local echoed source')):
            result=books.translate_inline(None,'test',('English',source,'Malagasy'),lambda:False,online_policy=self.policy)
        self.assertIn('no translation produced',result)

    def test_declared_source_admission_cannot_override_confident_conflict(self):
        from deepthort_local import translation_multilingual as broad
        source='Namaky gazety roa izahay tamin’ny alatsinainy.'
        for state,code,expected in [('uncertain',None,('mg',)),('identified','mg',('mg',)),('identified','en',()),('mixed',None,()),('invalid',None,())]:
            with self.subTest(state=state,code=code),patch.object(specialist,'language_assessment',return_value=(state,code)):
                self.assertEqual(broad.contextual_source_evidence(source,declared_source='mg')[0],expected)
        self.assertEqual(broad.contextual_source_evidence(source,declared_source='not-a-code')[0],())

if __name__=='__main__':unittest.main()
