"""Current one-click installed diagnostics contract, without model or GUI startup."""
import json
import tempfile
import threading
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock,patch
import queue
from deepthort_local.latest_acceptance import ALLOWED,SCHEMA,LatestTestError,load_test,run_checks,save_result,report_summary

class LatestTestDefinitionTests(unittest.TestCase):
    def test_current_definition(self):
        definition=load_test(Path(__file__).resolve().parents[1]/'LATEST_TEST.json')
        self.assertEqual(definition['schema'],SCHEMA)
        self.assertIn('intelligence_libraries',definition['checks'])
        self.assertIn('native_planning',definition['checks'])
        self.assertIn('source_update',definition['checks'])
        self.assertIn('production_review',definition['checks'])
        self.assertIn('receptionist',definition['checks'])
        self.assertIn('memory_instances',definition['checks'])
        self.assertLess(definition['checks'].index('triad_inference'),definition['checks'].index('concurrent_status'))
        self.assertLess(definition['checks'].index('live_memory'),definition['checks'].index('memory_core'))
        self.assertNotIn('native_model_benchmark',definition['checks'])
        self.assertLess(definition['checks'].index('triad_residency'),definition['checks'].index('native_planning'))

    def test_intelligence_probe_requires_receipt_and_real_smoke(self):
        import subprocess
        from deepthort_local.intelligence_plugins import acceptance_probe,RECEIPT
        from deepthort_local.triad_profiles import runtime_path
        with tempfile.TemporaryDirectory() as td:
            root=Path(td).resolve();runner=Mock()
            self.assertEqual(acceptance_probe(root,run=runner)['status'],'blocked')
            runner.assert_not_called()
            exe=runtime_path(root);exe.parent.mkdir(parents=True,exist_ok=True);exe.touch()
            marker=root/'runtime/intelligence-verified.json';marker.parent.mkdir(parents=True,exist_ok=True)
            marker.write_text(json.dumps(RECEIPT),encoding='utf-8')
            result=acceptance_probe(root,run=runner)
            self.assertEqual(result['status'],'passed')
            self.assertEqual(runner.call_args.args[0], [str(exe),'-I',str(root/'intelligence_library_probe.py'),'--smoke'])
            report=run_checks(dict(schema=SCHEMA,id='libraries',title='Libraries',checks=['intelligence_libraries']),
                {'intelligence_libraries':lambda:result})
            self.assertEqual(report['results'][0]['evidence']['intelligence_libraries'],RECEIPT)
            runner.side_effect=subprocess.CalledProcessError(1,'smoke')
            self.assertEqual(acceptance_probe(root,run=runner)['status'],'failed')
            self.assertEqual(acceptance_probe(root,run=runner,cancelled=lambda:True)['status'],'cancelled')

    def test_manifest_update_changes_checks_without_source_change(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'LATEST_TEST.json'
            path.write_text(json.dumps(dict(schema=SCHEMA,id='future-release',title='Future smoke check',checks=['shared_cap','state_health'])))
            checks=load_test(path)
            result=run_checks(checks,{key:lambda:{'status':'passed','detail':'ready'} for key in ALLOWED})
            self.assertEqual([r['check'] for r in result['results']],['shared_cap','state_health'])
            self.assertEqual(result['outcome'],'passed')

    def test_arbitrary_command_url_and_unknown_adapters_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            path=Path(td)/'LATEST_TEST.json'
            data=dict(schema=SCHEMA,id='sample',title='Test',checks=['shared_cap'])
            for malformed in [dict(data,command='arbitrary command'),dict(data,checks=['execute_shell']),
                              dict(data,checks=['shared_cap','shared_cap']),dict(data,checks=[]),
                              dict(data,checks=['http://example.com'])]:
                path.write_text(json.dumps(malformed))
                with self.assertRaises(LatestTestError):load_test(path)

    def test_failure_does_not_hide_remaining_probes_and_partial_checkpoint(self):
        d=dict(schema=SCHEMA,id='retry',title='Retry',checks=['native_planning','state_health'])
        def broken():raise RuntimeError('Model disconnected')
        snapshots=[]
        found=run_checks(d,{'native_planning':broken,'state_health':lambda:{'status':'passed','detail':'saved'}},
                         checkpoint=snapshots.append)
        self.assertEqual(found['outcome'],'failed')
        self.assertEqual([r['status'] for r in found['results']],['failed','passed'])
        self.assertIn('Model disconnected',found['results'][0]['detail'])
        self.assertIn('test_latest_acceptance_v53.py:',found['results'][0]['detail'])
        self.assertEqual(snapshots[0]['pending_checks'],d['checks'])
        self.assertEqual(snapshots[1]['pending_checks'],['state_health'])
        self.assertEqual(snapshots[1]['outcome'],'in_progress')
        self.assertIn('elapsed_seconds',found['results'][0])

    def test_cancel_never_reports_success(self):
        cancel=threading.Event()
        def first():cancel.set();return {'status':'passed','detail':'first'}
        found=run_checks(dict(schema=SCHEMA,id='cancel',title='Cancel',checks=['shared_cap','state_health']),
            {'shared_cap':first,'state_health':lambda:self.fail('cancel ignored')},cancelled=cancel)
        self.assertEqual(found['outcome'],'cancelled')
        self.assertEqual(found['results'][1]['status'],'cancelled')

    def test_report_atomic_and_no_untrusted_evidence(self):
        with tempfile.TemporaryDirectory() as td:
            result=run_checks(dict(schema=SCHEMA,id='safe',title='Safe',checks=['shared_cap']),
                {'shared_cap':lambda:{'status':'passed','detail':'member','evidence':{'pid':100,'secret':'must not persist'}}})
            out=save_result(Path(td)/'state',result)
            data=json.loads(out.read_text())
            self.assertEqual(data['results'][0]['evidence'],{'pid':100})
            self.assertEqual(json.loads((out.parent/'latest.json').read_text()),data)
            self.assertIn('PASSED',report_summary(data))

    def test_unavailable_probe_refused_before_execution(self):
        call=Mock()
        with self.assertRaises(LatestTestError):
            run_checks(dict(schema=SCHEMA,id='future',title='Future',checks=['state_health','source_update']),{'state_health':call})
        call.assert_not_called()

class LatestTestButtonTests(unittest.TestCase):
    def test_deferred_native_suite_keeps_dependents_inconclusive(self):
        import desktop_app as m
        class Immediate:
            def __init__(self,*,target,**kw):self.target=target
            def start(self):self.target()
        tests=['triad_residency','triad_inference','triad_collaboration','concurrent_status']
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);state=root/'state';state.mkdir()
            (root/'LATEST_TEST.json').write_text(json.dumps(dict(schema=SCHEMA,id='defer',title='Tests',checks=tests)))
            ui=SimpleNamespace(_creative_lane_thread=None,_dispatch_memory_busy=lambda:False,
                _latest_test_thread=None,_latest_test_stage='',_latest_test_last=None,tabs=Mock(),_log=Mock(),
                _project_key=lambda:str(root),node=None,council_node=None,events=queue.Queue(),
                active_job=None,active_conversation=42)
            with patch.object(m,'ROOT',root),patch.object(m,'STATE',state),patch.object(m.threading,'Thread',Immediate), \
                 patch('deepthort_local.residency_wait.wait_residency',return_value=({'janus':{}},{'status':'passed','detail':'fixture'})):
                m.DeepThorTDesktop._run_latest_test(ui)
            report=json.loads((state/'latest-tests'/'latest.json').read_text())
            self.assertEqual(report['outcome'],'inconclusive')
            self.assertEqual([r['status'] for r in report['results']],['passed','inconclusive','inconclusive','inconclusive'])
            self.assertTrue(all('Active real work' in r['detail'] for r in report['results'][1:]))

    def test_button_saves_report_and_verified_zip_without_gui_or_models(self):
        import desktop_app as m
        from deepthort_local.flight_recorder import verify_diagnostics_archive
        import zipfile
        class Thread:
            def __init__(self,*,target,**kw):self.target=target
            def start(self):self.target()
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);state=root/'state';state.mkdir()
            (root/'LATEST_TEST.json').write_text(json.dumps(dict(schema=SCHEMA,id='test-button',title='Functional diagnostic',checks=['state_health','source_update'])))
            ui=SimpleNamespace(_creative_lane_thread=None,_dispatch_memory_busy=lambda:False,
                _latest_test_thread=None,_latest_test_stage='',_latest_test_last=None,tabs=Mock(),_log=Mock(),
                _project_key=lambda:str(root),node=None,council_node=None,events=queue.Queue())
            with patch.object(m,'ROOT',root),patch.object(m,'STATE',state),patch.object(m.threading,'Thread',Thread), \
                 patch('deepthort_local.operational_probe.source_update',return_value={'status':'failed','detail':'fixture failure'}), \
                 patch.object(m.messagebox,'showerror') as errors:
                m.DeepThorTDesktop._run_latest_test(ui)
            events=[]
            while not ui.events.empty():events.append(ui.events.get_nowait())
            completed=[e for e in events if e[0]=='latest_test_completed']
            self.assertEqual(len(completed),1,events)
            report=completed[0][1]
            self.assertEqual(report['outcome'],'failed')
            self.assertEqual([r['status'] for r in report['results']],['passed','failed'])
            zip_path=Path(completed[0][3])
            verify_diagnostics_archive(zip_path)
            with zipfile.ZipFile(zip_path) as archive:
                self.assertEqual(json.loads(archive.read('latest-test.json'))['test_id'],'test-button')
            self.assertEqual(json.loads((state/'latest-tests'/'latest.json').read_text()),report)
            errors.assert_not_called()

class IntelligenceFailureEvidenceTests(unittest.TestCase):
    def test_library_probe_reports_fixture_without_leaking_output(self):
        import subprocess
        from unittest.mock import patch,Mock
        from deepthort_local import intelligence_plugins
        fail=subprocess.CalledProcessError(1,['private-argument'],stderr=
            'private directory details\nRuntimeError: Z3 exact contradiction probe failed\n')
        with patch.object(intelligence_plugins,'installed',return_value=True):
            result=intelligence_plugins.acceptance_probe(run=Mock(side_effect=fail))
        self.assertEqual(result['status'],'failed')
        self.assertIn('Z3 contradiction',result['detail'])
        self.assertNotIn('private',str(result))

    def test_receipt_refresh_failure_names_only_registered_mode_and_phase(self):
        import subprocess
        from deepthort_local import intelligence_plugins
        from intelligence_library_probe import verify_fixture_receipt
        ensure=Mock(side_effect=[{'evidence':'new_verified_fixture'},RuntimeError('private path')])
        with self.assertRaisesRegex(RuntimeError,'COBBLE_FIXTURE_FAILURE --unit-conversion reuse'):
            verify_fixture_receipt(ensure,Path('.'),'--unit-conversion')
        fail=subprocess.CalledProcessError(1,['private-argument'],stderr=
            'private path\nRuntimeError: COBBLE_FIXTURE_FAILURE --unit-conversion reuse\n')
        with patch.object(intelligence_plugins,'installed',return_value=True):
            result=intelligence_plugins.acceptance_probe(run=Mock(side_effect=fail))
        self.assertIn('unit-conversion (receipt reuse)',result['detail'])
        self.assertNotIn('private',str(result))

    def test_receipt_refresh_performs_one_native_fixture_and_reuses_it(self):
        from intelligence_library_probe import verify_fixture_receipt
        from deepthort_local.intelligence_mode_readiness import ensure
        with tempfile.TemporaryDirectory() as td:
            mode='--unit-conversion'
            identity=lambda *_: {'mode':mode,'mock_identity':True}
            native=Mock(return_value={'mode':mode,'status':'passed','fixture_only':True})
            verify_fixture_receipt(lambda root,key:ensure(root,key,observe_identity=identity,fixture=native),
                                   Path(td),mode)
            native.assert_called_once_with(mode)

class ReceptionistInstalledAcceptanceTests(unittest.TestCase):
    def test_distinct_process_and_fresh_exact_model_reply_required(self):
        from deepthort_local.triad_acceptance import receptionist_smoke
        from deepthort_local.triad_profiles import PROFILES,RECEPTIONIST_PROFILE
        resident={'pid':101,'ready':True,'offline':True,'backend':'native-openvino-ir-cpu',
                  'models':{role:{'name':profile[0],'pid':201+i,'resident':True,'busy':True}
                            for i,(role,profile) in enumerate(PROFILES.items())},
                  'memory_model':{'instances':[{'pid':301},{'pid':302}]},
                  'receptionist_model':{'name':RECEPTIONIST_PROFILE[0],'pid':400,'installed':True,'resident':True}}
        cancel=threading.Event()
        ask=Mock(return_value='Hello!')
        self.assertEqual(receptionist_smoke(lambda:resident,ask,101,cancel)['status'],'passed')
        self.assertEqual(ask.call_args.args[0],'receptionist')
        ask.return_value='Unrelated output'
        self.assertEqual(receptionist_smoke(lambda:resident,ask,101,cancel)['status'],'failed')
        other=dict(resident,receptionist_model=dict(resident['receptionist_model'],pid=401))
        health=Mock(side_effect=[resident,other])
        self.assertEqual(receptionist_smoke(health,ask,101,cancel)['status'],'inconclusive')
        resident['receptionist_model']['pid']=301
        ask.reset_mock()
        self.assertEqual(receptionist_smoke(lambda:resident,ask,101,cancel)['status'],'blocked')
        ask.assert_not_called()

class ActualInstalledFunctionalityTests(unittest.TestCase):
    def test_real_temporary_scheduled_recovery_and_diagnostic_export(self):
        from deepthort_local import installed_functionality
        self.assertEqual(installed_functionality.scheduled_recovery()['status'],'passed')
        self.assertEqual(installed_functionality.diagnostics_archive()['status'],'passed')

    def test_real_document_round_trips_with_installed_dependencies(self):
        from deepthort_local import installed_functionality
        result=installed_functionality.documents()
        if result['status']=='blocked':self.skipTest(result['detail'])
        self.assertEqual(result['status'],'passed')

if __name__=='__main__':unittest.main()
