"""Regression coverage for exact-diff verification routing."""
import unittest
from unittest.mock import patch
from pathlib import Path
import ci_scope as scope


class VerificationScopeTests(unittest.TestCase):
    def test_unattended_policy_and_regression_are_selected(self):
        module=scope.ROOT+'deepthort_local/unattended_work.py'
        mode,tests=scope.select([module])
        self.assertEqual(mode,'focused')
        self.assertEqual(set(tests),scope.UNATTENDED_TESTS)
        self.assertEqual(scope.select([scope.ROOT+'tests/test_unattended_long_video.py']),
                         ('focused',['test_unattended_long_video.py']))

    def test_cobble_branding_scope_is_exact(self):
        old="self.title('DeepThorTriad — Local intelligent workspace')"
        new="self.title('Cobble — Local intelligent workspace')"
        self.assertTrue(scope.desktop_branding_match(old,new))
        self.assertFalse(scope.desktop_branding_match(old,new+'\nOTHER=1'))
        self.assertFalse(scope.desktop_branding_match(old,new.replace('Cobble','Other')))
        self.assertFalse(scope.desktop_branding_match(new,new))
        path=scope.ROOT+'desktop_app.py'
        self.assertEqual(scope.select([path],desktop_branding=True),('focused',sorted(scope.BRANDING_TESTS)))
        self.assertEqual(scope.select([path]),('full',[]))

    def test_memory_core_probe_scope_includes_worker_and_governed_recall(self):
        path=scope.ROOT+'deepthort_local/memory_core_probe.py'
        mode,tests=scope.select([path])
        self.assertEqual(mode,'focused')
        self.assertEqual(set(tests),{'test_memory_core_v35.py','test_live_memory_v22.py',
                                    'test_triad_resident.py','test_latest_acceptance_v53.py'})

    def test_render_probe_scope_is_focused(self):
        self.assertEqual(scope.select([scope.ROOT+'deepthort_local/render_probe.py']),
                         ('focused',sorted(scope.MAPPING[scope.ROOT+'deepthort_local/video_render.py'])))

    def test_media_admission_scope_is_focused(self):
        paths=[scope.ROOT+'deepthort_local/'+name+'.py' for name in
               ('video_render','video_visuals','local_speech','video_production')]
        mode,tests=scope.select(paths)
        self.assertEqual(mode,'focused')
        self.assertTrue({'test_video_render_v30.py','test_video_visuals_v29.py',
                         'test_local_speech_v28.py','test_chat_action_router.py',
                         'test_unattended_long_video.py'}<=set(tests))
        self.assertNotIn('test_interface_acceptance.py',tests)

    def test_new_media_repairs_select_affected_suites_only(self):
        for module,expected in (('video_timing_repair','test_video_timing_repair.py'),
                                ('music_structure_audit','test_music_structure_audit.py'),
                                ('media_exports','test_media_exports.py'),
                                ('lyric_singing','test_lyric_singing.py'),
                                ('long_music','test_long_music.py')):
            mode,tests=scope.select([scope.ROOT+'deepthort_local/'+module+'.py'])
            self.assertEqual(mode,'focused')
            self.assertIn(expected,tests)
            self.assertNotIn('test_interface_acceptance.py',tests)

    def test_graph_receipt_only_scope(self):
        path=scope.ROOT+'deepthort_local/conversation_workflow.py'
        self.assertEqual(scope.select([path]),('full',[]))
        self.assertEqual(scope.select([path],graph_receipt=True),('focused',sorted({
            'test_conversation_workflow.py','test_chat_agent.py','test_chat_action_router.py','test_knowledge_graph_ability.py','test_api_testing_ability.py','test_scientific_computing_ability.py'})))
        raw="def observed_typed_artifact(state_root,action):\n    return {}\n\ndef unrelated():\n    return 1\n"
        signature=scope.function_signature(raw,{'observed_typed_artifact'})
        self.assertEqual(signature,scope.function_signature(raw.replace('return {}','return None'),{'observed_typed_artifact'}))
        self.assertNotEqual(signature,scope.function_signature(raw.replace('return 1','return 2'),{'observed_typed_artifact'}))

    def test_startup_reconciliation_scope_is_exact(self):
        path=scope.ROOT+'desktop_app.py'
        source=(Path(__file__).resolve().parents[1]/'desktop_app.py').read_text('utf-8')
        signature=scope.desktop_startup_reconciliation_signature(source)
        self.assertIsNotNone(signature)
        self.assertEqual(scope.select([path],desktop_startup_reconciliation=True),
                         ('focused',sorted(scope.STARTUP_RECONCILIATION_TESTS)))
        self.assertNotEqual(signature,scope.desktop_startup_reconciliation_signature(source+chr(10)+'UNRELATED=1'+chr(10)))
        current="                recovered_build=resume_interrupted(self.jobs,self.graphs,self.checkpoints,self.cycles,\n                    STATE/'project-grants',enabled=True,can_complete=lambda job:\n                    self._queue_view().allowed(job) and not self._superseded_build(job))"
        prior="                recovered_build=resume_interrupted(self.jobs,self.graphs,self.checkpoints,self.cycles,\n                    STATE/'project-grants',enabled=True)"
        if current in source:
            self.assertEqual(signature,scope.desktop_startup_reconciliation_signature(source.replace(current,prior,1)))
            self.assertIsNone(scope.desktop_startup_reconciliation_signature(source.replace(current,current.replace('not self._superseded_build(job)','True'),1)))

    def test_project_grant_lifetime_verification_is_component_scoped(self):
        path=scope.ROOT+'deepthort_local/project_authority.py'
        mode,tests=scope.select([path])
        self.assertEqual(mode,'focused')
        self.assertIn('test_project_authority_v40.py',tests)
        self.assertIn('test_interrupted_build_v61.py',tests)
        self.assertNotIn('test_interface_acceptance.py',tests)
        self.assertNotIn('test_interface_acceptance.py',scope.QUEUE_PAUSE_TESTS)
        self.assertIn('test_queue_auto_dispatch.py',scope.QUEUE_PAUSE_TESTS)

    def test_persistent_queue_pause_scope_preserves_dispatch(self):
        path=scope.ROOT+'desktop_app.py'
        source=(Path(__file__).resolve().parents[1]/'desktop_app.py').read_text('utf-8')
        signature=scope.desktop_queue_pause_signature(source)
        self.assertIsNotNone(signature)
        self.assertEqual(scope.select([path],desktop_queue_pause=True),
                         ('focused',sorted(scope.QUEUE_PAUSE_TESTS)))
        self.assertEqual(scope.select([path]),('full',[]))
        self.assertNotEqual(signature,scope.desktop_queue_pause_signature(source+chr(10)+'UNRELATED=1'+chr(10)))

    def test_due_admission_only_is_focused(self):
        path=scope.ROOT+'desktop_app.py'
        source=(Path(__file__).resolve().parents[1]/'desktop_app.py').read_text('utf-8')
        original=scope.desktop_schedule_signature(source)
        self.assertIsNotNone(original)
        changed=source.replace('self._last_schedule_check=now\n','self._last_schedule_check=now\n                    pass\n',1)
        self.assertNotEqual(source,changed)
        self.assertEqual(original,scope.desktop_schedule_signature(changed))
        self.assertNotEqual(original,scope.desktop_schedule_signature(changed+'\nUNRELATED=1\n'))
        self.assertEqual(scope.select([path],desktop_schedule=True),
                         ('focused',sorted(scope.SCHEDULE_DISPATCH_TESTS)))
        self.assertEqual(scope.select([path]),('full',[]))

    def test_documentation_only_needs_no_runtime_tests(self):
        self.assertEqual(scope.select([scope.ROOT+'RESTRICTION_REMOVAL_PROGRESS.md']),('docs',[]))
        self.assertEqual(scope.select([scope.ROOT+'NECESSARY_REGISTER.md',
                                      scope.ROOT+'WORKFLOW_DOCTRINE.md']),('docs',[]))

    def test_launcher_and_unattended_guide_use_focused_native_checks(self):
        launcher=scope.ROOT+'desktop_launcher.py'
        guide=scope.ROOT+'UNATTENDED_OPERATION.md'
        self.assertEqual(scope.select([guide]),('docs',[]))
        mode,tests=scope.select([launcher,guide,scope.ROOT+'ci_scope.py',
                                 scope.ROOT+'tests/test_no_console.py'])
        self.assertEqual(mode,'focused')
        self.assertTrue({'test_no_console.py','test_shared_cap_35.py','test_chat_startup.py',
                         'test_queue_auto_dispatch.py','test_ci_scope.py'}<=set(tests))
        self.assertEqual(scope.select([launcher,guide,scope.ROOT+'triad_server.py']),('full',[]))

    def test_source_generation_runs_only_its_regressions(self):
        mode,tests=scope.select([scope.ROOT+'deepthort_local/staged_source.py',
                                 scope.ROOT+'RESTRICTION_REMOVAL_PROGRESS.md'])
        self.assertEqual(mode,'focused')
        self.assertEqual(set(tests),{'test_staged_source_v61.py','test_structured_source_v61.py','test_new_source_units_v61.py'})

    def test_changed_regression_only(self):
        self.assertEqual(scope.select([scope.ROOT+'tests/test_staged_source_v61.py']),
                         ('focused',['test_staged_source_v61.py']))

    def test_mixed_known_components_union_their_suites(self):
        a=scope.ROOT+'deepthort_local/staged_source.py'
        b=scope.ROOT+'deepthort_local/response_continuation.py'
        mode,tests=scope.select([a,b])
        self.assertEqual(mode,'focused')
        self.assertEqual(set(tests),set(scope.select([a])[1])|set(scope.select([b])[1]))

    def test_isolated_chat_capability_changes_have_focused_verification(self):
        paths=[scope.ROOT+'deepthort_local/chat_action_router.py',
               scope.ROOT+'deepthort_local/chat_capabilities.py']
        mode,tests=scope.select(paths)
        self.assertEqual(mode,'focused')
        self.assertTrue({'test_chat_action_router.py','test_chat_capabilities.py',
                         'test_chat_agent.py','test_response_continuation.py'}<=set(tests))
        self.assertNotIn('test_git_commit_ability.py',tests)
        self.assertNotIn('test_worktree_batch_ability.py',tests)

    def test_mathematics_description_and_alias_only_scope(self):
        import json
        root=Path(__file__).resolve().parents[1]
        source=(root/'deepthort_local/chat_action_router.py').read_text('utf-8')
        before=scope.mathematics_description_signature(source)
        self.assertIsNotNone(before)
        changed=source.replace('pyAgrum bayesian_query','Bayesian inference',1)
        self.assertNotEqual(source,changed)
        self.assertEqual(scope.mathematics_description_signature(changed),before)
        self.assertNotEqual(scope.mathematics_description_signature(changed+'\nUNRELATED=1\n'),before)
        self.assertNotEqual(scope.mathematics_description_signature(source.replace("if module=='knowledge_graph':","if module=='other':",1)),before)
        raw=(root/'deepthort_local/chat_actions.json').read_text('utf-8')
        original=scope.mathematics_alias_signature(raw)
        data=json.loads(raw)
        row=next(r for r in data if r['id']=='tool.mathematics')
        row['aliases'].append('test math alias')
        self.assertEqual(scope.mathematics_alias_signature(json.dumps(data)),original)
        row['method']='other'
        self.assertNotEqual(scope.mathematics_alias_signature(json.dumps(data)),original)
        paths=[scope.TYPED_PREPARATION_PATH,scope.CHAT_ACTION_REGISTRY]
        with patch.object(scope,'mathematics_route_only',return_value=True):
            mode,tests=scope.select_diff('base','head',paths=paths)
        self.assertEqual(mode,'focused')
        self.assertEqual(set(tests),scope.MATHEMATICS_ROUTE_TESTS)
        self.assertNotIn('test_video_render_v30.py',tests)
        self.assertIn('test_video_render_v30.py',scope.select(paths)[1])
        self.assertIn('test_video_render_v30.py',scope.select(paths+[scope.ROOT+'deepthort_local/video_production.py'],mathematics_routes=paths)[1])

    def test_typed_preparation_scope_uses_exact_function_diff(self):
        path=scope.TYPED_PREPARATION_PATH
        source=(Path(__file__).resolve().parents[1]/'deepthort_local/chat_action_router.py').read_text(encoding='utf-8')
        signature=scope.typed_preparation_signature(source)
        self.assertIsNotNone(signature)
        local=source.replace("    raw=request_text(original)\n    if raw.startswith('/action '):return False",
                             "    raw=request_text(original)\n    if raw.startswith('/action '):return True",1)
        self.assertNotEqual(local,source)
        self.assertEqual(scope.typed_preparation_signature(local),signature)
        self.assertNotEqual(scope.typed_preparation_signature(local+"\nUNRELATED=1\n"),signature)
        self.assertIsNone(scope.typed_preparation_signature('pass'))
        self.assertIn('test_video_render_v30.py',scope.select([path])[1])
        with patch.object(scope,'changed_paths',return_value=[path]), \
             patch.object(scope,'typed_preparation_only',return_value=True):
            mode,tests=scope.select_diff('base','head')
        self.assertEqual(mode,'focused')
        self.assertEqual(set(tests),scope.TYPED_PREPARATION_TESTS)
        self.assertNotIn('test_video_render_v30.py',tests)
        for name in tests:self.assertTrue((Path(__file__).parent/name).is_file(),name)
        # Unknown/shared edits and genuine video changes retain their gates.
        self.assertEqual(scope.select([path,scope.ROOT+'deepthort_local/client.py'],typed_preparation=True),('full',[]))
        self.assertIn('test_video_render_v30.py',scope.select([path,scope.ROOT+'deepthort_local/video_production.py'],typed_preparation=True)[1])

    def test_intelligence_scope_keeps_native_smoke_and_skips_unrelated_application_tests(self):
        paths=[scope.ROOT+x for x in ('requirements-intelligence.txt','intelligence_library_probe.py',
            'deepthort_local/intelligence_plugins.py','deepthort_local/intelligence_runtime.py',
            'deepthort_local/intelligence_vocabulary.py','deepthort_local/chat_action_router.py',
            'deepthort_local/multimedia_profile.py','tests/test_multimedia_install.py',
            'tests/test_chat_action_router.py','NECESSARY_PROGRESS.md')]
        mode,tests=scope.select(paths,chat_discovery=True,install_plan=True)
        self.assertEqual(mode,'focused')
        self.assertTrue(scope.INTELLIGENCE_TESTS<=set(tests))
        self.assertTrue(scope.intelligence_required(paths))
        for name in ('test_video_render_v30.py','test_interface_acceptance.py',
                     'test_git_commit_ability.py','test_worktree_batch_ability.py'):
            self.assertNotIn(name,tests)
        self.assertFalse(scope.intelligence_required([scope.ROOT+'NECESSARY_PROGRESS.md']))
        self.assertTrue(scope.intelligence_required(['.github/workflows/deepthort-triad.yml']))
        self.assertEqual(scope.select(paths+[scope.ROOT+'triad_openvino_worker.py'],
                         chat_discovery=True,install_plan=True),('full',[]))

    def test_generated_api_scope_is_focused(self):
        paths=[scope.ROOT+x for x in ('deepthort_local/api_contract.py',
            'deepthort_local/api_testing.py','deepthort_local/intelligence_api_contract.py',
            'deepthort_local/intelligence_runtime.py','deepthort_local/intelligence_mode_identity.py',
            'deepthort_local/intelligence_mode_receipts.py','deepthort_local/intelligence_mode_fixtures.py',
            'deepthort_local/conversation_workflow.py','deepthort_local/chat_action_router.py',
            'tests/test_api_contract_ability.py','tests/test_api_testing_ability.py',
            'intelligence_library_probe.py','ci_independent_runtime.py','ci_scope.py','tests/test_ci_scope.py')]
        mode,tests=scope.select(paths,graph_receipt=True)
        self.assertEqual(mode,'focused')
        self.assertTrue({'test_api_contract_ability.py','test_api_testing_ability.py',
                         'test_intelligence_mode_fixtures.py'}<=set(tests))
        self.assertTrue(scope.intelligence_required(paths))
        self.assertNotIn('test_git_commit_ability.py',tests)

    def test_project_property_test_scope_is_focused(self):
        paths=[scope.ROOT+x for x in ('deepthort_local/behavior_tests.py',
            'tests/test_behavior_tests_v61.py','install_desktop_dependencies.py',
            'tests/test_dependency_install.py','intelligence_library_probe.py','ci_scope.py','tests/test_ci_scope.py')]
        mode,tests=scope.select(paths)
        self.assertEqual(mode,'focused')
        self.assertTrue({'test_behavior_tests_v61.py','test_test_execution_trace_v61.py',
                         'test_dependency_install.py'}<=set(tests))
        self.assertTrue(scope.intelligence_required(paths))
        self.assertNotIn('test_git_commit_ability.py',tests)

    def test_project_coverage_runner_scope_is_focused(self):
        paths=[scope.ROOT+'deepthort_local/integration_suite.py']
        self.assertEqual(scope.select(paths),('focused',sorted({
            'test_integration_suite_ability.py','test_test_coverage_ability.py','test_performance_profile_ability.py'})))
        paths += [scope.ROOT+'tests/test_test_coverage_ability.py',scope.ROOT+'desktop_app.py',
                  scope.ROOT+'install_desktop_dependencies.py',scope.ROOT+'intelligence_library_probe.py',
                  scope.ROOT+'tests/test_dependency_install.py',scope.ROOT+'tests/test_ci_scope.py',scope.ROOT+'ci_scope.py']
        mode,tests=scope.select(paths,desktop_dependencies=True)
        self.assertEqual(mode,'focused')
        self.assertTrue({'test_test_coverage_ability.py','test_integration_suite_ability.py',
                         'test_performance_profile_ability.py','test_dependency_install.py'}<=set(tests))
        self.assertNotIn('test_git_commit_ability.py',tests)
        self.assertTrue(scope.intelligence_required(paths))

    def test_installed_integrity_scope_is_focused_and_native(self):
        paths=[scope.ROOT+x for x in ('ci_installed_integrity.py',
            'deepthort_local/intelligence_installed_integrity.py',
            'tests/test_intelligence_installed_integrity.py')]
        mode,tests=scope.select(paths)
        self.assertEqual(mode,'focused')
        self.assertEqual(set(tests),{'test_ci_scope.py','test_intelligence_installed_integrity.py'})
        self.assertTrue(scope.intelligence_required(paths))

    def test_runtime_install_scope_requires_exact_function_boundary(self):
        paths=[scope.RUNTIME_INSTALL_PATH]
        self.assertEqual(scope.select(paths),('full',[]))
        self.assertEqual(scope.select(paths,runtime_install=True),
                         ('focused',sorted(scope.RUNTIME_INSTALL_TESTS)))
        self.assertTrue(scope.intelligence_required(paths))
        # Include actual changed test files as well as the implementation.
        # Otherwise an unregistered runtime test silently triggers full CI.
        changed=paths+[scope.ROOT+'tests/'+name for name in scope.RUNTIME_INSTALL_TESTS]
        self.assertEqual(scope.select(changed,runtime_install=True),
                         ('focused',sorted(scope.RUNTIME_INSTALL_TESTS)))
        self.assertEqual(scope.select(changed),('full',[]))
        source=(Path(__file__).resolve().parents[2]/scope.RUNTIME_INSTALL_PATH).read_text('utf-8')
        signature=scope.function_signature(source,{'install_runtime'})
        self.assertIsNotNone(signature)
        self.assertNotEqual(scope.function_signature(source+'\nUNRELATED=1\n',{'install_runtime'}),signature)

    def test_grammar_scope_keeps_native_execution_and_host_math_checks(self):
        paths=[scope.ROOT+'deepthort_local/intelligence_grammar.py',
               scope.ROOT+'deepthort_local/mathematics.py']
        mode,tests=scope.select(paths)
        self.assertEqual(mode,'focused')
        self.assertEqual(set(tests),{'test_mathematics_ability.py','test_chat_action_router.py'})
        self.assertTrue(scope.intelligence_required(paths))

    def test_evaluation_only_runs_its_own_tests(self):
        paths=[scope.ROOT+'deepthort_local/intelligence_evaluation.py',
               scope.ROOT+'tests/test_intelligence_evaluation_ability.py']
        self.assertEqual(scope.select(paths),('focused',['test_intelligence_evaluation_ability.py']))
        self.assertTrue(scope.intelligence_required(paths))

    def test_discovery_and_installer_scope_requires_exact_function_boundary(self):
        for path,names in ((scope.TYPED_PREPARATION_PATH,{'candidates'}),
                           (scope.INSTALL_PLAN_PATH,{'install_plan'})):
            source=(Path(__file__).resolve().parents[2]/path).read_text(encoding='utf-8')
            signature=scope.function_signature(source,names)
            self.assertIsNotNone(signature)
            self.assertNotEqual(scope.function_signature(source+'\nUNRELATED=1\n',names),signature)
            self.assertIsNone(scope.function_signature('pass',names))
        self.assertEqual(scope.select([scope.INSTALL_PLAN_PATH]),('full',[]))
        self.assertIn('test_video_render_v30.py',scope.select([scope.TYPED_PREPARATION_PATH])[1])

    def test_native_package_gate_is_independent_of_full_mode(self):
        workflow=(Path(__file__).resolve().parents[2]/'.github/workflows/deepthort-triad.yml').read_text(encoding='utf-8')
        self.assertIn('intelligence: ${{ steps.detect.outputs.intelligence }}',workflow)
        self.assertIn("Verify changed pinned intelligence libraries with real Windows package execution\n        if: needs.scope.outputs.intelligence == 'true'",workflow)
        self.assertIn("Install pinned native runtime in isolated venv\n        if: needs.scope.outputs.mode == 'full' || needs.scope.outputs.intelligence == 'true'",workflow)
        self.assertIn('--require-hashes --no-deps',workflow)
        self.assertIn('intelligence_library_probe.py --smoke',workflow)

    def test_gui_only_and_mixed_gui_changes(self):
        gui=scope.ROOT+'deepthort_local/ui_help.py'
        self.assertEqual(scope.select([gui]),('gui',[]))
        mode,tests=scope.select([gui,scope.ROOT+'deepthort_local/staged_source.py'])
        self.assertEqual(mode,'focused')
        self.assertIn('test_interface_acceptance.py',tests)
        self.assertIn('test_lattice_ui.py',tests)

    def test_unclassified_and_shared_changes_fail_closed(self):
        for path in ('desktop_app.py','triad_openvino_worker.py','deepthort_local/client.py','requirements-documents.txt','tests/fixtures/new.json'):
            self.assertEqual(scope.select([scope.ROOT+path]),('full',[]))
        self.assertEqual(scope.detect('', 'head'),'full')
        self.assertEqual(scope.select([]),('full',[]))

    def test_desktop_planning_scope_preserves_unrelated_content(self):
        source=(Path(__file__).resolve().parents[1]/'desktop_app.py').read_text(encoding='utf-8')
        signature=scope.desktop_planning_signature(source)
        self.assertIsNotNone(signature)
        anchor="                    request['mode']=='chat' and attachment_question)\n"
        self.assertEqual(source.count(anchor),1)
        local=source.replace(anchor,anchor+"                # scoped planning edit\n",1)
        self.assertNotEqual(local,source)
        self.assertEqual(scope.desktop_planning_signature(local),signature)
        # New attachment routing and output provenance are not planning-only.
        self.assertIsNone(scope.desktop_planning_signature(source.replace(anchor,anchor.replace('attachment_question','False'),1)))
        per_source="if pictures:answer=attachment_reply_with_provenance(answer)"
        self.assertEqual(source.count(per_source),1)
        self.assertNotEqual(scope.desktop_planning_signature(source.replace(per_source,"if pictures:answer=str(answer)",1)),signature)
        original="                    answer=attachment_reply_with_provenance(answer)"
        self.assertGreaterEqual(source.count(original),1)
        self.assertNotEqual(scope.desktop_planning_signature(source.replace(original,"                    answer=str(answer)",1)),signature)
        self.assertNotEqual(scope.desktop_planning_signature(local+'\n# unrelated edit\n'),signature)
        self.assertIsNone(scope.desktop_planning_signature('unknown desktop layout'))
        self.assertEqual(scope.select([scope.ROOT+'desktop_app.py']),('full',[]))
        with patch.object(scope,'changed_paths',return_value=[scope.ROOT+'desktop_app.py']), \
             patch.object(scope,'desktop_planning_only',return_value=True):
            mode,tests=scope.select_diff('base','head')
        self.assertEqual(mode,'focused')
        self.assertEqual(set(tests),scope.DESKTOP_PLANNING_TESTS)
        for name in tests:self.assertTrue((Path(__file__).parent/name).is_file(),name)

    def test_roadmap_recipe_authority_scope(self):
        paths=[scope.ROOT+'desktop_app.py',scope.ROOT+'deepthort_local/roadmap_recipe_authority.py']
        with patch.object(scope,'changed_paths',return_value=paths), \
             patch.object(scope,'desktop_roadmap_authority_only',return_value=True):
            mode,tests=scope.select_diff('base','head')
        self.assertEqual(mode,'focused')
        self.assertEqual(set(tests),scope.ROADMAP_AUTHORITY_TESTS)
        self.assertNotIn('test_video_render_v30.py',tests)

    def test_complete_project_scope_does_not_repeat_video_or_unrelated_suites(self):
        paths=[scope.ROOT+'desktop_app.py',scope.ROOT+'deepthort_local/production_intent.py']
        with patch.object(scope,'changed_paths',return_value=paths), \
             patch.object(scope,'desktop_production_only',return_value=True):
            mode,tests=scope.select_diff('base','head')
        self.assertEqual(mode,'focused')
        self.assertEqual(set(tests),scope.PRODUCTION_TESTS)
        self.assertNotIn('test_video_render_v30.py',tests)
        source=(Path(__file__).resolve().parents[1]/'desktop_app.py').read_text(encoding='utf-8')
        signature=scope.desktop_production_signature(source)
        self.assertIsNotNone(signature)
        self.assertNotEqual(scope.desktop_production_signature(source+'\n# unrelated\n'),signature)
        # The known media routing anchor is not erased by the production-only
        # signature. Changing it must not silently count as a narrow plan edit.
        if 'or long_music_request else resolve(prompt)' in source:
            changed=source.replace('or long_music_request else resolve(prompt)','else resolve(prompt)',1)
            self.assertNotEqual(scope.desktop_production_signature(changed),signature)

    def test_latest_test_scope_only_covers_the_known_method(self):
        source=(Path(__file__).resolve().parents[1]/'desktop_app.py').read_text(encoding='utf-8')
        signature=scope.diagnostic_signature(scope.desktop_planning_signature(source))
        self.assertIsNotNone(signature)
        local=source.replace('    def _run_latest_test(self):\n','    def _run_latest_test(self):\n        # diagnostic fixture\n',1)
        self.assertEqual(scope.diagnostic_signature(scope.desktop_planning_signature(local)),signature)
        self.assertNotEqual(scope.diagnostic_signature(scope.desktop_planning_signature(local+'\n# unrelated\n')),signature)
        mode,tests=scope.select([scope.ROOT+'LATEST_TEST.json'])
        self.assertEqual(mode,'focused')
        self.assertEqual(set(tests),scope.OPERATIONAL_TESTS)
        for name in tests:self.assertTrue((Path(__file__).parent/name).is_file(),name)

    def test_git_diff_compares_base_to_actual_tested_tree(self):
        with patch.object(scope.subprocess,'check_output',return_value=b'DeepThorT-Triad/RESTRICTION_REMOVAL_PROGRESS.md\0') as call:
            self.assertEqual(scope.detect('base','tested-merge'),'docs')
        self.assertEqual(call.call_args.args[0],['git','diff','--no-renames','--name-only','-z','base','tested-merge','--'])

    def test_ci_routing_and_manifest_are_valid(self):
        mode,tests=scope.select(['.github/workflows/deepthort-triad.yml',scope.ROOT+'ci_scope.py'])
        self.assertEqual(mode,'focused')
        self.assertEqual(set(tests),scope.CI_TESTS)
        for name in scope.KNOWN_TESTS|scope.CI_TESTS:
            self.assertTrue((Path(__file__).parent/name).is_file(),name)

    def test_dependency_install_scope_preserves_unrelated_desktop(self):
        source=(Path(__file__).resolve().parents[1]/'desktop_app.py').read_text('utf-8')
        signature=scope.desktop_dependency_signature(source)
        self.assertIsNotNone(signature)
        self.assertNotEqual(signature,scope.desktop_dependency_signature(source+'\nUNRELATED=1\n'))
        paths=[scope.ROOT+'desktop_app.py',scope.ROOT+'deepthort_local/dependency_install.py']
        with patch.object(scope,'desktop_dependency_only',return_value=True):
            mode,tests=scope.select_diff('base','head',paths=paths)
        self.assertEqual(mode,'focused')
        self.assertEqual(set(tests),scope.DEPENDENCY_TESTS)
        self.assertNotIn('test_video_render_v30.py',tests)
        self.assertEqual(scope.select([scope.ROOT+'tests/test_dependency_install.py']),
                         ('focused',['test_dependency_install.py']))
        self.assertEqual(scope.select([scope.ROOT+'tests/test_interface_acceptance.py']),
                         ('focused',['test_interface_acceptance.py']))
        self.assertEqual(scope.select([scope.ROOT+'tests/test_unmapped_desktop.py']),('full',[]))

    def test_runner_invokes_only_explicit_selected_suites(self):
        with patch.object(scope.subprocess,'run') as run:
            scope.run_focused(['test_staged_source_v61.py'])
        self.assertEqual(run.call_count,1)
        self.assertEqual(run.call_args.args[0][-2:],['test_staged_source_v61.py','-v'])
        self.assertTrue(run.call_args.kwargs['check'])

    def test_runner_refuses_empty_or_invalid_selection(self):
        for tests in ([],['../outside.py'],['test_missing_scope_fixture.py']):
            with self.assertRaises(ValueError):scope.run_focused(tests)


    def test_broker_lifetime_scope_requires_exact_main_boundary(self):
        paths=[scope.BROKER_LIFETIME_PATH,scope.ROOT+'tests/test_triad_resident.py']
        self.assertEqual(scope.select(paths),('full',[]))
        self.assertEqual(scope.select(paths,broker_lifetime=True),
                         ('focused',sorted(scope.BROKER_LIFETIME_TESTS)))
        source=(Path(__file__).resolve().parents[2]/scope.BROKER_LIFETIME_PATH).read_text('utf-8')
        signature=scope.function_signature(source,{'main'})
        self.assertIsNotNone(signature)
        self.assertNotEqual(scope.function_signature(source+'\nUNRELATED=1\n',{'main'}),signature)


    def test_client_retry_scope_preserves_payload_and_other_code(self):
        path=scope.CLIENT_RETRY_PATH
        self.assertEqual(scope.select([path]),('full',[]))
        self.assertEqual(scope.select([path],client_retry=True),
                         ('focused',sorted(scope.CLIENT_RETRY_TESTS)))
        source=(Path(__file__).resolve().parents[2]/path).read_text('utf-8')
        signature=scope.client_retry_signature(source)
        self.assertIsNotNone(signature)
        self.assertEqual(signature,scope.client_retry_signature(source.replace(
            '            delays=(5,15,30)','            delays=(10,20,30)')))
        self.assertNotEqual(signature,scope.client_retry_signature(source.replace(
            '            payload=json.dumps(body).encode','            payload=json.dumps(dict(body)).encode')))
        self.assertNotEqual(signature,scope.client_retry_signature(source+chr(10)+'UNRELATED=1'+chr(10)))

    def test_native_startup_scope_preserves_other_broker_methods(self):
        source=(Path(__file__).resolve().parents[2]/scope.BROKER_LIFETIME_PATH).read_text('utf-8')
        signature=scope.broker_waiter_signature(source)
        self.assertIsNotNone(signature)
        altered=source.replace('selected=profile(role) if instance is not None else self.cache_profiles.get(role,profile(role))',
                               'selected=profile(role)')
        self.assertNotEqual(source,altered)
        self.assertEqual(signature,scope.broker_waiter_signature(altered))
        altered=source.replace("self.stage=message;print(message,flush=True)","self.stage=message")
        self.assertNotEqual(source,altered)
        self.assertNotEqual(signature,scope.broker_waiter_signature(altered))

    def test_disconnected_waiter_scope_has_exact_boundary(self):
        paths=[scope.BROKER_LIFETIME_PATH,scope.ROOT+'deepthort_local/role_inbox.py',
               scope.ROOT+'tests/test_triad_inference_recovery.py']
        self.assertEqual(scope.select(paths),('full',[]))
        self.assertEqual(scope.select(paths,broker_lifetime=True),
                         ('focused',sorted(scope.BROKER_LIFETIME_TESTS)))
        source=(Path(__file__).resolve().parents[2]/scope.BROKER_LIFETIME_PATH).read_text('utf-8')
        signature=scope.broker_waiter_signature(source)
        self.assertIsNotNone(signature)
        self.assertNotEqual(scope.broker_waiter_signature(source+'\nUNRELATED=1\n'),signature)
        altered=source.replace('    def _infer(self,role,messages,tokens,*,memory_lane=None,memory_final_retry=False):',
                               '    def _infer(self,role,messages,tokens,*,memory_lane=None,memory_final_retry=False,extra=None):')
        self.assertNotEqual(source,altered)
        self.assertNotEqual(scope.broker_waiter_signature(altered),signature)

    def test_memory_scaling_diagnostic_scope(self):
        paths=[scope.ROOT+'deepthort_local/memory_instance_probe.py',scope.ROOT+'tests/test_memory_instance_probe.py']
        self.assertEqual(scope.select(paths),('focused',sorted({'test_memory_instance_probe.py','test_triad_native_memory.py','test_triad_resident.py'})))


    def test_creative_lifetime_scope_requires_both_exact_boundaries(self):
        paths=list(scope.CREATIVE_LIFETIME_PATHS)
        self.assertEqual(scope.select(paths),('full',[]))
        self.assertEqual(scope.select(paths,creative_lifetime=paths[:1]),('full',[]))
        self.assertEqual(scope.select(paths,creative_lifetime=paths),('focused',sorted(scope.CREATIVE_LIFETIME_TESTS)))
        for path,names in scope.CREATIVE_LIFETIME_PATHS.items():
            source=(Path(__file__).resolve().parents[2]/path).read_text('utf-8')
            signature=scope.function_signature(source,names)
            self.assertIsNotNone(signature)
            self.assertNotEqual(scope.function_signature(source+'\nUNRELATED=1\n',names),signature)


    def test_text_runtime_lease_scope_requires_exact_main_boundary(self):
        paths=[scope.TEXT_LIFETIME_PATH,scope.ROOT+'tests/test_triad_native_memory.py']
        self.assertEqual(scope.select(paths),('full',[]))
        self.assertEqual(scope.select(paths,text_lifetime=True),('focused',sorted(scope.TEXT_LIFETIME_TESTS)))
        source=(Path(__file__).resolve().parents[2]/scope.TEXT_LIFETIME_PATH).read_text('utf-8')
        signature=scope.function_signature(source,{'main'})
        self.assertIsNotNone(signature)
        self.assertNotEqual(scope.function_signature(source+'\nUNRELATED=1\n',{'main'}),signature)


    def test_standalone_preflight_scope_requires_exact_inner_boundary(self):
        paths=[scope.PREFLIGHT_LIFETIME_PATH,scope.ROOT+'tests/test_triad_native_memory.py']
        self.assertEqual(scope.select(paths),('full',[]))
        self.assertEqual(scope.select(paths,preflight_lifetime=True),('focused',sorted(scope.PREFLIGHT_LIFETIME_TESTS)))
        source=(Path(__file__).resolve().parents[2]/scope.PREFLIGHT_LIFETIME_PATH).read_text('utf-8')
        signature=scope.function_signature(source,{'inner'})
        self.assertIsNotNone(signature)
        self.assertNotEqual(scope.function_signature(source+'\nUNRELATED=1\n',{'inner'}),signature)


    def test_model_smoke_scope_requires_exact_main_boundary(self):
        paths=[scope.RUNTIME_INSTALL_PATH,scope.ROOT+'tests/test_triad_install_quality.py']
        self.assertEqual(scope.select(paths),('full',[]))
        self.assertEqual(scope.select(paths,model_smoke=True),('focused',sorted(scope.MODEL_SMOKE_TESTS)))
        self.assertTrue(scope.intelligence_required(paths))
        source=(Path(__file__).resolve().parents[2]/scope.RUNTIME_INSTALL_PATH).read_text('utf-8')
        signature=scope.function_signature(source,{'main'})
        self.assertIsNotNone(signature)
        self.assertNotEqual(scope.function_signature(source+'\nUNRELATED=1\n',{'main'}),signature)


    def test_pyagrum_record_comparison_scope(self):
        paths=[scope.ROOT+'ci_pyagrum_record.py',scope.ROOT+'tests/test_ci_pyagrum_record.py']
        self.assertEqual(scope.select(paths),('focused',['test_ci_pyagrum_record.py','test_intelligence_installed_integrity.py']))
        self.assertTrue(scope.intelligence_required(paths))


    def test_child_cleanup_scope_requires_exact_child_server_boundary(self):
        paths=[scope.CHILD_CLEANUP_PATH,scope.ROOT+'tests/test_shared_cap_35.py']
        self.assertEqual(scope.select(paths),('full',[]))
        self.assertEqual(scope.select(paths,child_cleanup=True),('focused',sorted(scope.CHILD_CLEANUP_TESTS)))
        source=(Path(__file__).resolve().parents[2]/scope.CHILD_CLEANUP_PATH).read_text('utf-8')
        signature=scope.function_signature(source,{'child_server'})
        self.assertIsNotNone(signature)
        self.assertNotEqual(scope.function_signature(source+'\nUNRELATED=1\n',{'child_server'}),signature)


    def test_smoke_generation_scope_is_explicit(self):
        paths=[scope.SMOKE_GENERATION_PATH,scope.BROKER_LIFETIME_PATH,scope.RUNTIME_INSTALL_PATH]
        self.assertEqual(scope.select(paths),('full',[]))
        self.assertEqual(scope.select(paths,smoke_generation=True,broker_status=True,model_smoke=True),
                         ('focused',sorted(scope.SMOKE_GENERATION_TESTS)))
        self.assertTrue(scope.intelligence_required([scope.SMOKE_GENERATION_PATH]))


class CreativeDiagnosticScopeTests(unittest.TestCase):
    def test_optional_diagnostic_wait_does_not_allow_other_dependency_changes(self):
        baseline="def native_generate(folder, cancelled, notify): pass\ndef specialist_group(): pass\ndef await_creative_headroom(cancelled, notify): pass\n"
        changed=baseline.replace("notify):","notify, *, wait_for_admission=True):",1)
        changed=changed.replace("specialist_group():","specialist_group(*, wait_for_admission=True):")
        changed=changed.replace("headroom(cancelled, notify):","headroom(cancelled, notify, *, wait=True):")
        exact=scope.creative_diagnostic_signature(baseline)
        self.assertIsNotNone(exact)
        self.assertEqual(scope.creative_diagnostic_signature(changed),exact)
        self.assertIsNone(scope.creative_diagnostic_signature(changed.replace('wait=True','wait=False')))
        self.assertNotEqual(scope.creative_diagnostic_signature(changed+'NEW_DEFAULT=1\n'),exact)

if __name__=='__main__':unittest.main()

class CapCeilingPresentationScopeTest(unittest.TestCase):
    def test_exact_text_does_not_allow_arbitrary_desktop_change(self):
        from ci_scope import CAP_TEXT_EDITS,ROOT,cap_text_only,select
        path=ROOT+'desktop_app.py'
        edits=CAP_TEXT_EDITS[path]
        before='\n'.join(line for old,new,count in edits for line in [old]*count)
        after='\n'.join(line for old,new,count in edits for line in [new]*count)
        self.assertTrue(cap_text_only(before,after,path))
        self.assertFalse(cap_text_only(before,after+'\nraise RuntimeError',path))
        self.assertIn('test_shared_cap_35.py',select([path],cap_text_paths={path})[1])
        self.assertEqual(select([path])[0],'full')
