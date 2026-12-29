"""v29: read-only engine checks, real test evidence and milestone gates."""
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from deepthort_local.engine_acceptance import audit_engine_project, main
from deepthort_local.job_queue import JobStore
from deepthort_local.hierarchical_planning import HierarchicalPlanStore
from deepthort_local.specification_library import SpecificationIndex
from deepthort_local.semantic_reconciliation import capture_verified_sources,verified_sources_current
from deepthort_local.verification_evidence import assess_verification,attach_verification


class GodotAndAndroidAudit(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup)
        self.root=Path(self.temp.name)

    def test_scene_link_checks_and_android_export_preset(self):
        (self.root/'project.godot').write_text('[application]\nrun/main_scene="res://main.tscn"\n')
        missing=audit_engine_project(self.root)
        self.assertIn('missing_main_scene',{i['code'] for i in missing['issues']})
        (self.root/'main.tscn').write_text('[gd_scene load_steps=2 format=3]\n[ext_resource type="Script" path="res://scripts/main.gd" id="1"]\n')
        missing=audit_engine_project(self.root)
        self.assertIn('missing_resource_reference',{i['code'] for i in missing['issues']})
        (self.root/'scripts').mkdir();(self.root/'scripts/main.gd').write_text('extends Node\n')
        (self.root/'export_presets.cfg').write_text('[preset.0]\nname="Android"\nplatform="Android"\n')
        result=audit_engine_project(self.root)
        self.assertEqual(result['issues'],[])
        self.assertTrue(any(x['code']=='android_export_preset_declared_not_built' for x in result['observations']))
        self.assertFalse(result['acceptance_confirmed'])

    def test_no_untrusted_godot_script_is_executed(self):
        (self.root/'project.godot').write_text('[application]\n')
        (self.root/'test').mkdir();(self.root/'test/test_bad.gd').write_text('extends GutTest\nfunc test_one():\n  OS.shell_open("evil")\n')
        result=audit_engine_project(self.root,[{'path':'test/test_bad.gd'}])
        self.assertEqual(result['static_test_functions'],1)
        self.assertFalse(result['acceptance_confirmed'])

    def test_res_uri_traversal_rejected(self):
        (self.root/'project.godot').write_text('run/main_scene="res://../outside.tscn"\n')
        with self.assertRaises(ValueError):
            audit_engine_project(self.root)

    def test_android_manifest_syntax(self):
        (self.root/'settings.gradle').write_text('include(":app")')
        (self.root/'content.xml').write_text('<content/>')
        (self.root/'app/src/main').mkdir(parents=True)
        (self.root/'app/src/main/AndroidManifest.xml').write_text('<manifest package="example.app"/>')
        self.assertEqual(audit_engine_project(self.root)['engine'],'android_gradle')
        self.assertTrue(audit_engine_project(self.root)['accepted'])
        (self.root/'app/src/main/AndroidManifest.xml').write_text('<resources/>')
        self.assertIn('android_manifest_invalid',{x['code'] for x in audit_engine_project(self.root)['issues']})


class EngineVerificationEvidenceTests(unittest.TestCase):
    def test_gut_pass_more_than_zero_and_complete_summary(self):
        command=['godot','--headless','--path','.', '-s','addons/gut/gut_cmdln.gd','-gexit']
        good=assess_verification(command,0,['res://test/test_one.gd','3/3 passed.','---- All tests passed! ----'])
        self.assertTrue(good['accepted'])
        self.assertEqual(good['assurance'],'godot_gut_tests_passed')
        self.assertEqual(good['test_count'],3)
        for output in (['0/0 passed.','All tests passed!'],['1/2 passed.','All tests passed!'],
                       ['3/3 passed.','SCRIPT ERROR: parse failed','All tests passed!'],
                       ['3/3 passed.']):
            with self.subTest(output=output):self.assertFalse(assess_verification(command,0,output)['accepted'])

    def test_static_audit_requires_supported_engine_and_complete_report(self):
        cmd=[sys.executable,'/app/engine_acceptance_cli.py','/proj']
        report={'engine':'godot','accepted':True,'issues':[],'pending':[],
                'issue_count':0,'pending_count':0}
        self.assertFalse(assess_verification(cmd,0,['No output'])['accepted'])
        self.assertFalse(assess_verification(cmd,0,['[]'])['accepted'])
        accepted=assess_verification(cmd,0,[json.dumps(report)])
        self.assertTrue(accepted['accepted'])
        self.assertEqual(accepted['assurance'],'engine_static_audit_passed')
        self.assertIsNone(accepted['test_count'])
        for invalid in (dict(report,issue_count=1),dict(report,engine='unknown'),
                        dict(report,pending=['main.tscn']),dict(report,accepted=False)):
            self.assertFalse(assess_verification(cmd,0,[json.dumps(invalid)])['accepted'])

    def test_modified_unplanned_scene_invalidates_verified_sources(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'project.godot').write_text('run/main_scene="res://main.tscn"\n')
            (root/'main.tscn').write_text('[gd_scene load_steps=1 format=3]\n')
            steps=[{'path':'project.godot','description':'Project settings'}]
            assessment=assess_verification([sys.executable,'/app/engine_acceptance_cli.py',str(root)],0,
                [json.dumps({'engine':'godot','issues':[],'pending':[],'accepted':True})])
            snap=attach_verification(capture_verified_sources(root,steps),assessment,['python','engine_acceptance_cli.py'],
                                     engine_report=audit_engine_project(root,steps))
            self.assertTrue(verified_sources_current(root,steps,snap))
            (root/'main.tscn').write_text('[gd_scene load_steps=2 format=3]\n')
            self.assertFalse(verified_sources_current(root,steps,snap))

    def test_forged_engine_assurance_does_not_pass_fingerprint_validation(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'project.godot').write_text('config_version=5')
            steps=[{'path':'project.godot','description':'settings'}]
            snap=capture_verified_sources(root,steps)
            snap['verification']={'assurance':'engine_static_audit_passed','test_count':None,
                                  'output_sha256':'0'*64,'argv_sha256':'0'*64,
                                  'engine':'godot','engine_sources':{'project.godot':'1'*64}}
            self.assertFalse(verified_sources_current(root,steps,snap))


class DesktopCommandSelection(unittest.TestCase):
    def test_gut_selected_when_real_tests_and_plugin_present(self):
        import desktop_app as app
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'project.godot').write_text('config_version=5')
            (root/'addons/gut').mkdir(parents=True)
            (root/'addons/gut/gut_cmdln.gd').write_text('extends SceneTree\n')
            (root/'tests').mkdir();(root/'tests/test_one.gd').write_text('extends GutTest\nfunc test_thing():\n  pass\n')
            actual=root/'godot'
            actual.write_bytes(b'local mocked executable')
            with patch.object(app.shutil,'which',return_value=str(actual)):
                cmd=app.DeepThorTDesktop._verification_command(None,root)
            self.assertIn('-gexit',cmd)
            self.assertIn('addons/gut/gut_cmdln.gd',cmd)
            self.assertNotIn('--editor',cmd)

    def test_editor_load_label_without_test_plugin(self):
        import desktop_app as app
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'project.godot').write_text('config_version=5')
            actual=root/'godot'
            actual.write_bytes(b'local mocked executable')
            with patch.object(app.shutil,'which',return_value=str(actual)):
                self.assertIn('--editor',app.DeepThorTDesktop._verification_command(None,root))


class MilestoneEngineIntegration(unittest.TestCase):
    def test_missing_godot_scene_blocks_milestone_after_green_process(self):
        with tempfile.TemporaryDirectory() as td:
            parent=Path(td); project=parent/'game'; project.mkdir()
            original='REQ-1: The project must load a playable scene.\n'+('x'*2200)
            index=SpecificationIndex(parent/'spec.sqlite3')
            index.index(101,original)
            index.save_response(101,original,0,json.dumps({'files':[
                {'path':'project.godot','description':'Register the main scene'},
            ]}),project=project)
            plan=HierarchicalPlanStore(parent/'hierarchy.sqlite3')
            plan.prepare(index,101,original,project,chat_id='chat',max_files=12)
            first=plan.milestone(index,101,original,1)
            jobs=JobStore(parent/'jobs.sqlite3')
            job=jobs.submit_approved_milestone_build(first['project'],first['chat_id'],
                first['scope_prompt'],first['steps'],first['approval_key'],
                master_prompt=original,master_steps=first['master_steps'])
            plan.link_job(index,101,original,1,job)
            (project/'project.godot').write_text('run/main_scene="res://main.tscn"\n')
            for s in jobs.steps(job):jobs.set_step(s['id'],'saved')
            jobs.change(job,'complete','Verified: test command exited 0 (mock)',
                result=json.dumps(capture_verified_sources(project,first['steps'])),allowed=('queued',))
            result=plan.reconcile_jobs(index,101,original,jobs)
            self.assertEqual(result['milestones_verified'],0)
            self.assertIn('Engine artifact audit',jobs.get(job)['detail'])
            (project/'main.tscn').write_text('[gd_scene load_steps=1 format=3]\n')
            self.assertEqual(plan.reconcile_jobs(index,101,original,jobs)['milestones_verified'],0)
            jobs.change(job,'running','User approved fresh check',allowed=('waiting_verification',))
            jobs.change(job,'complete','Verified: test command exited 0 (new approved check)',
                result=json.dumps(capture_verified_sources(project,first['steps'])),allowed=('running',))
            result=plan.reconcile_jobs(index,101,original,jobs)
            self.assertEqual(result['milestones_verified'],1)
            self.assertFalse(result['acceptance_confirmed'])


class EngineContractDiscovery(unittest.TestCase):
    def test_model_declared_godot_test_requires_real_test_function(self):
        from deepthort_local.acceptance_contracts import inspect_model_contracts
        from deepthort_local.requirements_intelligence import requirement_candidates
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'tests').mkdir()
            requirement='REQ-1: Ship movement must respond to input.\n'
            candidates=requirement_candidates(requirement,[(0,0,len(requirement),'','','')])
            steps=[{'path':'tests/test_movement.gd','description':'Test movement; verifies: REQ-1'}]
            (root/'tests/test_movement.gd').write_text('extends GutTest\n')
            self.assertIn('no_test_cases_found',{x['state'] for x in
                inspect_model_contracts(root,steps,requirement,candidates)['issues']})
            (root/'tests/test_movement.gd').write_text('extends GutTest\nfunc test_input():\n    assert_true(true)\n')
            report=inspect_model_contracts(root,steps,requirement,candidates)
            self.assertEqual(report['issues'],[])
            self.assertEqual(report['checks'][0]['state'],'static_test_discovered')
            self.assertFalse(report['acceptance_confirmed'])

    def test_android_test_claim_must_include_test_annotation(self):
        from deepthort_local.acceptance_contracts import inspect_model_contracts
        from deepthort_local.requirements_intelligence import requirement_candidates
        with tempfile.TemporaryDirectory() as td:
            root=Path(td); path=root/'app/src/test/java/game/ShipTest.kt'
            path.parent.mkdir(parents=True)
            requirement='REQ-1: The UI must accept commands.\n'
            candidates=requirement_candidates(requirement,[(0,0,len(requirement),'','','')])
            steps=[{'path':'app/src/test/java/game/ShipTest.kt','description':'Ship tests; verifies: REQ-1'}]
            path.write_text('class ShipTest { }')
            self.assertIn('no_test_cases_found',{x['state'] for x in
                inspect_model_contracts(root,steps,requirement,candidates)['issues']})
            path.write_text('class ShipTest {\n    @Test\n    fun move() = Unit\n}')
            self.assertFalse(inspect_model_contracts(root,steps,requirement,candidates)['issues'])

    def test_bounded_generic_summary_remains_parseable(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td);(root/'content.xml').write_text('<content id="audit"/>')
            lines=io.StringIO()
            with redirect_stdout(lines):
                self.assertEqual(main([str(root),'--summary']),0)
            output=lines.getvalue()
            self.assertLess(len(output),2000)
            self.assertTrue(json.loads(output)['accepted'])


if __name__=='__main__':unittest.main()
