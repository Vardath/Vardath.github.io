import json,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
from deepthort_local import translation_specialist as s,book_translation as b
from deepthort_local.chat_action_router import typed_generation_schema

class TranslationSpecialist(unittest.TestCase):
    def test_model_choice_is_restricted_to_observed_pairs(self):
        prompt=s.selection_packet('French','Lea non attraversa il ponte.',('en-fr','it-fr'))
        schema=json.loads(typed_generation_schema([dict(role='user',content=prompt)]))
        self.assertEqual(schema['properties']['pair']['enum'],['general','English to French','Italian to French'])
        self.assertEqual(s.choice('{"pair":"Italian to French"}',('en-fr','it-fr')),'it-fr')
        self.assertEqual(s.choice('{"pair":"English to French"}',('en-fr','it-fr')),'en-fr')
        self.assertEqual(s.choice('{"pair":"it-fr"}',('en-fr','it-fr')),'it-fr')
        with self.assertRaises(ValueError):s.choice('{"pair":"it-fr"}',('en-fr',))
        with self.assertRaises(ValueError):s.selection_packet('German','Test',('en-fr',))
    def test_screen_model_pair_against_independent_source_evidence(self):
        pairs=('en-fr','it-fr')
        for code,expected in [('en',('en-fr',)),('it',('it-fr',)),('de',()),(None,())]:
            with patch.object(s,'detect_source_for_app',return_value=code):
                self.assertEqual(s.evidence_pairs('A source fragment.',pairs),expected)
        prompt=s.selection_packet('French','The old bridge is closed.',('en-fr',),language_evidence=True)
        schema=json.loads(typed_generation_schema([dict(role='user',content=prompt)]))
        self.assertEqual(schema['properties']['pair']['enum'],['general','English to French'])
        with self.assertRaises(ValueError):s.choice('{"pair":"Italian to French"}',('en-fr',))

    def test_short_label_uses_document_evidence_without_overriding_local_language(self):
        pairs=('fr-en','de-en')
        short='Fermer'
        context='Fermer\nLe document est prêt pour la signature.'
        with patch.object(s,'detect_source_for_app',side_effect=[None,'fr']) as detector:
            self.assertEqual(s.evidence_pairs(short,pairs,source_context=context),('fr-en',))
            self.assertEqual([c.args[0] for c in detector.call_args_list],[short,context])
        with patch.object(s,'detect_source_for_app',return_value='de') as detector:
            self.assertEqual(s.evidence_pairs(short,pairs,source_context=context),('de-en',))
            detector.assert_called_once_with(short)
        with patch.object(s,'detect_source_for_app',side_effect=[None,None]):
            self.assertEqual(s.evidence_pairs(short,pairs,source_context=context),())
        with patch.object(s,'detect_source_for_app',return_value=None) as detector:
            self.assertEqual(s.evidence_pairs(short,pairs,source_context='Other document'),())
            detector.assert_called_once_with(short)
        long='Une phrase suffisamment longue, mais ambiguë.'
        with patch.object(s,'detect_source_for_app',return_value=None) as detector:
            self.assertEqual(s.evidence_pairs(long,pairs,source_context=long+'\n'+context),())
            self.assertEqual([c.args[0] for c in detector.call_args_list],[long,long+'\n'+context])
        with patch.object(s,'detect_source_for_app',side_effect=[None,'fr']):
            self.assertEqual(s.evidence_pairs(long,pairs,source_context=long+'\n'+context),('fr-en',))
        with patch.object(s,'detect_source_for_app',return_value='de') as detector:
            self.assertEqual(s.evidence_pairs(long,pairs,source_context=long+'\n'+context),('de-en',))
            detector.assert_called_once_with(long)

    def test_norwegian_written_variants_do_not_block_shared_translation_pack(self):
        import sys,types
        fake=types.ModuleType('py3langid')
        source='A sufficiently long test string in a written language.'
        fake.rank=lambda text:[('nn',-10),('no',-13),('da',-36),('sv',-75)]
        with patch.dict(sys.modules,{'py3langid':fake}):
            self.assertEqual(s.detect_source(source),'no')
            fake.rank=lambda text:[('no',-10),('nn',-13),('da',-20),('sv',-60)]
            self.assertIsNone(s.detect_source(source))
            fake.rank=lambda text:[('da',-10),('nn',-15),('no',-17),('sv',-60)]
            self.assertIsNone(s.detect_source(source))

    def test_ranked_related_language_evidence_only_admits_top_candidate(self):
        source='A sufficiently long ambiguous related-language source.'
        with patch.object(s,'detect_source_for_app',return_value=None),patch.object(s,'family_evidence_for_app',return_value=('id','ms')):
            self.assertEqual(s.evidence_pairs(source,('id-en','ms-en','fr-en')),('id-en',))
            self.assertEqual(s.evidence_pairs(source,('ms-en','fr-en')),())
        with patch.object(s,'detect_source_for_app',return_value='fr'),patch.object(s,'family_evidence_for_app',return_value=('id','ms')) as family:
            self.assertEqual(s.evidence_pairs(source,('id-en','fr-en')),('fr-en',))
            family.assert_not_called()

    def test_generated_metadata_crlf_is_accepted_only_by_exact_reviewed_digest(self):
        from hashlib import sha256
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);canonical=b'{\n  "a": 1\n}'
            receipt=dict(bytes=len(canonical),sha256=sha256(canonical).hexdigest())
            expected={n:receipt for n in ('config.json','shared_vocabulary.json')}
            for n in expected:(root/n).write_bytes(canonical.replace(b'\n',b'\r\n'))
            (root/'model.bin').write_bytes(b'untouched\r\n')
            s.canonicalize_generated_metadata(root,expected)
            for n in expected:self.assertEqual((root/n).read_bytes(),canonical)
            self.assertEqual((root/'model.bin').read_bytes(),b'untouched\r\n')
            (root/'config.json').write_bytes(canonical.replace(b'1',b'2'))
            with self.assertRaisesRegex(ValueError,'config.json'):
                s.canonicalize_generated_metadata(root,expected)
            self.assertIn(b'2',(root/'config.json').read_bytes())

    def test_reject_unreviewed_archive_without_conversion(self):
        with tempfile.TemporaryDirectory() as tmp,patch.object(s,'runtime_ok',return_value=True):
            root=Path(tmp);p=root/'fake.zip';p.write_bytes(b'not reviewed')
            with self.assertRaisesRegex(ValueError,'differs'):s.install_local(p,root/'packs','en-fr')
            self.assertFalse((root/'packs').exists())
    def test_completed_specialist_cache_is_scoped_and_not_repeated(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);source='Lea non attraversa il ponte.'
            client=Mock();client.db=root/'model.sqlite3';client.completed_exchange.return_value=None
            client.chat.return_value='{"pair":"it-fr"}'
            from hashlib import sha256
            pack=s.PACKS['it-fr']
            receipt=dict(pair='it-fr',draft='Lea ne traverse pas le pont.',human_reviewed=False,
                source_sha256=sha256(source.encode()).hexdigest(),archive_sha256=pack['archive_sha256'],
                model_sha256=pack['files']['model.bin']['sha256'])
            with patch.object(s,'available_for_app',return_value=('en-fr','it-fr')),patch.object(s,'detect_source_for_app',return_value='it'),patch.object(s,'invoke',return_value=receipt) as invoke:
                with self.assertRaises(InterruptedError):
                    b._specialist_receipt(client,'session','French',source,lambda:invoke.called)
                resumed=b._specialist_receipt(client,'session','French',source,lambda:False)
                self.assertEqual(resumed[1],receipt['draft']);invoke.assert_called_once()
                self.assertIsNone(b._specialist_receipt(client,'session','French','[illegible]',lambda:False))
                self.assertEqual(invoke.call_count,1)

    def test_private_runtime_probe_uses_observed_pair_not_desktop_packages(self):
        import sys
        from contextlib import nullcontext
        from types import SimpleNamespace
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            runtime=root/'private-python';runtime.write_bytes(b'fixture')
            with patch.object(s,'ROOT',root),patch.object(s,'runtime_ok',return_value=False),patch('deepthort_local.triad_profiles.runtime_path',return_value=runtime),patch('deepthort_local.triad_job.verify_root_cap') as cap,patch('deepthort_local.intelligence_mode_readiness.runtime_read_guard',return_value=nullcontext()) as lock,patch('subprocess.run',return_value=SimpleNamespace(stdout='["it-fr"]')) as run:
                self.assertEqual(s.available_for_app('French'),('it-fr',))
                self.assertEqual(run.call_args.args[0],[str(runtime),'-I',str(root/'deepthort_local'/'translation_specialist.py'),'--available','French'])
                cap.assert_called_once_with(include_cpu=True);lock.assert_called_once_with(root)
                run.return_value.stdout='["it-fr","en-fr","it-fr"]'
                self.assertEqual(s.available_for_app('French'),())
                run.return_value.stdout='["unknown"]'
                self.assertEqual(s.available_for_app('French'),())
                self.assertEqual(s.available_for_app('German'),())
    def test_private_runtime_busy_does_not_start_or_guess(self):
        import subprocess
        with tempfile.TemporaryDirectory() as tmp:
            runtime=Path(tmp)/'private-python';runtime.touch()
            with patch('deepthort_local.triad_profiles.runtime_path',return_value=runtime),patch('deepthort_local.triad_job.verify_root_cap'),patch('deepthort_local.intelligence_mode_readiness.runtime_read_guard',side_effect=RuntimeError('busy')),patch('subprocess.run') as run:
                self.assertEqual(s.available_for_app('French'),())
                run.assert_not_called()
    def test_unchanged_explicit_uncertainty(self):
        source='A [lacuna] and [...] then [illegible]'
        valid=('uncertain','A [lacuna] et [...] puis [illegible]','missing readings')
        self.assertEqual(b._checked_source_gaps(source,valid),valid)
        for result in (('draft',valid[1],''),('uncertain','A [lacuna] puis [illegible]','missing readings'),('uncertain','A [lacuna] et [...] puis [illegible] [gap]','missing readings')):
            with self.assertRaises(ValueError):b._checked_source_gaps(source,result)
    def test_unapproved_redirect_never_followed(self):
        from install_translation_specialist import ReviewedPublisherOnly
        with self.assertRaises(ValueError):
            ReviewedPublisherOnly().redirect_request(None,None,302,None,{},'https://unapproved.invalid/data.zip')

    def test_native_fragment_diagnostic_identifies_failed_invariant(self):
        from ci_book_specialist_evidence import verify
        from hashlib import sha256
        from html import escape
        source='A small synthetic test.'
        draft='Un petit test synthétique.'
        name='River-Hymn.txt'
        pair='en-fr'
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp);(root/name).write_bytes(source.encode())
            row={'name':name,'id':1,'locator':'line 1'}
            digest=sha256(source.encode()).hexdigest()
            raw=(f'<article id="p1-0"><h2>{name} · line 1, passage characters 1–{len(source)}</h2>'
                 f'<code>{digest}</code><pre>{escape(source)}</pre><pre>{escape(draft)}</pre></article>').encode()
            selection={'source':source,'pair':'it-fr','answer':'{"pair":"it-fr"}','generation':{'budget_observed':True}}
            pack=s.PACKS[pair]
            tool=dict(pair=pair,draft=draft,human_reviewed=False,source_sha256=digest,
                      archive_sha256=pack['archive_sha256'],model_sha256=pack['files']['model.bin']['sha256'])
            with self.assertRaisesRegex(ValueError,'selection_pair, model_pair'):
                verify(root,raw,[selection],[tool],[(row,0,len(source),source)])
            selection.update(pair=pair,answer='{"pair":"en-fr"}')
            tool['draft']+=' changed'
            with self.assertRaisesRegex(ValueError,'tool_output'):
                verify(root,raw,[selection],[tool],[(row,0,len(source),source)])

    def test_independent_sentence_evidence_rejects_mutations(self):
        from ci_book_specialist_evidence import verify_sentences
        name='River-Hymn.txt'
        prose="mira porte deux lampes rouges à la rivière. la porte occidentale n'est pas ouverte. le gardien demande aux voyageurs d'attendre jusqu'au matin. ils partagent trois pains avec un étranger. personne n'est autorisé à traverser le pont ce soir. l'eau est froide et les pierres sont noires. au lever du soleil le gardien ouvre la porte et les voyageurs rentrent chez eux. l'aîné se souvient du nom neris, mais ne parle pas ce nom à haute voix. mira laisse ses lampes sur la rive est et rentre à la maison sans l'étranger."
        self.assertEqual(verify_sentences(name,prose),9)
        for equivalent in ("la porte ouest n'est pas ouverte", "la porte de l'ouest est fermée"):
            self.assertEqual(verify_sentences(name,prose.replace("la porte occidentale n'est pas ouverte",equivalent)),9)
        for wrong in ("la porte orientale n'est pas ouverte", "la porte ouest est ouverte",
                      "la porte ouest n'est pas fermée", "la porte n'est pas ouverte"):
            with self.assertRaises(ValueError):
                verify_sentences(name,prose.replace("la porte occidentale n'est pas ouverte",wrong))
        for before,after in [('rive est', 'rive'), ('laisse ses lampes', 'allume ses lampes'), ("sans l'étranger", "avec l'étranger")]:
            with self.assertRaises(ValueError):verify_sentences(name,prose.replace(before,after))
        name='Ponte-Hymn.txt'
        prose="lea ne traverse pas le pont. le pont est dangereux. la gardienne apporte trois clés d'argent à la rivière. la porte orientale est fermée. l'enfant attend sa mère près du jardin. personne ne boit l'eau froide. le matin, le prêtre appelle neris par son nom. le vieux n'oublie pas la promesse. la femme allume deux lampes bleues. la gardienne met les clés dans la boîte et rentre à la maison. lea trouve une lettre sous la pierre et la lit en silence."
        self.assertEqual(verify_sentences(name,prose),11)
        self.assertEqual(verify_sentences(name,prose.replace('le vieux','le vieillard')),11)
        with self.assertRaises(ValueError):
            verify_sentences(name,prose.replace('le vieux','le jeune'))
        for before,after in [('porte orientale', 'porte'), ("n'oublie pas", 'ne se souvient pas'), ('ne traverse pas', 'traverse'), ('deux lampes bleues', 'deux lampes rouges')]:
            with self.assertRaises(ValueError):verify_sentences(name,prose.replace(before,after))

    def test_sentence_batched_specialist_preserves_later_source_sentences(self):
        from types import SimpleNamespace
        import sys
        translator=Mock()
        translator.translate_batch.return_value=[
            SimpleNamespace(hypotheses=[['first']]),SimpleNamespace(hypotheses=[['second']])]
        sp=Mock();sp.encode.side_effect=lambda text,out_type:[text];sp.decode.side_effect=lambda row:row[0]
        ct=SimpleNamespace(Translator=Mock(return_value=translator))
        sentencepiece=SimpleNamespace(SentencePieceProcessor=Mock(return_value=sp))
        with patch.object(s,'verify',return_value=Path('model')),patch.dict(sys.modules,{'ctranslate2':ct,'sentencepiece':sentencepiece}):
            out=s.translate_local(Path('base'),'en-fr','First sentence. Second sentence.')
        self.assertEqual(out['draft'],'first second')
        self.assertEqual(translator.translate_batch.call_args.args[0],[['First sentence.'],['Second sentence.']])
        self.assertEqual(ct.Translator.call_count,1)

