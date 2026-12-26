"""Installed actual Planner uses original Bayesian, SimPy and CP-SAT libraries.

All inputs are synthetic finite assumptions. The native worker is exact; only
its HTTP transport boundary is adapted for the owned isolated Windows probe.
The actual local library subprocess, result checks and final model call run.
"""
from __future__ import annotations
import argparse,json,os,sys,subprocess
from pathlib import Path
from tempfile import TemporaryDirectory
from contextlib import redirect_stdout,redirect_stderr
from types import SimpleNamespace
from unittest.mock import patch
from io import BytesIO
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from deepthort_local.structured_source import strict_json
from ci_native_gemma_midi import hosted_paths

BAYES={'nodes':[{'name':'Signal','parents':[],'p_true':['1/5']},{'name':'Alarm','parents':['Signal'],'p_true':['1/10','4/5']}],
       'evidence':{'Alarm':1},'query':'Signal'}
SIM={'capacity':2,'jobs':[{'name':'A','arrival':0,'duration':5},{'name':'B','arrival':1,'duration':4},
                        {'name':'C','arrival':1,'duration':2},{'name':'D','arrival':3,'duration':6}]}
OPT={'capacity':2,'jobs':[{'name':k,'arrival':0,'duration':n} for k,n in zip('ABCDE',(3,3,2,2,2))]}
CASES={
    'bayes':('bayesian-query',BAYES,
        'Calculate the conditional probability of Signal given Alarm from this exact binary Bayesian query, with the supplied assumptions only. Input: '+json.dumps(BAYES,separators=(',',':'))+
        '. Return only JSON with keys posterior, assumptions_only, causal_claim_verified, using the checked result. Do not assert causation.'),
    'simulation':('resource-simulation',SIM,
        "Use the local resource-simulation library to verify a finite FIFO resource allocation scenario for a fictional colony's two loading docks. These are supplied assumptions only. INPUT: "+json.dumps(SIM,separators=(',',':'))+
        '. Return only JSON with keys finish, total_wait, assumptions_only, using the checked tool output. Do not estimate or schedule real work.'),
    'optimization':('resource-optimization',OPT,
        "Use the local resource-optimization library to verify a finite nonpreemptive resource allocation scenario for a fictional colony's two loading docks. These are supplied assumptions only. INPUT: "+json.dumps(OPT,separators=(',',':'))+
        '. Return only JSON with keys fifo_finish, optimized_finish, feasibility_checked, independent_optimality_verified, using the checked tool output. Do not estimate or schedule real work.')
}


VARIANT_BAYES={'nodes':[{'name':'Pulse','parents':[],'p_true':['2/7']},{'name':'Marker','parents':['Pulse'],'p_true':['1/6','3/5']}],
               'evidence':{'Marker':1},'query':'Pulse'}
VARIANT_SIM={'capacity':2,'jobs':[{'name':name,'arrival':a,'duration':d}
             for name,a,d in [('A',0,4),('B',1,3),('C',2,5),('D',3,2),('E',4,1)]]}
VARIANT_OPT={'capacity':2,'jobs':[{'name':name,'arrival':0,'duration':d}
             for name,d in zip('ABCDE',(5,4,3,3,3))]}
VARIANT_CASES={
    'bayes':('bayesian-query',VARIANT_BAYES,
        'Calculate the conditional probability of Pulse given Marker from this exact binary Bayesian query for a synthetic laboratory, with the supplied assumptions only. Input: '+json.dumps(VARIANT_BAYES,separators=(',',':'))+
        '. Return only JSON with keys posterior, assumptions_only, causal_claim_verified, using the checked result. Do not assert causation.'),
    'simulation':('resource-simulation',VARIANT_SIM,
        "Use the local resource-simulation library to verify a finite FIFO resource allocation scenario for a fictional archive's two restoration benches. These are supplied assumptions only. INPUT: "+json.dumps(VARIANT_SIM,separators=(',',':'))+
        '. Return only JSON with keys finish, total_wait, assumptions_only, using the checked tool output. Do not estimate or schedule real work.'),
    'optimization':('resource-optimization',VARIANT_OPT,
        "Use the local resource-optimization library to verify a finite nonpreemptive resource allocation scenario for a fictional archive's two restoration benches. These are supplied assumptions only. INPUT: "+json.dumps(VARIANT_OPT,separators=(',',':'))+
        '. Return only JSON with keys fifo_finish, optimized_finish, feasibility_checked, independent_optimality_verified, using the checked tool output. Do not estimate or schedule real work.')
}


def cases_for(variant):
    return VARIANT_CASES if variant else CASES


def expected_posterior(inputs):
    from fractions import Fraction
    prior=Fraction(inputs['nodes'][0]['p_true'][0])
    false,true=map(Fraction,inputs['nodes'][1]['p_true'])
    return prior*true/(prior*true+(1-prior)*false)


def fifo_oracle(inputs):
    from heapq import heapify,heappop,heappush
    slots=[0]*inputs['capacity'];heapify(slots);rows=[]
    for job in sorted(inputs['jobs'],key=lambda j:j['arrival']):
        start=max(heappop(slots),job['arrival']);end=start+job['duration']
        heappush(slots,end);rows.append(dict(name=job['name'],start=start,end=end,wait=start-job['arrival']))
    return rows,max(slots),sum(r['wait'] for r in rows)


def optimum_oracle(inputs):
    from itertools import product
    if any(j['arrival']!=0 for j in inputs['jobs']):raise ValueError('Oracle requires simultaneous availability')
    durations=[j['duration'] for j in inputs['jobs']];k=inputs['capacity']
    return min(max(sum(d for d,m in zip(durations,assign) if m==i) for i in range(k))
               for assign in product(range(k),repeat=len(durations)))


def verify(kind,tools,calls,answer,variant=False):
    mode,inputs,_=cases_for(variant)[kind]
    if len(tools)!=1 or tools[0]['mode']!='--'+mode or tools[0]['input']!=inputs:
        raise ValueError('Native planner did not select and use exact scoped original tool')
    if len(calls) not in (2,3,4) or any(c['generation'].get('budget_observed') is not True for c in calls):
        raise ValueError('Missing actual native generation evidence')
    from deepthort_local.chat_action_router import typed_model_json
    value=typed_model_json(answer)
    if not isinstance(value,dict):raise ValueError('Expected exact final model result')
    result=tools[0]['result']
    if kind=='bayes':
        expected=expected_posterior(inputs)
        if not all(result[k].get('status')=='conditional' and abs(float(result[k]['posterior'])-float(expected))<1e-9 for k in ('pyagrum','pgmpy')):
            raise ValueError('Independent Bayesian library backends disagree')
        if value.get('posterior')!=str(expected) or value.get('assumptions_only') is not True or value.get('causal_claim_verified') is not False:
            raise ValueError('Actual Planner did not use exact conditional result and retain uncertainty')
    elif kind=='simulation':
        expected_jobs,finish,total_wait=fifo_oracle(inputs)
        if result.get('jobs')!=expected_jobs or result.get('finish')!=finish or result.get('total_wait')!=total_wait or value!={'finish':finish,'total_wait':total_wait,'assumptions_only':True}:
            raise ValueError('Actual SimPy response did not preserve independently known result')
    else:
        schedule=result.get('schedule')
        optimum=optimum_oracle(inputs);_,fifo_finish,_=fifo_oracle(inputs)
        if result.get('status')!='optimal' or not isinstance(schedule,list) or len(schedule)!=len(inputs['jobs']) or max(row['end'] for row in schedule)!=optimum:
            raise ValueError('Actual CP-SAT result missed exact fixture lower bound')
        durations={row['name']:row['duration'] for row in inputs['jobs']}
        if ({r['name'] for r in schedule}!=set(durations) or any(set(r)!={'name','start','end','wait'}
            or any(type(r[key]) is not int for key in ('start','end','wait')) or r['start']<0
            or r['end']-r['start']!=durations[r['name']] or r['wait']!=r['start'] for r in schedule)
            or any(sum(r['start']<=tick<r['end'] for r in schedule)>inputs['capacity'] for tick in range(optimum))):
            raise ValueError('Independent fixture schedule feasibility check failed')
        # Independent exhaustive assignment establishes the fixture optimum.
        # The native response must not claim it independently proved optimality.
        if value!={'fifo_finish':fifo_finish,'optimized_finish':optimum,'feasibility_checked':True,'independent_optimality_verified':False}:
            raise ValueError('Actual Planner ignored verified optimization or overstated proof')
    return value


def child(out,variant=False):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import ALL_PROFILES,MODEL_ID,smoke_verified
    from deepthort_local.client import LocalModelClient
    from deepthort_local.intelligence_runtime import invoke
    from triad_openvino_worker import Engine
    verify_root_cap(include_cpu=True)
    temp=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    if sys.platform!='win32' or os.environ.get('GITHUB_ACTIONS')!='true' or not ROOT.is_relative_to(temp) or not out.resolve().is_relative_to(temp) or not smoke_verified('janus',ROOT):
        raise ValueError('Expected exact installed hosted native planner')
    engine=Engine('janus');results=[];errors=[]
    with TemporaryDirectory(prefix='native-planner-scenarios-',dir=temp) as folder:
        client=LocalModelClient(Path(folder)/'model.sqlite3',timeout=None,role='janus')
        for kind,(_,_,question) in cases_for(variant).items():
            calls=[];tools=[]
            def transport(req,timeout):
                packet=json.loads(req.data)
                if packet['triad_role']!='janus' or packet['model']!=MODEL_ID:raise ValueError('Wrong native Planner route')
                answer=engine.generate(packet['messages'],packet['max_tokens'])
                receipt={'answer':answer,'generation':engine.last_generation.copy()}
                calls.append(receipt);print('SCENARIO_NATIVE '+json.dumps({'kind':kind,**receipt}),flush=True)
                return BytesIO(json.dumps({'model':MODEL_ID,'triad_role':'janus','choices':[{'message':{'content':answer},'finish_reason':'stop'}]}).encode())
            def trace(mode,data,**kwargs):
                result=invoke(mode,data,**kwargs);tools.append({'mode':mode,'input':data,'result':result})
                return result
            try:
                with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)),patch('deepthort_local.intelligence_runtime.invoke',side_effect=trace):
                    answer=client.chat_as('janus','planner-scenario-'+kind,question,max_tokens=512,library_request=question)
                checked=verify(kind,tools,calls,answer,variant)
                results.append({'kind':kind,'native_calls':calls,'tool_calls':tools,'answer':answer,'verified_result':checked})
                print('SCENARIO_PASSED '+kind,flush=True)
            except Exception as exc:
                errors.append(kind+': '+str(exc))
                print('SCENARIO_FAILED '+json.dumps({'kind':kind,'error':str(exc),'tool_calls':tools}),flush=True)
    if errors:raise ValueError('; '.join(errors))
    out.write_text(json.dumps({'role':'janus','revision':ALL_PROFILES['janus'][2],'pid':os.getpid(),'cases':results},indent=2),encoding='utf8')


def exercise(record,proof,variant=False):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import runtime_path,ALL_PROFILES
    verify_root_cap(include_cpu=True)
    with TemporaryDirectory(prefix='planner-scenarios-',dir=os.environ['RUNNER_TEMP']) as folder:
        out=Path(folder)/'native.json'
        p=subprocess.run([str(runtime_path(ROOT)),'-I',__file__,'--child',str(out)]+(['--variant'] if variant else []),cwd=ROOT,
                         capture_output=True,text=True,encoding='utf8',errors='replace',timeout=1200)
        print(p.stdout[-20000:],flush=True);print(p.stderr[-4000:],flush=True)
        if p.returncode:raise RuntimeError('Native Planner original-library scenarios failed')
        native=json.loads(out.read_text('utf8'))
        if native['role']!='janus' or native['revision']!=ALL_PROFILES['janus'][2] or [r['kind'] for r in native['cases']]!=list(cases_for(variant)):
            raise ValueError('Exact native Planner case list or revision mismatch')
        for row in native['cases']:
            if verify(row['kind'],row['tool_calls'],row['native_calls'],row['answer'],variant)!=row['verified_result']:
                raise ValueError('Independent scenario verification changed')
    return {'platform':'win32','scope':'installed-native-planner-original-scenarios',
            'source_commit':record['source_commit'],'source_tree':record['source_tree'],'setup_sha256':record['setup_sha256'],
            'native':native,'fixture_profile':'variety-v1' if variant else 'baseline-v1','verified_cases':3,'production_broker_verified':False,'whole_release_verified':False}


def main():
    if len(sys.argv) in (3,4) and sys.argv[1]=='--child':
        if len(sys.argv)==4 and sys.argv[3]!='--variant':raise ValueError('Invalid child profile')
        child(Path(sys.argv[2]),len(sys.argv)==4);return
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('proof',type=Path);p.add_argument('--capped',action='store_true');p.add_argument('--variant',action='store_true');a=p.parse_args()
    record,build,proof=hosted_paths(ROOT,a.build,a.proof,env=os.environ,platform=sys.platform)
    log=proof.with_suffix('.diagnostics.log')
    if a.capped:
        import traceback
        with log.open('x',encoding='utf8',buffering=1) as f,redirect_stdout(f),redirect_stderr(f):
            try:result=exercise(record,proof,a.variant);proof.write_text(json.dumps(result,indent=2),encoding='utf8')
            except BaseException:traceback.print_exc(file=f);raise
        return
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import run_capped,MAX_RAM_PERCENT
    code=run_capped([sys.executable,'-E',__file__,str(build),str(proof),'--capped']+(['--variant'] if a.variant else []),cwd=str(ROOT),
                    percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,fixed_ram_ceiling=True)
    if log.is_file():print(log.read_text('utf8')[-20000:],flush=True)
    raise SystemExit(code)

if __name__=='__main__':main()
