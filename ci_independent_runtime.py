"""CI-only end-to-end independent fallback under the real Windows root cap.

The CI venv already contains the hash-pinned libraries. No model weights,
remote requests, application installation or existing owner receipts.
"""
import json
import os
import shutil
import subprocess
import sys
import traceback
import time
from contextlib import contextmanager,ExitStack
from pathlib import Path
from importlib.metadata import version
from deepthort_local.triad_profiles import ROOT,RUNTIME_VERSION,runtime_path
from deepthort_local.win_cpu_cap import run_capped,MAX_CPU_PERCENT,MAX_RAM_PERCENT

def require(condition,label):
    if not condition:raise RuntimeError(label)

def progress(report_path,phase,**details):
    # CI-only synthetic evidence; the capped launcher creates a no-console
    # process. Persist the failing phase even when its stderr is invisible.
    report_path.write_text(json.dumps({'status':'running','phase':phase,**details}),encoding='utf-8')

@contextmanager
def ci_browser_target(root, factory, *, sleep=time.sleep, report_retry=lambda:None):
    """Retry a transient disposable target admission failure once in CI.

    Each attempt must pass the original resource guard. Never retry a failure
    in actual replay, fixture validation, or cleanup after target admission.
    """
    with ExitStack() as stack:
        for attempt in range(2):
            try:
                target=stack.enter_context(factory(root))
            except ValueError as error:
                if attempt or str(error)!='Browser resource bound exceeded':raise
                report_retry()
                sleep(3)
            else:
                break
        yield target

def inner(report_path):
    progress(report_path,'initializing')
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.intelligence_runtime import invoke
    from deepthort_local.intelligence_mode_receipts import receipt_path,load
    from deepthort_local.intelligence_google import listing_path,checked
    from deepthort_local.intelligence_calendar import parse_utc_due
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
        anchor=parse_utc_due('2024-01-31 08:00')
        leap=parse_utc_due('2024-02-29 08:00')
        cron_after=parse_utc_due('2024-02-02 08:00')
        cron_due=parse_utc_due('2024-02-05 08:00')
        from deepthort_local.intelligence_api_contract import checked_generated_get
        get_spec={'title':'Project GET verification','version':'1','endpoints':[
            {'path':'/items/{item}','method':'get','id':'item','summary':'Read item','request':[],
             'response':[],'status':200}]}
        get_options={'endpoint':'item','parameters':{'item':['one','two']},'port':18080}
        cases=[
            ('--api-get-cases',dict(spec=get_spec,**get_options),lambda r:checked_generated_get(get_spec,result=r,**get_options)==r['spec'] and r['domain_complete']),
            ('--vector-search',vector,lambda r:[row['id'] for row in r['rows']]==['same','other']),
            ('--unit-conversion',{'value':'2','source':'km','target':'m'},lambda r:r=={'status':'converted','magnitude':2000.0}),
            ('--verify-refactoring',refactor,lambda r:r=={'source':source.replace('    a =','    b =').replace('return a','return b'),'matched':2}),
            ('--google-drive-list-plan',{'folder_id':'root','limit':7},lambda r:checked({'folder_id':'root','limit':7},r).startswith('/files?')),
            ('--calendar-recurrence',{'anchor':anchor,'after':anchor,'months':1},lambda r:r=={'next_due_utc':leap}),
            ('--cron-recurrence',{'expression':'0 8 * * 1-5','after':cron_after},lambda r:r=={'next_due_utc':cron_due}),
            ('--structural-source',{'source':'function real() { return buy(3); }','suffix':'.js'},lambda r:{'name':'buy','line':1} in r['references']),
        ]
        from deepthort_local.intelligence_sat import checked_result as check_boolean
        def atom(relation,*terms):return {'relation':relation,'terms':list(terms)}
        x,y,z=({'var':name} for name in ('x','y','z'))
        sat={'variables':['A'],'clauses':[[{'atom':'A','negated':False}]],'query':'A'}
        relation={'relations':{'pair':[['A','A'],['A','B']]},
                  'goals':[atom('pair',x,x)],'select':['x']}
        datalog={'relations':{'edge':{'arity':2,'facts':[['A','B'],['B','C']]},
                             'reach':{'arity':2,'facts':[]}},
                 'rules':[{'head':atom('reach',x,y),'body':[atom('edge',x,y)]},
                          {'head':atom('reach',x,z),'body':[atom('reach',x,y),atom('edge',y,z)]}],
                 'query':'reach'}
        time_base=parse_utc_due('2026-12-01 00:00')
        jobs=[{'name':'A','arrival':0,'duration':4},{'name':'B','arrival':1,'duration':2}]
        cases.extend([
            ('--unification',{'pattern':[x,x],'ground':['A','A']},lambda r:r=={'status':'matched','bindings':{'x':'A'}}),
            ('--boolean-constraints',sat,lambda r:check_boolean(**sat,result=r)['status']=='entailed'),
            ('--relational-query',relation,lambda r:r=={'columns':['x'],'rows':[['A']]}),
            ('--datalog-query',datalog,lambda r:r=={'rows':[['A','B'],['A','C'],['B','C']],'independent_closure_checked':True}),
            ('--parse-schedule-time',{'text':'in 2 hours','base':time_base,'zone':'UTC'},lambda r:r['due_utc']==time_base+7200 and r['zone']=='UTC'),
            ('--resource-simulation',{'capacity':1,'jobs':jobs},lambda r:r['finish']==6 and r['total_wait']==3),
        ])
        logic_rules=[{'if':['A'],'then':'B'}]
        from deepthort_local.rule_reasoning import expected_deduction
        from deepthort_local.intelligence_grammar import expected_inference
        from deepthort_local.intelligence_defaults import checked_result as check_default
        from deepthort_local.intelligence_graph_constraints import expected as expect_graph
        logic={'facts':['A'],'rules':logic_rules,'query':'B'}
        text='fact "A"\nif "A" then "B"\nquery "B"'
        default={'facts':['A'],'rules':[{'then':'B','if':['A'],'unless':[]}],'query':'B'}
        ontology={'nodes':['A','B','C'],'edges':[{'id':'e1','from':'A','to':'B'},{'id':'e2','from':'B','to':'C'}],'source':'A','target':'C'}
        graph={'nodes':[{'id':'a','kind':'worker'},{'id':'b','kind':'artifact'}],
               'edges':[{'id':'e1','from':'a','to':'b','predicate':'produces'}],
               'rules':[{'id':'r1','source':'a','predicate':'produces','target_kind':'artifact','min_count':1,'max_count':1}]}
        cases.extend([
            ('--rules',logic,lambda r:r==expected_deduction(**logic)),
            ('--rule-text',{'text':text},lambda r:r==expected_inference(text)),
            ('--default-logic',default,lambda r:check_default(**default,result=r)['status']=='necessary_in_solver_models'),
            ('--ontology',ontology,lambda r:r=={'entailed':True}),
            ('--graph-constraints',graph,lambda r:r==expect_graph(**graph)),
            ('--fuzzy-vocabulary',{'words':['fonetic'],'vocabulary':['phonetic','document']},lambda r:r=={'suggestions':{'fonetic':'phonetic'}}),
        ])
        from deepthort_local.intelligence_mode_planning_fixtures import WEAK
        from deepthort_local.intelligence_counterexamples import checked as check_counterexample
        from deepthort_local.intelligence_planning import checked_result as check_plan
        plan={'facts':['raw','built','tested'],'initial':['raw'],'goal':['tested'],
              'actions':[{'name':'build','requires':['raw'],'adds':['built'],'removes':['raw']},
                         {'name':'test','requires':['built'],'adds':['tested'],'removes':[]}]}
        def counterexample_result(result):
            observed=check_counterexample(WEAK,result)
            return observed['status']=='counterexample_found' and observed['witness']['passed'] is False and observed['exhaustive'] is False
        cases.extend([
            ('--action-plan',plan,lambda r:check_plan(**plan,result=r)['status']=='goal_reached' and r['plan']==['build','test'] and r['minimum_steps']==2),
            ('--predicate-counterexample',{'source':WEAK},counterexample_result),
            ('--symbolic-counterexample',{'source':WEAK},counterexample_result),
        ])
        from deepthort_local.intelligence_numerical import compare as compare_numerical
        from deepthort_local.intelligence_sequential_drift import checked as check_drift
        from deepthort_local.intelligence_resource_optimization import checked as check_optimization
        optimization_jobs=[{'name':'A','arrival':0,'duration':2},{'name':'B','arrival':0,'duration':2},
                           {'name':'C','arrival':0,'duration':8}]
        def optimization_result(result):
            observed=check_optimization(2,optimization_jobs,result)
            return observed['status']=='optimal' and observed['schedule']['finish']==8 and observed['fifo_finish']==10
        cases.extend([
            ('--scientific-linear-check',{'matrix':[['2','1'],['1','-1']],'rhs':['7','2']},lambda r:compare_numerical(['3','1'],r)=='verified'),
            ('--change-points',{'values':['0']*12+['10']*12,'spec':{'count':1,'min_segment':4}},lambda r:r=={'points':[12]}),
            ('--sequential-drift',{'values':['0']*256+['1']*256,'spec':{'delta':'1/500'}},lambda r:bool(check_drift(r,512)) and all(256<i<=512 for i in r['signals'])),
            ('--resource-optimization',{'capacity':2,'jobs':optimization_jobs},optimization_result),
        ])
        cases.extend([
            ('--mathematical',{'coefficients':[[2,1],[1,-1]],'constants':[7,2]},lambda r:r=={'status':'unique','values':['3','1'],'verified_by_substitution':True}),
            ('--relationships',{'nodes':['A','B','C'],'edges':[['A','B'],['B','C']],'source':'A','target':'C'},lambda r:r=={'status':'path_found','path':['A','B','C'],'reachable':['B','C'],'acyclic':True,'evidence_scope':'supplied_edges_only'}),
            ('--symbolic',{'tasks':['A','B'],'requirements':[['R1','A','B'],['R2','B','A']]},lambda r:r=={'status':'inconsistent','conflicting_requirements':['R1','R2']}),
            ('--memory-contract-feedback',{'role':'MEMORY_SELECT','answer':'{"keep":["unknown"],"reason":"Relevant"}','offered':['N1']},lambda r:r=={'codes':['enum']}),
        ])
        from deepthort_local.intelligence_mode_probability_fixtures import BAYES,JOBS,CAPACITY,RECALL,causal_case,causal_result
        from deepthort_local.intelligence_bayesian import checked_backends
        from deepthort_local.intelligence_capacity_study import checked as check_capacity
        causal_spec=causal_case()
        cases.extend([
            ('--bayesian-query',BAYES,lambda r:checked_backends(BAYES,r)['posterior']=='4/13'),
            ('--causal-discovery',causal_spec,lambda r:causal_result(causal_spec,r)),
            ('--capacity-study',{'capacity':3,'jobs':JOBS,'spec':CAPACITY},lambda r:check_capacity(3,JOBS,CAPACITY,r)['selected']['capacity']==2),
            ('--rank-recall',{'query':'fonetic','records':RECALL},lambda r:r['order']==['B','A']),
        ])
        timings={}
        def exercise(mode,data,check):
            progress(report_path,mode,stage='first',completed=sorted(timings))
            path=receipt_path(ROOT,mode)
            require(not path.exists(),'Unexpected pre-existing mode receipt')
            start=time.monotonic()
            def diagnostic_run(*args,**kwargs):
                verify_root_cap()
                try:return subprocess.run(*args,**kwargs)
                except subprocess.CalledProcessError as exc:
                    raise RuntimeError('Capped fixture child failed: '+mode+'; stderr='+str(exc.stderr)[-6000:]) from exc
                except subprocess.TimeoutExpired as exc:
                    raise RuntimeError('Capped fixture child timed out: '+mode+'; stderr='+str(exc.stderr)[-6000:]) from exc
            require(check(invoke(mode,data,timeout=90,run=diagnostic_run)),'Native fallback result mismatch: '+mode)
            first=time.monotonic()-start
            record=load(ROOT,mode)
            require(record is not None and record['fixture']=={'mode':mode,'status':'passed','fixture_only':True},'Missing native receipt')
            stamp=path.stat().st_mtime_ns
            progress(report_path,mode,stage='reuse',completed=sorted(timings))
            start=time.monotonic()
            require(check(invoke(mode,data,timeout=90,run=diagnostic_run)),'Reused native result mismatch: '+mode)
            reused=time.monotonic()-start
            require(load(ROOT,mode)==record and path.stat().st_mtime_ns==stamp,'Unexpected receipt rewrite')
            timings[mode]={'first_seconds':first,'reuse_seconds':reused}
        for mode,data,check in cases:exercise(mode,data,check)
        from deepthort_local.intelligence_resident import Resident
        progress(report_path,'resident_intelligence_reuse')
        # The CI fixture verifies the actual inherited cap, worker protocol,
        # pinned independent dependencies and result. Production additionally
        # samples commit/physical headroom before admitting this helper.
        resident=Resident(ROOT,headroom=verify_root_cap)
        try:
            first=resident.exchange('--vector-search',vector,timeout=40)
            require(isinstance(first,dict) and [row['id'] for row in first['rows']]==['same','other'],
                    'Resident vector search did not use pinned packages')
            process=resident.process
            second=resident.exchange('--unit-conversion',{'value':'2','source':'km','target':'m'},timeout=40)
            require(second=={'status':'converted','magnitude':2000.0},
                    'Resident unit conversion did not use pinned packages')
            require(process is not None and resident.process is process,'Native library worker was not reused')
            require(resident.exchange('--smoke',{},timeout=5) is None,'Non-live operation accepted')
        finally:resident.close()
        require(process.poll() is not None,'Resident library worker survived shutdown')
        from deepthort_local.intelligence_mode_platform_fixtures import windows_target,browser_target,browser_result,ROWS
        progress(report_path,'windows-target-start',completed=sorted(timings))
        with windows_target() as target:
            exercise('--windows-control-identity',target,lambda r:r=={'matches':True})
        progress(report_path,'browser-target-start',completed=sorted(timings))
        with ci_browser_target(ROOT,browser_target,report_retry=lambda:progress(
                report_path,'browser-target-resource-retry',completed=sorted(timings))) as target:
            exercise('--browser-form-replay',target,lambda r:browser_result(r,len(ROWS)))
        progress(report_path,'google-consumer-and-lock',completed=sorted(timings))
        require(listing_path({'folder_id':'root','limit':7})[1]=='google_discovery_verified','Google consumer skipped independent route')
        from deepthort_local.symbolic_reasoning import cycle_evidence
        conflict=cycle_evidence({'A':('B',),'B':('A',)},root=ROOT)
        require('Z3 identified contradictory declared precedence:' in conflict,
                'Z3 consumer skipped independent route')
        require(cycle_evidence({'A':(), 'B':('A',)},root=ROOT)=='',
                'Z3 consumer reported a conflict for an acyclic graph')
        try:invoke('--unknown-mode',{})
        except ValueError as error:require('Unknown intelligence operation' in str(error),'Unexpected unknown-mode error')
        else:raise RuntimeError('Unknown mode was accepted')
        with installation_guard(ROOT):
            try:invoke('--vector-search',vector,timeout=30)
            except ValueError:pass
            else:raise RuntimeError('Fallback ran during exclusive installation lock')
        from deepthort_local.intelligence_mode_readiness import runtime_read_guard
        from concurrent.futures import ThreadPoolExecutor
        from deepthort_local.intelligence_plugins import RECEIPT
        # Actual concurrent children with a shared lease held by the parent.
        # The old exclusive child guard would reject both.
        with runtime_read_guard(ROOT):
            with ThreadPoolExecutor(max_workers=2) as pool:
                a=pool.submit(invoke,'--vector-search',vector)
                b=pool.submit(invoke,'--unit-conversion',{'value':'2','source':'km','target':'m'})
                require([row['id'] for row in a.result()['rows']]==['same','other'],'Concurrent vector dispatch failed')
                require(b.result()=={'status':'converted','magnitude':2000.0},'Concurrent unit dispatch failed')
            try:
                with installation_guard(ROOT):pass
            except RuntimeError:pass
            else:raise RuntimeError('Installer entered during shared lease')
        # Synthetic aggregate receipt in disposable CI only. Verify actual
        # aggregate-ready children also coexist with a parent read lease.
        try:
            aggregate.write_text(json.dumps(RECEIPT,sort_keys=True),encoding='utf-8')
            with runtime_read_guard(ROOT):
                require(invoke('--unit-conversion',{'value':'2','source':'km','target':'m'})==
                    {'status':'converted','magnitude':2000.0},'Aggregate shared dispatch failed')
        finally:aggregate.unlink(missing_ok=True)
        require(not aggregate.exists(),'Independent verification fabricated aggregate receipt')
        report_path.write_text(json.dumps({'status':'passed','timings':timings,'google_consumer':True,'aggregate_absent':True,'contention_verified':True}),encoding='utf-8')
    finally:
        marker.unlink(missing_ok=True)
        if receipts.exists():shutil.rmtree(receipts)

if __name__=='__main__':
    if os.name!='nt' or os.environ.get('GITHUB_ACTIONS')!='true':
        raise SystemExit('This fixture requires disposable Windows GitHub Actions workspace')
    if len(sys.argv)==3 and sys.argv[1]=='--inside':
        report=Path(sys.argv[2])
        try:inner(report)
        except Exception:
            try:previous=json.loads(report.read_text('utf-8'))
            except (OSError,ValueError):previous={}
            report.write_text(json.dumps({'status':'failed','previous':previous,'traceback':traceback.format_exc()}),encoding='utf-8')
            raise
    elif sys.argv[1:]==[]:
        import tempfile
        import math
        from deepthort_local.intelligence_mode_identity import ROOTS
        with tempfile.TemporaryDirectory() as directory:
            report=Path(directory)/'native-fallback.json'
            code=run_capped([sys.executable,str(Path(__file__).resolve()),'--inside',str(report)],
                            cwd=str(ROOT),percent=MAX_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT)
            if code:
                if report.is_file():print('Capped independent dispatch failure: '+report.read_text('utf-8'),flush=True)
                else:print('Capped independent dispatch exited before writing diagnostics',flush=True)
                raise SystemExit(code)
            result=json.loads(report.read_text('utf-8'))
            require(result.get('status')=='passed' and result.get('google_consumer') is True
                    and result.get('aggregate_absent') is True and result.get('contention_verified') is True,
                    'Missing capped native success evidence')
            timings=result.get('timings',{})
            require(set(timings)==set(ROOTS),'Incomplete capped native mode evidence')
            for mode,timing in sorted(timings.items()):
                require(set(timing)=={'first_seconds','reuse_seconds'} and all(type(v) in (int,float) and math.isfinite(v) and v>=0 for v in timing.values()),'Invalid elapsed time evidence')
                print(f"Capped independent dispatch {mode}: first={timing['first_seconds']:.3f}s reuse={timing['reuse_seconds']:.3f}s",flush=True)
            print('Actual capped independent fallback and Google consumer verified without aggregate receipt',flush=True)
    else:raise SystemExit('Unexpected fixture arguments')
