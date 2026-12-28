import hashlib,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from deepthort_local import translation_neural as n
from deepthort_local import translation_specialist_dialog as d

class NeuralTests(unittest.TestCase):
    def test_explicit_intent_and_hypothetical(self):
        for p,name in [('hymt3','Hy-MT3'),('translategemma','TranslateGemma')]:
            self.assertEqual(d.intent(f'Please install {name} translator'),p)
            for q in [f'What happens if I install {name} translator?',f'install {name} translator?',f'Can you explain install {name} translator']:
                self.assertIsNone(d.intent(q))
        self.assertIn('personally accept',d.approval_text('translategemma'))
        self.assertIn('telemetry disabled',d.approval_text('translategemma'))
    def test_telemetry_and_offline(self):
        with patch.dict(os.environ,{},clear=True):
            n.private_environment()
            for k in ('HF_HUB_DISABLE_TELEMETRY','DO_NOT_TRACK','HF_HUB_DISABLE_IMPLICIT_TOKEN','HF_HUB_OFFLINE','TRANSFORMERS_OFFLINE'):
                self.assertEqual(os.environ[k],'1')
            n.private_environment(offline=False)
            self.assertEqual(os.environ['HF_HUB_DISABLE_TELEMETRY'],'1')
            self.assertEqual(os.environ['HF_HUB_OFFLINE'],'0')
    def test_optional_missing_no_network(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(n,'root_default',return_value=Path(tmp)),patch.object(n,'_call',side_effect=AssertionError('unexpected process')):
            self.assertIsNone(n.available_for_app('translategemma','French','Good morning.'))
    def test_manifest_verifies_and_rejects_same_size_tampering(self):
        data=b'xyz';meta=b'abc'
        m={'files':{'model.safetensors':{'size':3,'sha256':hashlib.sha256(data).hexdigest()},'config.json':{'size':3,'git_blob_sha1':hashlib.sha1(b'blob 3\0'+meta).hexdigest()}}}
        with tempfile.TemporaryDirectory() as tmp,patch.dict(n.MANIFEST,{'hymt3':m}):
            root=Path(tmp);p=root/'hymt3';p.mkdir();(p/'model.safetensors').write_bytes(data);(p/'config.json').write_bytes(meta)
            self.assertEqual(n.verify(root,'hymt3'),p)
            (p/'model.safetensors').write_bytes(b'abc')
            with self.assertRaises(ValueError):n.verify(root,'hymt3')
    def test_modern_evidence_only(self):
        with patch.object(n,'verify'),patch.object(n,'_runtime'),patch.object(n.broad,'source_evidence',return_value=['en']):
            self.assertEqual(n.available('.', 'hymt3','French','Hello.'),'en')
            self.assertIsNone(n.available('.', 'hymt3','English','Hello.'))
        with patch.object(n,'verify'),patch.object(n,'_runtime'),patch.object(n.broad,'source_evidence',return_value=['en','fr']):
            self.assertIsNone(n.available('.', 'translategemma','French','Hello.'))
    def test_bounded_indonesian_malay_ambiguity_not_claimed_as_certainty(self):
        source='Dia membaca dan menyimpan tiga buku di dalam rumah.'
        with patch.object(n,'verify'),patch.object(n,'_runtime'),patch.object(n.broad,'source_evidence',return_value=['id','ms']):
            self.assertEqual(n.available('.', 'hymt3','English',source),'id')
            self.assertIsNone(n.available('.', 'hymt3','Malay',source))
            self.assertIsNone(n.available('.', 'translategemma','English',source))
        receipt=n.install_receipt('hymt3',False);receipt.pop('downloaded')
        receipt.update(draft='They read and stored three books inside the house.',roundtrip=source,
                       source_sha256=hashlib.sha256(source.encode()).hexdigest(),source_language='id',
                       source_language_candidates=['id','ms'],target_language='English',
                       backend='hymt3 offline Transformers CPU',human_reviewed=False)
        self.assertEqual(n.checked('hymt3',receipt,'English',source),receipt)
        for labels in (['id','en'],['id','id'],['ms','id'],['id','ms','en']):
            with self.assertRaises(ValueError):
                n.checked('hymt3',dict(receipt,source_language_candidates=labels),'English',source)

    def test_receipt_bound_to_source_and_provider(self):
        p='translategemma';source='The blue door.'
        row=n.install_receipt(p,False);row.pop('downloaded')
        row.update(draft='La porte bleue.',roundtrip=source,source_sha256=hashlib.sha256(source.encode()).hexdigest(),source_language='en',source_language_candidates=['en'],target_language='French',backend=p+' offline Transformers CPU',human_reviewed=False)
        self.assertEqual(n.checked(p,row,'French',source),row)
        with self.assertRaises(ValueError):n.checked(p,row,'French','The red door.')
        with self.assertRaises(ValueError):n.checked('hymt3',row,'French',source)
    def test_gemma_template(self):
        calls=[]
        def fake(**kw):
            calls.append(kw);return [{'generated_text':[{'role':'assistant','content':' Bonjour. '}]}]
        self.assertEqual(n._infer_gemma(fake,'en','fr','Hello.'),'Bonjour.')
        self.assertEqual(calls[0]['text'][0]['content'][0],{'type':'text','source_lang_code':'en','target_lang_code':'fr','text':'Hello.'})
        self.assertFalse(calls[0]['do_sample'])
    def test_receipt_tampering(self):
        for p in n.PACKS:
            r=n.install_receipt(p,True)
            self.assertEqual(d.checked_receipt(p,r),r)
            with self.assertRaises(ValueError):d.checked_receipt(p,dict(r,model_sha256='0'*64))
if __name__=='__main__':unittest.main()
