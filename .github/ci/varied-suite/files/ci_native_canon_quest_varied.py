"""Installed native Planner two-era canon quest, independently played in real Godot."""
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
from ci_native_grid_game import GODOT_ZIP_SHA,unpack_engine
from ci_canon_quest_evidence_varied import REQUEST,BOOK,ledger_fixture,verify_quest,exercise_engine,sha
from deepthort_local.triad_profiles import ALL_PROFILES,MODEL_ID,runtime_path
from deepthort_local import canon_quest as quest

def native_design(project,work):
    from deepthort_local.client import LocalModelClient
    from deepthort_local.chat_action_router import resolve,prepare_typed
    from triad_openvino_worker import Engine
    role='janus';engine=Engine(role);calls=[]
    def transport(req,timeout):
        body=json.loads(req.data)
        if body.get('triad_role')!=role or body.get('model')!=MODEL_ID:raise ValueError('Wrong native role')
        answer=engine.generate(body['messages'],body['max_tokens'])
        calls.append({'answer':answer,'generation':engine.last_generation.copy()})
        return BytesIO(json.dumps({'model':MODEL_ID,'triad_role':role,'choices':[{'message':{'content':answer},'finish_reason':'stop'}]}).encode())
    client=LocalModelClient(work/'role.sqlite3',timeout=None,role=role)
    try:
        with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)):
            draft=prepare_typed(client,'canon-quest-native',resolve(REQUEST),REQUEST,project,paths=['chronicle.json','excerpt.txt'])
        if draft['output']!='quest.zip':raise ValueError('Unexpected quest output')
        source=project/'quest-spec.json';source.write_text(json.dumps(draft['spec']),encoding='utf8')
        plan,_=quest.review(project,'quest-spec.json','quest.zip');receipt=quest.execute(project,plan)
    except Exception:
        print('Rejected native canon quest',json.dumps(calls),flush=True);raise
    return dict(role=role,revision=ALL_PROFILES[role][2],pid=os.getpid(),draft=draft,native_calls=calls,receipt=receipt)

def child(project,output):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import smoke_verified
    verify_root_cap(include_cpu=True)
    temp=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    if (sys.platform!='win32' or os.environ.get('GITHUB_ACTIONS')!='true'
            or not ROOT.is_relative_to(temp) or not project.resolve(strict=True).is_relative_to(temp)
            or not output.resolve().is_relative_to(temp) or output.exists() or not smoke_verified('janus',ROOT)):
        raise ValueError('Expected exact installed hosted role')
    r=native_design(project,output.parent)
    with output.open('x',encoding='utf8') as f:json.dump(r,f,indent=2)

def exercise(record,proof,archive):
    from deepthort_local.triad_job import verify_root_cap
    verify_root_cap(include_cpu=True)
    with TemporaryDirectory(prefix='cobble-canon-quest-',dir=os.environ['RUNNER_TEMP']) as folder:
        work=Path(folder);project=work/'project';project.mkdir()
        ledger=ledger_fixture();(project/'chronicle.json').write_bytes(ledger);(project/'excerpt.txt').write_bytes(BOOK)
        exe=unpack_engine(archive,work);out=work/'native.json'
        p=subprocess.run([str(runtime_path(ROOT)),'-I',__file__,'--child',str(project),str(out)],cwd=ROOT,
            stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8',errors='replace',timeout=720)
        print(p.stdout[-16000:],flush=True)
        if p.returncode!=0:raise RuntimeError('Native canon quest design failed')
        r=json.loads(out.read_text('utf8'))
        if r['role']!='janus' or r['revision']!=ALL_PROFILES['janus'][2] or type(r['pid']) is not int or r['pid']<=0:raise ValueError('Native quest role identity mismatch')
        raw=(project/'quest.zip').read_bytes();pack,data=verify_quest(raw,r['draft'],r['native_calls'],ledger,BOOK,r['receipt'])
        runtime=exercise_engine(exe,work,pack,data)
        if (project/'chronicle.json').read_bytes()!=ledger or (project/'excerpt.txt').read_bytes()!=BOOK:raise ValueError('Original manuscript or ledger changed')
        with proof.with_name('Native-canon-quest.zip').open('xb') as f:f.write(raw)
        return dict(platform='win32',fixture_profile='varied',scope='installed-native-canon-quest-real-godot',source_commit=record['source_commit'],
            source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],native=r,engine=runtime,artifact_sha256=sha(raw),
            ledger_sha256=data['ledger_sha256'],manuscript_sha256=data['manuscript_sha256'],passage_sha256=data['passage_sha256'],
            original_sources_verified=True,godot_archive_sha256=GODOT_ZIP_SHA,production_broker_verified=False,whole_release_verified=False)

def main():
    if len(sys.argv)>1 and sys.argv[1]=='--child':
        if len(sys.argv)!=4:raise ValueError('Expected child project and proof')
        child(Path(sys.argv[2]),Path(sys.argv[3]));return
    parser=argparse.ArgumentParser();parser.add_argument('build',type=Path);parser.add_argument('proof',type=Path)
    parser.add_argument('archive',type=Path);parser.add_argument('--capped',action='store_true');args=parser.parse_args()
    record,build,proof=hosted_paths(ROOT,args.build,args.proof,env=os.environ,platform=sys.platform)
    archive=args.archive.resolve(strict=True)
    if not archive.is_relative_to(Path(os.environ['RUNNER_TEMP']).resolve(strict=True)):raise ValueError('Expected owned hosted archive')
    log=proof.with_suffix('.diagnostics.log')
    if args.capped:
        import traceback
        with log.open('x',encoding='utf8',buffering=1) as f,redirect_stdout(f),redirect_stderr(f):
            try:
                result=exercise(record,proof,archive)
                with proof.open('x',encoding='utf8') as out:json.dump(result,out,indent=2)
            except BaseException:
                traceback.print_exc(file=f);raise
        return
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
    if log.exists():raise RuntimeError('Expected new diagnostics')
    code=run_capped([sys.executable,'-E',__file__,'--capped',str(build),str(proof),str(archive)],cwd=ROOT,
        percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,
        fixed_ram_ceiling=True,policy_event=lambda m:print(m,flush=True))
    if log.is_file():
        with log.open('rb') as f:
            f.seek(max(0,log.stat().st_size-16000));print(f.read().decode('utf8',errors='replace'),flush=True)
    raise SystemExit(code)
if __name__=='__main__':main()
