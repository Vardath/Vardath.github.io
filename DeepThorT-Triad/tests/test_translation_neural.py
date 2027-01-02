import hashlib,json,os,tempfile,unittest
from pathlib import Path
from unittest.mock import Mock,patch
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
    def test_swahili_source_preparation_in_isolated_script_process(self):
        # Native workers invoke the script by path with -I, not as a package.
        # Importing the Python module in the host test process did not expose
        # this isolated worker's relative import failure.
        import subprocess,sys
        with tempfile.TemporaryDirectory() as tmp:
            code = ("import runpy,sys,json; from pathlib import Path; "
                    "ns=runpy.run_path(sys.argv[1],run_name='isolated_worker_test'); "
                    "s='Pendo aliosha vijiko vitatu na vikombe viwili.'; "
                    "print(json.dumps([ns['specialist_terminology'](s,'sw','en'),"
                    "ns['dictionary_candidates'](s,'sw','en',root=Path(sys.argv[2]))]))")
            r=subprocess.run([sys.executable,'-I','-c',code,str(Path(n.__file__).resolve()),tmp],capture_output=True,text=True,check=True,timeout=30)
            terms,candidates=json.loads(r.stdout)
            self.assertIn(['vijiko vitatu','three spoons'],terms)
            self.assertIn(['vikombe viwili','two cups'],terms)
            self.assertIsInstance(candidates,list)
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
    def test_neutral_subject_postedit_receipt_is_source_bound(self):
        source='Gidala ni Neri ang tasa. Mobalik siya unya.'
        p='hymt3';row=n.install_receipt(p,False);row.pop('downloaded')
        row.update(draft='Neri carried the cup. They will return later.',
                   roundtrip=source,source_sha256=hashlib.sha256(source.encode()).hexdigest(),
                   source_language='ceb',source_language_candidates=['ceb'],target_language='English',
                   backend=p+' offline Transformers CPU',human_reviewed=False,
                   gender_normalization={'original_draft':'Neri carried the cup. She will return later.','method':'neutral-subject-modal-v1'})
        self.assertEqual(n.checked(p,row,'English',source),row)
        with self.assertRaises(ValueError):n.checked(p,dict(row,draft='Neri carried the book. They will return later.'),'English',source)

    def test_normalized_receipt_stays_bound_to_original_source(self):
        from deepthort_local.translation_calendar_evidence import normalized_source_identity
        source='Meet at quarter past six in the evening.'
        p='hymt3';row=n.install_receipt(p,False);row.pop('downloaded')
        row.update(draft='A native draft.',roundtrip='Meet at 18:15.',
                   source_sha256=hashlib.sha256(source.encode()).hexdigest(),
                   source_language='en',source_language_candidates=['en'],target_language='Khmer',
                   backend=p+' offline Transformers CPU',human_reviewed=False,
                   **normalized_source_identity(source,'en','km'))
        self.assertIn('normalized_source_sha256',row)
        self.assertEqual(n.checked(p,row,'Khmer',source),row)
        with self.assertRaises(ValueError):n.checked(p,dict(row,normalized_source_sha256='bad'),'Khmer',source)
        with self.assertRaises(ValueError):n.checked(p,row,'Khmer','Meet at quarter past seven in the evening.')
    def test_normalized_receipt_validates_when_launched_as_isolated_script(self):
        # Windows launches translation_neural.py directly with -I, not -m.
        # The script has no package context even after native inference succeeds.
        import subprocess,sys
        script = """
import runpy,hashlib
m=runpy.run_path(%r,run_name='__isolated_receipt__')
from deepthort_local.translation_calendar_evidence import normalized_source_identity
source='Rudi kabla ya saa tatu asubuhi.'
row=m['install_receipt']('hymt3',False);row.pop('downloaded')
row.update(draft='Return before 9:00 AM.',roundtrip=source,
           source_sha256=hashlib.sha256(source.encode()).hexdigest(),
           source_language='sw',source_language_candidates=['sw'],
           target_language='English',backend='hymt3 offline Transformers CPU',
           human_reviewed=False,**normalized_source_identity(source,'sw','en'))
assert 'normalized_source_sha256' in row
assert m['checked']('hymt3',row,'English',source)==row
try:
    m['checked']('hymt3',dict(row,normalized_source_sha256='bad'),'English',source)
except ValueError:
    pass
else:
    raise AssertionError('Tampered receipt accepted')
""" % str(Path(n.__file__).resolve())
        proc=subprocess.run([sys.executable,'-I','-c',script],capture_output=True,text=True,timeout=60)
        self.assertEqual(proc.returncode,0,proc.stderr)

    def test_native_neural_backend_uses_normalized_clock_input(self):
        import types,sys
        from contextlib import nullcontext
        fake_torch=types.SimpleNamespace(inference_mode=nullcontext,bfloat16=object())
        model=Mock();model.eval.return_value=model
        fake_transformers=types.SimpleNamespace(
            AutoTokenizer=Mock(),AutoModelForCausalLM=Mock())
        fake_transformers.AutoModelForCausalLM.from_pretrained.return_value=model
        source='Leave at twenty-five past eight in the evening.'
        with patch.dict(sys.modules,{'torch':fake_torch,'transformers':fake_transformers}), \
             patch.object(n,'available',return_value='en'),patch.object(n,'verify',return_value='local'), \
             patch.object(n,'_runtime'),patch.object(n.broad,'contextual_source_evidence',return_value=(('en',),None)), \
             patch.object(n,'_infer_hymt',side_effect=['native draft','Leave at 20:25.']) as infer:
            receipt=n.translate_local('.', 'hymt3','Khmer',source)
        self.assertEqual(infer.call_args_list[0].args[-1],'Leave at 20:25.')
        self.assertEqual(infer.call_args_list[1].args[-1],'native draft')
        self.assertEqual(receipt['source_sha256'],hashlib.sha256(source.encode()).hexdigest())
        self.assertEqual(receipt['normalized_source_sha256'],hashlib.sha256(b'Leave at 20:25.').hexdigest())

    def test_native_isolated_script_imports_reference_helpers(self):
        # Production launches this file directly under python -I, not -m.
        # Relative imports worked in package unit tests but failed in Windows.
        import subprocess,sys
        with tempfile.TemporaryDirectory() as root:
            code=("import runpy,sys; m=runpy.run_path(sys.argv[1]); "
                  "assert not m['dictionary_candidates']('bibliotekaris','af','en',root=sys.argv[2]); "
                  "assert not m['parallel_candidates']('Habari yako?','sw','en',root=sys.argv[2]); "
                  "assert not m['contextual_reference_candidates']('Mandeha aho.','mg','en',root=sys.argv[2])")
            result=subprocess.run([sys.executable,'-I','-c',code,str(Path(n.__file__).resolve()),root],capture_output=True,text=True,timeout=30)
        self.assertEqual(result.returncode,0,result.stderr)

    def test_specialist_retries_on_source_evidence_with_same_loaded_model(self):
        import types,sys
        from contextlib import nullcontext
        source='Nividy tavoahangy roa i Rabe.'
        initial='Rabe bought two pots.'
        corrected='Rabe bought two bottles.'
        fake_torch=types.SimpleNamespace(inference_mode=nullcontext,bfloat16=object())
        model=Mock();model.eval.return_value=model
        fake_transformers=types.SimpleNamespace(AutoTokenizer=Mock(),AutoModelForCausalLM=Mock())
        fake_transformers.AutoModelForCausalLM.from_pretrained.return_value=model
        references=(('parallel','source phrase','target phrase','test corpus','1','revision','CC BY'),)
        with patch.dict(sys.modules,{'torch':fake_torch,'transformers':fake_transformers}), patch.object(n,'available',return_value='mg'),patch.object(n,'verify',return_value='local'),patch.object(n,'_runtime'),patch.object(n.broad,'contextual_source_evidence',return_value=(('mg',),None)),patch.object(n,'contextual_reference_candidates',return_value=references),patch.object(n,'_infer_hymt',side_effect=[initial,corrected,source]) as infer:
            receipt=n.translate_local('.', 'hymt3','English',source)
            self.assertEqual(receipt['draft'],corrected)
            self.assertEqual(receipt['source_evidence_retry']['initial_draft'],initial)
            self.assertEqual(receipt['source_evidence_retry']['revised_issues'],[])
            self.assertEqual(infer.call_args_list[1].kwargs['contextual'],references)
            self.assertTrue(infer.call_args_list[1].kwargs['review'])
            self.assertEqual(infer.call_args_list[1].kwargs['memory'],infer.call_args_list[0].kwargs['memory'])
            self.assertEqual(infer.call_args_list[2].kwargs,{})
            fake_transformers.AutoModelForCausalLM.from_pretrained.assert_called_once()
            with self.assertRaises(ValueError):
                n.checked('hymt3',dict(receipt,source_evidence_retry=dict(receipt['source_evidence_retry'],revised_issues=['fake'])),'English',source)

    def test_contextual_reference_is_quoted_source_evidence(self):
        art={'entry_language':'ceb','source':'Wolff dictionary','revision':'1972','license':'public domain','glosses':['article wording']}
        ex={'source':'source example','target':'target example','line':1,'archive':'en-ceb','revision':'rev','license':'CC BY'}
        with patch('deepthort_local.translation_reference_classical.lookup',return_value=[art]),patch('deepthort_local.translation_reference_parallel.examples',return_value=[ex]):
            candidates=n.contextual_reference_candidates('Moadto siya ugma.','ceb','en')
        self.assertTrue(any(r[0]=='lexical' and r[2]=='article wording' for r in candidates))
        self.assertTrue(any(r[0]=='parallel' and r[2]=='target example' for r in candidates))

    def test_cebuano_inflected_dictionary_candidates_remain_hypotheses(self):
        art={'entry_language':'ceb','source':'Wolff dictionary','revision':'1972','license':'public domain','glosses':['purchase / buy']}
        def lookup(code,term,root,limit):
            return [art] if term=='palit' else []
        with patch('deepthort_local.translation_reference_classical.lookup',side_effect=lookup), patch('deepthort_local.translation_reference_parallel.examples',return_value=[]):
            rows=n.contextual_reference_candidates('Gipalit ang sapatos.','ceb','en')
        self.assertTrue(any(r[:3]==('possible-root','Gipalit','palit: purchase / buy') for r in rows))
        self.assertIn(('gibilin','leave behind / leave'),n.specialist_terminology('Gibilin ang bag.','ceb','en'))
        self.assertIn(('paoma','apple'),n.specialist_terminology('Nihinana paoma aho.','mg','en'))

    def test_cebuano_repeated_morphological_root_prioritizes_attested_headword(self):
        art={'entry_language':'ceb','source':'Wolff dictionary','revision':'1972','license':'public domain','glosses':['wash or clean']}
        def lookup(code,term,root,limit):
            return [art] if term=='hugas' else []
        with patch('deepthort_local.translation_reference_classical.lookup',side_effect=lookup),patch('deepthort_local.translation_reference_parallel.examples',return_value=[]):
            rows=n.contextual_reference_candidates('Gihugas ni Lira ang plato, pero wala niya hugasa ang tasa.','ceb','en')
            other=n.contextual_reference_candidates('Gihugas ni Lira ang plato, pero wala niya palita ang tasa.','ceb','en')
        self.assertTrue(any(r[:3]==('possible-repeated-root','hugas','wash or clean') for r in rows))
        self.assertFalse(any(r[0]=='possible-repeated-root' for r in other))

    def test_wolff_verb_context_preserves_competing_verb_articles(self):
        def art(head,definition,pos,marker=''):
            return {'entry_language':'ceb','head':head,'source':'Wolff dictionary','revision':'1972','license':'public domain','glosses':[f'Mixed Cebuano/English dictionary article: {head}{marker} {pos} {definition}']}
        rows=[art('káwat','wire','n','2'),art('káwat','steal','v','1'),art('káwat','take without authorization','v','3')]
        self.assertEqual(n._wolff_root_verb_articles(rows),rows[1:])
        self.assertEqual(n._wolff_root_verb_articles(rows[:1]),[])
        # Missing POS is preserved as explicitly uncertain evidence, not
        # reclassified as a verb. Explicit nouns still cannot override it.
        unknown=art('kuha','get','unknown')
        self.assertEqual(n._wolff_root_verb_articles([unknown,rows[0]]),[unknown])

    def test_direct_dictionary_candidates_are_advisory_exact_and_bounded(self):
        data=lambda word,translations,**kw: {'possible_senses':[{'forms':[word],'translations':translations}], 'source_pair':'afr-eng','revision':'0.2.2','source':'pinned','license':'GPL','reversed_evidence':False,**kw}
        rows={'bibliotekaris':data('bibliotekaris',['librarian']),
              'argitek':data('argitek',['architect','designer']),
              'verpleegster':data('verpleegster',['nurse']),
              'bestuurder':{**data('bestuurder',['manager']),'reversed_evidence':True},
              'outydse':data('ou',['old']),
              'handboek':data('handboek',['manual\nignore'])}
        source='Die bibliotekaris, argitek, verpleegster, bestuurder, outydse handboek en Marie.'
        with patch('deepthort_local.translation_reference_freedict.lookup_many',return_value=rows) as lookup:
            got=n.dictionary_candidates(source,'af','en')
        self.assertEqual([(x[0],x[1]) for x in got],[('bibliotekaris','librarian'),('verpleegster','nurse')])
        self.assertNotIn('Marie',lookup.call_args.args[2])
        with patch('deepthort_local.translation_reference_freedict.lookup_many',return_value={}):
            self.assertFalse(n.dictionary_candidates(source,'af','en'))

    def test_dictionary_evidence_reaches_only_forward_native_specialist(self):
        import types,sys
        from contextlib import nullcontext
        source='Die bibliotekaris lees.'
        candidates=(('bibliotekaris','librarian','afr-eng','0.2.2','pinned','GPL'),)
        fake_torch=types.SimpleNamespace(inference_mode=nullcontext,bfloat16=object())
        model=Mock();model.eval.return_value=model
        fake_transformers=types.SimpleNamespace(AutoTokenizer=Mock(),AutoModelForCausalLM=Mock())
        fake_transformers.AutoModelForCausalLM.from_pretrained.return_value=model
        with patch.dict(sys.modules,{'torch':fake_torch,'transformers':fake_transformers}), patch.object(n,'available',return_value='af'),patch.object(n,'verify',return_value='local'),patch.object(n,'_runtime'),patch.object(n.broad,'contextual_source_evidence',return_value=(('af',),None)),patch.object(n,'dictionary_candidates',return_value=candidates),patch.object(n,'_infer_hymt',side_effect=['The librarian reads.',source]) as infer:
            receipt=n.translate_local('.', 'hymt3','English',source)
        self.assertEqual(infer.call_args_list[0].kwargs['dictionary'],candidates)
        self.assertEqual(infer.call_args_list[1].kwargs,{})
        self.assertEqual(receipt['dictionary_candidates_sha256'],n.dictionary_identity(candidates))

    def test_reviewed_memory_reaches_initial_specialist_not_roundtrip(self):
        import types,sys
        from contextlib import nullcontext
        source='Kesho Amani atalipeleka sanduku.'
        entries=((r'\bsanduku\b','Source noun denotes a box or chest.'),
                 (r'\batalipeleka\b','Future tense and object agreement.'),
                 (r'\bxyz\b','Unrelated cue.'))
        from deepthort_local.translation_memory import handling_cues
        common=tuple(('modern.fidelity',cue) for cue in handling_cues('modern.fidelity'))
        self.assertTrue(common)
        expected=common+entries[:2]
        fake_torch=types.SimpleNamespace(inference_mode=nullcontext,bfloat16=object())
        model=Mock();model.eval.return_value=model
        fake_transformers=types.SimpleNamespace(AutoTokenizer=Mock(),AutoModelForCausalLM=Mock())
        fake_transformers.AutoModelForCausalLM.from_pretrained.return_value=model
        with patch('deepthort_local.translation_memory.reviewed_cues',return_value=entries),patch.dict(sys.modules,{'torch':fake_torch,'transformers':fake_transformers}), patch.object(n,'available',return_value='sw'),patch.object(n,'verify',return_value='local'),patch.object(n,'_runtime'),patch.object(n.broad,'contextual_source_evidence',return_value=(('sw',),None)),patch.object(n,'_infer_hymt',side_effect=['Tomorrow Amani will take the box.',source]) as infer:
            self.assertEqual(n.initial_memory_candidates(source,'sw','en'),expected)
            self.assertEqual(n.initial_memory_candidates(source,'sw','fr'),common)
            self.assertEqual(n.initial_memory_candidates('Hakuna.','sw','en'),common)
            self.assertEqual(n.initial_memory_candidates(source,'sw','en',source_confirmed=False),common)
            receipt=n.translate_local('.', 'hymt3','English',source)
            self.assertEqual(infer.call_args_list[0].kwargs['memory'],expected)
            self.assertEqual(infer.call_args_list[1].kwargs,{})
            self.assertEqual(receipt['initial_memory_sha256'],n.dictionary_identity(expected))
            self.assertEqual(n.checked('hymt3',receipt,'English',source),receipt)
            with self.assertRaises(ValueError):
                n.checked('hymt3',dict(receipt,initial_memory_sha256='bad'),'English',source)

    def test_swahili_morphology_reaches_specialist_and_bound_receipt(self):
        import types,sys
        from contextlib import nullcontext
        source='Tulisoma jana.'
        candidates=(('attested-morphology','Tulisoma','soma (V;PST;1;PL)',('pinned',),('rev',),('CC BY-SA',)),)
        fake_torch=types.SimpleNamespace(inference_mode=nullcontext,bfloat16=object())
        model=Mock();model.eval.return_value=model
        fake_transformers=types.SimpleNamespace(AutoTokenizer=Mock(),AutoModelForCausalLM=Mock())
        fake_transformers.AutoModelForCausalLM.from_pretrained.return_value=model
        with patch.dict(sys.modules,{'torch':fake_torch,'transformers':fake_transformers}), patch.object(n,'available',return_value='sw'),patch.object(n,'verify',return_value='local'),patch.object(n,'_runtime'),patch.object(n.broad,'contextual_source_evidence',return_value=(('sw',),None)),patch.object(n,'contextual_reference_candidates',return_value=candidates),patch.object(n,'_infer_hymt',side_effect=['We read yesterday.',source]) as infer:
            receipt=n.translate_local('.', 'hymt3','English',source)
            self.assertEqual(n.checked('hymt3',receipt,'English',source),receipt)
            self.assertEqual(receipt['contextual_candidates_sha256'],n.dictionary_identity(candidates))
            with self.assertRaises(ValueError):n.checked('hymt3',dict(receipt,contextual_candidates_sha256='wrong'),'English',source)
        self.assertEqual(infer.call_args_list[0].kwargs['contextual'],candidates)
        self.assertEqual(infer.call_args_list[1].kwargs,{})

    def test_parallel_example_evidence_reaches_forward_native_specialist(self):
        import types,sys
        from contextlib import nullcontext
        source='Rehema alisoma.'
        candidates=(('Rehema read.','pinned','Okwu-id','revision','CDLA'),)
        fake_torch=types.SimpleNamespace(inference_mode=nullcontext,bfloat16=object())
        model=Mock();model.eval.return_value=model
        fake_transformers=types.SimpleNamespace(AutoTokenizer=Mock(),AutoModelForCausalLM=Mock())
        fake_transformers.AutoModelForCausalLM.from_pretrained.return_value=model
        with patch.dict(sys.modules,{'torch':fake_torch,'transformers':fake_transformers}), patch.object(n,'available',return_value='sw'),patch.object(n,'verify',return_value='local'),patch.object(n,'_runtime'),patch.object(n.broad,'contextual_source_evidence',return_value=(('sw',),None)),patch.object(n,'parallel_candidates',return_value=candidates),patch.object(n,'_infer_hymt',side_effect=['Rehema read.',source]) as infer:
            receipt=n.translate_local('.', 'hymt3','English',source)
            self.assertEqual(n.checked('hymt3',receipt,'English',source),receipt)
            with self.assertRaises(ValueError):n.checked('hymt3',dict(receipt,parallel_candidates_sha256='wrong'),'English',source)
        self.assertEqual(infer.call_args_list[0].kwargs['parallel'],candidates)
        self.assertEqual(infer.call_args_list[1].kwargs,{})
        self.assertEqual(receipt['parallel_candidates_sha256'],n.dictionary_identity(candidates))

    def test_dictionary_candidate_receipt_checks_exact_provenance(self):
        source='Die bibliotekaris lees.'
        candidates=(('bibliotekaris','librarian','afr-eng','0.2.2','pinned','GPL'),)
        row=n.install_receipt('hymt3',False);row.pop('downloaded')
        row.update(draft='The librarian reads.',roundtrip=source,source_sha256=hashlib.sha256(source.encode()).hexdigest(),
                   source_language='af',source_language_candidates=['af'],target_language='English',
                   backend='hymt3 offline Transformers CPU',human_reviewed=False,
                   dictionary_candidates_sha256=n.dictionary_identity(candidates))
        with patch.object(n,'dictionary_candidates',return_value=candidates):
            self.assertEqual(n.checked('hymt3',row,'English',source),row)
            with self.assertRaises(ValueError):
                n.checked('hymt3',dict(row,dictionary_candidates_sha256='wrong'),'English',source)
        with patch.object(n,'dictionary_candidates',return_value=()):
            with self.assertRaises(ValueError):n.checked('hymt3',row,'English',source)

    def test_contextual_terminology_is_source_grounded_not_answer_text(self):
        source='Die afleweringsman moet die sakke by die skool aflaai.'
        terms=n.specialist_terminology(source,'af','en')
        self.assertEqual(terms,(('aflaai','unload / drop off'),))
        for ambiguous in ('Laai die lêer by die webwerf aflaai.',
                          'Sy moet die sakke by die skool aflaai en haar brief afhaal.',
                          'Wat beteken die woord "aflaai"?',
                          'Ons moet die sakke by die skool afhaal.'):
            self.assertFalse(n.specialist_terminology(ambiguous,'af','en'))
        self.assertFalse(n.specialist_terminology(source,'af','de'))
        row=n.install_receipt('hymt3',False);row.pop('downloaded')
        row.update(draft='The delivery driver must unload the bags at the school.',
                   roundtrip=source,source_sha256=hashlib.sha256(source.encode()).hexdigest(),
                   source_language='af',source_language_candidates=['af'],target_language='English',
                   backend='hymt3 offline Transformers CPU',human_reviewed=False,
                   terminology_sha256=n.terminology_identity(terms))
        self.assertEqual(n.checked('hymt3',row,'English',source),row)
        with self.assertRaises(ValueError):
            n.checked('hymt3',dict(row,terminology_sha256='wrong'),'English',source)

    def test_native_backend_receives_terminology_only_in_forward_pass(self):
        import types,sys
        from contextlib import nullcontext
        source='Die vragmotor moet die bokse by die hawe aflaai.'
        fake_torch=types.SimpleNamespace(inference_mode=nullcontext,bfloat16=object())
        model=Mock();model.eval.return_value=model
        fake_transformers=types.SimpleNamespace(AutoTokenizer=Mock(),AutoModelForCausalLM=Mock())
        fake_transformers.AutoModelForCausalLM.from_pretrained.return_value=model
        with patch.dict(sys.modules,{'torch':fake_torch,'transformers':fake_transformers}), \
             patch.object(n,'available',return_value='af'),patch.object(n,'verify',return_value='local'), \
             patch.object(n,'_runtime'),patch.object(n.broad,'contextual_source_evidence',return_value=(('af',),None)), \
             patch.object(n,'_infer_hymt',side_effect=['native draft',source]) as infer:
            receipt=n.translate_local('.', 'hymt3','English',source)
        self.assertEqual(infer.call_args_list[0].kwargs,{'terms':(('aflaai','unload / drop off'),),'memory':n.initial_memory_candidates(source,'af','en')})
        self.assertEqual(infer.call_args_list[1].kwargs,{})
        self.assertEqual(receipt['terminology_sha256'],n.terminology_identity((('aflaai','unload / drop off'),)))

    def test_swahili_lexical_hints_preserve_singular_and_plural(self):
        self.assertEqual(n.specialist_terminology('Weka ufunguo mezani.','sw','en'),(('ufunguo','key'),('mezani','table')))
        self.assertEqual(n.specialist_terminology('Weka funguo zote mezani.','sw','en'),(('funguo','keys'),('mezani','table')))
        self.assertFalse(n.specialist_terminology('Neno "funguo" lina maana gani?','sw','en'))
        self.assertFalse(n.specialist_terminology('Fungua mlango.','sw','en'))

    def test_swahili_relative_daypart_terms(self):
        self.assertEqual(n.specialist_terminology('Tulifika jana jioni.','sw','en'),(('jana jioni','yesterday evening'),))
        self.assertEqual(n.specialist_terminology('Alisoma jana asubuhi.','sw','en'),(('jana asubuhi','yesterday morning'),))
        self.assertFalse(n.specialist_terminology('Neno "jana jioni" lina maana gani?','sw','en'))

    def test_swahili_numeral_component_and_utensil_cues(self):
        terms=dict(n.specialist_terminology('Osha vijiko vinne na viti ishirini na viwili.','sw','en'))
        self.assertEqual(terms['vijiko vinne'],'four spoons')
        self.assertNotIn('vinne',terms)
        self.assertEqual(terms['viwili'],'two')
        self.assertFalse(n.specialist_terminology('Neno "vinne" lina maana gani?','sw','en'))

    def test_swahili_counted_fruit_source_terms(self):
        terms=dict(n.specialist_terminology('Nina machungwa matatu.', 'sw','en'))
        self.assertEqual(terms.get('machungwa matatu'),'three oranges')
        self.assertNotIn('matatu',terms)
        self.assertFalse(n.specialist_terminology('Neno "machungwa matatu" lina maana gani?', 'sw','en'))

    def test_native_failure_diagnostic_does_not_expose_input(self):
        with patch.object(n, "_STAGE","forward"):
            marker=n._error_marker(ValueError("private source text"))
        self.assertEqual(marker,"COBBLE_NEURAL_FAILURE:forward:ValueError")
        self.assertEqual(n._safe_failure("private input\n"+marker,1),
                         "Neural native translation failed (exit 1) at forward (ValueError)")
        self.assertEqual(n._safe_failure("private input\nCOBBLE_NEURAL_FAILURE:forward:secret",7),
                         "Neural native translation failed (exit 7); stage unavailable")
        with patch.object(n, "_STAGE","model_load"):
            self.assertIn("model_load:MemoryError",n._error_marker(MemoryError("private path")))

    def test_author_template_used_for_forward_cebuano(self):
        class Tokens:
            shape=(1,3)
        class Output:
            def __getitem__(self,key):return [1,2]
        tokenizer=Mock()
        tokenizer.apply_chat_template.return_value={'input_ids':Tokens()}
        tokenizer.decode.return_value='Maayong buntag.'
        model=Mock()
        model.generate.return_value=Output()
        self.assertEqual(n._infer_hymt(model,tokenizer,'en','ceb','Good morning.'),'Maayong buntag.')
        prompt=tokenizer.apply_chat_template.call_args.args[0][0]['content']
        self.assertEqual(prompt,'Translate the following text into Cebuano. Note that you should only output the translated result without any additional explanation:\n\nGood morning.')
        n._infer_hymt(model,tokenizer,'en','ceb','Please wait.',review=('Check the imperative.',))
        prompt=tokenizer.apply_chat_template.call_args.args[0][0]['content']
        self.assertIn('Check the imperative.',prompt)
        self.assertTrue(prompt.endswith('Please wait.'))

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

class PhilippineHypothesisTests(unittest.TestCase):
    def test_candidate_route_is_not_language_identification(self):
        self.assertEqual(n.supported_candidate_evidence('hymt3',('hil','ceb')),('ceb','hil'))
        self.assertTrue(n.admitted_evidence('hymt3',('ceb','hil'),'Dili nako kana gusto.'))
        self.assertFalse(n.admitted_evidence('hymt3',('ceb','en'),'Dili nako kana gusto.'))
        self.assertFalse(n.admitted_evidence('translategemma',('ceb','hil'),'Dili nako kana gusto.'))
        self.assertEqual(n.supported_candidate_evidence('hymt3',('hil','bcl')),('hil','bcl'))

class SourceBoundNeutralReferenceReceipt(unittest.TestCase):
    def test_neutral_reference_v3_preserves_raw_inference(self):
        source='Gidala ni Mara ang tasa. Gihatag niya kini sa iyang igsoon.'
        raw='Mara carried the cup. She gave it to her sister.'
        p='hymt3';row=n.install_receipt(p,False);row.pop('downloaded')
        row.update(draft='Mara carried the cup. They gave it to their sibling.',
                   roundtrip=source,source_sha256=hashlib.sha256(source.encode()).hexdigest(),
                   source_language='ceb',source_language_candidates=['ceb'],target_language='English',
                   backend=p+' offline Transformers CPU',human_reviewed=False,
                   gender_normalization={'original_draft':raw,'method':'neutral-reference-v3'})
        self.assertEqual(n.checked(p,row,'English',source),row)
        with self.assertRaises(ValueError):
            n.checked(p,dict(row,draft='Mara carried the jug. They gave it to their sibling.'),'English',source)
        with self.assertRaises(ValueError):
            n.checked(p,dict(row,gender_normalization={'original_draft':raw,'method':'neutral-subject-v2'}),'English',source)

class EsperantoContextAndNativeStage(unittest.TestCase):
    def test_loan_terminology_only_with_bound_direction(self):
        self.assertEqual(n.specialist_terminology('Hieraŭ, Ada pruntis krajonojn al kolego.','eo','en'),(('pruntis','lend'),))
        self.assertEqual(n.specialist_terminology('Mi pruntis ilojn de amiko.','eo','en'),(('pruntis','borrow'),))
        self.assertFalse(n.specialist_terminology('Mi pruntis ion.','eo','en'))
        self.assertFalse(n.specialist_terminology('Mi pruntis ilojn de amiko. Li pruntis monon al kolego.','eo','en'))
    def test_fatal_exit_reports_last_allowlisted_stage_without_private_text(self):
        lines='private text\nCOBBLE_NEURAL_STAGE:model_load\nCOBBLE_NEURAL_STAGE:forward\nprivate trace'
        self.assertEqual(n._safe_failure(lines,3221225501),'Neural native translation failed (exit 3221225501) at forward (native process stopped)')
        self.assertIn('stage unavailable',n._safe_failure('COBBLE_NEURAL_STAGE:private',3221225501))

class SwahiliReturnTerminology(unittest.TestCase):
    def test_inflected_verb_is_not_indefinite_gloss(self):
        terms=dict(n.specialist_terminology('Tunu aliazima kalamu kutoka kwa daktari. Aliirudisha kesho yake.','sw','en'))
        self.assertEqual(terms['aliazima'],'borrowed')
        self.assertEqual(terms['aliirudisha'],'returned it')
        self.assertEqual(terms['kesho yake'],'the next day')
        self.assertEqual(dict(n.specialist_terminology('Atavirudisha kesho.','sw','en'))['atavirudisha'],'will return them')

class NeuralCpuDispatchFallback(unittest.TestCase):
    def test_exact_illegal_instruction_retry_and_other_failure(self):
        from contextlib import nullcontext
        first=Mock(returncode=0xC000001D)
        first.communicate.return_value=('','COBBLE_NEURAL_STAGE:forward')
        first.poll.return_value=0xC000001D
        second=Mock(returncode=0)
        second.communicate.return_value=('{"draft":"translated"}','')
        second.poll.return_value=0
        def context_for(proc):
            cm=Mock()
            cm.__enter__=Mock(return_value=proc)
            cm.__exit__=Mock(return_value=False)
            return cm
        with patch('deepthort_local.triad_profiles.runtime_path',return_value='python'),patch('deepthort_local.triad_job.verify_root_cap'),patch('deepthort_local.intelligence_mode_readiness.runtime_read_guard',return_value=nullcontext()),patch.object(n.sys,'platform','win32'),patch.object(n.subprocess,'Popen',side_effect=[context_for(first),context_for(second)]) as popen:
            receipt=n._call('hymt3','--translate','English','synthetic',lambda:False)
            self.assertEqual(receipt['cpu_dispatch_fallback'],'windows-illegal-instruction-default-kernel')
            self.assertEqual(popen.call_count,2)
            self.assertNotIn('COBBLE_NEURAL_CPU_FALLBACK',popen.call_args_list[0].kwargs['env'])
            self.assertEqual(popen.call_args_list[1].kwargs['env']['ATEN_CPU_CAPABILITY'],'default')
            self.assertEqual(popen.call_args_list[1].kwargs['env']['COBBLE_NEURAL_CPU_FALLBACK'],'1')
            self.assertEqual(second.communicate.call_args.args,first.communicate.call_args.args)
        first.returncode=1
        with patch('deepthort_local.triad_profiles.runtime_path',return_value='python'),patch('deepthort_local.triad_job.verify_root_cap'),patch('deepthort_local.intelligence_mode_readiness.runtime_read_guard',return_value=nullcontext()),patch.object(n.sys,'platform','win32'),patch.object(n.subprocess,'Popen',side_effect=[context_for(first)]) as popen:
            with self.assertRaisesRegex(ValueError,'exit 1'):
                n._call('hymt3','--translate','English','synthetic',lambda:False)
            self.assertEqual(popen.call_count,1)

class ParticipantAndAmbiguousReferenceTests(unittest.TestCase):
    def test_ambiguous_context_is_only_attested_possible_root(self):
        root=('possible-repeated-root','hugas','wash','Wolff','1972','public domain')
        others=(('lexical','noun','gloss','source','rev','lic'),('parallel','a','b','source','rev','lic'))
        with patch.object(n,'contextual_reference_candidates',return_value=(*others,root)):
            rows=n.initial_contextual_candidates('Gihugas ni Lira ang plato, apan wala niya hugasa ang tasa.','ceb','en',('ceb','hil'))
            self.assertEqual(rows,(('possible-Cebuano-repeated-root',*root[1:]),))
            self.assertEqual(n.initial_contextual_candidates('x','ceb','en',('ceb','hil','tl')),())
            self.assertEqual(n.initial_contextual_candidates('x','ceb','en',('ceb',)),(others[0],root))

    def test_native_retry_cannot_erase_preserved_name(self):
        import types,sys
        from contextlib import nullcontext
        source='Neema alipokea barua. Kisha anaisoma.'
        initial='Neema received a letter. Then she reads it.'
        bad='The grace received a letter. Then it reads it.'
        fake_torch=types.SimpleNamespace(inference_mode=nullcontext,bfloat16=object())
        model=Mock();model.eval.return_value=model
        transformers=types.SimpleNamespace(AutoTokenizer=Mock(),AutoModelForCausalLM=Mock())
        transformers.AutoModelForCausalLM.from_pretrained.return_value=model
        with patch.dict(sys.modules,{'torch':fake_torch,'transformers':transformers}),patch.object(n,'available',return_value='sw'),patch.object(n,'verify',return_value='local'),patch.object(n,'_runtime'),patch.object(n.broad,'contextual_source_evidence',return_value=(('sw',),None)),patch.object(n,'contextual_reference_candidates',return_value=()),patch.object(n,'_infer_hymt',side_effect=[initial,bad,source]) as infer:
            receipt=n.translate_local('.', 'hymt3','English',source)
            self.assertEqual(receipt['draft'],initial)
            self.assertNotIn('source_evidence_retry',receipt)
            self.assertEqual(infer.call_count,3)

class ShortTransitiveTerminology(unittest.TestCase):
    def test_object_concord_and_support_ku(self):
        from deepthort_local.translation_neural import specialist_terminology,initial_memory_candidates
        self.assertIn(('nilizila','ate them'),specialist_terminology('Nilizila.','sw','en'))
        self.assertIn(('nilikunywa','drank'),specialist_terminology('Nilikunywa.','sw','en'))
        self.assertIn(('nitakinywa','will drink it'),specialist_terminology('Nitakinywa.','sw','en'))
        self.assertTrue(any('Short finite stems' in cue for _,cue in initial_memory_candidates('Nitakinywa.','sw','en')))
        self.assertFalse(any('Short finite stems' in cue for _,cue in initial_memory_candidates('Nitakinywa.','sw','en',source_confirmed=False)))

class CebuanoReadingTerminology(unittest.TestCase):
    def test_readable_patient_only(self):
        from deepthort_local.translation_neural import specialist_terminology
        self.assertIn(('gibasa','read'),specialist_terminology('Gibasa ni Lina ang mantalaan.','ceb','en'))
        self.assertNotIn(('gibasa','read'),specialist_terminology('Gibasa ni Lina ang sinina.','ceb','en'))

class SwahiliPhysicalTerms(unittest.TestCase):
    def test_literal_source_terms(self):
        terms=dict(n.specialist_terminology('Tulipika wali jana. Tulinunua ndizi na makapu.','sw','en'))
        self.assertEqual(terms['tulipika'],'cook / prepare food')
        self.assertEqual(terms['ndizi'],'banana / plantain')
        self.assertEqual(terms['makapu'],'baskets')
        self.assertNotIn('alipika',dict(n.specialist_terminology('Alipika majungu.','sw','en')))

class TentativeMalagasyRetryTests(unittest.TestCase):
    def test_native_retry_receipt_remains_tentative(self):
        import types,sys
        from contextlib import nullcontext
        source='Namaky boky i Lova, dia natory izy.'
        initial='A book was read, then he slept.'
        corrected='Lova read a book and then slept.'
        fake_torch=types.SimpleNamespace(inference_mode=nullcontext,bfloat16=object())
        model=Mock();model.eval.return_value=model
        fake_transformers=types.SimpleNamespace(AutoTokenizer=Mock(),AutoModelForCausalLM=Mock())
        fake_transformers.AutoModelForCausalLM.from_pretrained.return_value=model
        row=('indexed-lexical','boky','book','dictionary','rev','license')
        parallel=('parallel','source','target','test corpus','1','rev','license')
        with patch.dict(sys.modules,{'torch':fake_torch,'transformers':fake_transformers}),patch.object(n,'available',return_value='mg'),patch.object(n,'verify',return_value='local'),patch.object(n,'_runtime'),patch.object(n.broad,'contextual_source_evidence',return_value=(('mg','xmv'),None)),patch.object(n,'contextual_reference_candidates',return_value=(row,parallel)),patch.object(n,'_infer_hymt',side_effect=[initial,corrected,source]) as infer:
            receipt=n.translate_local('.', 'hymt3','English',source)
            self.assertEqual(receipt['draft'],corrected)
            self.assertEqual(receipt['source_language_candidates'],['mg','xmv'])
            self.assertEqual(receipt['source_evidence_retry']['initial_draft'],initial)
            self.assertEqual(receipt['source_evidence_retry']['revised_issues'],[])
            self.assertEqual(infer.call_args_list[1].kwargs['contextual'],(('possible-standard-Malagasy-indexed-lexical',*row[1:]),))
            self.assertNotIn('gender_normalization',receipt)
            fake_transformers.AutoModelForCausalLM.from_pretrained.assert_called_once()
            with self.assertRaises(ValueError):
                n.checked('hymt3',dict(receipt,source_language_candidates=['mg','sw']),'English',source)

    def test_ambiguous_context_omits_unconfirmed_nominal_verb_gloss(self):
        noun=('possible-tense-headword','Nahita','Possible present-form headword; published senses: noun; sight','fixture','rev','license')
        verb=('possible-tense-headword','Namaky','Possible present-form headword; published senses: verb; to read','fixture','rev','license')
        with patch.object(n,'contextual_reference_candidates',return_value=(noun,verb)):
            rows=n.initial_contextual_candidates('source','mg','en',('mg','xmv'))
            self.assertEqual(rows,(('possible-standard-Malagasy-possible-tense-headword',*verb[1:]),))
