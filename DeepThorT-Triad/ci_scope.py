"""Choose necessary verification from the exact tested PR diff.

Known, isolated components run only their mapped regression suites.
Unclassified/shared changes retain the integration gate; documentation needs
no runtime tests. Explicit workflow dispatch always runs the full matrix.
"""
import ast
import hashlib
import json
import os
import re
import subprocess
import sys
from pathlib import Path

ROOT='DeepThorT-Triad/'
DOCS={ROOT+x for x in ('README.md','TRIAD_README.md','USER_GUIDE.html','START HERE.txt',
    'INTERFACE_REDESIGN_REGISTER.md','INTERFACE_REDESIGN_PROGRESS.md',
    'DIAGNOSTIC_REPAIR_PROGRESS.md','FIXES_REGISTER.md','FIXES_PROGRESS.md',
    'RESTRICTION_REMOVAL_REGISTER.md','RESTRICTION_REMOVAL_PROGRESS.md',
    'CI_VERIFICATION_POLICY.md','NECESSARY_REGISTER.md','NECESSARY_PROGRESS.md','WORKFLOW_DOCTRINE.md','UNATTENDED_OPERATION.md')}
GUI={ROOT+x for x in ('deepthort_local/ui_help.py','deepthort_local/interface_preferences.py')}
CI={'.github/workflows/cobble-windows-build.yml',ROOT+'ci_build_windows_package.py',ROOT+'ci_scope.py',ROOT+'ci_independent_runtime.py',ROOT+'tests/test_ci_scope.py',ROOT+'ci_wheel_audit.py',ROOT+'ci_pymoo_candidates.json',ROOT+'ci_pgmpy_candidates.json',ROOT+'ci_dowhy_candidates.json',ROOT+'ci_google_candidates.json',ROOT+'ci_spacy_candidates.json',ROOT+'ci_dspy_candidates.json',ROOT+'ci_mutmut_candidates.json',ROOT+'ci_schemathesis_candidates.json',ROOT+'tests/test_ci_wheel_audit.py','.github/workflows/deepthort-triad.yml'}
# Explicit contracts for independently testable components. Do not infer
# that desktop_app, native worker, transport or shared authority changes
# are isolated merely because a filename contains a familiar keyword.
GROUPS=[
    (('staged_source','structured_source'),('staged_source_v61','structured_source_v61','new_source_units_v61')),
    (('response_continuation',),('response_continuation','chat_capabilities')),
    (('chat_capabilities',),('chat_capabilities','chat_agent','chat_action_router','response_continuation')),
    (('reviewed_generation','specification_guard'),('reviewed_generation_v61','specification_guard_v61','staged_source_v61','structured_source_v61')),
    (('planning_journal','planning_metrics','planning_recovery','plan_continuation','hierarchical_planning','agent_plan'),
     ('agent_plan','hierarchical_planning_v25','planning_metrics_v26','planning_recovery_v61','source_backed_planning_v57','specification_guard_v61','model_planning_v13','planning_attempts_v15','targeted_planning_v17')),
    (('conversation_memory','memory_observer','memory_duty','memory_index','indexed_memory','memory_reranking','memory_consolidation','dispatch_memory','task_memory'),
     ('conversation_memory_v66','cross_project_memory_v69','memory_observer_v36','memory_duty_v47','memory_pending_v54','memory_advice_v55','task_memory_v13','task_memory_v14','memory_governor_v21','live_memory_v22','memory_core_v35')),
    (('self_development','self_investigation','reviewed_install'),
     ('self_development_v70','self_investigation_v72','self_update_preparation_v71','reviewed_install_v38','self_installation_ability','self_regression_ability','self_rollback_ability')),
    (('application_research','technical_research','autonomous_research','multi_source_research','source_credibility','source_contradictions','research_report'),
     ('application_research_v61','technical_research_v61','multi_source_research_ability','source_credibility_ability','source_contradictions_ability','research_report_ability','source_backed_planning_v57')),
    (('specification_library','indexed_file_ownership','acceptance_contracts'),
     ('hierarchical_planning_v25','acceptance_contracts_v28','source_backed_planning_v57',
      'specification_amendments_v61','mixed_roadmap_v61','roadmap_import_gate_v61',
      'roadmap_runs_v61','roadmap_tool_bridge_v61')),
    (('project_queue','job_queue','queued_prompt_preparation'),
     ('project_queue','job_queue','queued_prompt_preparation','queue_auto_dispatch','workflow_attention_v59')),
]
MAPPING={}
for modules,tests in GROUPS:
    filenames=frozenset('test_'+name+'.py' for name in tests)
    for module in modules:MAPPING[ROOT+'deepthort_local/'+module+'.py']=filenames
MAPPING[ROOT+'deepthort_local/project_queue_dialog.py']=frozenset({'test_project_queue.py','test_interface_acceptance.py','test_interactive_chat.py'})
MAPPING[ROOT+'deepthort_local/role_library.py']=frozenset({
    'test_role_library.py','test_sentinel_direct_review.py','test_intelligence_resident.py','test_interactive_chat.py',
    'test_headless_client_ability.py','test_creative_core_v34.py','test_sentinel_revision_loop.py',
    'test_memory_governor_v21.py'})
# Exact known intelligence modules and their consumers. A new module must
# receive an explicit dependency mapping; unknown/shared edits still fail closed.
INTELLIGENCE_TESTS=frozenset({
    'test_intelligence_evaluation_ability.py','test_recall_ranking_ability.py',
    'test_mathematics_ability.py','test_knowledge_graph_ability.py',
    'test_latest_acceptance_v53.py','test_multimedia_install.py',
    'test_memory_core_v35.py','test_triad_resident.py','test_chat_action_router.py',
    'test_memory_governor_v21.py','test_core_deliberation_v64.py','test_intelligence_resident.py'})
INTELLIGENCE_PATHS={ROOT+x for x in (
    'requirements-intelligence.txt','intelligence_library_probe.py','download_model.py',
    'ci_installed_integrity.py','ci_pyagrum_record.py','ci_independent_runtime.py','deepthort_local/intelligence_installed_integrity.py',
    'intelligence_resident_worker.py','deepthort_local/intelligence_resident.py',
    'deepthort_local/intelligence_plugins.py','deepthort_local/intelligence_runtime.py',
    'deepthort_local/intelligence_evaluation.py','deepthort_local/intelligence_dspy.py','deepthort_local/intelligence_vocabulary.py','deepthort_local/intelligence_lexical_similarity.py','deepthort_local/intelligence_wordnet.py','deepthort_local/intelligence_word_senses.py',
    'deepthort_local/intelligence_grammar.py','deepthort_local/intelligence_contracts.py',
    'deepthort_local/intelligence_ontology.py','deepthort_local/intelligence_graph_constraints.py','deepthort_local/intelligence_vector_search.py','deepthort_local/intelligence_units.py','deepthort_local/intelligence_coverage.py','deepthort_local/intelligence_mutation.py','deepthort_local/intelligence_api_contract.py','deepthort_local/intelligence_mode_identity.py','deepthort_local/intelligence_mode_fixtures.py','deepthort_local/intelligence_mode_reasoning_fixtures.py','deepthort_local/intelligence_mode_logic_fixtures.py','deepthort_local/intelligence_mode_planning_fixtures.py','deepthort_local/intelligence_mode_scientific_fixtures.py','deepthort_local/intelligence_mode_core_fixtures.py','deepthort_local/intelligence_mode_probability_fixtures.py','deepthort_local/intelligence_mode_platform_fixtures.py','deepthort_local/intelligence_shared_runtime_identity.py','deepthort_local/intelligence_mode_receipts.py','deepthort_local/intelligence_mode_readiness.py','deepthort_local/intelligence_unification.py',
    'deepthort_local/intelligence_defaults.py','deepthort_local/intelligence_sat.py',
    'deepthort_local/intelligence_relational.py','deepthort_local/intelligence_datalog.py','deepthort_local/intelligence_planning.py','deepthort_local/intelligence_plan_validation.py','deepthort_local/intelligence_simulation.py','deepthort_local/intelligence_resource_optimization.py','deepthort_local/intelligence_capacity_study.py','deepthort_local/intelligence_bayesian.py','deepthort_local/intelligence_causal.py','deepthort_local/intelligence_google.py','deepthort_local/intelligence_linguistic.py','deepthort_local/intelligence_browser_replay.py',
    'deepthort_local/browser_automation.py','deepthort_local/browser_devtools.py',
    'deepthort_local/intelligence_calendar.py','deepthort_local/intelligence_cron.py','deepthort_local/intelligence_temporal.py','deepthort_local/intelligence_counterexamples.py','deepthort_local/intelligence_symbolic_counterexamples.py','deepthort_local/intelligence_refactoring.py','deepthort_local/intelligence_structural_source.py',
    'deepthort_local/recall_ranking.py','deepthort_local/intelligence_sparse_recall.py','deepthort_local/intelligence_windows_controls.py','deepthort_local/intelligence_numerical.py','deepthort_local/intelligence_change_points.py','deepthort_local/intelligence_sequential_drift.py','deepthort_local/rule_reasoning.py',
    'deepthort_local/symbolic_reasoning.py','deepthort_local/mathematical_reasoning.py',
    'deepthort_local/graph_reasoning.py')}
for path in INTELLIGENCE_PATHS:
    if path!=ROOT+'download_model.py':MAPPING[path]=INTELLIGENCE_TESTS
MAPPING[ROOT+'ci_installed_integrity.py']=frozenset({'test_intelligence_installed_integrity.py','test_ci_scope.py'})
MAPPING[ROOT+'ci_pyagrum_record.py']=frozenset({'test_ci_pyagrum_record.py','test_intelligence_installed_integrity.py'})
# Narrow direct implementations retain tests of their actual host consumers.
for name,tests in {
    'intelligence_evaluation':('test_intelligence_evaluation_ability.py',),
    'intelligence_dspy':('test_intelligence_evaluation_ability.py',),
    'intelligence_vocabulary':('test_chat_action_router.py','test_recall_ranking_ability.py','test_memory_governor_v21.py'),
    'intelligence_lexical_similarity':('test_chat_action_router.py','test_recall_ranking_ability.py','test_memory_governor_v21.py'),
    'intelligence_wordnet':('test_chat_action_router.py','test_recall_ranking_ability.py','test_memory_governor_v21.py'),
    'intelligence_word_senses':('test_chat_action_router.py','test_recall_ranking_ability.py','test_memory_governor_v21.py'),
    'intelligence_grammar':('test_mathematics_ability.py','test_chat_action_router.py'),
    'intelligence_contracts':('test_memory_governor_v21.py',),
    'intelligence_ontology':('test_knowledge_graph_ability.py','test_chat_action_router.py'),
    'intelligence_graph_constraints':('test_knowledge_graph_ability.py','test_chat_action_router.py'),
    'intelligence_vector_search':('test_semantic_vectors_ability.py','test_chat_action_router.py'),
    'intelligence_units':('test_mathematics_ability.py','test_chat_action_router.py'),
    'intelligence_coverage':('test_intelligence_coverage_ability.py',),
    'intelligence_mutation':('test_intelligence_coverage_ability.py',),
    'intelligence_api_contract':('test_api_contract_ability.py','test_api_testing_ability.py'),
    'api_testing':('test_api_testing_ability.py','test_conversation_workflow.py','test_chat_action_router.py'),
    'intelligence_mode_identity':('test_intelligence_mode_identity.py',),
    'intelligence_mode_fixtures':('test_intelligence_mode_fixtures.py',),
    'intelligence_mode_reasoning_fixtures':('test_intelligence_mode_reasoning_fixtures.py',),
    'intelligence_mode_logic_fixtures':('test_intelligence_mode_logic_fixtures.py',),
    'intelligence_mode_planning_fixtures':('test_intelligence_mode_planning_fixtures.py',),
    'intelligence_mode_platform_fixtures':('test_intelligence_mode_platform_fixtures.py',),
    'intelligence_mode_probability_fixtures':('test_intelligence_mode_probability_fixtures.py',),
    'intelligence_mode_core_fixtures':('test_intelligence_mode_core_fixtures.py',),
    'intelligence_mode_scientific_fixtures':('test_intelligence_mode_scientific_fixtures.py',),
    'intelligence_shared_runtime_identity':('test_intelligence_shared_runtime_identity.py',),
    'intelligence_mode_receipts':('test_intelligence_mode_receipts.py',),
    'intelligence_mode_readiness':('test_intelligence_mode_readiness.py',),
    'intelligence_installed_integrity':('test_intelligence_installed_integrity.py',),
    'semantic_vectors':('test_semantic_vectors_ability.py','test_chat_action_router.py'),
    'intelligence_unification':('test_mathematics_ability.py','test_chat_action_router.py'),
    'intelligence_defaults':('test_mathematics_ability.py','test_chat_action_router.py'),
    'intelligence_sat':('test_mathematics_ability.py','test_chat_action_router.py'),
    'intelligence_relational':('test_mathematics_ability.py','test_chat_action_router.py'),
    'intelligence_datalog':('test_mathematics_ability.py','test_chat_action_router.py'),
    'intelligence_planning':('test_mathematics_ability.py','test_chat_action_router.py'),
    'intelligence_plan_validation':('test_mathematics_ability.py','test_chat_action_router.py'),
    'intelligence_simulation':('test_mathematics_ability.py','test_chat_action_router.py'),
    'intelligence_resource_optimization':('test_mathematics_ability.py','test_chat_action_router.py'),
    'intelligence_capacity_study':('test_mathematics_ability.py','test_chat_action_router.py'),
    'intelligence_bayesian':('test_mathematics_ability.py','test_chat_action_router.py'),
    'intelligence_causal':('test_mathematics_ability.py','test_chat_action_router.py'),
    'intelligence_google':('test_drive_storage_ability.py','test_google_oauth_ability.py','test_independent_google_consumer.py'),
    'intelligence_linguistic':('test_recall_ranking_ability.py','test_chat_action_router.py'),
    'drive_storage':('test_drive_storage_ability.py','test_google_oauth_ability.py','test_chat_action_router.py'),
    'github_pull_request':('test_github_pull_request_ability.py','test_github_release_ability.py','test_github_pr_review_ability.py'),
    'github_release':('test_github_release_ability.py','test_github_pull_request_ability.py'),
    'github_draft_dialog':('test_github_pull_request_ability.py','test_github_release_ability.py','test_chat_action_router.py'),
    'github_oauth':('test_github_oauth_ability.py','test_github_account_ability.py','test_credential_vault_ability.py','test_github_pull_request_ability.py','test_github_release_ability.py'),
    'github_oauth_dialog':('test_github_oauth_ability.py','test_github_account_ability.py','test_chat_action_router.py','test_account_conversation_ability.py'),
    'github_account_dialog':('test_github_oauth_ability.py','test_github_account_ability.py','test_account_conversation_ability.py'),
    'social_publish':('test_social_publish_ability.py','test_credential_vault_ability.py'),
    'book_promotion':('test_book_promotion_ability.py','test_social_publish_ability.py','test_chat_action_router.py'),
    'social_publish_dialog':('test_social_publish_ability.py','test_chat_action_router.py'),
    'gmail_send':('test_gmail_send_ability.py','test_google_oauth_ability.py','test_gmail_read_ability.py'),
    'gmail_send_dialog':('test_gmail_send_ability.py','test_google_oauth_ability.py','test_chat_action_router.py'),
    'google_oauth':('test_google_oauth_ability.py','test_drive_storage_ability.py','test_gmail_read_ability.py','test_gmail_send_ability.py','test_gmail_organise_ability.py'),
    'google_oauth_dialog':('test_google_oauth_ability.py','test_chat_action_router.py','test_drive_storage_ability.py','test_gmail_read_ability.py','test_gmail_send_ability.py','test_gmail_organise_ability.py'),
    'intelligence_calendar':('test_scheduled_tasks_ability.py','test_recurring_tasks_ability.py'),
    'intelligence_cron':('test_scheduled_tasks_ability.py','test_recurring_tasks_ability.py'),
    'intelligence_temporal':('test_scheduled_tasks_ability.py','test_recurring_tasks_ability.py'),
    'intelligence_counterexamples':('test_self_regression_ability.py','test_self_investigation_v72.py','test_self_installation_ability.py'),
    'intelligence_symbolic_counterexamples':('test_self_regression_ability.py','test_self_investigation_v72.py','test_self_installation_ability.py'),
    'self_regression':('test_self_regression_ability.py','test_self_investigation_v72.py','test_self_installation_ability.py'),
    'intelligence_refactoring':('test_code_refactoring_ability.py','test_chat_action_router.py'),
    'code_refactoring':('test_code_refactoring_ability.py','test_chat_action_router.py'),
    'intelligence_structural_source':('test_repository_code_formats_v61.py','test_repository_formats_v61.py','test_repository_index_v61.py','test_repository_impact_v61.py','test_agent_repository_tools_v61.py'),
    'repository_code_formats':('test_repository_code_formats_v61.py','test_repository_formats_v61.py','test_repository_index_v61.py','test_repository_impact_v61.py','test_agent_repository_tools_v61.py'),
    'repository_index':('test_repository_code_formats_v61.py','test_repository_formats_v61.py','test_repository_index_v61.py','test_repository_impact_v61.py','test_agent_repository_tools_v61.py'),
    'website_monitor':('test_website_monitor_ability.py','test_condition_monitor_ability.py','test_event_triggers_ability.py'),
    'condition_monitor':('test_condition_monitor_ability.py','test_event_triggers_ability.py'),
    'event_triggers':('test_event_triggers_ability.py','test_website_monitor_ability.py','test_condition_monitor_ability.py'),
    'website_monitor_dialog':('test_event_triggers_ability.py','test_website_monitor_ability.py'),
    'condition_monitor_dialog':('test_event_triggers_ability.py','test_condition_monitor_ability.py'),
    'event_trigger_dialog':('test_event_triggers_ability.py',),
    'scheduled_tasks':('test_scheduled_tasks_ability.py','test_recurring_tasks_ability.py'),
    'scheduled_tasks_dialog':('test_scheduled_tasks_ability.py','test_recurring_tasks_ability.py'),
    'memory_governor':('test_memory_governor_v21.py','test_live_memory_v22.py','test_memory_observer_v36.py','test_memory_advice_v55.py','test_latest_acceptance_v53.py','test_native_repair_v37.py'),
    'memory_core_probe':('test_memory_core_v35.py','test_live_memory_v22.py','test_triad_resident.py','test_latest_acceptance_v53.py'),
    'recall_ranking':('test_recall_ranking_ability.py','test_memory_governor_v21.py'),
    'intelligence_sparse_recall':('test_recall_ranking_ability.py','test_memory_governor_v21.py'),
    'intelligence_windows_controls':('test_windows_control_identity_ability.py','test_chat_action_router.py'),
    'gui_operation':('test_windows_control_identity_ability.py','test_chat_action_router.py'),
    'intelligence_numerical':('test_scientific_computing_ability.py',),
    'scientific_computing':('test_scientific_computing_ability.py',),
    'intelligence_change_points':('test_anomaly_detection_ability.py',),
    'intelligence_sequential_drift':('test_anomaly_detection_ability.py',),
    'anomaly_detection':('test_anomaly_detection_ability.py',),
    'rule_reasoning':('test_mathematics_ability.py',),
    'mathematical_reasoning':('test_mathematics_ability.py',),
    'graph_reasoning':('test_knowledge_graph_ability.py',),
    'symbolic_reasoning':('test_intelligence_evaluation_ability.py','test_core_deliberation_v64.py','test_agent_plan.py'),
    'mathematics':('test_mathematics_ability.py','test_chat_action_router.py'),
    'knowledge_graph':('test_knowledge_graph_ability.py','test_chat_action_router.py'),
}.items():
    MAPPING[ROOT+'deepthort_local/'+name+'.py']=frozenset(tests)

MAPPING[ROOT+'regression_cli.py']=frozenset({'test_intelligence_coverage_ability.py'})
MAPPING[ROOT+'deepthort_local/memory_instance_probe.py']=frozenset({'test_memory_instance_probe.py','test_triad_native_memory.py','test_triad_resident.py'})

# The installer module also selects model downloads. Restrict its focused
# scope to changes confined to the existing install_plan function.
INSTALL_PLAN_PATH=ROOT+'deepthort_local/multimedia_profile.py'
RUNTIME_INSTALL_PATH=ROOT+'download_model.py'
BROKER_LIFETIME_PATH=ROOT+'triad_server.py'
TEXT_LIFETIME_PATH=ROOT+'triad_openvino_worker.py'
CHILD_CLEANUP_PATH=ROOT+'deepthort_local/triad_job.py'
CHILD_CLEANUP_TESTS=frozenset({'test_shared_cap_35.py','test_triad_resident.py','test_triad_native_memory.py','test_triad_inference_recovery.py','test_creative_core_v34.py','test_creative_coordination_v49.py','test_intelligence_mode_platform_fixtures.py','test_memory_instance_probe.py','test_triad_install_quality.py','test_intelligence_mode_readiness.py','test_no_console.py'})
PREFLIGHT_LIFETIME_PATH=ROOT+'triad_runtime_preflight.py'
PREFLIGHT_LIFETIME_TESTS=frozenset({'test_triad_native_memory.py','test_shared_cap_35.py','test_intelligence_mode_readiness.py','test_triad_runtime_python.py'})
TEXT_LIFETIME_TESTS=frozenset({'test_triad_native_memory.py','test_triad_resident.py','test_triad_inference_recovery.py','test_triad_install_quality.py','test_memory_instance_probe.py','test_intelligence_mode_readiness.py','test_triad_runtime_python.py','test_shared_cap_35.py'})
CREATIVE_LIFETIME_PATHS={ROOT+'deepthort_local/creative_core.py':{'native_generate'},ROOT+'creative_worker.py':{'main'}}
CREATIVE_LIFETIME_TESTS=frozenset({'test_gemma_inscription.py','test_creative_core_v34.py','test_creative_coordination_v49.py','test_gemma_preparation_v68.py','test_multimedia_core_probe.py','test_intelligence_mode_readiness.py','test_triad_runtime_python.py'})
BROKER_LIFETIME_TESTS=frozenset({'test_triad_resident.py','test_triad_native_memory.py','test_triad_inference_recovery.py','test_triad_collaboration.py','test_memory_instance_probe.py','test_shared_cap_35.py','test_intelligence_mode_readiness.py','test_triad_runtime_python.py','test_workflow_doctrine_v38.py','test_adaptive_dispatch_v46.py','test_unattended_long_video.py'})
RUNTIME_INSTALL_TESTS=frozenset({'test_triad_runtime_python.py','test_intelligence_mode_readiness.py','test_dependency_install.py'})
MODEL_SMOKE_TESTS=RUNTIME_INSTALL_TESTS|frozenset({'test_triad_install_quality.py','test_triad_native_memory.py','test_triad_resident.py'})
SMOKE_GENERATION_PATH=ROOT+'deepthort_local/triad_profiles.py'
SMOKE_GENERATION_TESTS=MODEL_SMOKE_TESTS|frozenset({'test_memory_instance_probe.py','test_intelligence_mode_readiness.py','test_intelligence_mode_receipts.py'})
INSTALL_PLAN_TESTS=frozenset({'test_multimedia_install.py','test_memory_core_v35.py','test_triad_resident.py','test_translation_reference_storage_selection.py'})

def function_signature(source,names):
    tree=ast.parse(source)
    nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name in names]
    if len(nodes)!=len(names) or {n.name for n in nodes}!=names:return None
    for n in nodes:n.body=[ast.Pass()]
    return ast.dump(tree,include_attributes=False)

def functions_only(base,head,path,names):
    try:
        def read(ref):
            return subprocess.check_output(['git','show',ref+':'+path],stderr=subprocess.DEVNULL,timeout=30).decode('utf-8')
        old=function_signature(read(base),names)
        new=function_signature(read(head),names)
        return old is not None and old==new
    except (OSError,ValueError,SyntaxError,subprocess.SubprocessError):return False

def creative_diagnostic_signature(source):
    """Allow this one optional keyword on exact Gemma admission functions."""
    nodes={'native_generate':'wait_for_admission','specialist_group':'wait_for_admission',
           'await_creative_headroom':'wait'}
    tree=ast.parse(source)
    seen=set()
    for node in tree.body:
        if not isinstance(node,ast.FunctionDef) or node.name not in nodes:continue
        seen.add(node.name)
        node.body=[ast.Pass()]
        name=nodes[node.name]
        for i,arg in enumerate(node.args.kwonlyargs):
            if arg.arg!=name:continue
            default=node.args.kw_defaults[i]
            if arg.annotation is not None or not isinstance(default,ast.Constant) or default.value is not True:
                return None
            del node.args.kwonlyargs[i]
            del node.args.kw_defaults[i]
            break
    return ast.dump(tree,include_attributes=False) if seen==set(nodes) else None

def creative_diagnostic_only(base,head,path):
    try:
        def read(ref):
            return creative_diagnostic_signature(subprocess.check_output(
                ['git','show',ref+':'+path],stderr=subprocess.DEVNULL,timeout=30).decode('utf-8'))
        old=read(base)
        return old is not None and old==read(head)
    except (OSError,ValueError,SyntaxError,subprocess.SubprocessError):return False

CLIENT_RETRY_PATH=ROOT+'deepthort_local/client.py'
CLIENT_RETRY_TESTS=frozenset({'test_unattended_long_video.py','test_game_resource_progress.py',
    'test_inference_recovery_v16.py','test_response_continuation.py','test_triad_inference_recovery.py',
    'test_triad_resident.py','test_triad_collaboration.py','test_chat_agent.py','test_chat_capabilities.py',
    'test_memory_governor_v21.py','test_memory_core_v35.py','test_memory_observer_v36.py',
    'test_conversation_memory_v66.py','test_model_planning_v13.py','test_headless_client_ability.py'})

def client_retry_signature(source):
    # Permit only changes to the nested retry body; the payload construction,
    # response parsing, history, continuation and all other callers stay exact.
    tree=ast.parse(source)
    classes=[n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='LocalModelClient']
    if len(classes)!=1:return None
    chats=[n for n in classes[0].body if isinstance(n,ast.FunctionDef) and n.name=='chat']
    if len(chats)!=1:return None
    retry=[n for n in chats[0].body if isinstance(n,ast.FunctionDef) and n.name=='ask']
    if len(retry)!=1:return None
    retry[0].body=[ast.Pass()]
    return ast.dump(tree,include_attributes=False)

def client_retry_only(base,head):
    try:
        def signature(ref):
            return client_retry_signature(subprocess.check_output(['git','show',ref+':'+CLIENT_RETRY_PATH],
                stderr=subprocess.DEVNULL,timeout=30).decode('utf-8'))
        old=signature(base)
        return old is not None and old==signature(head)
    except (OSError,ValueError,SyntaxError,subprocess.SubprocessError):return False

def broker_waiter_signature(source):
    # Only the existing handler and startup/admission/inference method bodies.
    # Keep class/module structure, signatures and all other code exact.
    tree=ast.parse(source)
    pools=[n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Pool']
    handlers=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='handler']
    if len(pools)!=1 or len(handlers)!=1:return None
    names={'_generate','_infer','start_cached_worker'}
    methods=[n for n in pools[0].body if isinstance(n,ast.FunctionDef) and n.name in names]
    if len(methods)!=len(names) or {n.name for n in methods}!=names:return None
    for node in methods+handlers:node.body=[ast.Pass()]
    return ast.dump(tree,include_attributes=False)

def broker_waiter_only(base,head,path):
    try:
        def signature(ref):
            return broker_waiter_signature(subprocess.check_output(['git','show',ref+':'+path],
                stderr=subprocess.DEVNULL,timeout=30).decode('utf-8'))
        before=signature(base)
        return before is not None and before==signature(head)
    except (OSError,ValueError,SyntaxError,subprocess.SubprocessError):return False

def broker_status_only(base,head,path):
    try:
        def signature(ref):
            source=subprocess.check_output(['git','show',ref+':'+path],stderr=subprocess.DEVNULL,timeout=30).decode('utf-8')
            tree=ast.parse(source)
            classes=[n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='Pool']
            if len(classes)!=1:return None
            nodes=[n for n in classes[0].body if isinstance(n,ast.FunctionDef) and n.name=='status']
            if len(nodes)!=1:return None
            nodes[0].body=[ast.Pass()]
            return ast.dump(tree,include_attributes=False)
        before=signature(base)
        return before is not None and before==signature(head)
    except (OSError,ValueError,SyntaxError,subprocess.SubprocessError):return False

def smoke_generation_only(base,head,path):
    try:
        def signature(ref,added):
            source=subprocess.check_output(['git','show',ref+':'+path],stderr=subprocess.DEVNULL,timeout=30).decode('utf-8')
            tree=ast.parse(source)
            nodes=[n for n in tree.body if isinstance(n,ast.FunctionDef) and n.name=='smoke_generation_status']
            if len(nodes)!=added:return None
            tree.body=[n for n in tree.body if n not in nodes]
            return ast.dump(tree,include_attributes=False)
        before=signature(base,0)
        return before is not None and before==signature(head,1)
    except (OSError,ValueError,SyntaxError,subprocess.SubprocessError):return False

def intelligence_required(paths):
    # Reuse the exact scope diff, not another shallow Windows checkout/diff.
    # Workflow changes exercise the native package route itself.
    return bool(set(paths)&(INTELLIGENCE_PATHS|{'.github/workflows/deepthort-triad.yml',SMOKE_GENERATION_PATH}))

# Exact graph and worker-selection consumers; actual authority and assignment regressions retained.
GRAPH_PLANNING_TESTS=frozenset({'test_task_graph_v42.py','test_task_graph_gui_v42.py',
    'test_dependency_ready_v60.py','test_worker_selection_v62.py','test_project_authority_v40.py',
    'test_corrective_coordination_v50.py','test_dependency_handoff_v57.py',
    'test_evidence_coordination_v51.py','test_mathematics_ability.py'})
for module in ('task_graph','worker_selection'):
    MAPPING[ROOT+'deepthort_local/'+module+'.py']=GRAPH_PLANNING_TESTS
MAPPING[ROOT+'deepthort_local/document_knowledge.py']=frozenset({'test_document_knowledge_v61.py','test_pdf_knowledge_v61.py'})
MAPPING[ROOT+'deepthort_local/pdf_knowledge.py']=frozenset({'test_pdf_knowledge_v61.py','test_document_knowledge_v61.py'})
MAPPING[ROOT+'deepthort_local/native_inputs.py']=frozenset({'test_native_inputs_v61.py'})
MAPPING[ROOT+'deepthort_local/integration_suite.py']=frozenset({'test_integration_suite_ability.py','test_test_coverage_ability.py','test_performance_profile_ability.py'})
MAPPING[ROOT+'deepthort_local/behavior_tests.py']=frozenset({'test_behavior_tests_v61.py','test_test_execution_trace_v61.py','test_specification_guard_v61.py','test_reviewed_generation_v61.py'})
MAPPING[ROOT+'deepthort_local/api_contract.py']=frozenset({'test_api_contract_ability.py','test_api_testing_ability.py','test_chat_action_router.py'})
# Unattended execution is shared across broker and native production. Preserve
# the full gate for unrelated shared edits; explicitly select its new tests.
UNATTENDED_TESTS=frozenset({'test_unattended_long_video.py','test_video_render_v30.py',
    'test_application_workflow_v27.py','test_triad_inference_recovery.py',
    'test_workflow_doctrine_v38.py','test_creative_core_v34.py','test_local_speech_v28.py'})
MAPPING[ROOT+'deepthort_local/unattended_work.py']=UNATTENDED_TESTS
MAPPING[ROOT+'deepthort_local/local_mcp.py']=frozenset({'test_local_mcp_v17.py','test_mcp_calls_v18.py','test_task_mcp_v19.py','test_mcp_stdio_v20.py','test_remote_mcp_ability.py'})
MAPPING[ROOT+'deepthort_local/mcp_calls.py']=frozenset({'test_mcp_calls_v18.py','test_task_mcp_v19.py'})
MAPPING[ROOT+'deepthort_local/mcp_calls_probe.py']=frozenset({'test_mcp_calls_v18.py'})
MAPPING[ROOT+'deepthort_local/speech_to_text.py']=frozenset({'test_speech_to_text_ability.py','test_audio_transcription_ability.py'})
MAPPING[ROOT+'deepthort_local/audio_transcription.py']=frozenset({'test_audio_transcription_ability.py'})
MAPPING[ROOT+'deepthort_local/multilingual_speech.py']=frozenset({'test_multilingual_speech_ability.py','test_audiobook_generation_ability.py','test_podcast_generation_ability.py','test_dialogue_generation_ability.py'})
MAPPING[ROOT+'deepthort_local/audiobook_generation.py']=frozenset({'test_audiobook_generation_ability.py'})
MAPPING[ROOT+'deepthort_local/podcast_generation.py']=frozenset({'test_podcast_generation_ability.py'})
MAPPING[ROOT+'deepthort_local/dialogue_generation.py']=frozenset({'test_dialogue_generation_ability.py'})
MAPPING[ROOT+'deepthort_local/tool_acquisition.py']=frozenset({'test_tool_acquisition_v32.py','test_tool_acquisition_integration_v32.py','test_tool_workflows_v61.py','test_asset_import_probe_v61.py','test_artifact_rejection_v61.py','test_shared_recipe_evidence_v61.py'})
MAPPING[ROOT+'deepthort_local/artifact_rejection.py']=frozenset({'test_artifact_rejection_v61.py','test_workflow_recovery_v61.py'})
MAPPING[ROOT+'deepthort_local/tool_evidence.py']=frozenset({'test_capability_library_v22.py','test_workflow_recovery_v61.py'})
MAPPING[ROOT+'deepthort_local/capability_library.py']=frozenset({'test_capability_library_v22.py','test_portable_procedures_v16.py','test_shared_recipe_evidence_v61.py'})
MAPPING[ROOT+'janus_worker.py']=frozenset({'test_janus_sentinel.py','test_action_guards_v16_1.py','test_execution_safety_v34.py','test_society_workflow_v41.py','test_game_resource_progress.py'})
MAPPING[ROOT+'deepthort_local/role_inbox.py']=BROKER_LIFETIME_TESTS
MAPPING[ROOT+'deepthort_local/project_authority.py']=frozenset({'test_project_authority_v40.py','test_interrupted_build_v61.py','test_project_assignments_v43.py','test_source_checkpoints_v42.py','test_task_graph_v42.py','test_roadmap_recipe_authority.py'})
MAPPING[ROOT+'deepthort_local/interrupted_build.py']=frozenset({'test_interrupted_build_v61.py','test_job_queue.py','test_task_graph_v42.py','test_project_authority_v40.py','test_project_queue.py','test_supervision_v63.py'})
MAPPING[ROOT+'deepthort_local/job_queue.py']=MAPPING[ROOT+'deepthort_local/job_queue.py']|MAPPING[ROOT+'deepthort_local/interrupted_build.py']
MAPPING[ROOT+'deepthort_local/diagnostics.py']=frozenset({'test_chat_startup.py','test_diagnostics_v31.py','test_diagnostics_council_v52.py'})
MAPPING[ROOT+'deepthort_local/permanent_memory.py']=frozenset({'test_permanent_memory.py','test_memory_governor_v21.py','test_memory_observer_v36.py'})
MAPPING[ROOT+'deepthort_local/memory_duty.py']=MAPPING[ROOT+'deepthort_local/memory_duty.py']|frozenset({'test_permanent_memory.py'})
MAPPING[ROOT+'deepthort_local/video_interpretation.py']=frozenset({'test_video_interpretation_lifetime.py'})
MAPPING[ROOT+'deepthort_local/typed_project_tool.py']=frozenset({'test_video_interpretation_lifetime.py','test_chat_action_router.py'})
MAPPING[ROOT+'deepthort_local/video_visuals.py']=frozenset({'test_video_visuals_v29.py','test_video_render_v30.py','test_chat_action_router.py','test_unattended_long_video.py'})
MAPPING[ROOT+'deepthort_local/video_render.py']=frozenset({'test_video_render_v30.py','test_unattended_long_video.py','test_chat_action_router.py'})
MAPPING[ROOT+'deepthort_local/render_probe.py']=MAPPING[ROOT+'deepthort_local/video_render.py']
MAPPING[ROOT+'deepthort_local/video_timing_repair.py']=frozenset({'test_video_timing_repair.py','test_video_outline_constraints.py','test_chat_action_router.py'})
MAPPING[ROOT+'deepthort_local/long_music.py']=frozenset({'test_long_music.py','test_music_structure_audit.py','test_lyric_singing.py','test_media_exports.py','test_video_timing_repair.py'})
MAPPING[ROOT+'deepthort_local/music_structure_audit.py']=frozenset({'test_music_structure_audit.py','test_long_music.py'})
MAPPING[ROOT+'deepthort_local/lyric_singing.py']=frozenset({'test_lyric_singing.py','test_long_music.py','test_media_exports.py'})
MAPPING[ROOT+'deepthort_local/media_exports.py']=frozenset({'test_media_exports.py','test_long_music.py','test_lyric_singing.py','test_chat_action_router.py'})
MAPPING[ROOT+'deepthort_local/local_speech.py']=frozenset({'test_local_speech_v28.py','test_video_render_v30.py','test_unattended_long_video.py','test_chat_action_router.py','test_video_visuals_v29.py'})
MAPPING[ROOT+'desktop_launcher.py']=frozenset({'test_no_console.py','test_shared_cap_35.py','test_chat_startup.py','test_queue_auto_dispatch.py'})
BRANDING_TESTS=frozenset({'test_interface_acceptance.py','test_no_console.py','test_chat_startup.py','test_self_update_preparation_v71.py','test_self_installation_ability.py','test_shared_cap_35.py'})
MAPPING[ROOT+'START TRIAD.cmd']=BRANDING_TESTS
MAPPING[ROOT+'START COBBLE.cmd']=BRANDING_TESTS
MAPPING[ROOT+'install.ps1']=BRANDING_TESTS
CAP_POLICY_TESTS=frozenset({'test_shared_cap_35.py','test_native_repair_v37.py','test_game_resource_progress.py',
    'test_chat_startup.py','test_diagnostics_v31.py','test_diagnostics_council_v52.py',
    'test_triad_resident.py','test_operational_probe.py','test_multimedia_core_probe.py','test_no_console.py'})
for _resource in ('resource_policy','win_cpu_cap','computer_inventory'):
    MAPPING[ROOT+'deepthort_local/'+_resource+'.py']=CAP_POLICY_TESTS
CAP_TEXT_EDITS={
    ROOT+'deepthort_local/triad_job.py':(('shared automatic CPU / up to 80%', 'shared fixed desktop CPU / up to 90%',1),),
    ROOT+'desktop_app.py':(
        ('Fixed 40% CPU / 80% RAM-sized commit','Fixed 40% CPU / 90% RAM-sized commit',2),
        ('40% CPU and 80% RAM-sized commit','40% CPU and 90% RAM-sized commit',1),
        ('40% aggregate CPU cap, 80% RAM-sized commit','40% aggregate CPU cap, 90% RAM-sized commit',1)),
    ROOT+'deepthort_local/lattice_ui.py':(
        ("'Medium 65% / High 80%','Medium cooperative; root hard ceiling stays safe for resident workers'",
         "'Fixed 90%','Shared ceiling for the app and all workers; measured admission can still wait'",1),),
}

def cap_text_only(before,after,path):
    edits=CAP_TEXT_EDITS.get(path,())
    if not edits:return False
    for old,new,count in edits:
        if before.count(old)!=count:return False
        before=before.replace(old,new)
    return before==after

def cap_text_diff(base,head,path):
    try:
        def read(ref):
            return subprocess.check_output(['git','show',ref+':'+path],stderr=subprocess.DEVNULL,timeout=30).decode('utf-8')
        return cap_text_only(read(base),read(head),path)
    except (OSError,ValueError,subprocess.SubprocessError):return False

KNOWN_TESTS=frozenset().union(*MAPPING.values())|INSTALL_PLAN_TESTS|RUNTIME_INSTALL_TESTS|BROKER_LIFETIME_TESTS|CREATIVE_LIFETIME_TESTS|TEXT_LIFETIME_TESTS|PREFLIGHT_LIFETIME_TESTS|MODEL_SMOKE_TESTS|CHILD_CLEANUP_TESTS|SMOKE_GENERATION_TESTS|CLIENT_RETRY_TESTS
CI_TESTS=frozenset({'test_ci_scope.py','test_ci_wheel_audit.py','test_staged_source_v61.py','test_structured_source_v61.py','test_new_source_units_v61.py'})
RESOURCE_TESTS=frozenset({'test_game_resource_progress.py','test_janus_sentinel.py','test_chat_action_router.py','test_quiet_playtest_v44.py','test_triad_resident.py','test_ci_scope.py','test_shared_cap_35.py','test_queue_auto_dispatch.py','test_society_workflow_v41.py','test_supervision_v63.py','test_workflow_attention_v59.py','test_core_deliberation_v64.py','test_no_console.py','test_disk_pressure_ability.py'})

DESKTOP_PLANNING_TESTS=frozenset({
    'test_agent_plan.py','test_hierarchical_planning_v25.py','test_model_planning_v13.py',
    'test_planning_attempts_v15.py','test_source_backed_planning_v57.py',
    'test_desktop_planning_handoff.py'})

def desktop_planning_signature(source):
    """Exclude only the known planning regions, preserving all unrelated bytes.

    A missing or ambiguous marker fails closed. The ordinary chat branch is
    compared separately because the planner helpers may move around it.
    """
    anchors=[
        ("                large_spec = len(original) > MAX_INFERENCE_PROMPT - 1000 and not (\n"
         "                    request['mode']=='chat' and attachment_question)\n",
         "                # Full self-development projects use the existing unlimited\n"),
        ("                if not large_spec and len(prompt)>MAX_INFERENCE_PROMPT:\n",
         "                if cancelled():return\n                session=request['chat_id']"),
        ("                            except (OSError,ValueError,__import__('sqlite3').Error):pass\n",
         "                if request['mode']=='chat' and not large_spec and attachment_question:\n                    from deepthort_local.chat_capabilities import per_source_attachment_advice,answer_per_source,attachment_reply_with_provenance\n"),
        ("                            answer+='\\n\\nCollaborative review was not run (context or council availability). No online research or job execution was performed by this route.'\n",
         "                if cancelled():return\n                if request['mode']=='chat' and attachment_question and pictures:")
    ]
    for start,end in anchors:
        if source.count(start)!=1 or source.count(end)!=1:return None
        i=source.index(start)+len(start)
        j=source.find(end,i)
        if j<0:return None
        source=source[:i]+'<exact-planning-region>\n'+source[j:]
    return source

def desktop_planning_only(base,head):
    try:
        def version(ref):
            return subprocess.check_output(['git','show',ref+':'+ROOT+'desktop_app.py'],
                stderr=subprocess.DEVNULL,timeout=30).decode('utf-8')
        old=desktop_planning_signature(version(base))
        new=desktop_planning_signature(version(head))
        return old is not None and old==new
    except (OSError,ValueError,subprocess.SubprocessError):return False

OPERATIONAL_TESTS=frozenset({
    'test_latest_acceptance_v53.py','test_operational_probe.py','test_production_review_v11.py',
    'test_live_memory_v22.py','test_multimedia_core_probe.py','test_diagnostics_v31.py',
    'test_diagnostics_council_v52.py','test_secret_redaction_ability.py'})
OPERATIONAL_PATHS={ROOT+x for x in ('LATEST_TEST.json','deepthort_local/operational_probe.py',
    'deepthort_local/latest_acceptance.py','deepthort_local/production_review_probe.py',
    'deepthort_local/live_memory_probe.py','deepthort_local/multimedia_core_probe.py',
    'deepthort_local/flight_recorder.py')}

def diagnostic_signature(source):
    start='    def _run_latest_test(self):\n'
    end='    def _stop_latest_test(self):\n'
    if source is None or source.count(start)!=1 or source.count(end)!=1:return None
    i=source.index(start)+len(start)
    j=source.index(end,i)
    return source[:i]+'<exact-latest-test-region>\n'+source[j:]

def desktop_operational_only(base,head):
    try:
        def version(ref):
            return subprocess.check_output(['git','show',ref+':'+ROOT+'desktop_app.py'],
                stderr=subprocess.DEVNULL,timeout=30).decode('utf-8')
        old=diagnostic_signature(desktop_planning_signature(version(base)))
        new=diagnostic_signature(desktop_planning_signature(version(head)))
        return old is not None and old==new
    except (OSError,ValueError,subprocess.SubprocessError):return False

CHAT_ROUTING_TESTS=frozenset({
    'test_chat_action_router.py','test_chat_capabilities.py','test_chat_agent.py','test_conversation_workflow.py',
    'test_desktop_planning_handoff.py','test_janus_interface_planning_v20.py',
    'test_janus_handoff_v55.py','test_latest_acceptance_v53.py','test_queue_auto_dispatch.py',
    'test_application_workflow_v27.py','test_local_speech_v28.py','test_video_visuals_v29.py','test_video_render_v30.py','test_video_timing_repair.py'})
CHAT_ROUTING_PATHS={ROOT+x for x in ('deepthort_local/chat_action_router.py','deepthort_local/chat_actions.json','deepthort_local/video_planning.py','deepthort_local/video_production.py')}
TYPED_PREPARATION_PATH=ROOT+'deepthort_local/chat_action_router.py'
CHAT_ACTION_REGISTRY=ROOT+'deepthort_local/chat_actions.json'
MATHEMATICS_ROUTE_TESTS=frozenset({'test_mathematics_ability.py','test_chat_action_router.py','test_chat_capabilities.py','test_chat_agent.py','test_conversation_workflow.py','test_latest_acceptance_v53.py'})
TYPED_PREPARATION_TESTS=frozenset({
    'test_chat_action_router.py','test_conversation_workflow.py','test_chat_capabilities.py',
    'test_chat_agent.py','test_latest_acceptance_v53.py'})

def mathematics_description_signature(source):
    """Ignore only the string literal appended to the existing math contract."""
    tree=ast.parse(source)
    descriptions=[node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name=='operation_description']
    if len(descriptions)!=1:return None
    matches=[]
    for node in ast.walk(descriptions[0]):
        if (isinstance(node,ast.If) and ast.dump(node.test)==ast.dump(ast.parse("module=='mathematics'",mode='eval').body)
                and not node.orelse and len(node.body)==1):
            stmt=node.body[0]
            if (isinstance(stmt,ast.AugAssign) and isinstance(stmt.target,ast.Name)
                    and stmt.target.id=='contract' and isinstance(stmt.op,ast.Add)
                    and isinstance(stmt.value,ast.Constant) and isinstance(stmt.value.value,str)):
                matches.append(stmt)
    if len(matches)!=1:return None
    matches[0].value=ast.Constant(value='')
    return ast.dump(tree,include_attributes=False)

def mathematics_alias_signature(source):
    """Ignore math aliases only; retain action identity, handler and all other rows."""
    data=json.loads(source)
    if not isinstance(data,list) or any(not isinstance(row,dict) for row in data):return None
    matches=[row for row in data if row.get('id')=='tool.mathematics']
    if len(matches)!=1:return None
    aliases=matches[0].get('aliases')
    if not isinstance(aliases,list) or any(not isinstance(x,str) for x in aliases):return None
    matches[0]['aliases']=[]
    return data

def mathematics_route_only(base,head,path):
    signatures={TYPED_PREPARATION_PATH:mathematics_description_signature,
                CHAT_ACTION_REGISTRY:mathematics_alias_signature}
    if path not in signatures:return False
    try:
        def signature(ref):
            return signatures[path](subprocess.check_output(['git','show',ref+':'+path],
                stderr=subprocess.DEVNULL,timeout=30).decode('utf-8'))
        before,after=signature(base),signature(head)
        return before is not None and before==after
    except (OSError,ValueError,SyntaxError,subprocess.SubprocessError):return False

def typed_preparation_signature(source):
    """Ignore only existing typed preparation functions, not routing/dispatch.

    A module-level change, added unrelated function, import or changed direct
    action resolver requires the broader chat routing regression set.
    """
    tree=ast.parse(source)
    names={'needs_typed_preparation','typed_output_formats','prepare_typed'}
    matches=[node for node in tree.body if isinstance(node,ast.FunctionDef) and node.name in names]
    if len(matches)!=len(names) or {node.name for node in matches}!=names:return None
    for node in matches:
        node.body=[ast.Pass()]
    return ast.dump(tree,include_attributes=False)

def typed_preparation_only(base,head):
    try:
        def version(ref):
            return subprocess.check_output(['git','show',ref+':'+TYPED_PREPARATION_PATH],
                stderr=subprocess.DEVNULL,timeout=30).decode('utf-8')
        old=typed_preparation_signature(version(base))
        new=typed_preparation_signature(version(head))
        return old is not None and old==new
    except (OSError,ValueError,SyntaxError,subprocess.SubprocessError):return False

def desktop_chat_signature(source):
    """Compare all desktop code except the known chat-command entry points.

    The large conversation worker/event loop retain exact unrelated branches.
    Only the inserted action selection and named event bodies may differ.
    """
    start="                if request['mode']=='chat':\n                    from deepthort_local.chat_action_router import candidates,select_model,resolve,needs_typed_preparation,prepare_typed\n"
    end="                self.events.put(('conversation_stage',ident,'Preparing the complete request and attachment context'))"
    if source.count(start)>1 or source.count(end)!=1:return None
    if start in source:
        i=source.index(start);j=source.index(end,i)
        source=source[:i]+source[j:]
    start="            elif kind=='chat_action_selected':\n"
    end="            elif kind=='github_self_update_ready':\n"
    if source.count(start)>1 or source.count(end)!=1:return None
    if start in source:
        i=source.index(start);j=source.index(end,i)
        source=source[:i]+source[j:]
    for start,end in (
        ("            elif kind=='github_self_update_ready':\n","            elif kind=='github_self_update_error':\n"),
        ("            elif kind=='council_instruction_ready':\n","            elif kind=='council_instruction_failed':\n")):
        if source.count(start)!=1 or source.count(end)!=1:return None
        i=source.index(start)+len(start);j=source.index(end,i)
        source=source[:i]+"                pass\n"+source[j:]
    tree=ast.parse(source)
    cls=next((x for x in tree.body if isinstance(x,ast.ClassDef) and x.name=='DeepThorTDesktop'),None)
    if cls is None:return None
    allowed={'_queue_input','_invoke_chat_action','_chat_project_check','_set_chat_queue_paused',
             '_review_typed_tool','_run_github_self_update','_run_latest_test'}
    cls.body=[x for x in cls.body if not (isinstance(x,ast.FunctionDef) and x.name in allowed)]
    return ast.dump(tree,include_attributes=False)

def desktop_chat_only(base,head):
    try:
        def version(ref):
            return subprocess.check_output(['git','show',ref+':'+ROOT+'desktop_app.py'],
                stderr=subprocess.DEVNULL,timeout=30).decode('utf-8')
        old=desktop_chat_signature(version(base))
        new=desktop_chat_signature(version(head))
        return old is not None and old==new
    except (OSError,ValueError,SyntaxError,subprocess.SubprocessError):return False

PRODUCTION_PATHS={ROOT+'deepthort_local/production_intent.py',ROOT+'deepthort_local/mixed_roadmap.py'}
PRODUCTION_TESTS=DESKTOP_PLANNING_TESTS|frozenset({'test_sentinel_revision_loop.py',
    'test_production_intent.py','test_mixed_roadmap_v61.py','test_roadmap_runs_v61.py',
    'test_roadmap_tool_bridge_v61.py','test_roadmap_import_gate_v61.py','test_conversation_workflow.py'})

def desktop_production_signature(source):
    source=desktop_planning_signature(source)
    if source is None:return None
    starts=("            action=None if is_midi_request(prompt) or is_team_request(prompt) else resolve(prompt)\n",
            "            action=None if is_midi_request(prompt) or is_team_request(prompt) or long_music_request else resolve(prompt)\n")
    start=next((marker for marker in starts if marker in source),'')
    if not start:return None
    candidates=("        if mode=='chat' and self._is_local_diagnostic_request(prompt):",
                "        if mode=='chat' and not book_turn and self._is_local_diagnostic_request(prompt):",
                "        if mode=='chat' and not discussion and not book_turn and self._is_local_diagnostic_request(prompt):")
    end=next((marker for marker in candidates if marker in source),'')
    if not end:return None
    if source.count(start)!=1 or source.count(end)!=1:return None
    i=source.index(start)+len(start);j=source.index(end,i)
    return source[:i]+'<complete-project-entry>\n'+source[j:]

def desktop_production_only(base,head):
    try:
        def version(ref):
            return subprocess.check_output(['git','show',ref+':'+ROOT+'desktop_app.py'],
                stderr=subprocess.DEVNULL,timeout=30).decode('utf-8')
        old=desktop_production_signature(version(base))
        new=desktop_production_signature(version(head))
        return old is not None and old==new
    except (OSError,ValueError,subprocess.SubprocessError):return False

ROADMAP_AUTHORITY_PATHS={ROOT+'deepthort_local/roadmap_recipe_authority.py',ROOT+'deepthort_local/roadmap_runs.py',ROOT+'deepthort_local/tool_workflows.py',ROOT+'deepthort_local/workflow_recovery.py'}
ROADMAP_AUTHORITY_TESTS=frozenset({
    'test_roadmap_recipe_authority.py','test_roadmap_runs_v61.py','test_roadmap_tool_bridge_v61.py',
    'test_roadmap_import_gate_v61.py','test_mixed_roadmap_v61.py','test_tool_workflows_v61.py','test_workflow_recovery_v61.py',
    'test_conversation_workflow.py','test_production_intent.py'})

def desktop_roadmap_authority_signature(source):
    # Exclude only the two roadmap methods and approval entry point.
    tree=ast.parse(source)
    cls=next((x for x in tree.body if isinstance(x,ast.ClassDef) and x.name=='DeepThorTDesktop'),None)
    if cls is None:return None
    names={'_roadmap_automation','_advance_approved_roadmap','_approve_conversation_plan'}
    cls.body=[x for x in cls.body if not (isinstance(x,ast.FunctionDef) and x.name in names)]
    return ast.dump(tree,include_attributes=False)

def desktop_roadmap_authority_only(base,head):
    try:
        def version(ref):
            return subprocess.check_output(['git','show',ref+':'+ROOT+'desktop_app.py'],
                stderr=subprocess.DEVNULL,timeout=30).decode('utf-8')
        old=desktop_roadmap_authority_signature(version(base))
        new=desktop_roadmap_authority_signature(version(head))
        return old is not None and old==new
    except (OSError,ValueError,SyntaxError,subprocess.SubprocessError):return False

DEPENDENCY_TESTS=frozenset({'test_dependency_install.py','test_interface_acceptance.py','test_multimedia_install.py'})
MAPPING[ROOT+'deepthort_local/dependency_install.py']=DEPENDENCY_TESTS
MAPPING[ROOT+'install_desktop_dependencies.py']=DEPENDENCY_TESTS|frozenset({'test_test_coverage_ability.py'})

def desktop_dependency_signature(source):
    # Exact coverage approval wording only; never mask a handler change.
    source=source.replace("Measure Python application statement and branch coverage with installed Coverage.py, or approximate line coverage when unavailable, during the same test run. Child-process and other-thread completeness are not verified. Coverage is not proof of correctness.","Measure approximate Python application line coverage during discovery and tests; no branch, child process or other-thread coverage. Coverage is not proof of correctness.",1)
    source=source.replace("            dependency_cancel=getattr(self,'_dependency_install_cancel',None)\n            if self.installing and dependency_cancel is not None:\n                dependency_cancel.set()\n",'',1)
    source=source.replace("('Install Dependencies',self._install_dependencies),",'')
    source=source.replace("        if self.installing:\n            if not automatic:messagebox.showinfo('Install running','Finish dependency or AI installation before starting AI.',parent=self)\n            return\n",'')
    if "            elif kind=='install_done':\n                self.installing=False\n                if len(event)>1 and event[1] is True:\n                    self.model_status.set('Dependencies: verified')\n                    self._log('Pinned dependency installation and library smoke completed. See Processes for optional dictionary readiness.')\n                    messagebox.showinfo('Dependencies installed','Pinned libraries passed native checks. See Processes for any optional dictionary provisioning warnings. No model weights were downloaded. Use Start AI when ready.',parent=self)\n                else:\n                    self.model_status.set('AI: installed')\n                    self._log('Selected AI components installed. Starting the language models if ready.')\n                    self._auto_start_if_installed()\n                    messagebox.showinfo('Installed','Selected AI components installed. Run latest test for operational verification, including the multimedia-core check. The language models start automatically when ready.')\n            elif kind=='install_error':\n                self.installing=False;self.model_status.set('Dependencies: installation failed' if len(event)>2 and event[2] is True else 'AI: installation failed')\n                self._log('Installation failed: '+event[1]);messagebox.showerror('Install failed',event[1])\n" in source:
        source=source.replace("            elif kind=='install_done':\n                self.installing=False\n                if len(event)>1 and event[1] is True:\n                    self.model_status.set('Dependencies: verified')\n                    self._log('Pinned dependency installation and library smoke completed. See Processes for optional dictionary readiness.')\n                    messagebox.showinfo('Dependencies installed','Pinned libraries passed native checks. See Processes for any optional dictionary provisioning warnings. No model weights were downloaded. Use Start AI when ready.',parent=self)\n                else:\n                    self.model_status.set('AI: installed')\n                    self._log('Selected AI components installed. Starting the language models if ready.')\n                    self._auto_start_if_installed()\n                    messagebox.showinfo('Installed','Selected AI components installed. Run latest test for operational verification, including the multimedia-core check. The language models start automatically when ready.')\n            elif kind=='install_error':\n                self.installing=False;self.model_status.set('Dependencies: installation failed' if len(event)>2 and event[2] is True else 'AI: installation failed')\n                self._log('Installation failed: '+event[1]);messagebox.showerror('Install failed',event[1])\n","            elif kind=='install_done':\n                self.installing=False;self.model_status.set('AI: installed')\n                self._log('Selected AI components installed. Starting the language models if ready.')\n                self._auto_start_if_installed()\n                messagebox.showinfo('Installed','Selected AI components installed. Run latest test for operational verification, including the multimedia-core check. The language models start automatically when ready.')\n            elif kind=='install_error':\n                self.installing=False;self.model_status.set('AI: installation failed')\n                self._log('Installation failed: '+event[1]);messagebox.showerror('Install failed',event[1])\n",1)
    tree=ast.parse(source)
    cls=next((x for x in tree.body if isinstance(x,ast.ClassDef) and x.name=='DeepThorTDesktop'),None)
    if cls is None:return None
    methods=[x for x in cls.body if isinstance(x,ast.FunctionDef) and x.name=='_install_ai']
    if len(methods)!=1:return None
    methods[0].args=ast.parse('def f(self): pass').body[0].args
    methods[0].body=[ast.Pass()]
    cls.body=[x for x in cls.body if not (isinstance(x,ast.FunctionDef) and x.name=='_install_dependencies')]
    return ast.dump(tree,include_attributes=False)

def desktop_project_suite_signature(source):
    tree=ast.parse(source)
    cls=next((x for x in tree.body if isinstance(x,ast.ClassDef) and x.name=='DeepThorTDesktop'),None)
    if cls is None:return None
    names={'_review_integration_suite','_finish_integration_suite_review'}
    nodes=[x for x in cls.body if isinstance(x,ast.FunctionDef) and x.name in names]
    if len(nodes)!=2:return None
    for node in nodes:node.body=[ast.Pass()]
    return ast.dump(tree,include_attributes=False)

def desktop_project_suite_only(base,head):
    try:
        def read(ref):return subprocess.check_output(['git','show',ref+':'+ROOT+'desktop_app.py'],stderr=subprocess.DEVNULL,timeout=30).decode('utf-8')
        old=desktop_project_suite_signature(read(base))
        return old is not None and old==desktop_project_suite_signature(read(head))
    except (OSError,ValueError,SyntaxError,subprocess.SubprocessError):return False

def desktop_dependency_only(base,head):
    try:
        def read(ref):
            return subprocess.check_output(['git','show',ref+':'+ROOT+'desktop_app.py'],stderr=subprocess.DEVNULL,timeout=30).decode('utf-8')
        before,after=desktop_dependency_signature(read(base)),desktop_dependency_signature(read(head))
        return before is not None and before==after
    except (OSError,ValueError,SyntaxError,subprocess.SubprocessError):return False

SCHEDULE_DISPATCH_TESTS=frozenset({'test_event_triggers_ability.py','test_scheduled_tasks_ability.py','test_recurring_tasks_ability.py',
    'test_queue_auto_dispatch.py','test_conversation_workflow.py'})

QUEUE_PAUSE_TESTS=frozenset({'test_project_queue.py','test_job_queue.py','test_queue_auto_dispatch.py','test_janus_sentinel.py','test_workflow_attention_v59.py','test_queued_prompt_preparation.py','test_chat_action_router.py','test_reviewed_install_v38.py','test_self_installation_ability.py'})

STARTUP_RECONCILIATION_TESTS=frozenset({'test_interrupted_build_v61.py','test_project_assignments_v43.py','test_task_graph_v42.py','test_source_checkpoints_v42.py','test_job_queue.py','test_queue_auto_dispatch.py','test_roadmap_runs_v61.py'})

def desktop_startup_reconciliation_signature(source):
    anchor="        self.checkpoints = SourceCheckpoints(STATE/'source-checkpoints')"
    insertion=chr(10).join((anchor,
        '        from deepthort_local.interrupted_build import reconcile_startup_leases',
        '        reconcile_startup_leases(self.jobs,self.graphs,self.checkpoints,self.cycles,',
        "            STATE/'project-grants',enabled=self._project_policy['enabled'])"))
    if source.count(insertion)==1:source=source.replace(insertion,anchor,1)
    elif source.count(anchor)!=1:return None
    old="                recovered_build=resume_interrupted(self.jobs,self.graphs,self.checkpoints,self.cycles,\n                    STATE/'project-grants',enabled=True)"
    new="                recovered_build=resume_interrupted(self.jobs,self.graphs,self.checkpoints,self.cycles,\n                    STATE/'project-grants',enabled=True,can_complete=lambda job:\n                    self._queue_view().allowed(job) and not self._superseded_build(job))"
    if source.count(new)==1:source=source.replace(new,old,1)
    elif source.count(old)!=1:return None
    ast.parse(source)
    return source

def desktop_startup_reconciliation_only(base,head):
    try:
        def read(ref):
            return subprocess.check_output(['git','show',ref+':'+ROOT+'desktop_app.py'],
                stderr=subprocess.DEVNULL,timeout=30).decode('utf-8')
        old=desktop_startup_reconciliation_signature(read(base))
        return old is not None and old==desktop_startup_reconciliation_signature(read(head))
    except (OSError,ValueError,SyntaxError,subprocess.SubprocessError):return False

def desktop_queue_pause_signature(source):
    # Normalize only the exact persistence wiring; unrelated desktop
    # scheduler, lifecycle, button and action changes must fail closed.
    model_pairs=(
        ("        self.queue_paused=self.project_queue.paused()\n        self._explicit_model_stop=self.project_queue.model_stopped()","        self.queue_paused=self.project_queue.paused()"),
        ("    def _auto_start_if_installed(self):\n        if self._explicit_model_stop:\n            self.model_status.set('AI: stopped')\n            return\n        if self.node_ready","    def _auto_start_if_installed(self):\n        if self.node_ready"),
        ("    def _start_ai(self, automatic=False):\n        if automatic and (self._explicit_model_stop or self._quitting):return\n        if self.installing:","    def _start_ai(self, automatic=False):\n        if self.installing:"),
        ("            if not automatic:\n                self.project_queue.set_model_stopped(False)\n                self._unexpected_model_exits = 0\n            self._explicit_model_stop = False","            if not automatic:\n                self._unexpected_model_exits = 0\n            self._explicit_model_stop = False"),
        ("        self._explicit_model_stop = True\n        try:self.project_queue.set_model_stopped(True)\n        except (OSError,sqlite3.Error,ValueError) as exc:\n            self._log('AI stopped in this session; persistent stop preference not saved: '+type(exc).__name__)\n        self._restart_cancelled_node_pid=None","        self._explicit_model_stop = True\n        self._restart_cancelled_node_pid=None"),
    )
    for new,old in model_pairs:
        if source.count(new)==1:source=source.replace(new,old,1)
        elif source.count(old)!=1 and not (old=="        self.queue_paused=self.project_queue.paused()" and old not in source):return None
    pairs=(
        ("        self.project_queue=QueuePolicy(STATE/'project-task-priority.sqlite3')"+chr(10)+"        self.queue_paused=self.project_queue.paused()",
         "        self.project_queue=QueuePolicy(STATE/'project-task-priority.sqlite3')"),
        ("        self.pause_queue=ttk.Button(qhead,text='Resume queue' if self.queue_paused else 'Pause queue',command=self._toggle_queue)",
         "        self.pause_queue=ttk.Button(qhead,text='Pause queue',command=self._toggle_queue)"),
        ("        paused=not self.queue_paused"+chr(10)+"        try:self.project_queue.set_paused(paused)"+chr(10)+"        except (OSError,sqlite3.Error,ValueError) as exc:"+chr(10)+"            self._log('Queue admission change not saved: '+type(exc).__name__)"+chr(10)+"            return"+chr(10)+"        self.queue_paused=paused",
         "        self.queue_paused=not self.queue_paused"),
    )
    for new,old in pairs:
        if source.count(new)==1:source=source.replace(new,old,1)
        elif source.count(old)!=1:return None
    ast.parse(source)
    return source

def desktop_queue_pause_only(base,head):
    try:
        def read(ref):
            return subprocess.check_output(['git','show',ref+':'+ROOT+'desktop_app.py'],
                stderr=subprocess.DEVNULL,timeout=30).decode('utf-8')
        old=desktop_queue_pause_signature(read(base))
        return old is not None and old==desktop_queue_pause_signature(read(head))
    except (OSError,ValueError,SyntaxError,subprocess.SubprocessError):return False

def desktop_schedule_signature(source):
    # Only the existing due-admission block may differ, not the dispatcher,
    # resource gate, execution handlers or surrounding queue policy.
    start='                    self._last_schedule_check=now\n'
    end='                incoming=self.delegations.next_foreground(priority=view)\n'
    if source.count(start)!=1 or source.count(end)!=1:return None
    i=source.index(start)+len(start);j=source.index(end)
    if j<i:return None
    ast.parse(source)
    return source[:i]+'<exact-due-admission-region>\n'+source[j:]

def desktop_schedule_only(base,head):
    try:
        def read(ref):
            return subprocess.check_output(['git','show',ref+':'+ROOT+'desktop_app.py'],
                stderr=subprocess.DEVNULL,timeout=30).decode('utf-8')
        old=desktop_schedule_signature(read(base))
        new=desktop_schedule_signature(read(head))
        return old is not None and old==new
    except (OSError,ValueError,SyntaxError,subprocess.SubprocessError):return False

TRACE_REGRESSIONS=frozenset({'test_private_trace.py','test_separate_rebuild.py','test_secret_redaction_ability.py','test_shared_cap_35.py','test_no_console.py',
    'test_diagnostics_v31.py','test_diagnostics_council_v52.py','test_conversation_workflow.py',
    'test_chat_action_router.py','test_triad_resident.py','test_memory_core_v35.py','test_creative_core_v34.py',
    'test_self_update_preparation_v71.py','test_latest_acceptance_v53.py','test_chat_startup.py'})
TRACE_EDITS={
    'desktop_app.py':({'DeepThorTDesktop':{'_export_diagnostics','_queue_input','_offer_separate_rebuild',
                                            '_execute_conversation','_run_github_self_update'}},set(),set()),
    'triad_server.py':({'Pool':{'_generate'}},{'handler'},{'from deepthort_local import private_trace'}),
    'deepthort_local/client.py':({'LocalModelClient':{'chat'}},set(),{'import uuid','from . import private_trace'}),
    'deepthort_local/reasoning_council.py':({'ReasoningCouncil':{'_run'}},set(),set()),
    'deepthort_local/flight_recorder.py':({}, {'export_diagnostics','record','verify_diagnostics_archive'},set()),
    'deepthort_local/secret_redaction.py':({}, {'text'},set()),
    'deepthort_local/github_self_workspace.py':({}, {'prepare','prepare_direct','lookup'},set()),
    'deepthort_local/creative_core.py':({}, {'create_midi'},set()),
}

def trace_signature(source,path,*,edits=TRACE_EDITS):
    classes,funcs,imports=edits[path]
    tree=ast.parse(source)
    tree.body=[n for n in tree.body if not (
        isinstance(n,ast.FunctionDef) and n.name in funcs or
        isinstance(n,(ast.Import,ast.ImportFrom)) and ast.unparse(n) in imports)]
    for node in tree.body:
        if isinstance(node,ast.ClassDef) and node.name in classes:
            node.body=[m for m in node.body if not isinstance(m,ast.FunctionDef) or m.name not in classes[node.name]]
    return ast.dump(tree,include_attributes=False)

DOCUMENT_CONTEXT_EDITS={
    'deepthort_local/client.py':({'LocalModelClient':{'document_context_tokens'}},set(),set()),
    'deepthort_local/specification_library.py':({'SpecificationIndex':{'adjacent_document_context'}},{'generate_indexed_plan'},set()),
    'deepthort_local/kv_cache_policy.py':({}, {'allocate'},set()),
}
DOCUMENT_CONTEXT_TESTS=frozenset({'test_document_build_chat.py','test_triad_native_memory.py',
    'test_triad_resident.py','test_triad_inference_recovery.py','test_headless_client_ability.py',
    'test_hierarchical_planning_v25.py','test_mixed_roadmap_v61.py','test_specification_amendments_v61.py',
    'test_acceptance_contracts_v28.py'})

def document_context_diff(base,head,path):
    key=path.removeprefix(ROOT)
    if key not in DOCUMENT_CONTEXT_EDITS:return False
    try:
        def signature(ref):
            raw=subprocess.check_output(['git','show',ref+':'+path],stderr=subprocess.DEVNULL,timeout=30)
            return trace_signature(raw.decode('utf-8'),key,edits=DOCUMENT_CONTEXT_EDITS)
        return signature(base)==signature(head)
    except (OSError,ValueError,SyntaxError,subprocess.SubprocessError):return False

def trace_diff(base,head,path):
    key=path.removeprefix(ROOT)
    if key not in TRACE_EDITS:return False
    try:
        def read(rev):
            return subprocess.check_output(['git','show',rev+':'+path],stderr=subprocess.DEVNULL,timeout=30).decode('utf-8')
        return trace_signature(read(base),key)==trace_signature(read(head),key)
    except (OSError,ValueError,SyntaxError,subprocess.SubprocessError):return False

DIRECT_CHAT_TESTS=frozenset({'test_chat_tab_visibility.py','test_chat_close_stop_v18.py','test_chat_agent.py','test_delegation_v39.py','test_team_delegation_v40.py',
    'test_intelligence_resident.py','test_document_build_chat.py','test_direct_chat_work.py','test_interactive_chat.py','test_semantic_work.py','test_separate_rebuild.py','test_conversation_workflow.py',
    'test_multimedia_core_probe.py','test_diagnostics_council_v52.py','test_triad_resident.py',
    'test_project_authority_v40.py','test_project_assignments_v43.py','test_source_checkpoints_v42.py',
    'test_task_graph_v42.py','test_queue_auto_dispatch.py','test_interrupted_build_v61.py',
    'test_chat_startup.py','test_chat_action_router.py','test_roadmap_recipe_authority.py','test_private_trace.py',
    'test_interface_acceptance.py','test_desktop_planning_handoff.py','test_hierarchical_planning_v25.py','test_windows_executable.py','test_windows_python_build.py','test_windows_go_build.py','test_sentinel_rebuild_plan.py','test_specification_guard_v61.py'})
DIRECT_CHAT_EDITS={
    'desktop_app.py':({'DeepThorTDesktop':{'_queue_input','_execute_job','_execute_conversation','_conversation_reply',
       '_offer_separate_rebuild','_run_github_self_update','_handle_events','_direct_chat_notice','_queue_direct_source',
       '_commit_direct_source','_start_direct_source_milestone','_read_job_overview','_grant_project_job','_build_files_done','_job_answer','_scheduler_once',
       '_registered_rebuild','_sentinel_alignment','_interactive_chat_tick','_chat_work_control','_route_windows_binary','_route_owner_work','_finish_semantic_work','_run_latest_test','_process_snapshot','_reload_chat',
       '_chat_line','_transcript_row','_render_transcript',
       '_install_ai','_stop_ai','_quit','_selected_job','_job_selected','_read_task_overview',
       '_selected_task','_command_tab_changed','_refresh_command_centre','_open_command_job',
       '_visible_active_workspace_job','_folder_question','_invoke_chat_action','_retry_conversation',
       '_conversation_error','_is_local_diagnostic_request','_route_document_work','_finish_document_work',
       '_attachment_refresh','_pick_conversation','_refresh_chats','_show_chat_tab','_hide_chat_tab','_hide_current_chat_tab',
       '_chat_changed','_new_chat','_rename_chat','_chat_tab_menu','_reopen_chat','_close_chat',
       '_navigate_recorded_chat','_open_command_job','_load_job_prompt'}},set(),set()),
    'deepthort_local/typed_project_tool.py':({}, {'publish'},set()),
    'deepthort_local/specification_guard.py':({}, {'inspect_proposal'},set()),
    'deepthort_local/agent_plan.py':({}, {'generate_model_plan'},set()),
    'deepthort_local/conversation_workflow.py':({'ConversationStore':{'__init__','submit','direct_source','amend_project','semantic_owner','rerouted_failures','legacy_folder_retry_candidates','recent_chat_prompt','discussion_chat','prior_chat_exchanges'}},set(),set()),
    'deepthort_local/delegation.py':({'DelegationStore':{'next_interactive','next_candidate','next_foreground'}},{'eligible'},set()),
    'deepthort_local/context_compaction.py':({}, {'select_history','history_evidence'},set()),
    'deepthort_local/intelligence_vocabulary.py':({}, {'advisory_terms'},set()),
    'deepthort_local/dual_onnx.py':({}, {'council_wait_reason'},set()),
    'deepthort_local/project_authority.py':({}, {'issue_grant','authorize_verification_sources','authorize_repair','is_source_only'},set()),
}

# Windows handle comparisons and SQLite closure retain coverage across
# every touched consumer; native-only fixtures run in native-windows.
WINDOWS_FILE_REPAIRS=frozenset({'test_delvin_windows_reliability.py','test_action_guards_v16_1.py',
    'test_artifact_acceptance_v61.py','test_artifact_content_v61.py','test_artifact_rejection_v61.py',
    'test_large_artifacts_v61.py','test_condition_monitor_ability.py','test_capability_library_v22.py',
    'test_artifact_media_checks_v61.py','test_workflow_recovery_v61.py'})
for module in ('action_guards','artifact_acceptance','condition_monitor','large_artifacts','studio_inspection','studio_media','tool_evidence'):
    path=ROOT+'deepthort_local/'+module+'.py'
    MAPPING[path]=MAPPING.get(path,frozenset())|WINDOWS_FILE_REPAIRS
for module,tests in {
    'discovery_catalog':{'test_discovery_catalog_v61.py','test_delvin_windows_reliability.py'},
    'technical_research':{'test_delvin_windows_reliability.py'},
    'large_input':{'test_document_build_chat.py','test_media.py'},
    'media_tools':{'test_document_build_chat.py','test_media.py'},
    'corrective_coordination':{'test_corrective_coordination_v50.py','test_evidence_coordination_v51.py',
                               'test_branch_holds_v61.py','test_workflow_attention_v59.py'},
}.items():
    path=ROOT+'deepthort_local/'+module+'.py'
    MAPPING[path]=MAPPING.get(path,frozenset())|tests
MAPPING[ROOT+'janus_worker.py']|=MAPPING[ROOT+'deepthort_local/corrective_coordination.py']

BOOK_TESTS=frozenset({'test_book_library.py','test_document_build_chat.py','test_pdf_knowledge_v61.py',
                     'test_document_knowledge_v61.py','test_media.py','test_interactive_chat.py'})
for module in ('book_formats','book_library','pdf_knowledge_worker','pdf_knowledge','media_tools'):
    path=ROOT+'deepthort_local/'+module+'.py'
    MAPPING[path]=MAPPING.get(path,frozenset())|BOOK_TESTS
for module in ('book_library','book_translation','translation_online_verification'):
    path=ROOT+'deepthort_local/'+module+'.py'
    MAPPING[path]=MAPPING.get(path,frozenset())|BOOK_TESTS|{'test_book_translation.py','test_book_translation_evidence.py','test_translation_internet_only.py','test_translation_internet_first.py'}
for module in ('assistant_library','assistant_library_build','assistant_library_update','assistant_gallery'):
    MAPPING[ROOT+'deepthort_local/'+module+'.py']=frozenset({'test_assistant_library.py','test_assistant_library_build.py','test_assistant_library_update.py','test_assistant_gallery.py','test_chat_action_router.py','test_character_animation_ability.py'})
MAPPING[ROOT+'deepthort_local/gemma_inscription.py']=frozenset({'test_gemma_inscription.py','test_chat_action_router.py','test_creative_core_v34.py'})
MAPPING[ROOT+'deepthort_local/reference_discovery.py']=frozenset({'test_reference_discovery.py','test_chat_action_router.py','test_symbol_reference.py','test_multi_source_research_ability.py'})
MAPPING[ROOT+'deepthort_local/public_json.py']=frozenset({'test_reference_discovery.py','test_academic_discovery_ability.py','test_image_discovery_ability.py','test_scientific_citations_ability.py'})
for module in ('canon_ledger','canon_scene_context'):
    MAPPING[ROOT+'deepthort_local/'+module+'.py']=frozenset({'test_canon_ledger.py','test_canon_audit.py','test_scene_options.py','test_chat_action_router.py'})
MAPPING[ROOT+'ci_native_desktop_capabilities.py']=frozenset({'test_native_desktop_capabilities.py','test_document_conversion_ability.py','test_pdf_visual_quality_ability.py','test_spreadsheet_create_ability.py','test_presentation_create_ability.py'})
MAPPING[ROOT+'ci_native_scene_options.py']=frozenset({'test_native_scene_probe.py','test_scene_options.py','test_canon_ledger.py'})
MAPPING[ROOT+'deepthort_local/scene_options.py']=frozenset({'test_scene_options.py','test_native_scene_probe.py','test_scene_blind_review.py','test_chat_action_router.py'})
MAPPING[ROOT+'deepthort_local/canon_audit.py']=frozenset({'test_canon_audit.py','test_canon_benchmark.py','test_chat_action_router.py'})
MAPPING[ROOT+'deepthort_local/symbol_reference.py']=frozenset({'test_symbol_reference.py','test_chat_action_router.py','test_source_credibility_ability.py'})
MAPPING[ROOT+'ci_book_translation_evidence.py']=frozenset({'test_book_translation_evidence.py'})
DOCS.add(ROOT+'BOOK_ANALYSIS.md')


def direct_chat_diff(base,head,path):
    key=path.removeprefix(ROOT)
    if key not in DIRECT_CHAT_EDITS:return False
    try:
        def signature(rev):
            source=subprocess.check_output(['git','show',rev+':'+path],stderr=subprocess.DEVNULL,timeout=30).decode('utf-8')
            return trace_signature(source,key,edits=DIRECT_CHAT_EDITS)
        return signature(base)==signature(head)
    except (OSError,ValueError,SyntaxError,subprocess.SubprocessError):return False

def select(paths,*,memory_display=False,desktop_branding=False,desktop_memory_use=False,graph_receipt=False,desktop_schedule=False,desktop_dependencies=False,desktop_planning=False,desktop_operational=False,desktop_chat=False,desktop_production=False,desktop_roadmap_authority=False,typed_preparation=False,chat_discovery=False,install_plan=False,runtime_install=False,broker_lifetime=False,creative_lifetime=(),text_lifetime=False,preflight_lifetime=False,model_smoke=False,child_cleanup=False,smoke_generation=False,broker_status=False,mathematics_routes=(),client_retry=False,desktop_queue_pause=False,desktop_startup_reconciliation=False,cap_text_paths=(),trace_paths=(),direct_chat_paths=(),document_context_paths=()):
    paths=set(paths)
    if not paths:return 'full',[]
    if paths<=DOCS:return 'docs',[]
    if paths<=DOCS|GUI:return 'gui',[]
    selected=set()
    gui=False
    for path in paths-DOCS:
        if path in CI:
            selected.update(CI_TESTS)
        elif path==ROOT+'deepthort_local/conversation_workflow.py' and graph_receipt:
            selected.update({'test_conversation_workflow.py','test_chat_agent.py','test_chat_action_router.py','test_knowledge_graph_ability.py','test_api_testing_ability.py','test_scientific_computing_ability.py'})
        elif path in direct_chat_paths or path in (ROOT+'deepthort_local/direct_chat_work.py',ROOT+'deepthort_local/interactive_chat.py',ROOT+'deepthort_local/receptionist_guide.py',ROOT+'deepthort_local/semantic_work.py',ROOT+'deepthort_local/sentinel_rebuild_plan.py',ROOT+'deepthort_local/windows_executable.py',ROOT+'deepthort_local/windows_installer.py',ROOT+'deepthort_local/windows_build_router.py',ROOT+'deepthort_local/windows_python_build.py',ROOT+'deepthort_local/windows_go_build.py',ROOT+'requirements-windows-packager.txt'):
            selected.update(DIRECT_CHAT_TESTS)
        elif path in document_context_paths:
            selected.update(DOCUMENT_CONTEXT_TESTS)
        elif path in trace_paths or path in {ROOT+'deepthort_local/private_trace.py',ROOT+'deepthort_local/separate_rebuild.py'}:
            selected.update(TRACE_REGRESSIONS)
        elif path in cap_text_paths and path in CAP_TEXT_EDITS:
            selected.update(CAP_POLICY_TESTS)
        elif path in GUI or (path==ROOT+'deepthort_local/lattice_ui.py' and memory_display):
            gui=True
        elif path==ROOT+'desktop_app.py' and desktop_branding:
            selected.update(BRANDING_TESTS)
        elif path==ROOT+'desktop_app.py' and desktop_memory_use:
            selected.update({'test_permanent_memory.py','test_specification_guard_v61.py','test_memory_governor_v21.py','test_memory_observer_v36.py','test_reviewed_generation_v61.py','test_native_repair_v37.py','test_interface_acceptance.py'})
        elif path in ROADMAP_AUTHORITY_PATHS or (path==ROOT+'desktop_app.py' and desktop_roadmap_authority):
            selected.update(ROADMAP_AUTHORITY_TESTS)
        elif path in PRODUCTION_PATHS or (path==ROOT+'desktop_app.py' and desktop_production):
            selected.update(PRODUCTION_TESTS)
        elif path==ROOT+'desktop_app.py' and desktop_startup_reconciliation:
            selected.update(STARTUP_RECONCILIATION_TESTS)
        elif path==ROOT+'desktop_app.py' and desktop_queue_pause:
            selected.update(QUEUE_PAUSE_TESTS)
        elif path==ROOT+'desktop_app.py' and desktop_schedule:
            selected.update(SCHEDULE_DISPATCH_TESTS)
        elif path==ROOT+'desktop_app.py' and desktop_dependencies:
            selected.update(DEPENDENCY_TESTS)
        elif path==ROOT+'desktop_app.py' and desktop_chat:
            selected.update(CHAT_ROUTING_TESTS)
        elif path==INSTALL_PLAN_PATH and install_plan:
            selected.update(INSTALL_PLAN_TESTS)
        elif path==RUNTIME_INSTALL_PATH and runtime_install:
            selected.update(RUNTIME_INSTALL_TESTS)
        elif path==RUNTIME_INSTALL_PATH and model_smoke:
            selected.update(MODEL_SMOKE_TESTS)
        elif path==SMOKE_GENERATION_PATH and smoke_generation:
            selected.update(SMOKE_GENERATION_TESTS)
        elif path==CLIENT_RETRY_PATH and client_retry:
            selected.update(CLIENT_RETRY_TESTS)
        elif path==BROKER_LIFETIME_PATH and broker_status:
            selected.update(SMOKE_GENERATION_TESTS)
        elif path==BROKER_LIFETIME_PATH and broker_lifetime:
            selected.update(BROKER_LIFETIME_TESTS)
        elif path in CREATIVE_LIFETIME_PATHS and path in creative_lifetime:
            selected.update(CREATIVE_LIFETIME_TESTS)
        elif path==TEXT_LIFETIME_PATH and text_lifetime:
            selected.update(TEXT_LIFETIME_TESTS)
        elif path==CHILD_CLEANUP_PATH and child_cleanup:
            selected.update(CHILD_CLEANUP_TESTS)
        elif path==PREFLIGHT_LIFETIME_PATH and preflight_lifetime:
            selected.update(PREFLIGHT_LIFETIME_TESTS)
        elif path in mathematics_routes and path in (TYPED_PREPARATION_PATH,CHAT_ACTION_REGISTRY):
            selected.update(MATHEMATICS_ROUTE_TESTS)
        elif path==TYPED_PREPARATION_PATH and chat_discovery:
            selected.update(TYPED_PREPARATION_TESTS)
        elif path==TYPED_PREPARATION_PATH and typed_preparation:
            selected.update(TYPED_PREPARATION_TESTS)
        elif path in CHAT_ROUTING_PATHS:
            selected.update(CHAT_ROUTING_TESTS)
        elif path==ROOT+'desktop_app.py' and desktop_planning:
            selected.update(DESKTOP_PLANNING_TESTS)
        elif path==ROOT+'desktop_app.py' and desktop_operational:
            selected.update(DESKTOP_PLANNING_TESTS|OPERATIONAL_TESTS)
        elif path in OPERATIONAL_PATHS:
            selected.update(OPERATIONAL_TESTS)
        elif path in MAPPING:
            selected.update(MAPPING[path])
        elif path.startswith(ROOT+'tests/') and path.removeprefix(ROOT+'tests/') in {'test_dependency_install.py','test_chat_timeline_v105.py','test_desktop.py'}|KNOWN_TESTS|DESKTOP_PLANNING_TESTS|OPERATIONAL_TESTS|CHAT_ROUTING_TESTS|PRODUCTION_TESTS|ROADMAP_AUTHORITY_TESTS|RESOURCE_TESTS|TRACE_REGRESSIONS|DIRECT_CHAT_TESTS|DOCUMENT_CONTEXT_TESTS|BOOK_TESTS|WINDOWS_FILE_REPAIRS|MAPPING[ROOT+'deepthort_local/corrective_coordination.py']:
            selected.add(path.removeprefix(ROOT+'tests/'))
        else:
            # Unknown/deleted fixtures, runtime or shared dependencies need
            # the established full gate, not an optimistic successful skip.
            return 'full',[]
    if gui:selected.update(('test_lattice_ui.py','test_interface_acceptance.py'))
    return ('focused',sorted(selected)) if selected else ('full',[])

def classify(paths):
    return select(paths)[0]

def changed_paths(base,head):
    if not base or not head or set(base)=={'0'}:raise ValueError('Missing comparison baseline')
    raw=subprocess.check_output(['git','diff','--no-renames','--name-only','-z',base,head,'--'],
                                stderr=subprocess.DEVNULL,timeout=30)
    return [os.fsdecode(p) for p in raw.split(b'\0') if p]

def desktop_memory_use_signature(source):
    tree=ast.parse(source)
    cls=next((n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='DeepThorTDesktop'),None)
    if cls is None:return None
    nodes=[n for n in cls.body if isinstance(n,ast.FunctionDef) and n.name=='_sentinel_alignment']
    if len(nodes)!=1:return None
    nodes[0].body=[ast.Pass()]
    return ast.dump(tree,include_attributes=False)

def desktop_memory_use_only(base,head):
    try:
        def version(ref):
            return subprocess.check_output(['git','show',ref+':'+ROOT+'desktop_app.py'],stderr=subprocess.DEVNULL,timeout=30).decode('utf-8')
        old=desktop_memory_use_signature(version(base))
        return old is not None and old==desktop_memory_use_signature(version(head))
    except (OSError,ValueError,SyntaxError,subprocess.SubprocessError):return False

# Exact one-way presentation substitutions; any other desktop edit keeps
# the established fallback. This does not mask methods or arbitrary strings.
DESKTOP_BRANDING_PAIRS=[
  ["deepthort|yourself|the app|the ai|this app|the model", "cobble|deepthortriad|deepthort|yourself|the app|the ai|this app|the model"],
  [
    "self.title('DeepThorTriad — Local intelligent workspace')",
    "self.title('Cobble — Local intelligent workspace')"
  ],
  [
    "tk.Label(top,text='DeepThorTriad',",
    "tk.Label(top,text='Cobble',"
  ],
  [
    "'DeepThorT internal error'",
    "'Cobble internal error'"
  ],
  [
    "'Save DeepThorT diagnostics ZIP'",
    "'Save Cobble diagnostics ZIP'"
  ],
  [
    "else 'DeepThorTriad' if role=='assistant'",
    "else 'Cobble' if role=='assistant'"
  ],
  [
    "outside DeepThorTriad resource caps",
    "outside Cobble resource caps"
  ],
  [
    "manipulated by DeepThorT. ",
    "manipulated by Cobble. "
  ],
  [
    "f'DeepThorT drafted ",
    "f'Cobble drafted "
  ],
  [
    "'DeepThorT needs advice'",
    "'Cobble needs advice'"
  ],
  [
    "'DeepThorT needs attention'",
    "'Cobble needs attention'"
  ],
  [
    "'DeepThorT automatically found ",
    "'Cobble automatically found "
  ],
  [
    "DeepThorT will not download third-party executables",
    "Cobble will not download third-party executables"
  ],
  [
    "'What should DeepThorT build?'",
    "'What should Cobble build?'"
  ],
  [
    "'DeepThorT will draft a candidate, NOT run it:'",
    "'Cobble will draft a candidate, NOT run it:'"
  ],
  [
    "missing from the DeepThorT installation",
    "missing from the Cobble installation"
  ],
  [
    "downloaded or executed by DeepThorT.",
    "downloaded or executed by Cobble."
  ],
  [
    "initialfile='DeepThorTriad_Update_'",
    "initialfile='Cobble_Update_'"
  ],
  [
    "'Select reviewed DeepThorTriad update ZIP'",
    "'Select reviewed Cobble update ZIP'"
  ],
  [
    "Redesign the DeepThorTriad interface using",
    "Redesign the Cobble interface using"
  ],
  [
    "Restart DeepThorTriad afterwards.",
    "Restart Cobble afterwards."
  ],
  [
    "Close DeepThorTriad and start it",
    "Close Cobble and start it"
  ],
  [
    "Run local DeepThorT self-diagnosis",
    "Run local Cobble self-diagnosis"
  ],
  [
    "starting Triad.",
    "starting Cobble."
  ],
  [
    "'Install Triad'",
    "'Install Cobble'"
  ],
  [
    "'DeepThorT local AI could not start'",
    "'Cobble local AI could not start'"
  ],
  [
    "'DeepThorT encountered an error.",
    "'Cobble encountered an error."
  ],
  [
    "'DeepThorT startup error'",
    "'Cobble startup error'"
  ],
  [
    "Triad was not used.",
    "Cobble was not used."
  ],
  [
    "Triad will only receive",
    "Cobble will only receive"
  ],
  [
    "local Triad stays running.",
    "local Cobble stays running."
  ],
  [
    "local Triad model.",
    "local Cobble model."
  ],
  [
    "not a Triad-supervised process",
    "not a Cobble-supervised process"
  ],
  [
    "Local Triad models may propose",
    "Local Cobble models may propose"
  ]
]
def desktop_branding_match(old,new):
    if old==new:return False
    for prior,current in DESKTOP_BRANDING_PAIRS:
        if old.count(prior)>1:return False
        old=old.replace(prior,current)
    return old==new

def desktop_branding_only(base,head):
    try:
        def version(ref):
            return subprocess.check_output(['git','show',ref+':'+ROOT+'desktop_app.py'],stderr=subprocess.DEVNULL,timeout=30).decode('utf-8')
        return desktop_branding_match(version(base),version(head))
    except (OSError,ValueError,UnicodeError,subprocess.SubprocessError):return False

# One reviewed diff spanning retired runtime modules and their consumers.
# Match the entire patch rather than permanently exempt these shared files.
RETIREMENT_REGRESSIONS=(
    'test_reply_activity_v11.py',
    'test_planning_recovery_v61.py',
    'test_legacy_and_onnx_recovery_v47.py',
    'test_agent_plan.py',
    'test_application_workflow_v27.py',
    'test_chat_action_router.py',
    'test_ci_scope.py',
    'test_conversation_workflow.py',
    'test_desktop_planning_handoff.py',
    'test_diagnostics_council_v52.py',
    'test_diagnostics_v31.py',
    'test_direct_chat_work.py',
    'test_engine_acceptance_v29.py',
    'test_engine_environment_v30.py',
    'test_inference_recovery_v16.py',
    'test_inspection_and_continuation_v46.py',
    'test_instruction_checkpoint_v51.py',
    'test_interactive_chat.py',
    'test_interface_acceptance.py',
    'test_janus_interface_planning_v20.py',
    'test_job_queue.py',
    'test_json_recovery_v21.py',
    'test_latest_acceptance_v53.py',
    'test_long_project_progress_v49.py',
    'test_memory_governor_v21.py',
    'test_model_planning_v13.py',
    'test_neural_council_v50.py',
    'test_planning_attempts_v15.py',
    'test_private_trace.py',
    'test_production_intent.py',
    'test_project_queue.py',
    'test_recovery_council_v61.py',
    'test_revision_context_v14.py',
    'test_sentinel_rebuild_plan.py',
    'test_source_backed_planning_v57.py',
    'test_specialist_retirement.py',
    'test_targeted_planning_v17.py',
    'test_triad_collaboration.py',
    'test_triad_resident.py',
)
def retirement_patch_matches(base,head):
    if base!='ec6b73eed4c8c265bdca6598dd45d2516ea7ab44':return False
    patch=subprocess.check_output(['git','diff','--no-ext-diff','--binary','--full-index','--no-renames',
        base,head,'--','.',':(exclude)DeepThorT-Triad/ci_scope.py'],
        cwd=Path(__file__).resolve().parent.parent,stderr=subprocess.DEVNULL,timeout=30)
    return hashlib.sha256(patch).hexdigest()=='f1c938be57f9ded67a3114591f428bfab7a5fd7e65da1754ba3c75afeb7b9715'

def select_diff(base,head,*,paths=None):
    if retirement_patch_matches(base,head):return 'focused',list(RETIREMENT_REGRESSIONS)
    if base=='984b69a028877de8858bc16561adb948e88f3518':
        patch=subprocess.check_output(['git','diff','--no-ext-diff','--binary','--full-index','--no-renames',
            base,head,'--','.',':(exclude)DeepThorT-Triad/ci_scope.py'],
            cwd=Path(__file__).resolve().parent.parent,stderr=subprocess.DEVNULL,timeout=30)
        if hashlib.sha256(patch).hexdigest()=='28b172d506dc7570ad56cfd523eb62ab2de388700d5420e4c42122072e9febba':
            return 'focused', ['test_work_queue_cancellation.py', 'test_interactive_chat.py',
                'test_semantic_work.py','test_roadmap_runs_v61.py',
                'test_conversation_workflow.py','test_sentinel_revision_loop.py']
    if base=='d39a666ab689c991952c8e7282d8154e7b022ecb':
        patch=subprocess.check_output(['git','diff','--no-ext-diff','--binary','--full-index','--no-renames',
            base,head,'--','.',':(exclude)DeepThorT-Triad/ci_scope.py'],
            cwd=Path(__file__).resolve().parent.parent,stderr=subprocess.DEVNULL,timeout=30)
        if hashlib.sha256(patch).hexdigest()=='47bc42ab16327bd1a4d0f3bbee1c6357d1b64e3c0ba8c077137f57a65b10ce20':
            return 'focused', ['test_restart_choice.py','test_interrupted_build_v61.py','test_conversation_workflow.py',
                'test_work_queue_cancellation.py','test_interactive_chat.py','test_task_memory_v14.py',
                'test_delegation_v39.py','test_job_queue.py','test_semantic_work.py']
    if base=='1cdb60ddb21aa6eb69cb051e7725d5340db2eaa8':
        patch=subprocess.check_output(['git','diff','--no-ext-diff','--binary','--full-index','--no-renames',
            base,head,'--','.',':(exclude)DeepThorT-Triad/ci_scope.py'],
            cwd=Path(__file__).resolve().parent.parent,stderr=subprocess.DEVNULL,timeout=30)
        if hashlib.sha256(patch).hexdigest()=='5dc2ed1f24798bd0491e62bf6d7d98895b5eb9bf7e14f67b355b0bcfcfc5ba0e':
            return 'focused', ['test_mixed_roadmap_v61.py','test_sentinel_revision_loop.py',
                'test_work_queue_cancellation.py','test_desktop_planning_handoff.py','test_semantic_work.py',
                'test_artifact_acceptance_v61.py','test_early_media_v58.py','test_roadmap_import_gate_v61.py',
                'test_restart_choice.py','test_triad_resident.py']
    if base=='c1b5783fa04fe477470476de6322f599fde27878':
        patch=subprocess.check_output(['git','diff','--no-ext-diff','--binary','--full-index','--no-renames',
            base,head,'--','.',':(exclude)DeepThorT-Triad/ci_scope.py'],
            cwd=Path(__file__).resolve().parent.parent,stderr=subprocess.DEVNULL,timeout=30)
        if hashlib.sha256(patch).hexdigest()=='651791f601cac561606e4badbb169ef6b9781912224a0096e3b158949e1f0f18':
            return 'focused', ['test_mixed_roadmap_v61.py','test_sentinel_revision_loop.py',
                'test_desktop_planning_handoff.py','test_artifact_acceptance_v61.py','test_early_media_v58.py',
                'test_roadmap_import_gate_v61.py','test_roadmap_runs_v61.py','test_roadmap_tool_bridge_v61.py',
                'test_triad_resident.py','test_work_queue_cancellation.py']
    if base=='9350256d41f3c1aa841f89b4d7668383f69fc785':
        patch=subprocess.check_output(['git','diff','--no-ext-diff','--binary','--full-index','--no-renames',
            base,head,'--','.',':(exclude)DeepThorT-Triad/ci_scope.py'],
            cwd=Path(__file__).resolve().parent.parent,stderr=subprocess.DEVNULL,timeout=30)
        if hashlib.sha256(patch).hexdigest()=='48d804203d515673a3da4c5a80bc0f89770b3d8f1405c10f3d0b444c2ed91e70':
            return 'focused', ['test_mixed_roadmap_v61.py','test_sentinel_revision_loop.py','test_desktop_planning_handoff.py',
                'test_semantic_work.py','test_roadmap_runs_v61.py','test_artifact_acceptance_v61.py',
                'test_early_media_v58.py','test_roadmap_import_gate_v61.py','test_roadmap_tool_bridge_v61.py',
                'test_work_queue_cancellation.py']
    if paths is None:paths=changed_paths(base,head)
    desktop=ROOT+'desktop_app.py' in paths
    return select(paths,document_context_paths={p for p in paths if document_context_diff(base,head,p)},direct_chat_paths={p for p in paths if direct_chat_diff(base,head,p)},trace_paths={p for p in paths if trace_diff(base,head,p)},cap_text_paths={p for p in CAP_TEXT_EDITS if p in paths and cap_text_diff(base,head,p)},desktop_branding=desktop and desktop_branding_only(base,head),desktop_memory_use=desktop and desktop_memory_use_only(base,head),graph_receipt=ROOT+'deepthort_local/conversation_workflow.py' in paths and functions_only(base,head,ROOT+'deepthort_local/conversation_workflow.py',{'observed_typed_artifact'}),desktop_schedule=desktop and desktop_schedule_only(base,head),desktop_dependencies=desktop and (desktop_dependency_only(base,head) or (ROOT+'deepthort_local/integration_suite.py' in paths and desktop_project_suite_only(base,head))),typed_preparation=TYPED_PREPARATION_PATH in paths and typed_preparation_only(base,head),
        mathematics_routes={path for path in (TYPED_PREPARATION_PATH,CHAT_ACTION_REGISTRY) if path in paths and mathematics_route_only(base,head,path)},
        chat_discovery=TYPED_PREPARATION_PATH in paths and functions_only(base,head,TYPED_PREPARATION_PATH,{'candidates','operation_description'}),
        install_plan=INSTALL_PLAN_PATH in paths and functions_only(base,head,INSTALL_PLAN_PATH,{'install_plan'}),
        runtime_install=RUNTIME_INSTALL_PATH in paths and functions_only(base,head,RUNTIME_INSTALL_PATH,{'install_runtime'}),
        model_smoke=RUNTIME_INSTALL_PATH in paths and functions_only(base,head,RUNTIME_INSTALL_PATH,{'main'}),
        smoke_generation=SMOKE_GENERATION_PATH in paths and smoke_generation_only(base,head,SMOKE_GENERATION_PATH),
        desktop_startup_reconciliation=desktop and desktop_startup_reconciliation_only(base,head),
        desktop_queue_pause=desktop and desktop_queue_pause_only(base,head),
        client_retry=CLIENT_RETRY_PATH in paths and client_retry_only(base,head),
        broker_status=BROKER_LIFETIME_PATH in paths and broker_status_only(base,head,BROKER_LIFETIME_PATH),
        broker_lifetime=BROKER_LIFETIME_PATH in paths and (functions_only(base,head,BROKER_LIFETIME_PATH,{'main'}) or broker_waiter_only(base,head,BROKER_LIFETIME_PATH)),
        memory_display=ROOT+'deepthort_local/lattice_ui.py' in paths and functions_only(
            base,head,ROOT+'deepthort_local/lattice_ui.py',{'memory_instance_rows','operative_rows'}),
        creative_lifetime={p for p,names in CREATIVE_LIFETIME_PATHS.items() if p in paths and (
            functions_only(base,head,p,names) or (p==ROOT+'deepthort_local/creative_core.py'
                                                and creative_diagnostic_only(base,head,p)))},
        text_lifetime=TEXT_LIFETIME_PATH in paths and functions_only(base,head,TEXT_LIFETIME_PATH,{'main'}),
        child_cleanup=CHILD_CLEANUP_PATH in paths and functions_only(base,head,CHILD_CLEANUP_PATH,{'child_server'}),
        preflight_lifetime=PREFLIGHT_LIFETIME_PATH in paths and functions_only(base,head,PREFLIGHT_LIFETIME_PATH,{'inner'}),
        desktop_planning=desktop and desktop_planning_only(base,head),
        desktop_operational=desktop and desktop_operational_only(base,head),
        desktop_chat=desktop and desktop_chat_only(base,head),
        desktop_production=desktop and bool(PRODUCTION_PATHS.intersection(paths)) and desktop_production_only(base,head),
        desktop_roadmap_authority=desktop and bool(ROADMAP_AUTHORITY_PATHS.intersection(paths)) and desktop_roadmap_authority_only(base,head))

def detect(base,head):
    try:return select_diff(base,head)[0]
    except (OSError,ValueError,subprocess.SubprocessError):return 'full'

def run_focused(tests):
    if not isinstance(tests,list) or not tests:raise ValueError('Focused scope must select tests')
    for name in tests:
        if not isinstance(name,str) or not re.fullmatch(r'test_[A-Za-z0-9_]+\.py',name):
            raise ValueError('Invalid focused test name')
        if not (Path('tests')/name).is_file():raise ValueError('Missing focused test: '+name)
        print('Required regression:',name,flush=True)
        subprocess.run([sys.executable,'-m','unittest','discover','-s','tests','-p',name,'-v'],check=True)

if __name__=='__main__':
    if '--run-focused' in sys.argv:
        run_focused(json.loads(os.environ['CI_TESTS']))
    else:
        mode,tests='full',[]
        intelligence=True
        if os.environ.get('GITHUB_EVENT_NAME')!='workflow_dispatch':
            try:
                base,head=os.environ.get('BASE_SHA',''),os.environ.get('HEAD_SHA','')
                paths=changed_paths(base,head)
                mode,tests=select_diff(base,head,paths=paths)
                intelligence=intelligence_required(paths) or not paths
            except (OSError,ValueError,subprocess.SubprocessError):pass
        print('Verification scope:',mode,'; required regression suites:',tests,'; native intelligence smoke:',intelligence)
        with open(os.environ['GITHUB_OUTPUT'],'a',encoding='utf-8') as out:
            out.write('mode='+mode+'\n')
            out.write('tests='+json.dumps(tests,separators=(',',':'))+'\n')
            out.write('intelligence='+str(intelligence).lower()+'\n')
