"""CI-only end-to-end independent fallback under the real Windows root cap.

The CI venv already contains the hash-pinned libraries. No model weights,
remote requests, application installation or existing owner receipts.
"""
import json
import os
import shutil
import sys
import time
from pathlib import Path
from importlib.metadata import version
from deepthort_local.triad_profiles import ROOT,RUNTIME_VERSION,runtime_path
from deepthort_local.win_cpu_cap import run_capped,MAX_CPU_PERCENT,MAX_RAM_PERCENT

def require(condition,label):
    if not condition:raise RuntimeError(label)

def inner():
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.intelligence_runtime import invoke
    from deepthort_local.intelligence_mode_receipts import receipt_path,load
    from deepthort_local.intelligence_google import listing_path,checked
    from deepthort_local.intelligence_mode_readiness import installation_guard
    verify_root_cap()
    marker=ROOT/'runtime/openvino-verified.json'
    aggregate=ROOT/'runtime/intelligence-verified.json'
    receipts=ROOT/'runtime/intelligence-mode-receipts'
    require(not any(p.exists() for p in (marker,aggregate,receipts)),'Refusing to change existing readiness records')
    require(runtime_path(ROOT).samefile(sys.executable),'Expected private native interpreter')
    require(version('openvino-genai')==RUNTIME_VERSION,'Unexpected native runtime package')
    # Explicit temporary CI fixture marker, never an owner install claim.
    try:
        marker.write_text(json.dumps({'version':RUNTIME_VERSION,'fixture_only':True}),encoding='utf-8')
        query=[1.,0.]
        vector={'query':query,'records':[{'id':'same','vector':query},{'id':'other','vector':[0.,1.]}]}
        source='def f(x):\n    a = x\n    return a\n'
        refactor={'source':source,'old':'a','new':'b','locations':[{'line':2,'utf8_column':4},{'line':3,'utf8_column':11}]}
        cases=[
            ('--vector-search',vector,lambda r:[row['id'] for row in r['rows']]==['same','other']),
            ('--unit-conversion',{'value':'2','source':'km','target':'m'},lambda r:r=={'status':'converted','magnitude':2000.0}),
            ('--verify-refactoring',refactor,lambda r:r=={'source':source.replace('    a =','    b =').replace('return a','return b'),'matched':2}),
            ('--google-drive-list-plan',{'folder_id':'root','limit':7},lambda r:checked({'folder_id':'root','limit':7},r).startswith('/files?')),
        ]
        for mode,data,check in cases:
            path=receipt_path(ROOT,mode)
            require(not path.exists(),'Unexpected pre-existing mode receipt')
            start=time.monotonic()
            require(check(invoke(mode,data,timeout=90)),'Native fallback result mismatch: '+mode)
            first=time.monotonic()-start
            record=load(ROOT,mode)
            require(record is not None and record['fixture']=={'mode':mode,'status':'passed','fixture_only':True},'Missing native receipt')
            stamp=path.stat().st_mtime_ns
            start=time.monotonic()
            require(check(invoke(mode,data,timeout=90)),'Reused native result mismatch: '+mode)
            reused=time.monotonic()-start
            require(load(ROOT,mode)==record and path.stat().st_mtime_ns==stamp,'Unexpected receipt rewrite')
            print(f'Capped independent dispatch {mode}: first={first:.3f}s reuse={reused:.3f}s',flush=True)
        require(listing_path({'folder_id':'root','limit':7})[1]=='google_discovery_verified','Google consumer skipped independent route')
        try:invoke('--rules',{})
        except ValueError as error:require('Install Dependencies' in str(error),'Unexpected unconverted-mode error')
        else:raise RuntimeError('Unconverted mode bypassed aggregate gate')
        with installation_guard(ROOT):
            try:invoke('--vector-search',vector,timeout=30)
            except ValueError:pass
            else:raise RuntimeError('Fallback ran during exclusive installation lock')
        require(not aggregate.exists(),'Independent verification fabricated aggregate receipt')
        print('Actual capped independent fallback and Google consumer verified without aggregate receipt',flush=True)
    finally:
        marker.unlink(missing_ok=True)
        if receipts.exists():shutil.rmtree(receipts)

if __name__=='__main__':
    if os.name!='nt' or os.environ.get('GITHUB_ACTIONS')!='true':
        raise SystemExit('This fixture requires disposable Windows GitHub Actions workspace')
    if sys.argv[1:]==['--inside']:inner()
    elif sys.argv[1:]==[]:
        raise SystemExit(run_capped([sys.executable,str(Path(__file__).resolve()),'--inside'],
                                    cwd=str(ROOT),percent=MAX_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT))
    else:raise SystemExit('Unexpected fixture arguments')
