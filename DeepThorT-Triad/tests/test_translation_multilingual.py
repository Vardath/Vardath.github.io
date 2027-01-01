import hashlib,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
from deepthort_local import translation_multilingual as b,translation_specialist_dialog as d,book_translation as book,translation_lid,translation_specialist

class BroadTests(unittest.TestCase):
    def test_failed_native_worker_has_safe_diagnostic_category(self):
        self.assertEqual(b._native_failure(1, 'Traceback: private source\nValueError: Unsupported model language marker\n'),
                         'Multilingual native translation failed (exit 1; ValueError/unsupported-language-marker)')
        self.assertEqual(b._native_failure(1, 'RuntimeError: out of memory in PRIVATE text'),
                         'Multilingual native translation failed (exit 1; RuntimeError/memory-exhaustion)')
        self.assertEqual(b._native_failure(3221225477, ''),
                         'Multilingual native translation failed (exit 3221225477; unclassified)')
        self.assertNotIn('PRIVATE', b._native_failure(1, 'ValueError: PRIVATE translation and path'))
    def test_explicit_not_questions(self):
        self.assertEqual(d.intent('Please install the multilingual translation pack.'),b.PACK)
        self.assertIsNone(d.intent('Should I install the multilingual translation pack?'))
        self.assertIsNone(d.intent('What happens if I install the multilingual translation pack'))
        self.assertIn('Approximately 3 GB',d.approval_text(b.PACK))
        self.assertEqual(d.checked_receipt(b.PACK,b.install_receipt(False)),b.install_receipt(False))
        with self.assertRaises(ValueError):d.checked_receipt(b.PACK,dict(b.install_receipt(False),model_sha256='bad'))
    def test_exact_data_and_safe_redirect(self):
        self.assertTrue(b._approved_url(b.BASE_URL+'model.bin?download=true'))
        self.assertTrue(b._approved_url('https://huggingface.co/api/resolve-cache/models/'+b.REPO+'/'+b.REVISION+'/config.json'))
        for u in ('http://huggingface.co/'+b.REPO,'https://huggingface.co/evil/model.bin','https://evil.invalid/model.bin','https://huggingface.co@evil.invalid/data','https://us.aws.cdn.hf.co/anything'):
            self.assertFalse(b._approved_url(u))
        with tempfile.TemporaryDirectory() as folder,patch.object(b,'runtime_ok',return_value=True):
            base=Path(folder);pack=base/b.PACK;pack.mkdir()
            data=b'test'
            with patch.dict(b.FILES,{'config.json':(len(data),hashlib.sha256(data).hexdigest())},clear=True):
                (pack/'config.json').write_bytes(data)
                self.assertEqual(b.verify(base),pack)
                (pack/'config.json').write_bytes(b'fail')
                with self.assertRaises(ValueError):b.verify(base)
    def test_ancient_and_gap_no_modern_guess(self):
        from deepthort_local import translation_specialist as s
        with patch.object(s,'detect_source',return_value='en') as detect:
            for text in ('Ancient symbols: 𐤀𐤁𐤂','This is [illegible]','Text including 𒀭𒁹'):
                self.assertIsNone(b.source_code(text))
            detect.assert_not_called()
            self.assertEqual(b.source_code('A clear modern English sentence.'),'en')
            self.assertNotIn('Sanskrit',b.CODES)
    def test_related_language_uncertainty_keeps_both_candidates(self):
        from deepthort_local import translation_specialist as s
        import sys,types
        fake=types.ModuleType('py3langid');fake.rank=lambda source:[('ms',-10),('id',-15),('jv',-100)]
        with patch.object(s,'detect_source',return_value=None),patch.dict(sys.modules,{'py3langid':fake}):
            self.assertEqual(b.source_evidence('A long ambiguous contemporary language sample.'),('ms','id'))
            fake.rank=lambda source:[('ms',-10),('ru',-15),('id',-100)]
            self.assertEqual(b.source_evidence('A long ambiguous contemporary language sample.'),())
    def test_related_three_language_family_remains_explicit(self):
        from deepthort_local import translation_specialist as s
        import sys,types
        fake=types.ModuleType('py3langid')
        fake.rank=lambda source:[('mr',-10),('gom',-19),('hi',-30),('ne',-80)]
        with patch.object(s,'detect_source',return_value=None),patch.dict(sys.modules,{'py3langid':fake}):
            self.assertEqual(b.source_evidence('An ambiguous contemporary related language sample.'),('mr','gom','hi'))
            fake.rank=lambda source:[('mr',-10),('gom',-19),('ru',-30),('ne',-80)]
            self.assertEqual(b.source_evidence('An ambiguous contemporary related language sample.'),())
    def test_malagasy_family_tentative_route_preserves_all_candidates(self):
        from deepthort_local import translation_specialist as s,translation_lid as lid,translation_neural as n
        import sys,types
        text="Nisy biby maro tany amin'ny ala lehibe."
        fake=types.ModuleType("py3langid");fake.rank=lambda source:[("mg",-20),("en",-80),("fr",-100)]
        wide=(("mg",.55),("tdx",.24),("skg",.13),("xmv",.07),("sw",.01))
        with patch.object(s,"detect_source",return_value=None),patch.object(s,"language_assessment",return_value=("uncertain",None)),patch.object(lid,"rank",return_value=wide) as rank,patch.object(s,"_legacy_confident",return_value="mg") as legacy,patch.dict(sys.modules,{"py3langid":fake}):
            evidence=b.source_evidence(text)
            self.assertEqual(evidence,("mg","tdx","skg","xmv"))
            self.assertTrue(n.admitted_evidence("hymt3",evidence,text))
            self.assertFalse(n.admitted_evidence("hymt3",("mg","sw"),text))
            receipt=dict(pair=b.PACK,manifest_sha256=b.MANIFEST_SHA256,model_sha256=b.FILES["model.bin"][1],
                source_sha256=hashlib.sha256(text.encode()).hexdigest(),source_language="mg",
                source_language_candidates=list(evidence),target_language="English",license=b.LICENSE,
                human_reviewed=False,draft="A draft.",roundtrip="A diagnostic.")
            self.assertEqual(b.checked(receipt,"English",text),receipt)
            with self.assertRaises(ValueError):
                b.checked(dict(receipt,source_language_candidates=["mg","tdx","sw","xmv"]),"English",text)
            # The independent classifier has a strong Malagasy-family
            # result even if the standard label has only a plurality.
            rank.return_value=(("mg",.39),("tdx",.28),("skg",.18),("xmv",.13),("sw",.02))
            self.assertEqual(b.source_evidence(text),("mg","tdx","skg","xmv"))
            rank.return_value=(("mg",.34),("tdx",.25),("skg",.18),("xmv",.12),("sw",.11))
            self.assertEqual(b.source_evidence(text),())
            rank.return_value=wide
            legacy.return_value="fr"
            self.assertEqual(b.source_evidence(text),())
            legacy.return_value="mg";rank.return_value=(("mg",.55),("sw",.25),("tdx",.15),("xmv",.05))
            self.assertEqual(b.source_evidence(text),())

    def test_four_indic_candidates_require_devanagari_and_separated_family(self):
        from deepthort_local import translation_specialist as s
        import sys,types
        fake=types.ModuleType('py3langid')
        source='आज बाजारात काही नवीन वस्तू दिसल्या आणि आम्ही घरी परत आलो.'
        with patch.object(s,'detect_source',return_value=None),patch.dict(sys.modules,{'py3langid':fake}):
            fake.rank=lambda source:[('mr',-10),('gom',-22),('hi',-39),('ne',-47),('sa',-95)]
            self.assertEqual(b.source_evidence(source),('mr','gom','hi','ne'))
            self.assertEqual(b.source_evidence('A long unrelated sample with Latin writing.'),())
            fake.rank=lambda source:[('mr',-10),('gom',-22),('hi',-39),('ne',-47),('sa',-49)]
            self.assertEqual(b.source_evidence(source),())
            fake.rank=lambda source:[('mr',-10),('gom',-22),('hi',-39),('ru',-47),('sa',-95)]
            self.assertEqual(b.source_evidence(source),())

    def test_four_indic_candidates_receipt_identity(self):
        source='आज बाजारात काही नवीन वस्तू दिसल्या आणि आम्ही घरी परत आलो.'
        receipt=dict(pair=b.PACK,manifest_sha256=b.MANIFEST_SHA256,model_sha256=b.FILES['model.bin'][1],
            source_sha256=hashlib.sha256(source.encode()).hexdigest(),source_language='mr',
            source_language_candidates=['mr','gom','hi','ne'],target_language='English',
            license=b.LICENSE,human_reviewed=False,draft='A draft.',roundtrip='A diagnostic.')
        self.assertEqual(b.checked(receipt,'English',source),receipt)
        with self.assertRaises(ValueError):
            b.checked(dict(receipt,source_language_candidates=['mr','gom','hi','ru']),'English',source)
        latin='A long unrelated sample with Latin writing.'
        with self.assertRaises(ValueError):
            b.checked(dict(receipt,source_sha256=hashlib.sha256(latin.encode()).hexdigest()),'English',latin)

    def test_scandinavian_ambiguity_keeps_distinct_written_standards(self):
        from deepthort_local import translation_specialist as s
        import sys,types
        fake=types.ModuleType('py3langid')
        fake.rank=lambda source:[('no',-10),('da',-19),('nn',-30),('sv',-90)]
        with patch.object(s,'detect_source',return_value=None),patch.dict(sys.modules,{'py3langid':fake}):
            self.assertEqual(b.source_evidence('An ambiguous contemporary Scandinavian language sample.'),('no','da','nn'))
            fake.rank=lambda source:[('no',-10),('da',-19),('sv',-30),('nn',-90)]
            self.assertEqual(b.source_evidence('An ambiguous contemporary Scandinavian language sample.'),())
        self.assertEqual(b.CODES['Norwegian Nynorsk'],'nn')

    def test_pack_installation_is_explicit(self):
        ui=Mock();ui.installing=False;ui.install_process=None
        self.assertIsNone(d.start(ui,Path('.'),Path('.'),'Install multilingual translation pack',b.PACK,approve=lambda prompt:False))
        ui.conversations.submit.assert_not_called()
        with self.assertRaises(ValueError):d.start(ui,Path('.'),Path('.'),'What if I install multilingual translation pack?',b.PACK,approve=lambda prompt:True)
    def test_receipt_checked_and_cancellation_preserves_cache(self):
        with tempfile.TemporaryDirectory() as folder:
            c=Mock();c.db=Path(folder)/'state.sqlite3'
            source='The book is open.';lang='Korean'
            receipt=dict(pair=b.PACK,manifest_sha256=b.MANIFEST_SHA256,model_sha256=b.FILES['model.bin'][1],
                source_sha256=hashlib.sha256(source.encode()).hexdigest(),source_language='en',source_language_candidates=['en'],target_language=lang,
                license=b.LICENSE,human_reviewed=False,draft='책이 열려 있다.',roundtrip='The book is open.')
            with patch.object(b,'available_for_app',return_value='en'),patch.object(b,'invoke',return_value=receipt) as invoke,patch.object(book,'_specialist_only_review',return_value=('draft',receipt['draft'],'test')):
                with self.assertRaises(InterruptedError):book._multilingual_receipt(c,'run',lang,source,lambda:invoke.called)
                self.assertEqual(book._multilingual_receipt(c,'run',lang,source,lambda:False)[1],receipt['draft'])
                invoke.assert_called_once()
            with self.assertRaises(ValueError):b.checked(dict(receipt,human_reviewed=True),lang,source)
            with self.assertRaises(ValueError):b.checked(receipt,lang,'Another source')
    def test_normalization_keeps_original_sentence_identity(self):
        from deepthort_local.translation_calendar_evidence import normalized_source_identity
        source='Arrive at quarter past six in the evening. Bring the ticket.'
        units=book._aligned_sentences(source)
        receipt=dict(pair=b.PACK,manifest_sha256=b.MANIFEST_SHA256,model_sha256=b.FILES['model.bin'][1],
            source_sha256=hashlib.sha256(source.encode()).hexdigest(),source_language='en',source_language_candidates=['en'],
            target_language='Georgian',license=b.LICENSE,human_reviewed=False,draft='first second',roundtrip='first back second back',
            aligned_units=[dict(source=units[0],draft='first',roundtrip='first back'),dict(source=units[1],draft='second',roundtrip='second back')],
            **normalized_source_identity(source,'en','ka'))
        self.assertIn('normalized_source_sha256',receipt)
        self.assertEqual(b.checked(receipt,'Georgian',source),receipt)
        with self.assertRaises(ValueError):b.checked(dict(receipt,normalized_source_sha256='bad'),'Georgian',source)
        edited=receipt['aligned_units'].copy();edited[0]=dict(edited[0],source='Arrive at 18:15.')
        with self.assertRaises(ValueError):b.checked(dict(receipt,aligned_units=edited),'Georgian',source)
    def test_native_broad_backend_uses_normalized_input_and_original_unit(self):
        import types,sys
        source='Meet at ten past seven in the evening. Bring a bag.'
        sp=Mock();sp.piece_to_id.return_value=1;sp.unk_id.return_value=0
        sp.encode.side_effect=lambda value,**kw:[value]
        sp.decode.side_effect=lambda tokens:' '.join(tokens)
        tr=Mock()
        result=lambda value:types.SimpleNamespace(hypotheses=[[value]])
        tr.translate_batch.side_effect=[[result('draft one'),result('draft two')],
                                       [result('Meet at 19:10.'),result('Bring a bag.')]]
        fakes={'sentencepiece':types.SimpleNamespace(SentencePieceProcessor=lambda **kw:sp),
               'ctranslate2':types.SimpleNamespace(Translator=lambda *a,**kw:tr)}
        with patch.dict(sys.modules,fakes),patch.object(b,'available',return_value='en'), \
             patch.object(b,'verify',return_value=Path('.')),patch.object(b,'contextual_source_evidence',return_value=(('en',),None)):
            r=b.translate_local('.', 'Georgian',source)
        self.assertEqual(tr.translate_batch.call_args_list[0].args[0][0][0],'<2ka> Meet at 19:10.')
        self.assertEqual(r['aligned_units'][0]['source'],'Meet at ten past seven in the evening.')
        self.assertEqual(r['normalized_source_sha256'],hashlib.sha256(b'Meet at 19:10. Bring a bag.').hexdigest())
        self.assertEqual(b.checked(r,'Georgian',source),r)

    def test_native_beam_retry_preserves_source_and_records_only_improvement(self):
        import types,sys
        source='Osha vikombe vitatu. Hakuacha vikombe pale.'
        sp=Mock();sp.piece_to_id.return_value=1;sp.unk_id.return_value=0
        sp.encode.side_effect=lambda value,**kw:[value]
        sp.decode.side_effect=lambda tokens:' '.join(tokens)
        tr=Mock()
        result=lambda *values:types.SimpleNamespace(hypotheses=[[v] for v in values])
        tr.translate_batch.side_effect=[
            [result('Wash three cups.'),result('They did not leave the cup.')],
            [result('They did not leave the cup.','They did not leave the cups there.')],
            [result('Osha vikombe vitatu.'),result('Hakuacha vikombe pale.')]]
        fakes={'sentencepiece':types.SimpleNamespace(SentencePieceProcessor=lambda **kw:sp),
               'ctranslate2':types.SimpleNamespace(Translator=lambda *a,**kw:tr)}
        with patch.dict(sys.modules,fakes),patch.object(b,'available',return_value='sw'), \
             patch.object(b,'verify',return_value=Path('.')),patch.object(b,'contextual_source_evidence',return_value=(('sw',),None)):
            r=b.translate_local('.', 'English',source)
        self.assertEqual(r['draft'],'Wash three cups. They did not leave the cups there.')
        self.assertEqual(tr.translate_batch.call_args_list[1].kwargs['num_hypotheses'],8)
        self.assertEqual(len(tr.translate_batch.call_args_list[1].args[0]),1)
        self.assertEqual(r['source_evidence_beam_retry'][0]['unit'],1)
        self.assertEqual(b.checked(r,'English',source),r)
        wrong=dict(r,source_evidence_beam_retry=[dict(r['source_evidence_beam_retry'][0],revised_issues=['invented'])])
        with self.assertRaises(ValueError):b.checked(wrong,'English',source)

    def test_exact_pair_retains_priority(self):
        with patch.object(book,'_specialist_receipt',return_value=('draft','exact','proof')),patch.object(book,'_multilingual_receipt') as broad:
            self.assertEqual(book._translate_fragment(Mock(),'s','French','x','Source text',lambda:False)[1],'exact')
            broad.assert_not_called()
    def test_uncertain_exact_pair_can_use_an_independently_reviewed_alternative(self):
        with patch.object(book,'_specialist_receipt',return_value=('uncertain','first','needs review')),patch.object(book,'_multilingual_receipt',side_effect=[None,('draft','second','Independent source review')]) as broad:
            result=book._translate_fragment(Mock(),'s','French','x','Source text',lambda:False)
            self.assertEqual(result[:2],('draft','second'))
            self.assertIn('Independent source review',result[2])
            self.assertIn('Earlier unresolved specialist candidates: exact pair uncertain SHA-256',result[2])
            self.assertEqual(broad.call_count,2)
    def test_uncertain_candidates_never_promoted_and_source_gaps_preserved(self):
        with patch.object(book,'_specialist_receipt',return_value=('uncertain','first','needs review')),patch.object(book,'_multilingual_receipt',side_effect=[None,('uncertain','second','ambiguous')]):
            result=book._translate_fragment(Mock(),'s','French','x','Source text',lambda:False)
            self.assertEqual(result[:2],('uncertain','first'))
            self.assertIn('multilingual uncertain SHA-256',result[2])
        with patch.object(book,'_specialist_receipt',return_value=('uncertain','first','ambiguous readable span')) as specialist,patch.object(book,'_multilingual_receipt',return_value=None) as broad:
            result=book._translate_fragment(Mock(),'s','French','x','Source [illegible]',lambda:False)
            self.assertEqual(result[:2],('uncertain','first [illegible]'))
            self.assertEqual(specialist.call_args.args[3],'Source')
            self.assertEqual(broad.call_count,2)
            self.assertIn('source gap',result[2].lower())
if __name__=='__main__':unittest.main()

