import hashlib,json,tempfile,unittest,zipfile
from pathlib import Path
from unittest.mock import patch
from deepthort_local import translation_specialist as s
from deepthort_local import translation_specialist_dialog as d

class ExpandedSpecialistTests(unittest.TestCase):
    def test_pinned_model_receipts(self):
        for pair in tuple(s.PACKS):
            if pair in ('en-fr','it-fr'):continue
            with self.subTest(pair=pair):
                pack=s.PACKS[pair]
                self.assertEqual(pack['license'],'CC-BY-4.0')
                self.assertEqual(set(pack['files']),set(s.FINAL))
                self.assertEqual(set(pack['source_members']),
                    set((*s.DATA[:2],pack['model_member'],pack['vocab_member'],*s.DATA[4:])))
                self.assertRegex(pack['archive_sha256'],r'^[a-f0-9]{64}$')
                for record in (*pack['source_members'].values(),*pack['files'].values()):
                    self.assertRegex(record['sha256'],r'^[a-f0-9]{64}$')
                    self.assertGreater(record['bytes'],0)

    def test_explicit_only_install_routing_for_every_pair(self):
        for pair,row in s.PACKS.items():
            with self.subTest(pair=pair):
                self.assertEqual(d.intent('Please install translation pack '+pair),pair)
                self.assertEqual(d.intent('Install '+row['source']+' to '+row['target']+' translation pack'),pair)
                self.assertEqual(d.intent('/action install_translation_'+pair.replace('-','_')),pair)
                for noncommand in ('Can I install translation pack '+pair+'?',
                  'What happens if I install translation pack '+pair,
                  'Install translation pack '+pair+' and delete my data',
                  '"Install translation pack '+pair+'"'):
                    self.assertIsNone(d.intent(noncommand))

    def test_source_detection_never_selects_incompatible_pack(self):
        pairs=tuple(pair for pair in s.PACKS if pair.endswith('-en'))
        for code in (*[p.split('-')[0] for p in pairs],'hi',None):
            with patch.object(s,'detect_source_for_app',return_value=code):
                self.assertEqual(s.evidence_pairs('source text',pairs),
                    (code+'-en',) if code and code+'-en' in pairs else ())

    def test_norwegian_variants_do_not_route_to_other_language_packs(self):
        for code in ('nb','nn','nob','nno','no'):
            with patch.object(s,'detect_source_for_app',return_value=code):
                self.assertEqual(s.evidence_pairs('source text',('sv-en','da-en','no-en')),('no-en',))

    def test_changed_member_even_with_matching_archive_receipt_refused(self):
        pair='zh-en'
        pack=s.PACKS[pair]
        payloads={n:b'reviewed' for n in pack['source_members']}
        review={n:{'bytes':len(b),'sha256':hashlib.sha256(b).hexdigest()} for n,b in payloads.items()}
        payloads[pack['model_member']]=b'changed!'
        with tempfile.TemporaryDirectory() as temp:
            p=Path(temp);archive=p/'a.zip'
            with zipfile.ZipFile(archive,'w') as z:
                for n,data in payloads.items():z.writestr(n,data)
            patched=dict(pack,archive_sha256=s.sha(archive),source_members=review)
            with patch.dict(s.PACKS,{pair:patched}),patch.object(s,'runtime_ok',return_value=True):
                with self.assertRaisesRegex(ValueError,'Publisher data differs'):
                    s.install_local(archive,p/'models',pair)
                self.assertFalse((p/'models'/pair).exists())

    def test_sentence_coverage_across_scripts(self):
        from deepthort_local import book_translation as b
        source='今天下雨。明天我们走。'
        self.assertEqual(len(b._aligned_sentences(source)),2)
        b._check_sentence_coverage(source,'It is raining today. We leave tomorrow.')
        with self.assertRaises(ValueError):
            b._check_sentence_coverage(source,'It is raining today.')
        self.assertEqual(b._sentence_boundary_count('Wait 2.5 seconds. Stop.'),2)
        self.assertEqual(b._sentence_boundary_count('أين أنت؟ أنا هنا.'),2)



class BroadRegistryTests(unittest.TestCase):
    def test_all_language_targets_resolve_without_control_tokens(self):
        from deepthort_local.translation_language_registry import TARGETS
        from deepthort_local import book_translation as b, translation_multilingual as m
        self.assertGreaterEqual(len(TARGETS),400)
        for name,code in TARGETS.items():
            actual=b.target_language('Translate this text into '+name)
            self.assertIn(actual,m.CODES)
            self.assertRegex(code,r'^[a-z]{2,3}(?:_[A-Z][a-z]{3})?(?:_[A-Z]{2})?$')
            self.assertNotIn(code,('la','grc','ang','sa','syr','zxx'))
        for name in ('translate','transliterate','back_translated','Latn','CA','Voynich','Rongorongo','Maori and delete my files'):
            with self.assertRaises(ValueError):
                b.target_language('Translate this text into '+name)
    def test_rare_dialect_and_classical_targets(self):
        from deepthort_local import book_translation as b, translation_multilingual as m
        for name,code in [('Maori','mi'),('Welsh','cy'),('Hawaiian','haw'),('Klingon','tlh'),('Swahili','sw'),('Portuguese (Brazil)','pt')]:
            self.assertEqual(m.CODES[b.target_language('Translate this text into '+name)],code)
        for name in ('Latin','Ancient Greek','Sanskrit','Vedic Sanskrit','Biblical Hebrew','Phoenician','Akkadian'):
            self.assertNotIn(b.target_language('Translate this text into '+name),m.CODES)

    def test_ambiguous_han_source_does_not_invent_spoken_dialect(self):
        from deepthort_local import translation_multilingual as m, translation_specialist as s
        source='请把旧地图放在北边的柜子里。明天上午九点之前检查完毕。'
        ranks=[('zh',-100.),('wuu',-113.),('ja',-155.)]
        from types import SimpleNamespace
        from unittest.mock import Mock
        import sys
        fake=SimpleNamespace(rank=Mock(return_value=ranks))
        with patch.object(s,'detect_source',return_value=None),patch.dict(sys.modules,{'py3langid':fake}):
            self.assertEqual(m.source_evidence(source),('zh','wuu'))
            self.assertEqual(m.source_evidence(source+' ひらがな'),())
            self.assertEqual(m.source_evidence(source+' 한글'),())
            with patch.object(fake,'rank',return_value=[('zh',-100.),('ja',-112.),('wuu',-150.)]):
                self.assertEqual(m.source_evidence(source),())
