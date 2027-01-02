"""Hosted original app native Planner creates a game-ready acoustic bank."""
from __future__ import annotations
import argparse
from contextlib import redirect_stdout,redirect_stderr
from io import BytesIO
import json,os,subprocess,sys
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from ci_native_grid_game import GODOT_ZIP_SHA,unpack_engine
from ci_acoustic_bank_evidence_varied import REQUEST,sha,verify_bank,exercise_engine
from deepthort_local.triad_profiles import ALL_PROFILES,MODEL_ID,runtime_path
from deepthort_local import acoustic_runtime_bank as bank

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
        return BytesIO(json.dumps({'model':MODEL_ID,'triad_role':role,
            'choices':[{'message':{'content':answer},'finish_reason':'stop'}]}).encode())
    client=LocalModelClient(work/'role.sqlite3',timeout=None,role=role)
    try:
        with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)):
            draft=prepare_typed(client,'bank-native',resolve(REQUEST),REQUEST,project,paths=['band.wav'])
        if draft['output']!='bank.zip':raise ValueError('Unexpected bank output')
        source=project/'bank-spec.json';source.write_text(json.dumps(draft['spec']),encoding='utf8')
        plan,_=bank.review(project,'bank-spec.json','bank.zip');receipt=bank.execute(project,plan)
    except Exception:
        print('Rejected native acoustic bank',json.dumps(calls),flush=True);raise
    return dict(role=role,revision=ALL_PROFILES[role][2],pid=os.getpid(),draft=draft,native_calls=calls,receipt=receipt)

def child(project,output):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import smoke_verified
    verify_root_cap(include_cpu=True)
    temp=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    if (sys.platform!='win32' or os.environ.get('GITHUB_ACTIONS')!='true'
            or not ROOT.is_relative_to(temp) or not project.resolve(strict=True).is_relative_to(temp)
            or not output.resolve().is_relative_to(temp) or output.exists() or not smoke_verified('janus',ROOT)):
        raise ValueError('Expected exact installed hosted model')
    result=native_design(project,output.parent)
    with output.open('x',encoding='utf8') as f:json.dump(result,f,indent=2)

def exercise(record,proof,archive):
    from deepthort_local.triad_job import verify_root_cap
    verify_root_cap(include_cpu=True)
    audio_proof=json.loads(proof.with_name('Varied-native-audio-tools-proof.json').read_text('utf8'))
    if any(audio_proof.get(k)!=record[k] for k in ('source_commit','source_tree','setup_sha256')) or audio_proof.get('platform')!='win32' or audio_proof.get('variant')!='crystal-night-garden-v1':
        raise ValueError('Prior actual audio receipt identity mismatch')
    audio=proof.with_name('Varied-native-custom-instrument-mix.wav').read_bytes()
    if sha(audio)!=audio_proof['artifact_sha256']['Varied-native-custom-instrument-mix.wav']:raise ValueError('Prior actual mix bytes mismatch')
    with TemporaryDirectory(prefix='cobble-acoustic-bank-',dir=os.environ['RUNNER_TEMP']) as folder:
        work=Path(folder);project=work/'project';project.mkdir();(project/'band.wav').write_bytes(audio)
        exe=unpack_engine(archive,work);result=work/'native.json'
        p=subprocess.run([str(runtime_path(ROOT)),'-I',__file__,'--child',str(project),str(result)],
            cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8',errors='replace',timeout=720)
        print(p.stdout[-16000:],flush=True)
        if p.returncode!=0:raise RuntimeError('Native bank design failed')
        r=json.loads(result.read_text('utf8'))
        if r['role']!='janus' or r['revision']!=ALL_PROFILES['janus'][2] or type(r['pid']) is not int or r['pid']<=0:
            raise ValueError('Native bank role identity mismatch')
        if (project/'band.wav').read_bytes()!=audio:raise ValueError('Source waveform changed')
        raw=(project/'bank.zip').read_bytes()
        pack,manifest,physics=verify_bank(raw,r['draft'],r['native_calls'],audio,r['receipt'])
        runtime=exercise_engine(exe,work,pack)
        with proof.with_name('Varied-native-acoustic-bank.zip').open('xb') as f:f.write(raw)
        return dict(variant='crystal-night-garden-v1',platform='win32',scope='installed-native-acoustic-bank-real-godot',source_commit=record['source_commit'],
            source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],native=r,
            source_audio_sha256=manifest['source_sha256'],original_input_verified=True,physics=physics,engine=runtime,
            artifact_sha256=sha(raw),godot_archive_sha256=GODOT_ZIP_SHA,production_broker_verified=False,whole_release_verified=False)

def main():
    from ci_native_gemma_midi import hosted_paths
    if len(sys.argv)>1 and sys.argv[1]=='--child':
        if len(sys.argv)!=4:raise ValueError('Expected child project and output')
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
