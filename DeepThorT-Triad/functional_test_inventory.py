"""Print the exact Cobble operation test design. Does not execute tests or tools.

A mapped suite is a candidate evidence source, never a pass. GUI coverage and
installed checks are tracked separately because routing is not execution.
"""
from __future__ import annotations

import json
from pathlib import Path

ROOT=Path(__file__).resolve().parent
TABS=('Chats','Work queue','File review','Tasks','Processes','Team coordination',
      'Computer & Tools','Files & Images','Command Centre','Approvals & PC Activity',
      'Knowledge & Memory','Studio','Settings & Integrations')

GROUPED={
    'application_workflow_v27': 'android_emulator android_game_compilation autonomous_research collision_testing '
        'container_management database_backup database_restore end_to_end_testing game_project_generation '
        'level_generation npc_behaviour webpage_elements website_control_selection website_navigation world_generation',
    'owned_window_input': 'background_desktop controller_input gui_operation keyboard_control live_screen mouse_control visual_gameplay',
    'website_crawling_ability': 'browser_authenticated browser_authenticated_research browser_automation browser_devtools '
        'webpage_elements website_control_selection website_file_download website_file_upload website_form_completion website_navigation',
    'browser_form_assist':'browser_authenticated_form',
    'logo_generation_ability':'editable_graphic',
    'image_composition_ability':'layered_image',
    'texture_generation_ability':'game_asset_generation',
    'model_format_conversion_ability':'model_format_export',
    'video_trimming_ability':'video_highlights video_interpretation video_motion_tracking video_timeline',
    'video_interpretation_lifetime':'video_interpretation',
    'windows_control_identity_ability':'gui_operation',
    'intelligence_mode_platform_fixtures':'browser_devtools',
    'assistant_library_build':'assistant_library_build',
    'assistant_library_update':'assistant_library_update',
    'assistant_library':'assistant_library_build assistant_library_update',
    'assistant_gallery':'assistant_library_build assistant_library_update',
    'gemma_inscription':'gemma_inscription',
    'reference_discovery':'reference_discovery',
    'symbol_reference':'symbol_reference',
    'canon_ledger':'canon_ledger canon_scene_context',
    'canon_audit':'canon_audit',
    'native_scene_probe':'canon_audit scene_options canon_scene_context',
    'scene_options':'scene_options',
    'timeline_study':'timeline_study',
    'owned_webview_search':'owned_webview_search',
    'canon_series':'canon_series_plan canon_chapter canon_series_assemble',
    'canon_saga_audit':'canon_saga_audit canon_chapter_rebase approved_canon_plan canon_series_assemble',
    'canon_book_export':'canon_epub_export canon_docx_export',
    'ci_canon_series_evidence':'canon_series_plan canon_chapter canon_series_assemble',
    'canon_quest':'canon_quest',
    'ci_canon_quest_evidence':'canon_quest',
    'acoustic_runtime_bank':'acoustic_runtime_bank',
    'ci_acoustic_bank_evidence':'acoustic_runtime_bank',
    'acoustic_propagation':'acoustic_propagation',
    'ci_native_audio_tools':'acoustic_propagation',
    'instrument_stage':'instrument_stage',
    'ci_instrument_stage_evidence':'instrument_stage',
}

def suite(name):
    return 'test_'+name+'.py'


def desktop_case(ident):
    """Deterministic test design for designer-owned desktop action classes."""
    if ident.startswith(('show_github','show_gmail','show_drive','show_social','show_openai','network_permissions')):
        return ('account_transport_fixture',['account_conversation_ability'],
                'Confirm correct account and permission scope with a disposable transport; deny wrong identity; verify exact read or simulated receipt. No live mail, posts or publishing.')
    if ident=='install_vision':
        return ('isolated_vision_install',['pinned_vision_download','media'],
                'Verify exact portable runtime, JS lock and all pinned model members; independently run native vision in the installed app. Never count import or mocked captions as actual inference.')
    if ident=='analyze_image':
        return ('native_attachment_vision',['media','pinned_vision_download','interface_acceptance'],
                'Run real installed offline model on distinct synthetic images, bind each observation to original bytes and path, reject swaps or changes, and distinguish observation from verified fact.')
    if ident.startswith(('install_','approve_tool_install','approve_inspected_install','review_self_installation','review_self_rollback','rollback_interface','run_github_self_update','run_interface_self_update','review_interface','export_github')):
        return ('isolated_install',['dependency_install','self_installation_ability','reviewed_install_v38'],
                'Run only in an isolated install target with fixed payload; verify versions or output bytes and data preservation; refuse stale or mismatched targets.')
    if ident.startswith(('queue_','cancel_','pause_queue','resume_','retry_','scheduled_','condition_monitor','event_trigger','open_selected_job','refresh_jobs','link_task','unlink_task','inspect_task')):
        return ('durable_workflow',['queue_auto_dispatch','scheduled_tasks_ability','project_queue'],
                'Use disposable project and chat IDs; compare exact persisted transition and visible result; reopen state and check scope, cancellation, duplicate dispatch and unsupported actions.')
    if ident.startswith(('export_diag','locate_diag','diagnose','run_latest_test','stop_latest_test','run_quiet','stop_quiet','run_isolated','stop_isolated')):
        return ('diagnostics_and_checks',['latest_acceptance_v53','quiet_playtest_v44','interface_acceptance'],
                'Use an isolated fixture, run the selected check, inspect result and output receipt; exercise stop or failure without reporting a pass or changing live state.')
    if ident.startswith(('review_document','review_pdf','analyze_image','asset_import','show_audio','show_neural','show_dialogue',
                        'show_podcast','show_reaper','show_blender','show_musical','show_instrument','show_multilingual','show_speech')):
        return ('file_or_media',['application_workflow_v27','interface_acceptance'],
                'Use known local input; reopen or decode the output and compare contents; distinguish native backend, absent prerequisite, preview and verified render.')
    if ident in {'coverage','dependency_audit','dotnet_test','git_history','git_status','godot_validate','integration_tests',
                 'npm_test','python_tests','security_scan','run_project_check','verify_build'}:
        return ('development_check',['integration_suite_ability','windows_python_build','windows_go_build'],
                'Use disposable benign source with known positive and negative results; prove observed process exit and artifact/test receipt, not a command preview.')
    return ('desktop_state',['interface_acceptance','lattice_ui'],
            'Invoke the bound control in a disposable workspace; compare visible or persisted preconditions and outcomes, including rejection of invalid context and preserving unrelated state.')


def build(root=ROOT):
    rows=json.loads((root/'deepthort_local/chat_actions.json').read_text('utf-8'))
    available={p.name for p in (root/'tests').glob('test_*.py')}
    result=[]
    for row in rows:
        ident=row['id']
        if ident.startswith('tool.'):
            module=ident.partition('.')[2]
            direct=suite(module+'_ability')
            suites=([direct] if direct in available else [])+[
                suite(name) for name,modules in GROUPED.items() if module in modules.split() and suite(name) in available]
            category='typed_project_tool'
            test_design=('Submit a valid typed fixture through the reviewed operation; assert actual output with an independent reader, known result or receipt. '
                         'Reject malformed, stale and out-of-scope input. Use disposable fixtures; optional dependencies and live services must be reported separately.')
        else:
            category,names,test_design=desktop_case(ident)
            suites=[suite(n) for n in names if suite(n) in available]
        result.append({'operation':ident,'label':row['label'],'handler':row['method'],
                       'category':category,'candidate_suites':suites,'scenario':test_design,
                       'status':'design_only' if suites else 'needs_test_binding'})
    return {'schema':'cobble-functional-test-inventory-v1','note':'Candidate suites and plans only, not test results.',
            'gui_tabs':[{'tab':title,'candidate_suite':'test_interface_acceptance.py',
                         'scenario':'Navigate, exercise representative control, verify resulting state and that chat draft is preserved.'}
                        for title in TABS],
            'operations':result}


if __name__=='__main__':
    print(json.dumps(build(),ensure_ascii=True,indent=2))
