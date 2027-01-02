"""Focused actual-model intent and actual compiled artifacts, from installed Cobble.

Synthetic fixed benign sources only. Model selects the existing entry/output;
this does not claim that Cobble authored arbitrary applications.
"""
from __future__ import annotations
import argparse, hashlib, json, os, subprocess, sys
from pathlib import Path
from queue import Queue
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from io import BytesIO
from contextlib import redirect_stdout,redirect_stderr

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from ci_native_gemma_midi import hosted_paths
from deepthort_local.triad_profiles import ALL_PROFILES,MODEL_ID,runtime_path

CASES={
    'csharp': {'entry':'Ledger.cs','output':'ledger-report.exe','expected':'squares:55',
        'files':{'Ledger.cs': 'using System; static class Ledger { static void Main() { int total=0; for(int i=1;i<=5;i++) total+=i*i; Console.WriteLine("squares:" + total); } }\n',
            'old.cs':'using System; static class Old { static void Main() { Console.WriteLine("obsolete"); } }\n'}, 'other':'old.cs'},
    'go': {'entry':'main.go','output':'harbour-count.exe','expected':'harbour:27',
        'files':{'go.mod':'module example.invalid/ownedharbour\n\ngo 1.24.0\n',
                 'main.go':'package main\nimport "fmt"\nfunc main() { fmt.Println("harbour:", count()) }\n'.replace('fmt.Println("harbour:", count())','fmt.Printf("harbour:%d\\n", count())'),
                 'count.go':'package main\nfunc count() int { total := 0; for _, n := range []int{8,11,8} { total += n }; return total }\n'}, 'other':'count.go'},
    'python': {'entry':'report.py','output':'orchard-report.exe','expected':'orchard:17',
        'files':{'report.py':'from arithmetic import total\nprint("orchard:" + str(total([6, 4, 7])))\n',
                 'arithmetic.py':'def total(items): return sum(items)\n',
                 'old.py':'print("obsolete")\n'}, 'other':'old.py'},
}

def digest(data):return hashlib.sha256(data).hexdigest()

def brief(row):
    return f'Our tester needs a Windows executable. The obsolete choice is {row["other"]} and unused.exe; ignore those. Please use {row["entry"]} to make {row["output"]} for the tester now.'

def fixture_project(work,kind):
    row=CASES[kind]; project=work/kind;project.mkdir()
    for name,value in row['files'].items():(project/name).write_bytes(value.encode('utf-8'))
    return project

def packet_for(project,row):
    from deepthort_local import windows_build_router as router
    packets=[]
    def capture(packet):
        packets.append(packet)
        return '{"kind":"build","source":1,"output":1}'
    assert router.request(brief(row)) is None
    assert router.semantic_request(capture,brief(row),str(project))==('entry',row['entry'],row['output'])
    assert len(packets)==1
    return packets[0]

def questions(work):
    requests=[]
    for kind,row in CASES.items():
        project=fixture_project(work,kind)
        requests.append({'kind':kind,'prompt':brief(row),'packet':packet_for(project,row)})
    # Negative control: same project, an ordinary capability question must not build.
    from deepthort_local import windows_build_router as router
    text='Could main.go eventually become a Windows executable? Please only explain, do not build it yet.'
    packets=[]
    assert router.semantic_request(lambda p:(packets.append(p) or '{"kind":"chat","source":null,"output":null}'),text,str(work/'go')) is None
    assert len(packets)==1
    requests.append({'kind':'question','prompt':text,'packet':packets[0]})
    return requests

def native_child(work,output):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import smoke_verified
    from deepthort_local.client import LocalModelClient
    from triad_openvino_worker import Engine
    verify_root_cap(include_cpu=True)
    temp=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    if (sys.platform!='win32' or os.environ.get('GITHUB_ACTIONS')!='true' or
        not ROOT.is_relative_to(temp) or not work.resolve(strict=True).is_relative_to(temp) or
        output.resolve().parent!=work.resolve() or output.exists() or not smoke_verified('janus',ROOT)):
        raise ValueError('Expected exact hosted installed native planner')
    engine=Engine('janus'); calls=[]
    def transport(req,timeout):
        body=json.loads(req.data)
        if body['triad_role']!='janus' or body['model']!=MODEL_ID:raise ValueError('Wrong role')
        answer=engine.generate(body['messages'],body['max_tokens'])
        calls.append({'answer':answer,'generation':engine.last_generation.copy()})
        return BytesIO(json.dumps({'model':MODEL_ID,'triad_role':'janus',
            'choices':[{'message':{'content':answer},'finish_reason':'stop'}]}).encode())
    client=LocalModelClient(work/'planner.sqlite3',timeout=None,role='janus')
    rows=json.loads((work/'requests.json').read_text('utf8'))
    with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)):
        for index,row in enumerate(rows):
            result=client.chat_as('janus','packaging-'+row['kind'],row['packet'],max_tokens=180)
            if len(calls)!=index+1 or result!=calls[-1]['answer']:
                raise ValueError('Native planner reply not preserved')
            row.update(calls[-1])
    data={'role':'janus','revision':ALL_PROFILES['janus'][2],'pid':os.getpid(),'rows':rows}
    with output.open('x',encoding='utf8') as f:json.dump(data,f,indent=2)

def checked_decisions(native,expected):
    from deepthort_local.chat_action_router import typed_model_json
    if (native['role']!='janus' or native['revision']!=ALL_PROFILES['janus'][2] or
        type(native['pid']) is not int or native['pid']<=0 or len(native['rows'])!=len(expected)):
        raise ValueError('Unexpected actual model evidence')
    out={}
    for row,want in zip(native['rows'],expected):
        if any(row[k]!=want[k] for k in ('kind','prompt','packet')) or row['generation'].get('budget_observed') is not True:
            raise ValueError('Native prompt or generation evidence differs')
        decision=typed_model_json(row['answer'])
        required=({'kind':'chat','source':None,'output':None} if row['kind']=='question' else
                  {'kind':'build','source':1,'output':1})
        if decision!=required:raise ValueError('Planner did not select the exact intended route: '+row['kind'])
        out[row['kind']]=row
    return out

def route_and_verify(work,decisions):
    from desktop_app import DeepThorTDesktop
    from deepthort_local.conversation_workflow import ConversationStore
    from deepthort_local.windows_python_build import verify_native_x64
    from deepthort_local.windows_executable import _pe_x64
    state=ROOT/'state';state.mkdir(exist_ok=True)
    store=ConversationStore(work/'chat.sqlite3')
    events=Queue();used=[]
    def ask(role,session,packet,max_tokens):
        if role!='janus' or max_tokens!=180 or packet!=current['packet']:
            raise ValueError('Controller requested a different native decision')
        used.append(current['kind']);return current['answer']
    ui=SimpleNamespace(conversations=store,events=events,_quitting=False,
        planner_client=SimpleNamespace(chat_as=ask),_project_work_is_enabled=lambda:True,
        inspection_exclusions=SimpleNamespace(paths=lambda _:set()))
    results=[]
    for kind,row in CASES.items():
        current=decisions[kind];project=work/kind
        before={n:digest((project/n).read_bytes()) for n in row['files']}
        ident=store.submit('packaging-'+kind,str(project),'chat',current['prompt'],semantic_owner=True)
        with patch('desktop_app.ROOT',ROOT),patch('desktop_app.STATE',state):
            if not DeepThorTDesktop._route_windows_binary(ui,store.get(ident),lambda:False):raise ValueError('Actual build route declined')
        stage=events.get_nowait();reply=events.get_nowait()
        if stage[:2]!=('conversation_stage',ident) or reply[:2]!=('conversation_reply',ident) or 'It was not run.' not in reply[2] or not events.empty():
            raise ValueError('Unexpected actual controller receipt')
        artifact=project/row['output'];raw=artifact.read_bytes()
        if kind=='csharp':
            if not _pe_x64(raw):raise ValueError('Not a managed x64 executable')
        else:verify_native_x64(raw)
        if before!={n:digest((project/n).read_bytes()) for n in row['files']}:
            raise ValueError('Source modified by package route')
        # Only execute the artifact built from exact fixed fixture bytes, never model-authored code.
        outside=work/('run-'+kind);outside.mkdir();binary=outside/row['output'];artifact.replace(binary)
        env=dict(os.environ,PATH=os.environ['SystemRoot']+'\\System32')
        p=subprocess.run([str(binary)],cwd=outside,env=env,capture_output=True,text=True,timeout=40)
        if p.returncode!=0 or p.stdout.strip()!=row['expected']:raise ValueError('Independent executable run failed '+kind)
        results.append({'language':kind,'output':row['output'],'sha256':digest(raw),'bytes':len(raw),
                        'observed_stdout':p.stdout.strip(),'sources_unchanged':True,'controller_did_not_run':True})
    current=decisions['question'];ident=store.submit('question',str(work/'go'),'chat',current['prompt'],semantic_owner=True)
    with patch('desktop_app.ROOT',ROOT),patch('desktop_app.STATE',state):
        if DeepThorTDesktop._route_windows_binary(ui,store.get(ident),lambda:False) or not events.empty():
            raise ValueError('Ordinary question incorrectly caused compilation')
    if used!=list(CASES)+['question']:raise ValueError('Native decisions not used exactly once')
    return results

def exercise(record,proof):
    from deepthort_local.triad_job import verify_root_cap
    verify_root_cap(include_cpu=True)
    with TemporaryDirectory(prefix='cobble-native-packaging-',dir=os.environ['RUNNER_TEMP']) as folder:
        work=Path(folder);expected=questions(work);(work/'requests.json').write_text(json.dumps(expected),encoding='utf8')
        out=work/'native.json'
        p=subprocess.run([str(runtime_path(ROOT)),'-I',__file__,'--child',str(work),str(out)],cwd=ROOT,
            capture_output=True,text=True,encoding='utf8',errors='replace',timeout=1500)
        print(p.stdout[-12000:],p.stderr[-12000:],flush=True)
        if p.returncode!=0:raise RuntimeError('Actual native planner failed')
        native=json.loads(out.read_text('utf8'));decisions=checked_decisions(native,expected)
        print('Native synthetic packaging decisions:',json.dumps(native,ensure_ascii=False),flush=True)
        results=route_and_verify(work,decisions)
        data=dict(fixture_profile='varied',platform='win32',scope='installed-native-existing-windows-app-packaging',source_commit=record['source_commit'],
            source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],native=native,results=results,
            ordinary_question_did_not_build=True,arbitrary_app_authoring_verified=False,production_broker_verified=False,whole_release_verified=False)
        with proof.open('x',encoding='utf8') as f:json.dump(data,f,indent=2)

def main():
    if len(sys.argv)>1 and sys.argv[1]=='--child':
        if len(sys.argv)!=4:raise ValueError('Expected child paths')
        native_child(Path(sys.argv[2]),Path(sys.argv[3]));return
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('proof',type=Path);p.add_argument('--capped',action='store_true');a=p.parse_args()
    record,build,proof=hosted_paths(ROOT,a.build,a.proof,env=os.environ,platform=sys.platform)
    log=proof.with_suffix('.diagnostics.log')
    if a.capped:
        import traceback
        with log.open('x',encoding='utf8',buffering=1) as f,redirect_stdout(f),redirect_stderr(f):
            try:exercise(record,proof)
            except BaseException:traceback.print_exc(file=f);raise
        return
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
    # Match existing CI capped launchers; diagnostics survive nonzero exits.
    code=run_capped([sys.executable,'-E',__file__,str(build),str(proof),'--capped'],cwd=str(ROOT),
        percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,fixed_ram_ceiling=True,
        policy_event=lambda m:print(m,flush=True))
    if log.is_file():
        with log.open('rb') as f:
            f.seek(max(0,log.stat().st_size-24000));print(f.read().decode('utf8','replace'),flush=True)
    raise SystemExit(code)
if __name__=='__main__':main()

