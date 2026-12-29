import unittest
from pathlib import Path
from triad_server import validate,admission,command,Pool
from deepthort_local.triad_profiles import PROFILES,role_for_council,MODEL_ID,MODEL_SET_DIR,model_path
from deepthort_local.triad_acceptance import resident_roles

class TriadTests(unittest.TestCase):
    def test_three_pinned_ir_models(self):
        self.assertEqual(len({p[1] for p in PROFILES.values()}),3)
        self.assertTrue(all(len(p[2])==40 for p in PROFILES.values()))
        self.assertEqual({p[1] for p in PROFILES.values()},{
            'HarmenWessels/granite-4.1-3b-int4-cw-code-ov',
            'HarmenWessels/SmolLM3-3B-int4-symg128-ov',
            'OpenVINO/Qwen2.5-Coder-7B-Instruct-int4-ov'})
        self.assertEqual(MODEL_SET_DIR,'triad-openvino-compact-v1')
        self.assertTrue(all(model_path(r).parent.name==MODEL_SET_DIR for r in PROFILES))
        self.assertTrue(all('triad-openvino' not in model_path(r).parts for r in PROFILES))
        self.assertEqual(len({model_path(r) for r in PROFILES}),3)
        self.assertEqual(model_path('janus').name,'janus-smollm3')
        self.assertEqual(model_path('implementation').name,'implementation-qwen2.5-coder-7b')
        self.assertEqual(model_path('sentinel').name,'review-granite-4.1')
        self.assertEqual(PROFILES['sentinel'][2],'0e0f06a3823a72ab3755ecf9715050b5125cf5a4')
    def test_routing(self):
        self.assertEqual(role_for_council('SENTINEL_SPEC_0'),'sentinel')
        self.assertEqual(role_for_council('JANUS_WORKFLOW'),'janus')
        for role in PROFILES:
            body={'model':MODEL_ID,'triad_role':role,'messages':[{'role':'user','content':'test'}]}
            self.assertEqual(validate(body,'implementation')[0],role)
            argv=command(role,12345,'test')
            self.assertEqual(argv[1],'-I')
            self.assertTrue(argv[2].endswith('triad_openvino_worker.py'))
            self.assertEqual(argv[3],role)
            self.assertNotIn('llama-server',str(argv))
    def test_invalid_request(self):
        with self.assertRaises(ValueError):validate({'triad_role':'other'},'janus')
    def test_combined_admission(self):
        with self.assertRaises(RuntimeError):admission(8_000_000_000,30_000_000_000,40_000_000_000,7_580_000_000)
        admission(12_000_000_000,30_000_000_000,40_000_000_000,7_580_000_000)
    def test_all_models_required(self):
        p=Pool();p.ready=True
        import os
        p.children={r:(10,'secret',os.getpid()+i+1,lambda:True) for i,r in enumerate(PROFILES)}
        self.assertTrue(p.healthy())
        h=p.status(False)
        self.assertEqual(set(h['model_smoke_generation']),{'janus','sentinel','implementation','memory','receptionist'})
        self.assertEqual(h['backend'],'native-openvino-ir-cpu')
        self.assertEqual(set(resident_roles(h,h['pid'])),set(PROFILES))
        h['models']['sentinel']['pid']=h['models']['janus']['pid']
        with self.assertRaises(ValueError):resident_roles(h,h['pid'])
        p.children['sentinel']=(10,'secret',3,lambda:False)
        self.assertFalse(p.healthy())
        with self.assertRaises(RuntimeError):p.infer('janus',[],2)
    def test_current_manifest(self):
        from deepthort_local.latest_acceptance import load_test
        m=load_test(Path(__file__).resolve().parents[1]/'LATEST_TEST.json')
        self.assertRegex(m['id'],r'^installed-operational-diagnostics-v[0-9]+$')
        self.assertIn('Cobble installed diagnostics',m['title'])
        for required in ('shared_cap','state_health','triad_residency','receptionist','triad_inference',
                         'multimedia_core','native_planning','production_review','memory_instances','live_memory',
                         'memory_core','project_assignment','application_workflow','source_update',
                         'intelligence_libraries','documents','scheduled_recovery','diagnostics_archive'):
            self.assertIn(required,m['checks'])
        for before,after in (('triad_residency','receptionist'),('triad_inference','concurrent_status'),
                             ('live_memory','memory_core')):
            self.assertLess(m['checks'].index(before),m['checks'].index(after))

    def test_functionality_inventory_tracks_every_registered_action_without_claiming_passes(self):
        from deepthort_local.chat_action_router import actions
        from functional_test_inventory import build
        report=build()
        rows=report['operations']
        self.assertEqual({r['operation'] for r in rows},set(actions()))
        self.assertEqual(len(rows),len(actions()))
        self.assertTrue(all(r['candidate_suites'] and r['status']=='design_only' for r in rows))
        self.assertEqual(len(report['gui_tabs']),13)
        self.assertIn('Team coordination',{row['tab'] for row in report['gui_tabs']})
        self.assertNotIn('JANUS & Sentinel',{row['tab'] for row in report['gui_tabs']})
        tests=Path(__file__).resolve().parent
        self.assertTrue(all((tests/suite).is_file() for row in rows for suite in row['candidate_suites']))
        # Real candidate bindings are required when an operation is added;
        # merely registering the chat action cannot constitute testing it.
        by_id={r['operation']:r for r in rows}
        for operation,suite in (
            ('install_vision','test_pinned_vision_download.py'),
            ('analyze_image','test_media.py'),
            ('tool.scene_options','test_native_scene_probe.py'),
            ('tool.canon_audit','test_canon_audit.py'),
            ('tool.canon_ledger','test_canon_ledger.py'),
            ('tool.canon_scene_context','test_canon_ledger.py'),
            ('tool.gemma_inscription','test_gemma_inscription.py'),
            ('tool.reference_discovery','test_reference_discovery.py'),
            ('tool.symbol_reference','test_symbol_reference.py'),
            ('tool.assistant_library_build','test_assistant_library_build.py'),
            ('tool.assistant_library_update','test_assistant_library_update.py'),
            ('tool.timeline_study','test_timeline_study.py'),
            ('tool.owned_webview_search','test_owned_webview_search.py'),
            ('tool.canon_series_plan','test_canon_series.py'),
            ('tool.canon_chapter','test_canon_series.py'),
            ('tool.canon_series_assemble','test_canon_series.py'),
            ('tool.canon_quest','test_canon_quest.py'),
            ('tool.acoustic_runtime_bank','test_acoustic_runtime_bank.py'),
            ('tool.acoustic_propagation','test_acoustic_propagation.py'),
            ('tool.instrument_stage','test_instrument_stage.py')):
            self.assertIn(suite,by_id[operation]['candidate_suites'])

    def test_disconnected_loopback_reply_does_not_raise_or_retry(self):
        from triad_server import handler
        from unittest.mock import Mock
        instance=object.__new__(handler(None,'test',False))
        instance.send_response=Mock()
        instance.send_header=Mock()
        instance.end_headers=Mock()
        instance.wfile=Mock()
        instance.wfile.write.side_effect=ConnectionAbortedError(10053,'fixture disconnect')
        instance.reply(200,{'ok':True})
        self.assertTrue(instance.close_connection)
        instance.send_response.assert_called_once_with(200)
        instance.wfile.write.assert_called_once()
        instance.wfile.write.side_effect=ValueError('unrelated failure')
        with self.assertRaises(ValueError):instance.reply(200,{'ok':True})

    def test_loading_duration_stops_on_readiness(self):
        from unittest.mock import patch
        p=Pool();p.started=10;p.worker_commit_limit=100
        import os
        p.children={r:(10,'secret',os.getpid()+i+1,lambda:True) for i,r in enumerate(PROFILES)}
        with patch('triad_server.time.monotonic',return_value=35):p.activate_resident_pool()
        with patch('triad_server.time.monotonic',return_value=1000):
            self.assertEqual(p.status(False)['loading_seconds'],25)


class NativeThreadAllocationTests(unittest.TestCase):
    def test_native_threads_scale_without_removing_os_cap(self):
        from deepthort_local.resource_policy import native_thread_budget
        self.assertEqual(native_thread_budget(1),1)
        self.assertEqual(native_thread_budget(8),2)
        self.assertEqual(native_thread_budget(16),4)
        self.assertEqual(native_thread_budget(32),7)
        self.assertEqual(native_thread_budget(None),1)
        self.assertEqual(native_thread_budget(16,workers=5),3)
        with self.assertRaises(ValueError):native_thread_budget(8,workers=0)


class VerificationScopeTests(unittest.TestCase):
    def test_scope_fails_closed_for_shared_code_and_unknown_changes(self):
        from ci_scope import classify
        root='DeepThorT-Triad/'
        self.assertEqual(classify([root+'README.md']),'docs')
        self.assertEqual(classify([root+'deepthort_local/ui_help.py',root+'README.md']),'gui')
        for path in ('desktop_app.py','deepthort_local/lattice_ui.py','triad_openvino_worker.py','unknown.md'):
            with self.subTest(path=path):
                self.assertEqual(classify([root+path,root+'README.md']),'full')
        self.assertEqual(classify(['.github/workflows/deepthort-triad.yml']),'focused')
        self.assertEqual(classify([]),'full')

    def test_mapped_interface_test_runs_focused_unless_shared_source_changes(self):
        from ci_scope import select
        root='DeepThorT-Triad/'
        paths=[root+'tests/test_interface_acceptance.py',root+'README.md']
        self.assertEqual(select(paths),('focused',['test_interface_acceptance.py']))
        self.assertEqual(select(paths+[root+'desktop_app.py']),('full',[]))


class BrokerRuntimeLeaseTests(unittest.TestCase):
    def test_runtime_mutation_blocks_before_readiness_and_socket_launch(self):
        import tempfile
        from unittest.mock import patch
        import triad_server as server
        from deepthort_local.intelligence_mode_readiness import installation_guard
        with tempfile.TemporaryDirectory() as root:
            with (patch.object(server,'ROOT',Path(root)),
                  patch.object(server,'verify_root_cap'),
                  patch.object(server,'ready') as ready,
                  patch.object(server,'ThreadingHTTPServer') as http):
                with installation_guard(root):
                    with self.assertRaisesRegex(RuntimeError,'busy'):
                        server.main()
                ready.assert_not_called()
                http.assert_not_called()

    def test_shared_lease_survives_startup_and_failure_cleanup(self):
        import tempfile
        from unittest.mock import patch, MagicMock
        import triad_server as server
        from deepthort_local.intelligence_mode_readiness import installation_guard,runtime_read_guard
        with tempfile.TemporaryDirectory() as root:
            observed=[]
            def check_lease(phase):
                with self.assertRaisesRegex(RuntimeError,'busy'):
                    with installation_guard(root):pass
                with runtime_read_guard(root):pass
                observed.append(phase)
            def ready():
                check_lease('readiness')
                return True
            def start(stack):
                check_lease('startup')
                stack.callback(check_lease,'child_cleanup')
                raise RuntimeError('synthetic startup failure')
            pool=MagicMock()
            pool.start.side_effect=start
            http=MagicMock()
            http.__enter__.return_value=http
            http.shutdown.side_effect=lambda:check_lease('shutdown')
            http.__exit__.side_effect=lambda *args:check_lease('socket_cleanup')
            with (patch.object(server,'ROOT',Path(root)),
                  patch.object(server,'verify_root_cap'),
                  patch.object(server,'ready',side_effect=ready),
                  patch.dict(server.os.environ,{'DEEPTHORT_TRIAD_TOKEN':'a'*32}),
                  patch.object(server,'Pool',return_value=pool),
                  patch.object(server,'ThreadingHTTPServer',return_value=http),
                  patch.object(server.threading,'Thread')):
                with self.assertRaisesRegex(RuntimeError,'synthetic startup failure'):
                    server.main()
            self.assertEqual(observed,['readiness','startup','shutdown','shutdown',
                                      'child_cleanup','socket_cleanup','socket_cleanup'])
            with installation_guard(root):pass
