"""Explicit native installed-file audit in the disposable Windows CI runtime.

No install, model startup, network or production readiness writes. This is
measurement before policy enforcement; inconsistencies are reported by package
and operation, not silently converted into verified receipts.
"""
import json
import os
import sys
import tempfile
import traceback
from pathlib import Path
from deepthort_local.triad_profiles import ROOT,runtime_path
from deepthort_local.win_cpu_cap import run_capped,MAX_CPU_PERCENT,MAX_RAM_PERCENT

def require(condition,message):
    if not condition:raise RuntimeError(message)

def inner(report):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.intelligence_mode_readiness import installation_guard
    from deepthort_local.intelligence_installed_integrity import audit_modes
    verify_root_cap()
    require(runtime_path(ROOT).samefile(sys.executable),'Expected private native interpreter')
    with installation_guard(ROOT):
        result=audit_modes(ROOT)
    report.write_text(json.dumps(result,sort_keys=True),encoding='utf-8')

def validate(result):
    import math
    from deepthort_local.intelligence_mode_identity import ROOTS
    require(result.get('status') in ('record_consistent','inconsistent'),'Missing audit status')
    require(result.get('production_receipts_written') is False and result.get('wheel_authenticity_verified') is False,
            'Misleading integrity authority')
    require(set(result.get('modes',{}))==set(ROOTS),'Incomplete operation coverage')
    packages=result.get('packages',{})
    require(isinstance(packages,dict) and packages,'No installed distributions measured')
    require(all(type(v.get('seconds')) in (float,int) and math.isfinite(v['seconds']) and v['seconds']>=0
                and v['report']['status'] in ('record_consistent','inconsistent') for v in packages.values()),
            'Invalid package evidence')
    for mode,row in result['modes'].items():
        require(row.get('status') in ('metadata_inconsistent','record_consistent','inconsistent'),'Invalid mode result: '+mode)
        if row['status']=='metadata_inconsistent':continue
        names=row.get('packages',[])
        require(bool(names) and set(names)<=set(packages),'Missing distribution coverage: '+mode)
        expected='record_consistent' if all(packages[n]['report']['status']=='record_consistent' for n in names) else 'inconsistent'
        require(row['status']==expected,'Incorrect mode result: '+mode)
    require(type(result.get('elapsed_seconds')) in (float,int) and math.isfinite(result['elapsed_seconds'])
            and result['elapsed_seconds']>=0,'Invalid audit duration')
    for name,row in sorted(packages.items()):
        evidence=row['report']
        print('Installed integrity '+name+': '+json.dumps({
            'status':evidence['status'],'seconds':round(row['seconds'],3),
            'hashed_files_verified':evidence.get('hashed_files_verified',0),
            'generated_bytecode_unverified':evidence.get('generated_bytecode_unverified',0),
            'normalized_paired_record_rows':evidence.get('normalized_paired_record_rows',0),
            'issues':evidence.get('issues',[])[:12]},sort_keys=True),flush=True)
    print('Installed integrity summary: '+json.dumps({
        'status':result['status'],'packages':len(packages),
        'modes':len(result['modes']),'elapsed_seconds':result['elapsed_seconds'],
        'inconsistent_modes':{k:v for k,v in result['modes'].items() if v['status']!='record_consistent'},
        'wheel_authenticity_verified':False,'production_receipts_written':False},sort_keys=True),flush=True)

if __name__=='__main__':
    require(os.name=='nt' and os.environ.get('GITHUB_ACTIONS')=='true','Disposable Windows CI required')
    if len(sys.argv)==3 and sys.argv[1]=='--inside':
        report=Path(sys.argv[2])
        try:inner(report)
        except Exception:
            report.write_text(json.dumps({'status':'failed','traceback':traceback.format_exc()}),encoding='utf-8')
            raise
    elif sys.argv[1:]==[]:
        with tempfile.TemporaryDirectory() as directory:
            report=Path(directory)/'integrity.json'
            code=run_capped([sys.executable,str(Path(__file__).resolve()),'--inside',str(report)],
                            cwd=str(ROOT),percent=MAX_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT)
            if code:
                print(report.read_text('utf-8') if report.is_file() else 'Audit child failed before report',flush=True)
                raise SystemExit(code)
            validate(json.loads(report.read_text('utf-8')))
    else:raise SystemExit('Unexpected audit arguments')
