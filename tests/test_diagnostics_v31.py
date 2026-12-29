"""Regression: diagnostics must preserve bounded inspection proof, never raw source."""
import json
import tempfile
import unittest
import zipfile
from pathlib import Path
from deepthort_local.diagnostic_evidence import (
    summarize_inventory, matches_project,
    save_snapshot, read_snapshot)
from deepthort_local.flight_recorder import export_diagnostics

class DiagnosticsEvidenceTests(unittest.TestCase):
    def test_unscanned_never_claims_evidence(self):
        item=summarize_inventory(None)
        self.assertFalse(item['scanned'])
        self.assertNotIn('engine_preflight',item)

    def test_inventory_preserves_engine_readiness_not_private_paths(self):
        data={'hostname':'MY_PRIVATE_PC','project_folder':r'D:\projects\my_game',
              'tools':[{'name':'Godot','found':True},{'name':'Gradle','found':False}],
              'drives':[{'path':'D:'}],
              'engine_preflight':{'engine':'godot','static_issues':2,
                  'static_pending':3,'static_clean':False,
                  'tools':{'godot':r'D:\PrivateTools\Godot.exe'},
                  'missing_prerequisites':[]}}
        item=summarize_inventory(data)
        self.assertEqual(item['tools_detected'],1)
        self.assertEqual(item['engine_preflight']['engine'],'godot')
        self.assertEqual(item['engine_preflight']['static_issues'],2)
        self.assertTrue(item['engine_preflight']['tool_presence']['godot'])
        serialized=json.dumps(item)
        self.assertNotIn('MY_PRIVATE_PC',serialized)
        self.assertNotIn('PrivateTools',serialized)
        self.assertTrue(matches_project(item,r'D:\projects\my_game'))

    def test_saved_snapshot_survives_restart_without_raw_paths(self):
        with tempfile.TemporaryDirectory() as temp:
            f=Path(temp)/'state'/'inspection.json'
            entry=summarize_inventory({'project_folder':r'D:\projects\my_game'})
            self.assertTrue(save_snapshot(f,entry))
            self.assertEqual(read_snapshot(f),entry)
            self.assertTrue(matches_project(read_snapshot(f),r'D:\projects\my_game'))
            self.assertNotIn('projects',f.read_text(encoding='utf-8'))
            f.write_text('{broken',encoding='utf-8')
            self.assertIsNone(read_snapshot(f))

    def test_summary_zip_includes_inspection_without_raw_documents(self):
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);state=root/'state';state.mkdir()
            snapshot=summarize_inventory({'project_folder':r'D:\projects\my_game',
                'engine_preflight':{'engine':'godot','static_clean':False}})
            zip_path=export_diagnostics(state,root/'diag.zip',app_root=root,app_state={
                'engine_readiness_scan':snapshot})
            with zipfile.ZipFile(zip_path) as z:
                summary=json.loads(z.read('summary.json'))
                exported=summary['application_state']['engine_readiness_scan']
                self.assertTrue(exported['scanned'])
                self.assertFalse(exported['engine_preflight']['static_clean'])
                self.assertNotIn('projects',z.read('summary.json').decode())

    def test_memory_feasibility_export_is_bounded_and_model_bound(self):
        from deepthort_local.triad_profiles import MEMORY_PROFILE,RUNTIME_VERSION
        with tempfile.TemporaryDirectory() as temp:
            root=Path(temp);state=root/'state';state.mkdir()
            receipt={'schema':'deepthort-memory-instance-feasibility-v1',
                'revision':MEMORY_PROFILE[2],'runtime':RUNTIME_VERSION,'status':'passed',
                'model_path':'PRIVATE MODEL PATH','detail':'PRIVATE ERROR',
                'dual':{'requests':[{'pid':123,'correct':True,'elapsed_seconds':1.25,
                                     'unexpected':'PRIVATE TEXT'}],
                        'initial':{'workers':{'123':{'private_commit_bytes':123456}}},
                        'per_process_peak_commit_bytes':{'123':234567},
                        'cpu_rates_observed':[5000,8500]}}
            (state/'memory-feasibility.json').write_text(json.dumps(receipt),encoding='utf-8')
            (state/'memory-full-team-feasibility.json').write_text(json.dumps(dict(receipt,
                schema='deepthort-memory-full-team-feasibility-v1',revision='wrong')),encoding='utf-8')
            with zipfile.ZipFile(export_diagnostics(state,root/'diag.zip')) as z:
                raw=z.read('memory-feasibility/memory-feasibility.json')
                self.assertNotIn(b'PRIVATE',raw)
                row=json.loads(raw)
                self.assertEqual(row['dual']['requests'][0]['elapsed_seconds'],1.25)
                self.assertTrue(row['dual']['requests'][0]['correct'])
                self.assertEqual(row['dual']['initial']['workers']['123']['private_commit_bytes'],123456)
                self.assertEqual(row['dual']['per_process_peak_commit_bytes']['123'],234567)
                self.assertEqual(row['dual']['cpu_rates_observed'],[5000,8500])
                self.assertNotIn('memory-feasibility/memory-full-team-feasibility.json',z.namelist())

if __name__=='__main__':unittest.main()
