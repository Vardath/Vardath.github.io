"""Exact installed native model drafts and reopens a small canon-linked manuscript."""
from __future__ import annotations
import argparse,json,os,subprocess,sys
from contextlib import redirect_stdout,redirect_stderr
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from ci_native_gemma_midi import hosted_paths
from ci_canon_series_evidence import fixture,request,verify_drafts,verify_manuscript,verify_scene_specificity,sha
from deepthort_local.triad_profiles import ALL_PROFILES,MODEL_ID,runtime_path
from deepthort_local import canon_chapter as chapter,canon_series_assemble as assembly

def native_design(project,work):
    from deepthort_local.client import LocalModelClient
    from deepthort_local.chat_action_router import resolve,prepare_typed
    from triad_openvino_worker import Engine
    role='implementation';engine=Engine(role);calls=[];results=[]
    def transport(req,timeout):
        body=json.loads(req.data)
        if body.get('triad_role')!=role or body.get('model')!=MODEL_ID:raise ValueError('Wrong native writing role')
        answer=engine.generate(body['messages'],body['max_tokens'])
        calls.append({'answer':answer,'generation':engine.last_generation.copy()})
        return BytesIO(json.dumps({'model':MODEL_ID,'triad_role':role,'choices':[{'message':{'content':answer},'finish_reason':'stop'}]}).encode())
    # Use the original Planner client, proving the actual writing action's
    # scoped implementation-role dispatch rather than overriding its default.
    client=LocalModelClient(work/'role.sqlite3',timeout=None,role='janus')
    ledger,plan=fixture()
    try:
        for chapter_id in ('origin-chapter','alternate-chapter'):
            calls.clear();req=request(chapter_id)
            with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)):
                draft=prepare_typed(client,chapter_id,resolve(req),req,project,paths=['series-plan.json','chronicle.json'])
            source=chapter_id+'-spec.json';(project/source).write_text(json.dumps(draft['spec']),encoding='utf8')
            reviewed,_=chapter.review(project,source,chapter_id+'.json');receipt=chapter.execute(project,reviewed)
            results.append({'draft':draft['spec'],'calls':list(calls),'proof':json.loads((project/(chapter_id+'.json')).read_text('utf8')),'receipt':receipt})
        proofs=verify_drafts(ledger,plan,results);specific=verify_scene_specificity(proofs)
        calls.clear();req='Assemble canon manuscript from series-plan.json, origin-chapter.json and alternate-chapter.json. Save volume.txt.'
        with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)):
            draft=prepare_typed(client,'assemble',resolve(req),req,project,paths=['series-plan.json','origin-chapter.json','alternate-chapter.json'])
        if draft['output']!='volume.txt':raise ValueError('Unexpected manuscript destination')
        (project/'assemble-spec.json').write_text(json.dumps(draft['spec']),encoding='utf8')
        reviewed,_=assembly.review(project,'assemble-spec.json','volume.txt');receipt=assembly.execute(project,reviewed)
        exact=verify_manuscript((project/'volume.txt').read_bytes(),proofs,ledger,plan)
    except Exception:
        print('Rejected native canon chapter',json.dumps({'previous':results,'active':calls}),flush=True);raise
    return dict(role=role,revision=ALL_PROFILES[role][2],pid=os.getpid(),chapters=results,assembly_draft=draft,assembly_calls=calls,
                receipt=receipt,verified=exact,specificity=specific)

def child(project,output):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import smoke_verified
    verify_root_cap(include_cpu=True)
    temp=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    if (sys.platform!='win32' or os.environ.get('GITHUB_ACTIONS')!='true' or not ROOT.is_relative_to(temp)
            or not project.resolve(strict=True).is_relative_to(temp) or not output.resolve().is_relative_to(temp)
            or output.exists() or not smoke_verified('implementation',ROOT)):
        raise ValueError('Expected exact installed hosted writer role')
    r=native_design(project,output.parent)
    with output.open('x',encoding='utf8') as f:json.dump(r,f,indent=2)

def exercise(record,proof):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.chat_action_router import typed_model_json
    verify_root_cap(include_cpu=True)
    with TemporaryDirectory(prefix='cobble-canon-series-',dir=os.environ['RUNNER_TEMP']) as folder:
        work=Path(folder);project=work/'project';project.mkdir()
        ledger,plan=fixture();(project/'chronicle.json').write_bytes(ledger);(project/'series-plan.json').write_bytes(plan)
        out=work/'native.json'
        p=subprocess.run([str(runtime_path(ROOT)),'-I',__file__,'--child',str(project),str(out)],cwd=ROOT,
            stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8',errors='replace',timeout=1500)
        print(p.stdout[-22000:],flush=True)
        if p.returncode!=0:raise RuntimeError('Native canon series writing failed')
        r=json.loads(out.read_text('utf8'))
        if r['role']!='implementation' or r['revision']!=ALL_PROFILES['implementation'][2] or type(r['pid']) is not int or r['pid']<=0:
            raise ValueError('Native writer role identity mismatch')
        proofs=verify_drafts(ledger,plan,r['chapters']);specific=verify_scene_specificity(proofs)
        for row,proofrow in zip(r['chapters'],proofs,strict=True):
            path=project/(proofrow['chapter']['id']+'.json')
            raw=path.read_bytes()
            if json.loads(raw)!=proofrow or sha(raw)!=row['receipt']['sha256']:raise ValueError('Draft artifact receipt mismatch')
        calls=r['assembly_calls']
        if len(calls)!=1 or calls[0]['generation'].get('budget_observed') is not True or typed_model_json(calls[0]['answer'])!=r['assembly_draft']:
            raise ValueError('Assembly model receipt mismatch')
        raw=(project/'volume.txt').read_bytes()
        exact=verify_manuscript(raw,proofs,ledger,plan)
        if (exact!=r['verified'] or specific!=r['specificity'] or sha(raw)!=r['receipt']['sha256']
                or (project/'chronicle.json').read_bytes()!=ledger or (project/'series-plan.json').read_bytes()!=plan):
            raise ValueError('Independent series evidence mismatch')
        with proof.with_name('Native-canon-series.txt').open('xb') as f:f.write(raw)
        return dict(platform='win32',scope='installed-native-canon-series',source_commit=record['source_commit'],
            source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],native=r,verified=exact,specificity=specific,
            artifact_sha256=sha(raw),ledger_sha256=sha(ledger),plan_sha256=sha(plan),original_sources_verified=True,
            production_broker_verified=False,whole_release_verified=False)

def main():
    if len(sys.argv)>1 and sys.argv[1]=='--child':
        if len(sys.argv)!=4:raise ValueError('Expected child project and proof')
        child(Path(sys.argv[2]),Path(sys.argv[3]));return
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
            f.seek(max(0,log.stat().st_size-22000));print(f.read().decode('utf8',errors='replace'),flush=True)
    raise SystemExit(code)
if __name__=='__main__':main()
