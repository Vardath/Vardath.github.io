from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
from tempfile import TemporaryDirectory
from deepthort_local import translation_lid as lid
from deepthort_local import translation_specialist as specialist
from deepthort_local import translation_multilingual as broad

CEB='Gibilin ni Ana ang duha ka payong sa balay samtang naghulat siya sa iyang igsoon.'
TAG='Bukas ng umaga ay ibabalik namin ang tatlong aklat sa silid-aklatan.'
ENG='Tomorrow we are returning the books to the library.'

class LanguageIdentifierTests(TestCase):
    def test_exact_pinned_provider_urls(self):
        url='https://huggingface.co/'+lid.REPO+'/resolve/'+lid.REVISION+'/model_v4.bin'
        self.assertTrue(lid._allowed(url))
        for changed in (url.replace('https:','http:'),url.replace(lid.REVISION,'main'),
                        url.replace('huggingface.co','example.com'),url+'/other'):
            self.assertFalse(lid._allowed(changed))
        self.assertFalse(lid._allowed('https://us.aws.cdn.hf.co/xet-bridge-us/'+'a'*24+'/'+'b'*64))
        self.assertEqual(lid.canonical('ceb'),'ceb')
        self.assertEqual(lid.canonical('tgl'),'tl')
        self.assertEqual(lid.canonical('plt'),'mg')
        self.assertEqual(lid.canonical('swh'),'sw')
        self.assertEqual(lid.canonical('tpi'),'tpi')
        self.assertEqual(lid.canonical('pcm'),'pcm')
        self.assertEqual(lid.canonical('ilo'),'ilo')

    def test_wide_identifies_cebuano_despite_biased_narrow_classifier(self):
        with patch.object(lid,'rank',return_value=(('ceb',.97),('tl',.02))),patch.object(specialist,'_legacy_confident',return_value='tl'):
            self.assertEqual(specialist.detect_source(CEB),'ceb')
            self.assertEqual(broad.source_evidence(CEB),('ceb',))

    def test_mixed_inputs_not_admitted_as_a_single_translation_language(self):
        mixed=CEB+' '+TAG
        def rank(text):
            return (('ceb',.91),('tl',.06)) if text.startswith('Gibilin') else (('tl',.98),('ceb',.01))
        with patch.object(lid,'rank',side_effect=rank),patch.object(specialist,'_legacy_confident',return_value='tl'):
            self.assertEqual(lid.assess(mixed,specialist._legacy_confident),('mixed',None))
            self.assertIsNone(specialist.detect_source(mixed))
            self.assertEqual(broad.source_evidence(mixed),())

    def test_nigerian_pidgin_like_uncertainty_does_not_claim_english(self):
        text='Na tomorrow morning we go carry those three books go give the woman for market.'
        with patch.object(lid,'rank',return_value=(('en',.76),('pcm',.112))),patch.object(specialist,'_legacy_confident',return_value='en'):
            self.assertEqual(lid.assess(text,specialist._legacy_confident),('uncertain',None))
            self.assertIsNone(specialist.detect_source(text))
    def test_supported_or_unavailable_distinguished_from_unsupported(self):
        with patch.object(lid,'rank',return_value=(('xyz',.99),('en',.001))),patch.object(specialist,'_legacy_confident',return_value='en'):
            self.assertEqual(specialist.detect_source(ENG),'xyz')
            self.assertEqual(broad.source_evidence(ENG),())
        with patch.object(lid,'rank',return_value=None),patch.object(specialist,'_legacy_confident',return_value='en'):
            self.assertEqual(specialist.detect_source(ENG),'en')

    def test_corrupted_or_partial_data_does_not_fallback_to_legacy(self):
        with TemporaryDirectory() as tmp:
            base=Path(tmp);(base/lid.PACK).mkdir()
            with patch.object(lid,'root_default',return_value=base),patch.object(specialist,'_legacy_confident',return_value='en'):
                self.assertEqual(lid.assess(ENG,specialist._legacy_confident),('invalid',None))
                self.assertIsNone(specialist.detect_source(ENG))
                self.assertEqual(broad.source_evidence(ENG),())
    def test_no_text_or_install_action_on_short_or_empty_input(self):
        with patch.object(lid,'rank') as rank:
            self.assertIsNone(specialist.detect_source('Hi!'))
            self.assertIsNone(specialist.detect_source(''))
            rank.assert_not_called()

    def test_philippine_family_uses_wide_candidates_not_legacy(self):
        source="Ang mga tawo nagpuyo sa daplin sa suba ug nagtrabaho kada adlaw."
        with patch.object(lid,'rank',return_value=(('hil',.49),('ceb',.45),('war',.02))),patch.object(specialist,'_legacy_confident',return_value='tl'):
            self.assertEqual(lid.assess(source,specialist._legacy_confident),('uncertain',None))
            self.assertEqual(broad.source_evidence(source),('hil','ceb'))
        from types import SimpleNamespace
        with patch.object(lid,'rank',return_value=(('hil',.49),('en',.45))),patch.object(specialist,'_legacy_confident',return_value='tl'),patch.dict('sys.modules',{'py3langid':SimpleNamespace(rank=lambda _: [('tl',-1.),('en',-40.),('fr',-60.)])}):
            self.assertEqual(broad.source_evidence(source),())
