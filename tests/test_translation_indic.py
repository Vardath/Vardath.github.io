from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch
from hashlib import sha256
from deepthort_local import translation_indic as indic
from deepthort_local import translation_specialist_dialog as dialog
from deepthort_local import book_translation as book

class IndicTranslationTests(TestCase):
    def test_intent_only_explicit(self):
        self.assertEqual(dialog.intent('Please install the Indic translation pack.'),indic.PACK)
        self.assertEqual(dialog.intent('/action install_translation_indic'),indic.PACK)
        self.assertIsNone(dialog.intent('What happens if I install the Indic translation pack?'))
        self.assertIsNone(dialog.intent('Could we discuss install the Indic translation pack'))
    def test_fixed_manifest_receipt(self):
        receipt=indic.install_receipt(False)
        self.assertEqual(dialog.checked_receipt(indic.PACK,receipt),receipt)
        with self.assertRaises(ValueError):dialog.checked_receipt(indic.PACK,dict(receipt,license='other'))
    def test_exact_data_allowlist(self):
        for pack in indic.MANIFEST.values():
            good='https://huggingface.co/'+pack['repo']+'/resolve/'+pack['revision']+'/model.bin'
            self.assertTrue(indic.approved(good,pack))
            self.assertFalse(indic.approved(good.replace('https://','http://'),pack))
            self.assertFalse(indic.approved(good.replace('/model.bin','/code.py'),pack))
            self.assertFalse(indic.approved('https://huggingface.co.evil.example/'+pack['repo'],pack))
            self.assertTrue(indic.approved('https://us.aws.cdn.hf.co/xet-bridge-us/'+pack['xet_id']+'/'+'0'*64,pack))
            self.assertFalse(indic.approved('https://us.aws.cdn.hf.co/xet-bridge-us/wrong/'+'0'*64,pack))
    def test_source_evidence_and_direction(self):
        with TemporaryDirectory() as d,patch.object(indic,'ready',return_value=True),patch.object(indic,'verified'),patch.object(indic.broad,'source_evidence',return_value=('en',)):
            self.assertEqual(indic.available(d,'Tamil','test'), 'en')
            self.assertIsNone(indic.available(d,'French','test'))
            self.assertIsNone(indic.available(d,'English','test'))
        with TemporaryDirectory() as d,patch.object(indic,'ready',return_value=True),patch.object(indic,'verified'),patch.object(indic.broad,'source_evidence',return_value=('hi','mr')):
            self.assertEqual(indic.available(d,'English','test'),'hi')
        with TemporaryDirectory() as d,patch.object(indic,'ready',return_value=True),patch.object(indic,'verified'),patch.object(indic.broad,'source_evidence',return_value=('ne','hi')):
            self.assertEqual(indic.available(d,'English','test'),'ne')
        with TemporaryDirectory() as d,patch.object(indic,'ready',return_value=True),patch.object(indic,'verified'),patch.object(indic.broad,'source_evidence',return_value=('mr','gom')):
            self.assertIsNone(indic.available(d,'English','test'))
    def test_receipt_preserves_source_and_provenance(self):
        src='The glass bowl is beside the blue cup.'
        data=dict(pair=indic.PACK,draft='கண்ணாடி கிண்ணம் நீலக் கோப்பைக்கு அருகில் உள்ளது.',roundtrip=src,source_sha256=sha256(src.encode()).hexdigest(),manifest_sha256=indic.MANIFEST_SHA256,model_sha256=indic.MANIFEST['en-indic']['files']['model.bin']['sha256'],license='MIT',source_language='en',source_language_candidates=['en'],target_language='Tamil',human_reviewed=False)
        self.assertEqual(indic.checked(data,'Tamil',src),data)
        with self.assertRaises(ValueError):indic.checked(data,'Tamil',src+'!')
        with self.assertRaises(ValueError):indic.checked(dict(data,human_reviewed=True),'Tamil',src)
    def test_route_prefers_available_indic_before_generic(self):
        with patch.object(book,'_specialist_receipt',return_value=None),patch.object(book,'_multilingual_receipt',return_value=('draft','result','note')) as invoke:
            self.assertEqual(book._translate_fragment(object(),'s','Tamil','p','text',lambda:False),('draft','result','note'))
            self.assertTrue(invoke.call_args.kwargs['indic'])
        with patch.object(book,'_specialist_receipt',return_value=None),patch.object(book,'_multilingual_receipt',side_effect=[None,('draft','generic','note')]) as invoke:
            self.assertEqual(book._translate_fragment(object(),'s','Tamil','p','text',lambda:False),('draft','generic','note'))
            self.assertEqual(invoke.call_count,2)
