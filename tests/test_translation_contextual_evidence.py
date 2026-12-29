import hashlib
import unittest
import sys,types
from unittest.mock import patch
from deepthort_local import translation_multilingual as broad, translation_neural as neural
from deepthort_local import translation_specialist as exact

class ContextualEvidenceTests(unittest.TestCase):
    def test_document_context(self):
        for source, other, code in [
            ('Taza verde sin asa','Dos cajas pequeñas, una vacía','es'),
            ('La porte bleue','Deux valises sont dans le couloir.','fr'),
            ('Uma caixa vazia','Os visitantes chegaram ontem.','pt'),
        ]:
            with self.subTest(code=code):
                context=source+'\n'+other
                fake=types.ModuleType('py3langid');fake.rank=lambda s:[(code,-10),('it',-15),('ca',-20),('ja',-90)]
                with patch.dict(sys.modules,{'py3langid':fake}),patch.object(exact,'detect_source',return_value=None):
                    self.assertEqual(broad.contextual_source_evidence(source,context),((code,),hashlib.sha256(context.encode()).hexdigest()))
                    self.assertEqual(broad.contextual_source_evidence(source,'Unrelated context without the target fragment.'),((),None))
    def test_mixed_language_in_document_not_borrowed(self):
        fake=types.ModuleType('py3langid');fake.rank=lambda s:[('es',-10),('it',-15),('ca',-20),('ja',-90)]
        with patch.dict(sys.modules,{'py3langid':fake}),patch.object(exact,'detect_source',side_effect=lambda s:'en' if s.startswith('This') else None):
            self.assertEqual(broad.contextual_source_evidence('Taza verde sin asa','Taza verde sin asa\nThis box has no lid'),((),None))
    def test_direct_evidence_not_overridden(self):
        with patch.object(broad,'source_evidence',return_value=('de',)):
            self.assertEqual(broad.contextual_source_evidence('A phrase','Other document'),(('de',),None))
    def test_han_classifier_hypotheses(self):
        source='今天没下雨，但是明天可能会下雨。'
        fake=types.ModuleType('py3langid');fake.rank=lambda s:[('zh',-188),('wuu',-194),('yue',-208),('ja',-250)]
        with patch.dict(sys.modules,{'py3langid':fake}),patch.object(exact,'detect_source',return_value=None):
            evidence=broad.source_evidence(source)
            self.assertEqual(evidence,('zh','wuu','yue'))
            self.assertFalse(broad.han_text(source+'かな'))
            with patch.object(neural,'verify'),patch.object(neural,'_runtime'):
                self.assertEqual(neural.available('.', 'hymt3','English',source),'zh')
    def test_neural_receipt_binds_context(self):
        source='Taza verde sin asa';ctx=source+'\nDos cajas pequeñas, una vacía'
        pack='hymt3';row=neural.install_receipt(pack,False);row.pop('downloaded')
        row.update(draft='Green cup without a handle',roundtrip=source,source_sha256=hashlib.sha256(source.encode()).hexdigest(),source_language='es',source_language_candidates=['es'],source_context_sha256=hashlib.sha256(ctx.encode()).hexdigest(),target_language='English',backend=pack+' offline Transformers CPU',human_reviewed=False)
        self.assertEqual(neural.checked(pack,row,'English',source,source_context=ctx),row)
        for other in (None,ctx+'!',source):
            with self.assertRaises(ValueError): neural.checked(pack,row,'English',source,source_context=other)
    def test_multilingual_receipt_binds_context(self):
        source='Taza verde sin asa';ctx=source+'\nDos cajas pequeñas, una vacía'
        row=dict(pair=broad.PACK,manifest_sha256=broad.MANIFEST_SHA256,model_sha256=broad.FILES['model.bin'][1],source_sha256=hashlib.sha256(source.encode()).hexdigest(),source_language='es',source_language_candidates=['es'],source_context_sha256=hashlib.sha256(ctx.encode()).hexdigest(),target_language='English',license=broad.LICENSE,human_reviewed=False,draft='Green cup without a handle',roundtrip=source)
        self.assertEqual(broad.checked(row,'English',source,source_context=ctx),row)
        with self.assertRaises(ValueError):broad.checked(row,'English',source,source_context=ctx+'!')
