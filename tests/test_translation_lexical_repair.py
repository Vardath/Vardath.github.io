import json
import unittest
from unittest.mock import patch
from deepthort_local import book_translation as b

class TranslationLexicalRepairTests(unittest.TestCase):
    def test_contextual_cues_are_scoped_to_identified_source(self):
        source='아이는 동생에게 우산을 빌려주었다.'
        hint=b._lexical_review_hint(source,{'source_language':'ko'})
        self.assertIn('sex unspecified',hint)
        self.assertIn('lend to another',hint)
        self.assertEqual(b._lexical_review_hint(source,{'source_language_candidates':['ko','ja']}),'')
        self.assertEqual(b._lexical_review_hint(source,{'source_language':'ja'}),'')
        explicit=b._lexical_review_hint('여동생은 형광등을 켰다.',{'source_language':'ko'})
        self.assertIn('explicitly female',explicit)
        self.assertNotIn('sex unspecified',explicit)
        self.assertNotIn('older brother',explicit)
        self.assertIn('not yet',b._lexical_review_hint('Adiknya belum tiba.',{'source_language_candidates':['id','ms']}))
        self.assertIn('older brother',b._lexical_review_hint('Tôi vẫn chưa gặp anh trai.',{'source_language':'vi'}))
        self.assertIn('identity card',b._lexical_review_hint('Sie zeigte ihren Personalausweis.',{'source_language':'de'}))
        self.assertIn('not passport',b._lexical_review_hint('Sie zeigte ihren Personalausweis.',{'source_language':'de'}))

    def test_invalid_initial_note_only_allows_independent_strict_resolution(self):
        source='Cierra las ventanas.'
        raw='Close the windows.'
        receipt={'draft':raw,'pair':'es-en','archive_sha256':'f'*64,'source_language_candidates':['es']}
        def run(note):
            class Client:
                def chat(self,tag,prompt,**kw):
                    if prompt.startswith(b.NAME_PREFIX):return '{"indices":[1]}'
                    if 'name-disagreement' in tag:
                        return json.dumps({'status':'draft','draft':raw,'note':note})
                    return json.dumps({'status':'draft','draft':raw,'note':''})
            with patch('deepthort_local.translation_modern_morphology.evidence_for_specialist',return_value=None):
                return b._review_specialist_draft(Client(),'case','English',source,receipt,lambda:False)
        self.assertEqual(run('Cierra = ordinary imperative : Close')[:2],('draft',raw))
        self.assertEqual(run('Cierra = ordinary imperative : Open')[0],'uncertain')
        self.assertEqual(run('Correct translation.')[0],'uncertain')
        self.assertEqual(run('Cierra = proper person : Cierra')[0],'uncertain')
