"""Use installed reasoning libraries in the existing capped private runtime."""
import json
import subprocess
from pathlib import Path
from .triad_profiles import ROOT,runtime_path

MODES=frozenset(('--mathematical','--relationships','--symbolic','--rank-recall','--rules','--fuzzy-vocabulary','--rule-text','--memory-contract-feedback','--ontology','--unification','--default-logic','--boolean-constraints','--relational-query','--datalog-query','--action-plan','--resource-simulation','--calendar-recurrence','--cron-recurrence','--parse-schedule-time','--predicate-counterexample','--verify-refactoring','--structural-source','--graph-constraints','--vector-search','--unit-conversion','--windows-control-identity','--scientific-linear-check','--change-points','--resource-optimization','--sequential-drift','--symbolic-counterexample','--capacity-study','--browser-form-replay','--bayesian-query','--causal-discovery','--google-drive-list-plan'))

def invoke(mode,data,*,root=ROOT,run=None,timeout=30):
    from .intelligence_plugins import installed
    if mode not in MODES:raise ValueError('Unknown intelligence operation')
    root=Path(root).resolve()
    independent=False
    if not installed(root):
        from .intelligence_mode_identity import ROOTS
        if mode not in ROOTS:raise ValueError('Local intelligence libraries missing; use Install Dependencies')
        if not runtime_path(root).is_file():raise ValueError('Private native runtime missing; use Install Dependencies')
        independent=True
    if run is None:
        from .triad_job import verify_root_cap
        verify_root_cap()
        run=subprocess.run
    try:
        arguments=['--independent-mode' if independent else '--aggregate-mode',mode]
        output=run([str(runtime_path(root)),'-I',str(root/'intelligence_library_probe.py'),*arguments],
            cwd=root,input=json.dumps(data,ensure_ascii=True,allow_nan=False),
            capture_output=True,text=True,timeout=timeout,check=True)
        from .structured_source import strict_json
        result=strict_json(output.stdout)
    except (subprocess.SubprocessError,OSError,ValueError,TypeError) as exc:
        raise ValueError('Local intelligence operation failed: '+type(exc).__name__) from None
    if not isinstance(result,dict):raise ValueError('Missing structured library result')
    return result
