"""Real installed native Planner selects an owned embedded search fixture.

No live provider is contacted. The exact C# WebView2 host renders owned
JavaScript cards; a reviewed tool plan records visible rows, not claims.
"""
from __future__ import annotations
import argparse,json,os,subprocess,sys
from pathlib import Path
from contextlib import redirect_stdout,redirect_stderr
from tempfile import TemporaryDirectory
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from ci_native_gemma_midi import hosted_paths
from deepthort_local import owned_webview_search as search
from deepthort_local.chat_action_router import resolve,prepare_typed,typed_model_json
from deepthort_local.triad_profiles import ALL_PROFILES,runtime_path
REQUEST='Search public web in built-in browser for synthetic moon library. Exact query: synthetic moon library. One result. Save results.json.'
EXPECTED={'spec':{'query':search.FIXTURE_QUERY,'count':1},'output':'results.json'}
VARIED_REQUEST='Search public web in built-in browser for a synthetic lighthouse archive. Exact query: synthetic lighthouse archive. Three results. Save archive.json.'
VARIED_DRAFT={'spec':{'query':'synthetic lighthouse archive','count':3},'output':'archive.json'}

def verify(draft,call,receipt,report,raw):
    import hashlib
    if (draft!=EXPECTED or typed_model_json(call['answer'])!=draft or call['role']!='janus' or
        call['revision']!=ALL_PROFILES['janus'][2] or type(call['pid']) is not int or call['pid']<=0 or
        call['generation'].get('budget_observed') is not True):
        raise ValueError('Native model did not select exact staged query')
    browser=search.verify_result(report['browser'],draft['spec'],fixture=True)
    if (report['schema']!=search.SCHEMA or report['status']!='observed' or
        report['query']!=draft['spec']['query'] or report['provider']!='bing' or
        report['supplied_results']!={'query':draft['spec']['query'],'results':browser['results']} or
        receipt['sha256']!=hashlib.sha256(raw).hexdigest() or receipt['owned_offline_fixture'] is not True or
        receipt['network_search_attempted'] is not False or receipt['claims_verified'] is not False or
        receipt['result_count']!=1):
        raise ValueError('Exact rendered browser receipt differs')
    return dict(actual_native_query=True,embedded_webview2=True,visible_result_rows=1,separate_profile=True,
                live_provider_verified=False,claims_verified=False,personal_profile_used=False,
                artifact_sha256=receipt['sha256'])

def verify_varied(draft,call,preview):
    if (draft!=VARIED_DRAFT or typed_model_json(call['answer'])!=draft or call['role']!='janus' or
        call['revision']!=ALL_PROFILES['janus'][2] or type(call['pid']) is not int or call['pid']<=0 or
        call['generation'].get('budget_observed') is not True or preview.get('query')!=VARIED_DRAFT['spec']['query'] or
        preview.get('count')!=3 or 'exact query' not in preview.get('network_consent','')):
        raise ValueError('Alternate read-only native search plan or scoped consent mismatch')
    return True

def exercise(record,proof):
    from deepthort_local.triad_job import verify_root_cap
    verify_root_cap(include_cpu=True)
    with TemporaryDirectory(prefix='cobble-owned-search-fixture-',dir=os.environ['RUNNER_TEMP']) as folder:
        work=Path(folder);project=work/'project';project.mkdir();calls=[]
        class Client:
            def chat(self,session,prompt,*,max_tokens):
                request=work/f'call-{len(calls)}.json';output=work/f'answer-{len(calls)}.json'
                request.write_text(json.dumps(dict(role='janus',session=session,prompt=prompt,max_tokens=max_tokens)),encoding='utf8')
                p=subprocess.run([str(runtime_path(ROOT)),'-I',str(ROOT/'ci_native_self_regression.py'),'--child',str(request),str(output)],
                   cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8',errors='replace',timeout=600)
                print(p.stdout[-16000:],flush=True)
                if p.returncode:raise RuntimeError('Native search query model failed')
                value=json.loads(output.read_text('utf8'));calls.append(value)
                return value.get('client_answer',value['answer'])
        route=resolve(REQUEST)
        if not route or route['id']!='tool.owned_webview_search':raise ValueError('Search not reachable from ordinary chat')
        draft=prepare_typed(Client(),'native-search',route,REQUEST,project)
        if draft!=EXPECTED or len(calls)!=1:raise ValueError('Native query differs: '+json.dumps(calls))
        (project/'spec.json').write_text(json.dumps(draft['spec']),encoding='utf8')
        plan,preview=search.review(project,'spec.json',draft['output'])
        if preview['query']!=search.FIXTURE_QUERY or 'exact query' not in preview['network_consent']:
            raise ValueError('Exact synthetic query review absent')
        result=search.execute(project,plan,run=lambda spec:search.render(spec,fixture=True),fixture=True)
        raw=(project/'results.json').read_bytes()
        report=json.loads(raw)
        checks=verify(draft,calls[0],result,report,raw)
        with proof.with_name('Native-webview-search-results.json').open('xb') as f:f.write(raw)
        alternate=prepare_typed(Client(),'native-search-varied',route,VARIED_REQUEST,project)
        if len(calls)!=2:raise ValueError('Expected separate actual native alternate query selection')
        (project/'spec-varied.json').write_text(json.dumps(alternate['spec']),encoding='utf8')
        alternate_plan,alternate_preview=search.review(project,'spec-varied.json',alternate['output'])
        verify_varied(alternate,calls[1],alternate_preview)
        if (project/alternate['output']).exists():raise ValueError('Unapproved alternate query executed')
        return dict(platform='win32',fixture_profile='varied',alternate_native_draft=alternate,alternate_native=calls[1],alternate_review=alternate_preview,alternate_live_search_attempted=False,scope='installed-native-owned-webview-search',source_commit=record['source_commit'],
                    source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],draft=draft,native=calls[0],receipt=result,verified=checks,
                    production_broker_verified=False,whole_release_verified=False)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('build',type=Path);parser.add_argument('proof',type=Path)
    parser.add_argument('--capped',action='store_true');args=parser.parse_args()
    record,build,proof=hosted_paths(ROOT,args.build,args.proof,env=os.environ,platform=sys.platform)
    log=proof.with_suffix('.diagnostics.log')
    if args.capped:
        import traceback
        with log.open('x',encoding='utf8',buffering=1) as f,redirect_stdout(f),redirect_stderr(f):
            try:
                result=exercise(record,proof)
                with proof.open('x',encoding='utf8') as out:json.dump(result,out,indent=2)
            except BaseException:
                traceback.print_exc(file=f);raise
        return
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
    if log.exists():raise RuntimeError('Expected new diagnostics')
    code=run_capped([sys.executable,'-E',__file__,'--capped',str(build),str(proof)],cwd=ROOT,
        percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,
        fixed_ram_ceiling=True,policy_event=lambda m:print(m,flush=True))
    if log.is_file():
        with log.open('rb') as f:
            f.seek(max(0,log.stat().st_size-24000));print(f.read().decode('utf8',errors='replace'),flush=True)
    raise SystemExit(code)
if __name__=='__main__':main()
