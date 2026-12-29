import unittest
from unittest.mock import patch
from types import SimpleNamespace
from triad_openvino_worker import bounded_scheduler,final_text,smoke_result,model_messages,thinking_enabled,Engine,MAX_CONTEXT_TOKENS
from deepthort_local.quiet_playtest import is_capped_windows_process

class NativeMemoryTests(unittest.TestCase):
    def test_scheduler_has_explicit_bounds(self):
        cfg=bounded_scheduler(SimpleNamespace(SchedulerConfig=SimpleNamespace))
        self.assertEqual(cfg.max_num_seqs,1)
        self.assertEqual(cfg.max_num_batched_tokens,128)
        self.assertEqual(cfg.num_kv_blocks,256)
        self.assertEqual(MAX_CONTEXT_TOKENS,4096)
        self.assertFalse(cfg.enable_prefix_caching)
    def test_contended_role_prefill_chunks_are_smaller_without_reducing_cache(self):
        from deepthort_local.kv_cache_policy import profile
        runtime=SimpleNamespace(SchedulerConfig=SimpleNamespace)
        for role in ('memory','receptionist','janus','implementation','sentinel'):
            with self.subTest(role=role):
                cache=profile(role,4096)
                cfg=bounded_scheduler(runtime,cache.blocks,role=role)
                self.assertEqual(cfg.max_num_batched_tokens,32 if role in ('memory','receptionist','implementation','sentinel') else 128)
                self.assertEqual((cache.context,cfg.num_kv_blocks),(4096,256))
                self.assertEqual((cfg.max_num_seqs,cfg.cache_size),(1,0))
                self.assertFalse(cfg.enable_prefix_caching)

    def test_read_only_weight_mapping_preserves_proven_memory_worker(self):
        from triad_openvino_worker import native_properties
        from deepthort_local.resource_policy import native_role_threads
        for role in ('implementation','memory','janus','sentinel','receptionist'):
            with self.subTest(role=role):
                props=native_properties(role,4)
                self.assertEqual(props,{'INFERENCE_NUM_THREADS':native_role_threads(role,4),
                                        'NUM_STREAMS':1,'ENABLE_MMAP':role in ('implementation','janus','sentinel','receptionist')})

    def test_runtime_detail_is_only_for_the_owned_public_windows_fixture(self):
        from triad_openvino_worker import owned_front_failure_detail
        fixture=[{'role':'user','content':"You are Cobble’s receptionist. "
            "Verification label IRIS-729; waiting for independent verification. "
            "Receptionist, what did the recorded job report as its verification label?"}]
        flags={'GITHUB_ACTIONS':'true','RUNNER_OS':'Windows','COBBLE_CI_TRACE_MEMORY_JOBS':'1'}
        error=RuntimeError('Synthetic native assertion')
        with patch.dict('os.environ',flags,clear=True):
            self.assertEqual(owned_front_failure_detail('receptionist',fixture,error),'Synthetic native assertion')
            self.assertIsNone(owned_front_failure_detail('memory',fixture,error))
            self.assertIsNone(owned_front_failure_detail('receptionist',[],error))
            self.assertIsNone(owned_front_failure_detail('receptionist',[{'role':'user','content':'Private text'}],error))
            casual=[{'role':'user','content':'You are Cobble’s receptionist. What if my fantasy story takes place in an underwater city? How could bells help the inhabitants?'}]
            self.assertEqual(owned_front_failure_detail('receptionist',casual,error),'Synthetic native assertion')
        for flag in flags:
            with patch.dict('os.environ',{k:v for k,v in flags.items() if k!=flag},clear=True):
                self.assertIsNone(owned_front_failure_detail('receptionist',fixture,error))

    def test_named_root_validator_is_used(self):
        with patch('deepthort_local.triad_job.verify_root_cap',return_value=(14*1024**3,24*1024**3,40*1024**3)) as verify:
            self.assertTrue(is_capped_windows_process(os_name='nt'))
            verify.assert_called_once()
        with patch('deepthort_local.triad_job.verify_root_cap',side_effect=RuntimeError('not capped')):
            self.assertFalse(is_capped_windows_process(os_name='nt'))

    def test_reasoning_final_answer_is_not_fabricated(self):
        self.assertEqual(final_text('janus','<think>calculate</think>4'),'4')
        self.assertEqual(final_text('janus','calculate</think>PLAN_READY'),'PLAN_READY')
        self.assertEqual(final_text('sentinel','<think>\n\n</think>REVIEW_READY'),'REVIEW_READY')
        self.assertEqual(final_text('implementation','print("<think>")'),'print("<think>")')
        with self.assertRaises(ValueError):final_text('janus','<think>unfinished')
        with self.assertRaises(ValueError):final_text('janus','<think>reason</think>')

    def test_nonempty_generation_is_not_an_exact_answer_pass(self):
        result=smoke_result('janus','To solve the problem, add the numbers.')
        self.assertEqual(result['native_generation'],'passed')
        self.assertEqual(result['exact_arithmetic_reply'],'failed')
        self.assertEqual(smoke_result('janus','<think>unfinished')['exact_arithmetic_reply'],'failed')
        self.assertEqual(smoke_result('janus','<think>calculate</think>4')['exact_arithmetic_reply'],'passed')
        with self.assertRaises(RuntimeError):smoke_result('janus',' ')

    def test_smollm3_mode_preserves_user_and_system_text(self):
        messages=[{'role':'system','content':'Preserve the original specification.'},{'role':'user','content':'Plan the next test.'}]
        from deepthort_local.agent_doctrine import role_instruction
        prepared=model_messages('janus',messages)
        self.assertTrue(prepared[0]['content'].startswith(role_instruction('janus')))
        self.assertTrue(prepared[0]['content'].endswith('Preserve the original specification.\n/no_think'))
        self.assertEqual(messages[0]['content'],'Preserve the original specification.')
        self.assertEqual(prepared[1],messages[1])
        for role in ('sentinel','implementation','memory'):
            self.assertTrue(model_messages(role,messages)[0]['content'].startswith(role_instruction(role)))
            self.assertEqual(model_messages(role,messages)[1],messages[1])
        self.assertEqual(model_messages('janus',messages[1:])[0],{'role':'system','content':role_instruction('janus')+'\n/no_think'})

    def test_review_and_other_plain_roles_accept_a_final_answer_without_a_thought_transcript(self):
        for role in ('sentinel','janus','implementation','receptionist'):
            for tokens in (16,192,511,768):
                self.assertFalse(thinking_enabled(role,tokens))
        e=Engine.__new__(Engine);e.role='sentinel'
        verdict='{"required":360,"verdict":"mismatch"}'
        with patch.object(e,'generate_raw',return_value=verdict):
            self.assertEqual(e.generate([],768),verdict)
        with patch.object(e,'generate_raw',return_value='<think>private scratch</think>'+verdict):
            self.assertEqual(e.generate([],768),verdict)
        with patch.object(e,'generate_raw',return_value='<think>unfinished scratch'):
            with self.assertRaises(ValueError):e.generate([],768)

    def test_final_memory_recovery_keeps_maximum_and_uses_native_reply(self):
        from triad_server import memory_final_recovery
        self.assertFalse(memory_final_recovery({},'memory'))
        self.assertTrue(memory_final_recovery({'memory_final_retry':True},'memory'))
        for invalid,role in ((1,'memory'),('true','memory'),(True,'receptionist')):
            with self.assertRaises(ValueError):
                memory_final_recovery({'memory_final_retry':invalid},role)
        engine=Engine.__new__(Engine)
        engine.role='memory'
        engine.cache_profile=SimpleNamespace(blocks=256,context=4096)
        engine.genai=SimpleNamespace(GenerationConfig=SimpleNamespace)
        used=[]
        def native(history,config):
            used.append((history,config.max_new_tokens,getattr(config,'min_new_tokens',0)))
            return SimpleNamespace(texts=['{"order":["native"]}'])
        engine.pipe=SimpleNamespace(generate=native)
        with patch('deepthort_local.context_compaction.fit_native_output',
                   side_effect=lambda m,b,c,p:('test history',264,0,b)):
            self.assertEqual(engine.generate([],360),'{"order":["native"]}')
            self.assertEqual(engine.generate([],360,memory_final_retry=True),'{"order":["native"]}')
            self.assertEqual(engine.generate([],1,memory_final_retry=True),'{"order":["native"]}')
            engine.role='receptionist'
            with self.assertRaises(ValueError):engine.generate([],360,memory_final_retry=True)
        self.assertEqual(used,[('test history',360,0),('test history',360,2),('test history',1,1)])

    def test_selection_uses_grammar_without_forcing_choice(self):
        from deepthort_local.role_library import RECALL_GUIDANCE,recall_selection_prompt
        from ci_memory_evidence_cases import statement
        expected=statement('active')[2]
        engine=Engine.__new__(Engine)
        engine.role='memory'
        engine.cache_profile=SimpleNamespace(blocks=256,context=4096)
        engine.genai=SimpleNamespace(GenerationConfig=SimpleNamespace,StructuredOutputConfig=SimpleNamespace)
        used=[]
        responses=iter(['{"operation":"rank-recall"}','{"operation":"none"}',
                        '{"order":["A7","D3"]}','{"operation":"none"}','4'])
        def native(history,config):
            used.append((config.max_new_tokens,config.do_sample,getattr(getattr(config,'structured_output_config',None),'grammar',None)))
            return SimpleNamespace(texts=[next(responses)])
        engine.pipe=SimpleNamespace(generate=native)
        packet=lambda retry:[{'role':'system','content':RECALL_GUIDANCE},
            {'role':'user','content':recall_selection_prompt(expected,retry=retry)}]
        with patch('deepthort_local.context_compaction.fit_native_output',
                   side_effect=lambda m,b,c,p:('history',264,0,b)):
            self.assertEqual(engine.generate(packet(False),360),'{"operation":"rank-recall"}')
            self.assertEqual(engine.generate(packet(True),360),'{"operation":"none"}')
            final=[{'role':'system','content':'Recall result'}, {'role':'user','content':'Return verified order.'}]
            self.assertEqual(engine.generate(final,360),'{"order":["A7","D3"]}')
            self.assertEqual(engine.generate(packet(True)+[{'role':'user','content':'Other'}],360),'{"operation":"none"}')
            engine.role='receptionist'
            self.assertEqual(engine.generate(packet(True),360),'4')
        from triad_openvino_worker import MEMORY_SELECTION_GRAMMAR
        self.assertEqual(used,[(360,False,MEMORY_SELECTION_GRAMMAR),(360,False,MEMORY_SELECTION_GRAMMAR),
                               (360,False,None),(360,False,None),(360,False,None)])
        self.assertIn('rank-recall',MEMORY_SELECTION_GRAMMAR)
        self.assertIn('none',MEMORY_SELECTION_GRAMMAR)

    def test_context_errors_stay_classified(self):
        from deepthort_local.triad_errors import native_error
        self.assertEqual(native_error(ValueError('Input 1500 + output 768 exceeds 2048-token Triad profile; use indexed planning')),'context_limit')
        self.assertEqual(native_error(RuntimeError("Check 'shape_size(shape) == 0 || m_ptr != nullptr' failed")),'native_error')
        self.assertEqual(native_error(ValueError('Sentinel reasoning budget ended without completed thought block')),'reasoning_budget')
        self.assertEqual(native_error(ValueError('Model exhausted its reasoning budget before a final answer')),'reasoning_budget')
        self.assertEqual(native_error(ValueError('Empty model response')),'empty_answer')
        self.assertEqual(native_error(ValueError('unrelated value')),'native_error')

    def test_process_local_telemetry_policy_blocks_sender_and_consent(self):
        import sys
        from deepthort_local.native_offline import disable_openvino_telemetry
        class Checker:
            def check(self,*args,**kwargs):raise AssertionError('Original consent checker called')
        class Sender:
            def send(self,*args,**kwargs):raise AssertionError('Original telemetry sender called')
        with patch.dict(sys.modules,{
            'openvino_telemetry.utils.opt_in_checker':SimpleNamespace(
                OptInChecker=Checker,ConsentCheckResult=SimpleNamespace(DECLINED=0)),
            'openvino_telemetry.utils.sender':SimpleNamespace(TelemetrySender=Sender)}):
            disable_openvino_telemetry()
            self.assertEqual(Checker().check(False),0)
            self.assertIsNone(Sender().send('backend','event'))

    def test_native_error_mode_preserves_existing_flags(self):
        from deepthort_local import win_cpu_cap as cap
        from unittest.mock import MagicMock
        k=MagicMock()
        k.GetErrorMode.return_value=0x10
        with patch.object(cap.os,'name','nt'),patch.object(cap.ctypes,'WinDLL',return_value=k,create=True):
            cap.suppress_native_error_dialogs()
        k.SetErrorMode.assert_called_once_with(0x8013)

    def test_probe_never_enumerates_gpu_devices(self):
        import inspect
        from triad_openvino_worker import probe
        import ast
        tree=ast.parse(inspect.getsource(probe))
        self.assertFalse(any(isinstance(n,ast.Attribute) and n.attr in ('available_devices','get_available_devices')
                             for n in ast.walk(tree)))
        self.assertTrue(any(isinstance(n,ast.Call) and isinstance(n.func,ast.Attribute)
                           and n.func.attr=='compile_model' and len(n.args)>1
                           and isinstance(n.args[1],ast.Constant) and n.args[1].value=='CPU'
                           for n in ast.walk(tree)))


class IndependentCacheProfilesTests(unittest.TestCase):
    def test_context_admission_and_role_targets(self):
        from deepthort_local.kv_cache_policy import allocate,config_geometry,GIB,TEXT_ROLES
        geometry=config_geometry({'num_hidden_layers':24,'num_key_value_heads':4,
            'head_dim':128,'max_position_embeddings':65536})
        self.assertEqual(geometry,(65536,49152))
        weights={r:GIB for r in TEXT_ROLES}
        shapes={r:geometry for r in TEXT_ROLES}
        high=allocate((32*GIB,35*GIB,40*GIB,8500),shapes,weights)
        self.assertEqual(high['janus'].context,32768)
        self.assertEqual(high['sentinel'].context,16384)
        self.assertEqual(high['implementation'].blocks,2048)
        self.assertEqual(high['memory'].context,4096) # dedicated 3 GiB cap
        self.assertIsNot(high['janus'],high['implementation'])
        medium=allocate((32*GIB,35*GIB,40*GIB,5000),shapes,weights)
        # Medium still protects its RAM allowance, but does not categorically
        # prohibit expanded context when the measured budget permits it.
        self.assertGreater(medium['janus'].context,4096)
        self.assertGreater(medium['implementation'].context,4096)
        self.assertEqual(medium['memory'].context,4096)
        from deepthort_local.kv_cache_policy import fallback_profiles
        self.assertEqual([p.context for p in fallback_profiles('janus',high['janus'])],
                         [32768,16384,8192,4096])
        self.assertTrue(all(p.context==4096 for p in allocate((8*GIB,10*GIB,40*GIB,8500),shapes,weights).values()))
        self.assertEqual(allocate((32*GIB,35*GIB,40*GIB,8500),{},weights)['janus'].context,4096)
    def test_document_context_floor_remains_inside_measured_budget(self):
        from deepthort_local.kv_cache_policy import allocate,GIB,TEXT_ROLES
        weights={r:GIB for r in TEXT_ROLES}
        profiles=allocate((32*GIB,23*GIB+300*1024**2,40*GIB,8500),
                          {r:(32768,49152) for r in TEXT_ROLES},weights)
        self.assertEqual(profiles['janus'].context,8192)
        self.assertLessEqual(sum(p.estimated_extra_bytes for p in profiles.values()),300*1024**2)
        self.assertTrue(all(profiles[r].context==4096 for r in TEXT_ROLES if r!='janus'))

    def test_scheduler_uses_independent_block_count(self):
        from deepthort_local.kv_cache_policy import profile
        p=profile('janus',32768)
        cfg=bounded_scheduler(SimpleNamespace(SchedulerConfig=SimpleNamespace),p.blocks)
        self.assertEqual(cfg.num_kv_blocks,2048)
        self.assertFalse(cfg.enable_prefix_caching)
        with self.assertRaises(ValueError):profile('sentinel',32768)


class TextRuntimeLeaseTests(unittest.TestCase):
    def test_serving_and_model_smoke_block_before_native_load(self):
        import tempfile
        from pathlib import Path
        import triad_openvino_worker as worker
        from deepthort_local.intelligence_mode_readiness import installation_guard
        from deepthort_local import win_cpu_cap
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with (patch.object(worker,'ROOT',root),patch.object(worker,'verify_root_cap'),
                  patch.object(win_cpu_cap,'suppress_native_error_dialogs'),
                  patch.object(worker,'serve') as serve,patch.object(worker,'Engine') as engine):
                with installation_guard(root):
                    for args in (['janus','8767','a'*64],['--smoke','memory']):
                        with patch.object(worker.sys,'argv',['worker']+args):
                            with self.assertRaisesRegex(RuntimeError,'busy'):worker.main()
                serve.assert_not_called()
                engine.assert_not_called()

    def test_serving_and_smoke_hold_independent_lease_and_release_on_failure(self):
        import tempfile
        from pathlib import Path
        import triad_openvino_worker as worker
        from deepthort_local.intelligence_mode_readiness import installation_guard,runtime_read_guard
        from deepthort_local import win_cpu_cap
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            def native(*args):
                with self.assertRaisesRegex(RuntimeError,'busy'):
                    with installation_guard(root):pass
                with runtime_read_guard(root):pass
                raise RuntimeError('synthetic native failure')
            with (patch.object(worker,'ROOT',root),patch.object(worker,'verify_root_cap'),
                  patch.object(win_cpu_cap,'suppress_native_error_dialogs'),
                  patch.object(worker,'serve',side_effect=native) as serve,
                  patch.object(worker,'Engine',side_effect=native) as engine):
                with runtime_read_guard(root):
                    for args in (['janus','8767','a'*64],['--smoke','memory']):
                        with patch.object(worker.sys,'argv',['worker']+args):
                            with self.assertRaisesRegex(RuntimeError,'synthetic native failure'):worker.main()
                serve.assert_called_once()
                engine.assert_called_once_with('memory')
            with installation_guard(root):pass

    def test_installer_owned_probe_remains_callable_under_exclusive_lease(self):
        import tempfile
        from pathlib import Path
        import triad_openvino_worker as worker
        from deepthort_local.intelligence_mode_readiness import installation_guard
        from deepthort_local import win_cpu_cap
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with (patch.object(worker,'ROOT',root),patch.object(worker,'verify_root_cap'),
                  patch.object(win_cpu_cap,'suppress_native_error_dialogs'),
                  patch.object(worker.sys,'argv',['worker','--probe']),
                  patch.object(worker,'probe') as probe):
                with installation_guard(root):worker.main()
                probe.assert_called_once_with()


class StandalonePreflightLeaseTests(unittest.TestCase):
    def test_preflight_locks_before_native_import_and_releases_on_failure(self):
        import tempfile
        from pathlib import Path
        import triad_runtime_preflight as preflight
        from deepthort_local import native_offline
        from deepthort_local.intelligence_mode_readiness import installation_guard,runtime_read_guard
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            def native():
                with self.assertRaisesRegex(RuntimeError,'busy'):
                    with installation_guard(root):pass
                with runtime_read_guard(root):pass
                raise RuntimeError('synthetic preflight failure')
            with (patch.object(preflight,'ROOT',root),patch.object(preflight,'verify_root_cap',return_value=(1,2,100)),
                  patch.object(native_offline,'disable_openvino_telemetry',side_effect=native) as run,
                  patch.object(preflight,'child_server') as child):
                with installation_guard(root):
                    with self.assertRaisesRegex(RuntimeError,'busy'):preflight.inner()
                run.assert_not_called()
                with runtime_read_guard(root):
                    with self.assertRaisesRegex(RuntimeError,'synthetic preflight failure'):preflight.inner()
                run.assert_called_once()
                child.assert_not_called()
            with installation_guard(root):pass
