"""Hosted exact installed desktop dependency and artifact checks. No owner state."""
from __future__ import annotations
import argparse
import contextlib
import hashlib
import json
import os
from pathlib import Path
import re
import sys
import unittest

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from ci_native_gemma_midi import hosted_paths

# Existing pure, synthetic artifact tests. Their test inputs and original
# implementation ship with the exact installer. No account or model access.
SUITES=('test_document_conversion_ability','test_pdf_document_ability',
        'test_pdf_diagrams_ability','test_pdf_layout_ability','test_pdf_visual_quality_ability',
        'test_pdf_page_edit_ability','test_pdf_table_extraction_ability',
        'test_word_document_ability','test_spreadsheet_create_ability',
        'test_spreadsheet_edit_ability','test_spreadsheet_formula_ability',
        'test_presentation_create_ability','test_presentation_edit_ability',
        'test_presentation_template_ability','test_contract_policy_review_ability',
        'test_queue_atomic_transitions')


def verify_artifacts(probes):
    if set(probes)!={'documents','scheduled_recovery','diagnostics_archive'}:
        raise RuntimeError('Installed capability probe set changed')
    for name,probe in probes.items():
        result=probe()
        if not isinstance(result,dict) or result.get('status')!='passed':
            raise RuntimeError('Installed capability blocked or failed: '+name)
    return sorted(probes)


def verify_interrupted_work(proof):
    """Fail if a real process interruption or approved work receipt is missing."""
    exact={'status':'passed','actual_process_terminations':3,'saved_prefix_files':3,
           'final_files':4,'actual_independent_test_count':1,
           'same_original_job':True,'exact_hashes_and_mtimes_preserved':True,
           'explicit_restart_choice_required':True,'external_edit_refused':True,'queue_hold_respected':True,
           'model_inference_verified':False,'whole_release_verified':False}
    if not isinstance(proof,dict) or set(proof)!=set(exact) or any(
            type(proof[key]) is not type(expected) or proof[key]!=expected for key,expected in exact.items()):
        raise RuntimeError('Owned actual process interruption proof incomplete')
    return proof

def verify_suite_result(result):
    if (result.testsRun<=0 or result.skipped or result.expectedFailures or
            result.unexpectedSuccesses or not result.wasSuccessful()):
        raise RuntimeError('Installed document/visual regression suite did not fully pass')
    return result.testsRun


def verify_dependency_pins():
    from importlib.metadata import version
    from install_desktop_dependencies import GROUPS,group_pins
    pins={}
    for _,_,manifests,modules in GROUPS:
        pins.update(group_pins(ROOT,manifests,modules))
    pins.update({'coverage':'7.16.2','hypothesis':'6.151.2','sortedcontainers':'2.4.0','pillow':'11.3.0'})
    if any(version(name)!=expected for name,expected in pins.items()):
        raise RuntimeError('Installed desktop dependency pins differ')
    return pins


def exercise():
    from deepthort_local.installed_functionality import documents,scheduled_recovery,diagnostics_archive
    pins=verify_dependency_pins()
    probes=verify_artifacts(dict(documents=documents,scheduled_recovery=scheduled_recovery,
                                 diagnostics_archive=diagnostics_archive))
    from ci_native_interrupted_work_varied import exercise as interrupted_work
    recovery=verify_interrupted_work(interrupted_work())
    sys.path.insert(0,str(ROOT/'tests'))
    suites=unittest.defaultTestLoader.loadTestsFromNames(SUITES)
    count=verify_suite_result(unittest.TextTestRunner(stream=sys.stderr,verbosity=1).run(suites))
    varied=unittest.defaultTestLoader.loadTestsFromName('test_varied_desktop_artifacts')
    varied_count=verify_suite_result(unittest.TextTestRunner(stream=sys.stderr,verbosity=1).run(varied))
    if varied_count!=4:raise RuntimeError('Expected all four varied artifact cases')
    return {'desktop_dependency_pins':pins,'artifact_probes':probes,'regression_suites':list(SUITES),
            'regression_tests':count,'varied_artifact_tests':varied_count,'variant':'night-garden-temperature-v1','skipped':0,'interrupted_work':recovery,'model_inference_verified':False,
            'external_accounts_used':False,'whole_release_verified':False}


def native(record,proof,*,dependencies_only=False):
    from deepthort_local.triad_job import verify_root_cap
    from install_desktop_dependencies import install_groups
    verify_root_cap(include_cpu=True)
    if not re.fullmatch(r'[a-f0-9]{40}',str(record.get('source_tree',''))):
        raise RuntimeError('Expected exact installed source tree')
    # Actual production Install Dependencies implementation, in the bundled
    # desktop interpreter, not the private OpenVINO runtime or CI system Python.
    install_groups(ROOT,python=sys.executable)
    if dependencies_only:
        result={'desktop_dependency_pins':verify_dependency_pins(),'regression_tests':0,
                'artifact_verification_performed':False,'whole_release_verified':False}
        scope='installed-desktop-dependencies-only'
    else:
        result=exercise();scope='installed-desktop-dependencies-and-artifacts'
    result.update(platform='win32',scope=scope,
                  source_commit=record['source_commit'],source_tree=record['source_tree'],
                  setup_sha256=record['setup_sha256'],
                  installer_source_sha256=hashlib.sha256((ROOT/'install_desktop_dependencies.py').read_bytes()).hexdigest())
    with proof.open('x',encoding='utf8') as out:json.dump(result,out,indent=2)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('build',type=Path);p.add_argument('proof',type=Path)
    p.add_argument('--native',action='store_true');p.add_argument('--dependencies-only',action='store_true');args=p.parse_args()
    record,build,proof=hosted_paths(ROOT,args.build,args.proof,env=os.environ,platform=sys.platform)
    log=proof.with_suffix('.diagnostics.log')
    if args.native:
        with log.open('x',encoding='utf8',buffering=1) as stream,contextlib.redirect_stdout(stream),contextlib.redirect_stderr(stream):
            try:native(record,proof,dependencies_only=args.dependencies_only)
            except BaseException:
                import traceback
                traceback.print_exc(file=stream)
                raise
    else:
        from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
        from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
        if log.exists():raise RuntimeError('Use a new proof path')
        command=[sys.executable,'-E',__file__,'--native',str(build),str(proof)]
        if args.dependencies_only:command.append('--dependencies-only')
        code=run_capped(command,cwd=str(ROOT),
                        percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,
                        free_reserve_percent=HIGH_RESERVE,fixed_ram_ceiling=True,
                        policy_event=lambda message:print(message,flush=True))
        if log.is_file():
            with log.open('rb') as stream:
                stream.seek(max(0,log.stat().st_size-10000))
                print(stream.read(10000).decode('utf8',errors='replace'),flush=True)
        raise SystemExit(code)

if __name__=='__main__':main()
