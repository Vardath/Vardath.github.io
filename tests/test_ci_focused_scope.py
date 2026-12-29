import unittest
from ci_focused_scope import choose,outputs,DURATIONS,NEW_CASES

class FocusedScopeTests(unittest.TestCase):
    def test_default_and_manual_dispatch_keep_all_native_groups(self):
        self.assertEqual(choose()['music_seconds'],list(DURATIONS))
        self.assertEqual(choose()['new_cases'],list(NEW_CASES))
        self.assertEqual(choose({'reason':'ordinary marker'}),choose())
        self.assertEqual(choose({'selection':{}},manual=True),choose())
    def test_explicit_narrowed_music_retry_does_not_repeat_green_jobs(self):
        marker={'previous_run':123,'reason':'20 minute scoring repair','final_release_acceptance':False,
                'selection':{'broker':False,'music_seconds':[1200],'media_apps':False,'new_capabilities':False}}
        scope=choose(marker);flags=outputs(scope)
        self.assertEqual(flags,{'scheduler':'false','scheduler_only':'false','continuation_provision':'all','browser_only':'false','player_only':'false','repair_only':'false','broker':'false','music_enabled':'true','music_seconds':'[1200]','media_apps':'false','codec_exports':'false','new_capabilities':'false','new_cases':'[]','broker_cases':'[]','desktop_deps_only':'false','godot_only':'false'})
        marker['selection']['music_seconds']=[];marker['selection']['broker']=True
        self.assertEqual(outputs(choose(marker))['music_enabled'],'false')
    def test_only_failed_memory_series_and_translation_narrow_unaffected_preflight(self):
        from pathlib import Path
        marker={'previous_run':123,'reason':'Earlier native memory, series and translation failed',
                'final_release_acceptance':False,'selection':{
                    'broker':True,'broker_cases':['memory'],'music_seconds':[],
                    'media_apps':False,'codec_exports':False,'new_capabilities':True,
                    'new_cases':['series','translation']}}
        self.assertEqual(outputs(choose(marker))['repair_only'],'true')
        self.assertEqual(outputs(choose(marker,manual=True))['repair_only'],'false')
        self.assertEqual(outputs(choose())['repair_only'],'false')
        for key,changed in [('media_apps',True),('codec_exports',True),
                            ('music_seconds',[480]),('new_cases',['series','self']),
                            ('broker_cases',['memory','video'])]:
            with self.subTest(key=key):
                before=marker['selection'][key];marker['selection'][key]=changed
                self.assertEqual(outputs(choose(marker))['repair_only'],'false')
                marker['selection'][key]=before
        workflow=(Path(__file__).resolve().parents[2]/'.github/workflows/cobble-original-focused-capabilities.yml').read_text()
        repair=workflow.split('      - name: Check directly affected',1)[1].split('      - name: Check broad original',1)[0]
        broad=workflow.split('      - name: Check broad original',1)[1].split('      - name: Provision pinned installer builder',1)[0]
        self.assertIn("steps.scope.outputs.repair_only == 'true'",repair)
        self.assertIn("steps.scope.outputs.repair_only != 'true'",broad)
        self.assertIn('test_triad_inference_recovery',repair)
        self.assertIn('test_canon_series',repair)
        self.assertIn('test_translation_specialist',repair)
        self.assertNotIn('test_instrumental_synthesis',repair)
        self.assertIn('test_instrumental_synthesis_ability',broad)
        self.assertIn('test_owned_audio_service_fixture',broad)
        self.assertIn('Build installer from the exact checked-out original engine',workflow)

    def test_scheduler_only_scope_uses_exact_installer_without_native_model_loading(self):
        from pathlib import Path
        marker={'previous_run':123,'reason':'recurring scheduler','final_release_acceptance':False,
                'selection':{'broker':False,'music_seconds':[],'media_apps':False,'new_capabilities':False,'scheduler':True}}
        flags=outputs(choose(marker))
        self.assertEqual(flags['scheduler_only'],'true')
        self.assertEqual(flags['new_capabilities'],'false')
        self.assertEqual(flags['music_enabled'],'false')
        self.assertTrue(choose()['scheduler'])
        marker['selection']['scheduler']=1
        with self.assertRaises(ValueError):choose(marker)
        workflow=(Path(__file__).resolve().parents[2]/'.github/workflows/cobble-original-focused-capabilities.yml').read_text()
        job=workflow.split('  installed-recurring-scheduler:\n',1)[1].split('  affected-broker-and-new-receptionist:\n',1)[0]
        self.assertIn('verify_installed_source_origin',job)
        self.assertIn('recurring_chat_recovery',job)
        self.assertNotIn('ci_secondary_provision',job)
        self.assertIn('p.actual_admissions -ne 1',job)

    def test_gallery_preflight_installs_pinned_pillow_before_importing_contracts(self):
        from pathlib import Path
        root=Path(__file__).resolve().parents[2]
        workflow=(root/'.github/workflows/cobble-original-focused-capabilities.yml').read_text()
        step=workflow.split('      - name: Check affected assistant gallery contracts',1)[1].split('      - name:',1)[0]
        self.assertIn("contains(fromJSON(steps.scope.outputs.new_cases), 'gallery')",step)
        self.assertIn('requirements-intelligence.txt',step)
        self.assertIn('--require-hashes',step)
        self.assertIn('--only-binary=:all:',step)
        self.assertLess(step.index('python -m pip'),step.index('python -m unittest'))
        self.assertLess(step.index('Pinned gallery preflight dependency failed'),step.index('python -m unittest'))
        lock=(root/'DeepThorT-Triad/requirements-intelligence.txt').read_text().splitlines()
        self.assertEqual(len([line for line in lock if line.startswith('pillow==11.3.0 --hash=sha256:')]),1)

    def test_codec_retry_is_independent_of_the_three_minute_song(self):
        marker={'previous_run':123,'reason':'codec diagnostic only','final_release_acceptance':False,
                'selection':{'broker':False,'music_seconds':[],'media_apps':False,'new_capabilities':False,'codec_exports':True}}
        self.assertTrue(choose(marker)['codec_exports'])
        self.assertEqual(outputs(choose(marker))['music_enabled'],'false')
        marker['selection']['music_seconds']=[180];marker['selection']['codec_exports']=False
        self.assertTrue(outputs(choose(marker))['music_enabled']=='true')
        self.assertFalse(choose(marker)['codec_exports'])
        del marker['selection']['codec_exports'];self.assertTrue(choose(marker)['codec_exports'])
        marker['selection']['codec_exports']='false'
        with self.assertRaises(ValueError):choose(marker)

    def test_codec_job_does_not_gate_actual_song_or_provision_models(self):
        from pathlib import Path
        workflow=(Path(__file__).resolve().parents[2]/'.github/workflows/cobble-original-focused-capabilities.yml').read_text()
        song=workflow.split('  exact-duration-local-song:\n',1)[1].split('  actual-installed-codec-exports:\n',1)[0]
        codec=workflow.split('  actual-installed-codec-exports:\n',1)[1].split('  native-browser-player-authoring:\n',1)[0]
        self.assertNotIn('test_media_exports',song)
        self.assertIn('ci_native_long_music.py',song)
        self.assertIn('ci_native_media_exports.py',codec)
        self.assertNotIn('ci_secondary_provision',codec)
        self.assertIn('verify_installed_source_origin',codec)
        self.assertIn('tests_skipped -ne 0',codec)
        self.assertIn('actual_exports.PSObject.Properties).Count -ne 20',codec)
        self.assertTrue(choose()['codec_exports'])

    def test_broker_retry_can_select_video_without_repeating_memory(self):
        marker={'previous_run':123,'reason':'video timing failed after memory passed','final_release_acceptance':False,
                'selection':{'broker':True,'broker_cases':['video'],'music_seconds':[],'media_apps':False,'new_capabilities':False}}
        self.assertEqual(choose(marker)['broker_cases'],['video'])
        self.assertEqual(outputs(choose(marker))['broker_cases'],'["video"]')
        for bad in ([],['other'],['memory','memory'],'video'):
            marker['selection']['broker_cases']=bad
            with self.assertRaises(ValueError):choose(marker)

    def test_independent_continuation_retries_include_only_exact_dependencies(self):
        marker={'previous_run':123,'reason':'acoustic runtime and translation still unverified','final_release_acceptance':False,
                'selection':{'broker':False,'music_seconds':[],'media_apps':False,'new_capabilities':True,
                             'new_cases':['translation','acoustic']}}
        self.assertEqual(choose(marker)['new_cases'],['audio','acoustic','translation'])
        flags=outputs(choose(marker))
        self.assertEqual(flags['godot_only'],'true')
        self.assertEqual(flags['desktop_deps_only'],'true')
        self.assertNotIn('desktop',choose(marker)['new_cases'])
        self.assertNotIn('grid',choose(marker)['new_cases'])
        marker['selection']['new_cases']=['scene','packaging']
        flags=outputs(choose(marker));self.assertEqual(flags['desktop_deps_only'],'false');self.assertEqual(flags['godot_only'],'false')
        marker['selection']['new_cases']=['grid','quest','desktop']
        flags=outputs(choose(marker));self.assertEqual(flags['godot_only'],'false');self.assertEqual(flags['desktop_deps_only'],'false')
        for bad in ([],['unknown'],['vision','vision'],'vision',[1]):
            marker['selection']['new_cases']=bad
            with self.assertRaises(ValueError):choose(marker)
        marker['selection']['new_capabilities']=False;marker['selection']['broker']=True;marker['selection']['new_cases']=['scene']
        with self.assertRaises(ValueError):choose(marker)

    def test_independent_case_failure_does_not_skip_other_eligible_cases(self):
        import re
        from pathlib import Path
        workflow=(Path(__file__).resolve().parents[2]/'.github/workflows/cobble-original-focused-capabilities.yml').read_text().split('  new-installed-capabilities:\n',1)[1]
        steps=re.split(r'(?=^      - (?:name:|uses:))',workflow,flags=re.M)[1:]
        byid={}
        for step in steps:
            ident=re.search(r'^        id: (.+)$',step,re.M).group(1)
            self.assertNotIn(ident,byid)
            match=re.search(r'^        if: (.+)$',step,re.M)
            byid[ident]={'if':match.group(1) if match else None}
            self.assertNotIn('continue-on-error:',step)
        self.assertEqual(len(byid),len(steps))
        vision=byid['focused_18']['if'];translation=byid['focused_37']['if']
        self.assertIn('always() && !cancelled()',translation)
        self.assertNotIn('focused_18.outcome',translation)
        self.assertNotIn('focused_08.outcome',translation)
        for common in range(1,6):
            self.assertIn(f"steps.focused_{common:02}.outcome == 'success'",translation)
        self.assertIn("steps.focused_15.outcome == 'success' || steps.focused_desktop_prereq.outcome == 'success'",vision)
        self.assertIn("steps.focused_06.outcome == 'success'",byid['focused_08']['if'])
        for i in (27,29):
            gate=byid[f'focused_{i:02}']['if']
            self.assertIn("steps.focused_20.outcome == 'success'",gate)
            self.assertIn("steps.focused_21.outcome == 'success'",gate)
            self.assertIn("steps.focused_25.outcome == 'success' || steps.focused_godot_prereq.outcome == 'success'",gate)
        self.assertIn("steps.focused_37.outcome == 'success'",byid['focused_38']['if'])
        self.assertIn("steps.focused_18.outcome == 'failure'",byid['focused_57']['if'])

    def test_dependency_only_native_mode_keeps_exact_capped_launch_and_does_not_claim_artifacts(self):
        from unittest.mock import patch
        from tempfile import TemporaryDirectory
        from pathlib import Path
        import json,sys
        from ci_native_desktop_capabilities import main,native
        with TemporaryDirectory() as d:
            root=Path(d);build=root/'build.json';proof=root/'proof.json'
            with patch.object(sys,'argv',['ci_native_desktop_capabilities.py',str(build),str(proof),'--dependencies-only']),                  patch('ci_native_desktop_capabilities.hosted_paths',return_value=({},build,proof)),                  patch('deepthort_local.win_cpu_cap.run_capped',return_value=0) as run:
                with self.assertRaises(SystemExit) as result:main()
                self.assertEqual(result.exception.code,0)
                self.assertIn('--dependencies-only',run.call_args.args[0])
                self.assertTrue(run.call_args.kwargs['fixed_ram_ceiling'])
            record={'source_commit':'a'*40,'source_tree':'b'*40,'setup_sha256':'c'*64}
            with patch('deepthort_local.triad_job.verify_root_cap'),patch('install_desktop_dependencies.install_groups') as install,                  patch('ci_native_desktop_capabilities.verify_dependency_pins',return_value={'pillow':'11.3.0'}),                  patch('ci_native_desktop_capabilities.exercise',side_effect=AssertionError('Unrelated artifact tests repeated')):
                native(record,proof,dependencies_only=True)
                install.assert_called_once()
            result=json.loads(proof.read_text())
            self.assertEqual(result['scope'],'installed-desktop-dependencies-only')
            self.assertEqual(result['regression_tests'],0)
            self.assertFalse(result['artifact_verification_performed']);self.assertFalse(result['whole_release_verified'])

    def test_only_explicit_text_scopes_omit_unrelated_reviewer(self):
        marker={'previous_run':123,'reason':'exact affected text cases','final_release_acceptance':False,
                'selection':{'broker':False,'music_seconds':[],'media_apps':False,'new_capabilities':True}}
        for cases,expected in [(['series'],'writer-planner'),(['translation'],'planner-only'),
                (['translation','series'],'writer-planner'),(['planner_scenarios'],'planner-only'),
                (['planner_scenarios','translation'],'planner-only'),(['planner_scenarios','series'],'writer-planner'),(['series','scene'],'all'),(['search'],'all')]:
            marker['selection']['new_cases']=cases
            self.assertEqual(outputs(choose(marker))['continuation_provision'],expected)
        self.assertEqual(outputs(choose())['continuation_provision'],'all')
        self.assertEqual(outputs(choose(marker,manual=True))['continuation_provision'],'all')

    def test_planner_scenarios_only_skips_unrelated_native_capabilities(self):
        marker={'previous_run':123,'reason':'new installed native planner libraries','final_release_acceptance':False,
                'selection':{'broker':False,'music_seconds':[],'media_apps':False,'new_capabilities':True,'new_cases':['planner_scenarios'],'codec_exports':False}}
        scope=choose(marker)
        self.assertEqual(scope['new_cases'],['planner_scenarios'])
        self.assertEqual(outputs(scope)['continuation_provision'],'planner-only')
        self.assertEqual(outputs(scope)['repair_only'],'true')
        self.assertEqual(outputs(scope)['desktop_deps_only'],'false')
        self.assertEqual(outputs(scope)['godot_only'],'false')
        from pathlib import Path
        workflow=(Path(__file__).resolve().parents[2]/'.github/workflows/cobble-original-focused-capabilities.yml').read_text()
        old=workflow.split('      - name: Check directly affected',1)[1].split('      - name: Check additional Planner',1)[0]
        planner=workflow.split('      - name: Check additional Planner',1)[1].split('      - name: Check only affected standalone app',1)[0]
        self.assertIn("steps.scope.outputs.broker == 'true'",old)
        self.assertIn("contains(fromJSON(steps.scope.outputs.new_cases), 'series')",old)
        self.assertIn("contains(fromJSON(steps.scope.outputs.new_cases), 'translation')",old)
        self.assertIn("contains(fromJSON(steps.scope.outputs.new_cases), 'planner_scenarios')",planner)
        self.assertIn('test_ci_native_planner_scenarios',planner)
        self.assertNotIn('test_canon_series',planner)
        self.assertNotIn('test_instrumental_synthesis',planner)

    def test_empty_unknown_duplicate_or_final_selection_rejected(self):
        marker={'previous_run':123,'reason':'retry','final_release_acceptance':False,
                'selection':{'broker':False,'music_seconds':[],'media_apps':False,'new_capabilities':False}}
        with self.assertRaises(ValueError):choose(marker)
        marker['selection']['music_seconds']=[1200,1200]
        with self.assertRaises(ValueError):choose(marker)
        marker['selection']['music_seconds']=[999]
        with self.assertRaises(ValueError):choose(marker)
        marker['selection']['music_seconds']=[480];marker['final_release_acceptance']=True
        with self.assertRaises(ValueError):choose(marker)
        marker['final_release_acceptance']=False;marker['selection']['media_apps']='false'
        with self.assertRaises(ValueError):choose(marker)

    def test_browser_only_is_explicit_standalone_and_never_full(self):
        marker={'previous_run':123,'reason':'Browser navigation retry','final_release_acceptance':False,
                'selection':{'broker':False,'music_seconds':[],'media_apps':True,'new_capabilities':False,
                             'codec_exports':False,'browser_only':True}}
        self.assertTrue(choose(marker)['browser_only'])
        self.assertEqual(outputs(choose(marker))['browser_only'],'true')
        self.assertFalse(choose(marker,manual=True)['browser_only'])
        self.assertFalse(choose()['browser_only'])
        for key,changed in [('broker',True),('music_seconds',[480]),('new_capabilities',True),
                            ('codec_exports',True),('media_apps',False),('browser_only','true')]:
            with self.subTest(key=key):
                prev=marker['selection'][key];marker['selection'][key]=changed
                with self.assertRaises(ValueError):choose(marker)
                marker['selection'][key]=prev

    def test_player_only_is_explicit_standalone_and_never_full(self):
        marker={'previous_run':123,'reason':'Player behavior retry','final_release_acceptance':False,
                'selection':{'broker':False,'music_seconds':[],'media_apps':True,'new_capabilities':False,
                             'codec_exports':False,'browser_only':False,'player_only':True}}
        self.assertTrue(choose(marker)['player_only'])
        self.assertEqual(outputs(choose(marker))['player_only'],'true')
        self.assertFalse(choose(marker,manual=True)['player_only'])
        self.assertFalse(choose()['player_only'])
        for key,changed in [('broker',True),('music_seconds',[480]),('new_capabilities',True),
                            ('codec_exports',True),('media_apps',False),('player_only','true'),('browser_only',True)]:
            with self.subTest(key=key):
                prev=marker['selection'][key];marker['selection'][key]=changed
                with self.assertRaises(ValueError):choose(marker)
                marker['selection'][key]=prev
