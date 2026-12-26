"""Owned unfamiliar executable proof, with actual native recipe selection."""
from __future__ import annotations
import argparse
from hashlib import sha256
from io import BytesIO
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from ci_native_gemma_midi import hosted_paths
from deepthort_local.triad_profiles import ALL_PROFILES,MODEL_ID,runtime_path

TOOL='Atlas Ledger'
HELP=('Atlas Ledger: enumerate a survey inventory. Usage: --write OUTPUT --read INPUT --format numbered\n'
      'Input and output are separate file paths. Format numbered writes an uppercase item with its 1-based row number.')
GOAL=('Use Atlas Ledger to process the existing selected survey.txt into numbered inventory atlas.txt. '
      'Learn the exact command flags from reviewed help, use input and output placeholders, no scripts.')
ARGS=['--write','{{output}}','--read','{{input}}','--format','numbered']
INPUT=b'winter tide\ncobalt ridge\nmoon archive\n'
OUTPUT=b'1|WINTER TIDE\n2|COBALT RIDGE\n3|MOON ARCHIVE\n'
CS='''using System;
using System.IO;
using System.Text;
class Program {
  static int Main(string[] args) {
    if (args.Length == 1 && args[0] == "--help") {
      Console.WriteLine("Atlas Ledger: enumerate a survey inventory. Usage: --write OUTPUT --read INPUT --format numbered");
      Console.WriteLine("Input and output are separate file paths. Format numbered writes an uppercase item with its 1-based row number.");
      return 0;
    }
    if(args.Length != 6 || args[0] != "--write" || args[2] != "--read" || args[4] != "--format" || args[5] != "numbered") return 2;
    if(File.Exists(args[1])) return 3;
    using(var stream = new FileStream(args[1],FileMode.CreateNew,FileAccess.Write))
    using(var writer = new StreamWriter(stream,new UTF8Encoding(false))) {
      int row = 0;
      foreach(var item in File.ReadAllLines(args[3])) writer.Write((++row).ToString(System.Globalization.CultureInfo.InvariantCulture)+"|"+item.ToUpperInvariant()+"\\n");
    }
    return 0;
  }
}
'''
PROJECT='''<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup>
<OutputType>Exe</OutputType><TargetFramework>net8.0</TargetFramework>
<AssemblyName>AtlasLedger</AssemblyName><UseAppHost>true</UseAppHost>
<RestoreIgnoreFailedSources>true</RestoreIgnoreFailedSources>
</PropertyGroup></Project>'''

def digest(raw):return sha256(raw).hexdigest()

def verify_result(result):
    from deepthort_local.chat_action_router import typed_model_json
    if (result.get('fixture_profile')!='varied' or result.get('role')!='implementation' or result.get('revision')!=ALL_PROFILES['implementation'][2]
            or type(result.get('pid')) is not int or result['pid']<=0
            or not result.get('native_calls') or result.get('approval_gates_verified') is not True
            or result.get('recipe_reopened_verified') is not True or result.get('no_pending_replay') is not True
            or result.get('independent_behavior_verified') is not True or result.get('input_unchanged') is not True
            or result.get('actual_external_account_used') is not False or result.get('whole_release_verified') is not False):
        raise ValueError('Missing owned unfamiliar-tool native or approval evidence')
    calls=result['native_calls'];last=calls[-1]
    if len(calls)!=1 or last.get('generation',{}).get('budget_observed') is not True:
        raise ValueError('Expected one native recipe generation')
    recipe=typed_model_json(last['answer'])
    if recipe.get('args')!=ARGS or recipe.get('artifact')!='atlas.txt' or 'script' in recipe:
        raise ValueError('Native recipe differs from actual documented command')
    if (result.get('input_sha256')!=digest(INPUT) or result.get('artifact_sha256')!=digest(OUTPUT)
            or result.get('compiled_source_sha256')!=digest(CS.encode()) or result.get('artifact_bytes')!=len(OUTPUT)
            or result.get('help_excerpt')!=HELP or result.get('receipt_status')!='artifact_produced'):
        raise ValueError('Owned help, source or independently verified file evidence changed')
    return True

def compile_fixture(folder):
    # Exact synthetic source, installed hosted SDK, offline package sources only.
    dotnet=shutil.which('dotnet')
    if not dotnet:raise RuntimeError('Hosted Windows .NET SDK unavailable')
    source=folder/'source';source.mkdir();empty=folder/'empty-feed';empty.mkdir()
    cs=source/'Program.cs';cs.write_text(CS,encoding='utf8')
    project=source/'Fixture.csproj';project.write_text(PROJECT,encoding='utf8')
    output=folder/'compiled'
    env={**os.environ,'DOTNET_CLI_TELEMETRY_OPTOUT':'1','DOTNET_NOLOGO':'1'}
    for cmd in ([dotnet,'restore',str(project),'--source',str(empty),'--ignore-failed-sources'],
                [dotnet,'build',str(project),'--no-restore','--configuration','Release','--output',str(output)]):
        completed=subprocess.run(cmd,cwd=source,env=env,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
                                 encoding='utf8',errors='replace',timeout=180)
        print('Owned executable build',completed.returncode,completed.stdout[-8000:],flush=True)
        if completed.returncode:raise RuntimeError('Could not compile owned unfamiliar tool fixture offline')
    exe=output/'AtlasLedger.exe'
    if not exe.is_file():raise ValueError('Missing compiled synthetic Windows executable')
    return exe

def exercise_recipe(executable,folder):
    from deepthort_local.client import LocalModelClient
    from deepthort_local.tool_acquisition import ToolAcquisition
    from deepthort_local.janus_engine import JanusStore
    from janus_worker import JanusWorker
    from triad_openvino_worker import Engine
    project=folder/'project';project.mkdir();state=folder/'state';state.mkdir()
    source=project/'survey.txt';source.write_bytes(INPUT)
    store=ToolAcquisition(state/'acquisition.sqlite3')
    try:store.enroll(TOOL,executable,'--help',user_approved=False)
    except PermissionError:pass
    else:raise ValueError('Enrolled without explicit approval')
    store.enroll(TOOL,executable,'--help',user_approved=True)
    janus=JanusStore(state/'janus.sqlite3');worker=JanusWorker(janus.path,state/'jobs.sqlite3',folder/'games.txt')
    try:store.authorize_probe(TOOL,project,janus,user_approved=False)
    except PermissionError:pass
    else:raise ValueError('Help probe did not require approval')
    aid=store.authorize_probe(TOOL,project,janus,user_approved=True)
    if worker.execute_next_approved()!=aid:raise ValueError('Actual supervised help did not execute')
    help_result=store.probe_evidence(TOOL,janus)
    if not help_result or help_result['excerpt']!=HELP:raise ValueError('Help evidence does not match executed fixture')
    store.start_learning(563,TOOL,project,GOAL)
    prompt=store.learning_prompt(563,janus)
    role='implementation';engine=Engine(role);calls=[]
    def transport(req,timeout):
        body=json.loads(req.data)
        if body.get('triad_role')!=role or body.get('model')!=MODEL_ID:raise ValueError('Wrong native role')
        answer=engine.generate(body['messages'],body['max_tokens'])
        calls.append({'answer':answer,'generation':engine.last_generation.copy()})
        return BytesIO(json.dumps({'model':MODEL_ID,'triad_role':role,
              'choices':[{'message':{'content':answer},'finish_reason':'stop'}]}).encode())
    client=LocalModelClient(state/'sessions.sqlite3',timeout=None,role=role)
    # Match the original desktop tool learning lane's actual implementation client.
    with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)):
        answer=client.chat('tool-learn-563-fixture',prompt,max_tokens=768,visible_prompt=GOAL)
    print('Native recipe response',answer,flush=True)
    recipe=store.propose_recipe(563,answer)
    preview=store.preview_recipe(recipe,project,input_file='survey.txt')
    expected=[str(executable.resolve()),'--write',str((project/'atlas.txt').resolve()),'--read',str(source.resolve()),'--format','numbered']
    if preview['status']!='candidate' or preview['argv']!=expected or (project/'atlas.txt').exists():
        raise ValueError('Candidate did not preserve documented scoped argv')
    try:store.authorize_recipe(recipe,project,janus,user_approved=False,input_file='survey.txt')
    except PermissionError:pass
    else:raise ValueError('Recipe unauthorized execution')
    action=store.authorize_recipe(recipe,project,janus,user_approved=True,input_file='survey.txt',expected_argv=preview['argv'])
    if worker.execute_next_approved()!=action:raise ValueError('Actual approved unfamiliar tool did not execute')
    result=store.reconcile(recipe,project,janus)
    output=(project/'atlas.txt').read_bytes()
    independent = b''.join(str(i).encode()+b'|'+line.upper()+b'\n' for i,line in enumerate(INPUT.splitlines(),1))
    if output!=OUTPUT or output!=independent or source.read_bytes()!=INPUT or result.get('artifact_sha256')!=digest(output):
        raise ValueError('Independent exact artifact behavior verification failed')
    reopened=ToolAcquisition(store.path).current_recipes(project,janus)
    if len(reopened)!=1 or worker.execute_next_approved() is not None:raise ValueError('Reusable recipe persistence or no-replay failed')
    record={'fixture_profile':'varied','role':role,'revision':ALL_PROFILES[role][2],'pid':os.getpid(),'native_calls':calls,
        'help_excerpt':help_result['excerpt'],'help_sha256':help_result['sha256'],'compiled_source_sha256':digest(CS.encode()),
        'input_sha256':digest(INPUT),'artifact_sha256':digest(output),'artifact_bytes':len(output),
        'approval_gates_verified':True,'recipe_reopened_verified':True,'no_pending_replay':True,
        'independent_behavior_verified':True,'input_unchanged':True,'actual_external_account_used':False,
        'receipt_status':result['status'],'whole_release_verified':False}
    verify_result(record)
    return record

def child(folder,output):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import smoke_verified
    verify_root_cap(include_cpu=True)
    work=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    if (sys.platform!='win32' or os.environ.get('GITHUB_ACTIONS')!='true' or not ROOT.is_relative_to(work)
            or not folder.resolve(strict=True).is_relative_to(work) or not output.resolve().is_relative_to(work)
            or output.exists() or not smoke_verified('implementation',ROOT)):
        raise ValueError('Only exact hosted owned unfamiliar app fixture')
    executable=compile_fixture(folder)
    result=exercise_recipe(executable,folder)
    with output.open('x',encoding='utf8') as f:json.dump(result,f,indent=2)

def exercise(record,proof):
    from deepthort_local.triad_job import verify_root_cap
    verify_root_cap(include_cpu=True)
    with TemporaryDirectory(prefix='cobble-owned-new-tool-',dir=os.environ['RUNNER_TEMP']) as folder:
        root=Path(folder);out=root/'child.json'
        completed=subprocess.run([str(runtime_path(ROOT)),'-I',__file__,'--child',str(root),str(out)],
            cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8',errors='replace',timeout=600)
        print('Owned app proof child',completed.returncode,completed.stdout[-15000:],flush=True)
        if completed.returncode:raise RuntimeError('Actual installed unfamiliar-tool fixture failed')
        result=json.loads(out.read_text('utf8'));verify_result(result)
        return dict(result,platform='win32',scope='installed-native-unfamiliar-tool-acquisition',
                    source_commit=record['source_commit'],source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],
                    production_broker_verified=False,actual_aimusic_verified=False,actual_third_party_service_verified=False)

def main():
    if len(sys.argv)>1 and sys.argv[1]=='--child':
        if len(sys.argv)!=4:raise ValueError('Expected exact owned child project and proof path')
        child(Path(sys.argv[2]),Path(sys.argv[3]));return
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('proof',type=Path);p.add_argument('--capped',action='store_true')
    args=p.parse_args();record,build,proof=hosted_paths(ROOT,args.build,args.proof,env=os.environ,platform=sys.platform)
    log=proof.with_suffix('.diagnostics.log')
    if args.capped:
        from contextlib import redirect_stdout,redirect_stderr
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
    if log.exists():raise RuntimeError('Expected new owned synthetic diagnostic log')
    code=run_capped([sys.executable,'-E',__file__,'--capped',str(build),str(proof)],cwd=ROOT,
        percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,
        fixed_ram_ceiling=True,policy_event=lambda m:print(m,flush=True))
    if log.is_file():
        with log.open('rb') as f:f.seek(max(0,log.stat().st_size-16000));print(f.read().decode('utf8',errors='replace'),flush=True)
    raise SystemExit(code)
if __name__=='__main__':main()
