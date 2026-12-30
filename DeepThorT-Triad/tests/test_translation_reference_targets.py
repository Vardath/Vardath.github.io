import json
from unittest import TestCase
from unittest.mock import patch

from deepthort_local import book_translation as bt
from deepthort_local.translation_reference_db import target_reference_code
from deepthort_local.translation_reference_targets import reference_targets
from deepthort_local.translation_multilingual import CODES


class ReferenceTargets(TestCase):
    def test_named_references_resolve_without_inventing_model_tokens(self):
        for name,code in [('Tok Pisin','tpi'),('Nigerian Pidgin','pcm'),('Naija','pcm'),('Ainu','ain'),('Coptic','cop')]:
            with self.subTest(name=name):
                self.assertEqual(bt.target_language('Translate this book into '+name),name)
                self.assertEqual(bt.inline_request('Translate into '+name+': A new sentence.'),(name,'A new sentence.'))
                self.assertEqual(target_reference_code(name),code)
                self.assertNotIn(name,CODES)
        self.assertNotIn('tpi',CODES.values())
        self.assertNotIn('pcm',CODES.values())

    def test_canonical_existing_targets_unchanged(self):
        self.assertEqual(bt.target_language('Translate this book into French'),'French')
        self.assertEqual(target_reference_code('French'),'fr')
        self.assertEqual(bt.target_language('Translate this book into Biblical Hebrew'),'Biblical Hebrew')
        self.assertNotIn('Biblical Hebrew',bt.REFERENCE_ONLY_TARGETS)
        for name in bt.REFERENCE_ONLY_TARGETS:
            self.assertEqual(bt.target_language('Translate this book into '+name),name)
            self.assertEqual(target_reference_code(name),reference_targets()[name])

    def test_ambiguous_or_nontext_or_action_not_accepted(self):
        for name in ('Pidgin','French Sign Language','Naga','Tok Pisin and upload it','Unknown language'):
            with self.subTest(name=name):
                with self.assertRaises(ValueError):bt.target_language('Translate this book into '+name)
        self.assertEqual(target_reference_code('Naga (nmf)'),'nmf')

    def test_installed_comparative_reference_routing_is_provisional(self):
        with patch('deepthort_local.translation_reference_cldf.named_language',side_effect=lambda name: ('Dyirbal','dbl') if name.casefold()=='dyirbal' else None):
            self.assertEqual(bt.target_language('Translate this book into Dyirbal'),'Dyirbal')
            self.assertEqual(bt.inline_request('Translate into Dyirbal: A tree.'),('Dyirbal','A tree.'))
            self.assertEqual(target_reference_code('Dyirbal'),'dbl')
            self.assertTrue(bt._reference_only_target('Dyirbal'))
            self.assertFalse(bt._reference_only_target('French'))
            self.assertNotIn('Dyirbal',CODES)

    def test_no_specialist_is_provisional_and_target_evidence_used(self):
        class Client:
            def chat(self,tag,prompt,**kwargs):
                self.prompt=prompt
                self.role=kwargs['triad_role']
                return json.dumps({'status':'draft','draft':'Mi go long maket.','note':''})
        c=Client()
        with patch.object(bt,'_specialist_receipt',return_value=None),patch.object(bt,'_multilingual_receipt',return_value=None),patch.object(bt,'_neural_receipt',return_value=None),patch.object(bt,'_protected_names',return_value=[]),patch('deepthort_local.translation_specialist.detect_source_for_app',return_value='en'),patch.object(bt,'_lexical_review_hint',return_value='Reference evidence') as hint:
            result=bt._translate_fragment(c,'session','Tok Pisin','test','I am going to the market.',lambda:False)
        self.assertEqual(result[0],'uncertain')
        self.assertIn('Mi go',result[1])
        self.assertIn('no verified specialist',result[2])
        self.assertIn('Reference evidence',c.prompt)
        self.assertEqual(c.role,'receptionist')
        hint.assert_called_with('I am going to the market.',{'source_language':'en'},target='Tok Pisin')
