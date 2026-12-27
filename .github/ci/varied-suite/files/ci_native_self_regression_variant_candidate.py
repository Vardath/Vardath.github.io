"""Owned installed-native self-investigation: proposal, independent review, inert regression.

No model-generated Python is run, no installed source is changed, and no
GitHub action or update is authorized. The fixture is a disposable source copy.
"""
from __future__ import annotations
import argparse,json,os,subprocess,sys,time,sqlite3
from contextlib import closing
from contextlib import redirect_stdout,redirect_stderr
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from ci_native_gemma_midi import hosted_paths
from deepthort_local import self_investigation as investigation,self_regression as regression
from deepthort_local.triad_profiles import ALL_PROFILES,MODEL_ID,runtime_path
from deepthort_local.structured_source import strict_json
BASE="def _cross_allowed(row):\n    return row['mode']=='draft_plan' and row['project']!='(general)'\n"
VARIANT_BASE="def _cross_allowed(row):\n    return row['mode']=='draft_plan' or row['project']!='(general)'\n"
ROLES=('janus','implementation','sentinel')

def verify_held_out(source):
    # Host-owned independent examples, interpreted by the existing bounded
    # evaluator. Never execute model-generated Python.
    cases=(
        ({'mode':'draft_plan','project':'Tide Archive'},True),
        ({'mode':'planning','project':'Tide Archive'},False),
        ({'mode':None,'project':'Tide Archive'},False),
        ({'mode':'draft_plan','project':'project_42'},True),
        ({'mode':'draft_plan','project':'(general)','extra':'ignored'},False),
        ({'mode':'draft_plan','project':None,'extra':'ignored'},False),
        ({'mode':'chat','project':'project_42','extra':'draft_plan'},False),
        ({'mode':'draft_plan','other':'project_42'},False),
    )
    expr=regression.expression(source)
    for row,expected in cases:
        actual=regression.evaluate(expr,row)
        if type(actual) is not bool or actual!=expected:
            raise ValueError('Held-out scoped regression failed')
    return len(cases)


def fixture(work,base=BASE):
    project=work/'synthetic-source'
    target=project/regression.TARGET
    target.parent.mkdir(parents=True)
    target.write_bytes(base.encode())
    state=work/'state';logs=state/'logs';logs.mkdir(parents=True)
    event={'component':'desktop','event':'memory_conversation_failed','data':{'error_type':'KeyError'}}
    (logs/'desktop.jsonl').write_text((json.dumps(event)+'\n')*3,encoding='utf8')
    return project,state,target

def verify_trace(calls,steps,final,source,manifest,base=BASE):
    if not 3<=len(calls)<=7 or len(steps)!=len(calls)+1 or final!=steps[-1] or source!=base:
        raise ValueError('Missing complete native investigation and original source')
    if [c['role'] for c in calls][0]!='janus' or calls[-1]['role']!='sentinel':
        raise ValueError('Planning and independent review must be distinct')
    if any(c['revision']!=ALL_PROFILES[c['role']][2] or c['role'] not in ROLES
           or type(c['pid']) is not int or c['pid']<=0 or c['generation'].get('budget_observed') is not True
           for c in calls):
        raise ValueError('Native worker identity or generation receipt missing')
    from deepthort_local.chat_action_router import typed_model_json
    if any('client_answer' in c and typed_model_json(c['answer'])!=typed_model_json(c['client_answer']) for c in calls):
        raise ValueError('Native and client structured answers differ')
    # Reparse each actual response and compare with saved state transition.
    case={'source':base,'functions':[regression.FUNCTION],
          'evidence':steps[0]['evidence'],'key':steps[0]['key']}
    plan=investigation._plan(calls[0]['answer'],case)
    if plan!=steps[0]['plan'] or plan['function']!=regression.FUNCTION or steps[0]['state']!='investigation_planned':
        raise ValueError('Model did not identify scoped defect')
    for c,step in zip(calls[1:-1],steps[1:-2],strict=True):
        if c['role'] not in ('implementation','janus'):raise ValueError('Reviewer cannot author candidate')
        candidate=investigation._candidate(case,plan,c['answer'])
        if candidate['candidate_sha']!=step['candidate']['candidate_sha'] or candidate['function_source']!=step['candidate']['function_source']:
            raise ValueError('Candidate does not match native model output')
        check=step['candidate_precheck']
        if check['candidate_sha']!=candidate['candidate_sha'] or check['generated_python_executed'] is not False:
            raise ValueError('Precheck identity differs')
        if step['state']=='investigation_planned':
            if check['status'] not in ('failed','unsupported'):raise ValueError('Unexpected retry evidence')
        elif step['state']!='investigation_candidate' or check['status']!='passed':
            raise ValueError('Untested candidate advanced')
    if steps[-3]['state']!='investigation_candidate':
        raise ValueError('Review did not follow a passing candidate')
    selected=investigation._candidate(case,plan,calls[-2]['answer'])
    review=investigation._review(calls[-1]['answer'],selected)
    r=final['regression']
    if (review!=final['review'] or review['accepted'] is not True or
        final['state']!='investigation_regression_checked' or steps[-2]['state']!='investigation_staged' or
        r['candidate_sha']!=selected['candidate_sha'] or r['baseline_sha']!=investigation.sha(base) or
        r['baseline']!=regression.outcomes(base) or r['candidate']!=regression.outcomes(selected['source']) or
        r['status']!='passed' or not all(x['passed'] for x in r['candidate']) or all(x['passed'] for x in r['baseline']) or
        any(r[k] is not False for k in ('generated_python_executed','native_runtime_verified','installation_authorized')) or
        manifest['candidate']!=final['candidate'] or manifest['review']!=review or
        manifest['installation_authorized'] is not False or manifest['runtime_verified'] is not False):
        raise ValueError('Independent restricted regression or authority evidence differs')
    for name in ('property_search','symbolic_search'):
        if r[name]!={'status':'no_counterexample_found','witness':None,'exhaustive':False}:
            raise ValueError('Required original library did not complete: '+name)
    extra=verify_held_out(selected['source']) if base==VARIANT_BASE else 0
    return {'fixed_cases':len(regression.CASES),'held_out_cases':extra,'native_calls':len(calls),
            'property_and_symbolic_search_completed':True,'original_unchanged':True,
            'model_generated_python_executed':False,'installation_authorized':False,
            'whole_app_self_upgrade_verified':False}

def run_fixture(work,call,*,wait_for_retry=time.sleep,variant=False):
    base=VARIANT_BASE if variant else BASE
    project,state,target=fixture(work,base)
    calls=[];steps=[];rejected_calls=[]
    class Client:
        def chat_as(self,role,session,prompt,max_tokens):
            result=call(role,session,prompt,max_tokens)
            calls.append(result)
            return result.get('client_answer',result['answer'])
    for _ in range(10):
        prior_count=len(calls)
        step=investigation.run_once(project,state,Client(),lambda:False)
        if step is None:
            # Preserve the precise installed rejection instead of a generic
            # "did not advance" error. No diagnostic changes product state.
            logfile=state/'logs'/'desktop.jsonl'
            diagnostic=logfile.read_text('utf8',errors='replace').splitlines()[-12:]
            with closing(sqlite3.connect(state/'self-development.sqlite3')) as db:
                rejection_rows=db.execute('SELECT case_key,phase,failures,failure_stage,retry_at FROM self_investigation_rejections').fetchall()
            probe={}
            if steps and calls and steps[-1]['state']=='investigation_planned':
                try:
                    previous=steps[-1]
                    diagnostic_case={'source':base,'functions':[regression.FUNCTION],'evidence':previous['evidence'],'key':previous['key']}
                    candidate=investigation._candidate(diagnostic_case,previous['plan'],calls[-1].get('client_answer',calls[-1]['answer']))
                    probe=regression.precheck(diagnostic_case,previous['plan'],candidate)
                except (ValueError,TypeError,KeyError,SyntaxError) as exc:
                    probe={'error_type':type(exc).__name__,'reason':str(exc)}
            print('SELF_REJECTION_DIAGNOSTICS '+json.dumps({'recent_events':diagnostic,'rejections':rejection_rows,'last_step':steps[-1] if steps else None,'last_native':calls[-1] if calls else None,'independent_precheck':probe}),flush=True)
            # A genuinely malformed model candidate must be rejected, but
            # the app can recover using its normal persisted retry deadline.
            # Keep the rejected raw response and validate the failure separately.
            if (not steps or steps[-1]['state']!='investigation_planned'
                    or len(calls)!=prior_count+1 or len(rejected_calls)>=2):
                raise ValueError('Investigation did not advance: '+json.dumps(calls))
            rejected=calls[-1]
            prior=steps[-1]
            case={'source':base,'functions':[regression.FUNCTION],'evidence':prior['evidence'],'key':prior['key']}
            try:investigation._candidate(case,prior['plan'],rejected['answer'])
            except (ValueError,SyntaxError,TypeError,KeyError):pass
            else:raise ValueError('A valid candidate unexpectedly failed before review')
            with closing(sqlite3.connect(state/'self-development.sqlite3')) as db:
                entry=db.execute('SELECT retry_at,failure_stage,failures FROM self_investigation_rejections WHERE case_key=? AND phase=?',(prior['key'],'investigation_planned')).fetchone()
            if (not entry or entry[1]!='validation' or not 1<=entry[2]<=2
                    or entry[0]-time.time()>125):
                raise ValueError('Expected persisted bounded validation retry')
            if (rejected['role'] not in ('implementation','janus')
                    or rejected['revision']!=ALL_PROFILES[rejected['role']][2]
                    or rejected['generation'].get('budget_observed') is not True
                    or type(rejected['pid']) is not int or rejected['pid']<=0):
                raise ValueError('Rejected reply missing actual native identity')
            calls.pop();rejected_calls.append(rejected)
            wait_for_retry(max(0,entry[0]-time.time()+0.1))
            continue
        steps.append(step)
        if step['state']=='investigation_regression_checked':break
        if step['state'] in ('investigation_declined','investigation_rejected'):
            raise ValueError('Model repair rejected: '+json.dumps({'steps':steps,'calls':calls}))
    final=steps[-1]
    if final['state']!='investigation_regression_checked':raise ValueError('Incomplete investigation')
    folder=state/'self-development'/final['key']
    manifest=json.loads((folder/'manifest.json').read_text('utf8'))
    selected=(folder/'candidate.py.txt').read_text('utf8')
    if investigation.sha(selected)!=final['candidate']['candidate_sha'] or (folder/'baseline.py.txt').read_text('utf8')!=base:
        raise ValueError('Staged source bytes differ')
    proof=verify_trace(calls,steps,final,target.read_text('utf8'),manifest,base)
    if investigation.run_once(project,state,Client(),lambda:False) is not None:
        raise ValueError('Completed investigation repeated')
    return {'calls':calls,'rejected_calls':rejected_calls,'steps':steps,'final':final,'manifest':manifest,'verified':dict(proof,malformed_candidates_rejected=len(rejected_calls))}

def child(request,output):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import smoke_verified
    from deepthort_local.client import LocalModelClient
    from triad_openvino_worker import Engine
    verify_root_cap(include_cpu=True)
    temp=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    if sys.platform!='win32' or os.environ.get('GITHUB_ACTIONS')!='true' or not ROOT.is_relative_to(temp):
        raise ValueError('Expected hosted installed scope')
    if not request.resolve(strict=True).is_relative_to(temp) or not output.resolve().is_relative_to(temp) or output.exists():
        raise ValueError('Expected new owned result')
    packet=strict_json(request.read_text('utf8'))
    role=packet['role']
    if role not in ROLES or not smoke_verified(role,ROOT):raise ValueError('Expected exact native role')
    engine=Engine(role);trace=[]
    def transport(req,timeout):
        body=json.loads(req.data)
        if body.get('triad_role')!=role or body.get('model')!=MODEL_ID:raise ValueError('Native role mismatch')
        answer=engine.generate(body['messages'],body['max_tokens'])
        trace.append(dict(role=role,revision=ALL_PROFILES[role][2],pid=os.getpid(),answer=answer,generation=engine.last_generation.copy()))
        return BytesIO(json.dumps({'model':MODEL_ID,'triad_role':role,'choices':[{'message':{'content':answer},'finish_reason':'stop'}]}).encode())
    client=LocalModelClient(request.with_suffix('.sqlite3'),timeout=None,role=role)
    with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)):
        answer=client.chat_as(role,packet['session'],packet['prompt'],max_tokens=packet['max_tokens'],library_request=packet.get('library_request'))
    from deepthort_local.chat_action_router import typed_model_json
    if not trace or any(t['generation'].get('budget_observed') is not True for t in trace):
        raise ValueError('Native response missing or unbounded')
    if packet.get('gallery_retry_evidence') is True:
        # The gallery router owns structured validation and one correction.
        # Preserve malformed native text exactly so rejection is observable.
        if role!='janus' or not packet['prompt'].startswith(('COBBLE_TYPED_ASSISTANT_LIBRARY_BUILD\n','COBBLE_TYPED_ASSISTANT_LIBRARY_UPDATE\n')):
            raise ValueError('Unexpected raw gallery scope')
        if trace[-1]['answer'].strip()!=answer.strip():
            raise ValueError('Native gallery response changed')
    elif typed_model_json(trace[-1]['answer'])!=typed_model_json(answer):
        raise ValueError('Native response changed')
    final=dict(trace[-1],client_answer=answer,native_calls=len(trace))
    with output.open('x',encoding='utf8') as f:json.dump(final,f)

def exercise(record,proof,variant=False):
    from deepthort_local.triad_job import verify_root_cap
    verify_root_cap(include_cpu=True)
    with TemporaryDirectory(prefix='cobble-self-regression-',dir=os.environ['RUNNER_TEMP']) as folder:
        work=Path(folder);index=0
        def call(role,session,prompt,max_tokens):
            nonlocal index
            index+=1
            packet=work/f'call-{index}.json';output=work/f'answer-{index}.json'
            packet.write_text(json.dumps(dict(role=role,session=session,prompt=prompt,max_tokens=max_tokens)),encoding='utf8')
            p=subprocess.run([str(runtime_path(ROOT)),'-I',__file__,'--child',str(packet),str(output)],cwd=ROOT,
                    stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8',errors='replace',timeout=600)
            print(p.stdout[-16000:],flush=True)
            if p.returncode:raise RuntimeError('Native self regression role failed: '+role)
            result=json.loads(output.read_text('utf8'));print('RAW_SELF_ROLE '+json.dumps(result),flush=True)
            return result
        return dict(platform='win32',scope='installed-native-inert-self-regression',source_commit=record['source_commit'],
            source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],fixture_profile='variety-v1' if variant else 'baseline-v1',**run_fixture(work,call,variant=variant),
            production_broker_verified=False,whole_release_verified=False)

def main():
    if len(sys.argv)>1 and sys.argv[1]=='--child':
        child(Path(sys.argv[2]),Path(sys.argv[3]));return
    parser=argparse.ArgumentParser();parser.add_argument('build',type=Path);parser.add_argument('proof',type=Path)
    parser.add_argument('--capped',action='store_true');parser.add_argument('--variant',action='store_true');args=parser.parse_args()
    record,build,proof=hosted_paths(ROOT,args.build,args.proof,env=os.environ,platform=sys.platform)
    log=proof.with_suffix('.diagnostics.log')
    if args.capped:
        import traceback
        with log.open('x',encoding='utf8',buffering=1) as f,redirect_stdout(f),redirect_stderr(f):
            try:
                result=exercise(record,proof,args.variant)
                with proof.open('x',encoding='utf8') as out:json.dump(result,out,indent=2)
            except BaseException:
                traceback.print_exc(file=f);raise
        return
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
    if log.exists():raise RuntimeError('Expected new diagnostics')
    code=run_capped([sys.executable,'-E',__file__,'--capped',str(build),str(proof)]+(['--variant'] if args.variant else []),cwd=ROOT,
        percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,
        fixed_ram_ceiling=True,policy_event=lambda m:print(m,flush=True))
    if log.is_file():
        with log.open('rb') as f:
            f.seek(max(0,log.stat().st_size-24000));print(f.read().decode('utf8',errors='replace'),flush=True)
    raise SystemExit(code)
if __name__=='__main__':main()
