"""Owned Windows feasibility test of two different native memory checkpoints.

This does not change the production single-worker configuration. Both
diagnostic children use the original native engine, actual recall library,
existing shared Windows job and unchanged 3 GiB Memory child limits.
"""
from __future__ import annotations
import argparse,io,json,os,re,secrets,sys,threading,time
from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from urllib.request import Request,urlopen
from deepthort_local.triad_profiles import ROOT,MEMORY_PROFILE,REQUIRED,OPTIONAL,RUNTIME_VERSION,runtime_path
from deepthort_local.kv_cache_policy import BASE_CONTEXT,profile
from ci_native_gemma_midi import hosted_paths
from ci_memory_evidence_cases import statement
from deepthort_local.structured_source import strict_json

CANDIDATE_REPO='OpenVINO/Qwen2.5-Coder-3B-Instruct-int4-ov'
CANDIDATE_REVISION='3ed0cd90e9b8abb148df6d0c570be70a7a6fb840'
CANDIDATE_BYTES=1_835_239_583
CANDIDATE_WEIGHT_BYTES=1_808_049_864
LANES=('active','long_term')
def candidate_path(root=ROOT):return Path(root)/'state'/'ci-distinct-memory-long-term'

def candidate_manifest(data):
    if data.get('sha')!=CANDIDATE_REVISION:raise ValueError('Wrong candidate publisher revision')
    files={}
    for row in data['siblings']:
        name=row['rfilename']
        if name not in REQUIRED|OPTIONAL:continue
        digest=(row.get('lfs') or {}).get('sha256') or row.get('blobId')
        if name in files or type(row.get('size')) is not int or row['size']<=0 or not isinstance(digest,str) or not re.fullmatch(r'[0-9a-f]{40}|[0-9a-f]{64}',digest):
            raise ValueError('Invalid candidate publisher member')
        files[name]={'size':row['size'],'digest':digest}
    if (not REQUIRED<=files.keys() or files['openvino_model.bin']['size']!=CANDIDATE_WEIGHT_BYTES
            or sum(v['size'] for v in files.values())!=CANDIDATE_BYTES):
        raise ValueError('Candidate exact file set or size changed')
    return {'repo':CANDIDATE_REPO,'revision':CANDIDATE_REVISION,'files':files}

def verified_candidate(folder):
    folder=Path(folder)
    marker=folder/'verified-install.json'
    if folder.is_symlink() or marker.is_symlink() or not marker.is_file():raise ValueError('Missing exact candidate manifest')
    result=json.loads(marker.read_text('utf-8'))
    if result.get('repo')!=CANDIDATE_REPO or result.get('revision')!=CANDIDATE_REVISION:raise ValueError('Wrong candidate manifest')
    entries=result['files']
    # Revalidate bounded exact manifest independently at each child startup.
    converted=candidate_manifest({'sha':result['revision'],'siblings':[
        {'rfilename':n,'size':v['size'],'blobId':v['digest']} for n,v in entries.items()]})
    if converted!=result:raise ValueError('Candidate manifest changed')
    for n,v in entries.items():
        f=folder/n
        if f.is_symlink() or not f.is_file() or f.stat().st_size!=v['size']:raise ValueError('Candidate member missing or changed')
    return result

def provision_candidate():
    from ci_hosted_model_download import model_gate
    from download_model import download,atomic_json
    gate=model_gate(bytes_per_second=3*1024**2,game_names_path=ROOT/'game_executables.txt',game_flag=ROOT/'state/game-active.flag')
    url='https://huggingface.co/api/models/'+CANDIDATE_REPO+'/revision/'+CANDIDATE_REVISION+'?blobs=true'
    with urlopen(Request(url,headers={'User-Agent':'Cobble/owned-distinct-memory-proof'}),timeout=60) as response:
        data=candidate_manifest(json.loads(response.read(4*1024**2)))
    folder=candidate_path();folder.mkdir(parents=True,exist_ok=True)
    if folder.is_symlink():raise ValueError('Linked diagnostic model path')
    for name,meta in sorted(data['files'].items()):
        p=folder/name
        if p.is_symlink() or p.with_suffix(p.suffix+'.part').is_symlink():raise ValueError('Linked candidate file')
        download('https://huggingface.co/'+CANDIDATE_REPO+'/resolve/'+CANDIDATE_REVISION+'/'+name,p,meta,gate)
    atomic_json(folder/'verified-install.json',data)
    return verified_candidate(folder)

def diagnostic_profile(role,root,lane,*,env=None,platform=None):
    """Explicit hosted-only identity; no general arbitrary checkpoint path."""
    env=os.environ if env is None else env
    platform=sys.platform if platform is None else platform
    if (role!='memory' or lane not in LANES or platform!='win32'
            or env.get('GITHUB_ACTIONS')!='true' or env.get('RUNNER_OS')!='Windows'
            or not env.get('RUNNER_TEMP')
            or not Path(root).resolve().is_relative_to(Path(env['RUNNER_TEMP']).resolve(strict=True))):
        raise ValueError('Distinct Memory checkpoint diagnostic is hosted-only')
    if lane=='active':return None,MEMORY_PROFILE[2]
    folder=candidate_path(root)
    verified_candidate(folder)
    return folder,CANDIDATE_REVISION

def start_worker(stack,group,lane,build,proof):
    from triad_server import free_port,request,command
    from deepthort_local.triad_job import child_server,memory_specialist_admission
    from deepthort_local.unattended_work import ActivityWatch
    memory_specialist_admission()
    port=free_port();token=secrets.token_hex(32)
    logs=proof.parent/(proof.stem+'-'+lane+'.log')
    # Use the original fixed supervised memory-worker command and its exact
    # existing specialist-job validation. This hosted-only variable is inherited
    # just by the child being launched, not by later ordinary work.
    with patch.dict(os.environ,{'COBBLE_CI_DISTINCT_MEMORY_INSTANCE':lane}):
        _,alive=stack.enter_context(child_server(command('memory',port,token,BASE_CONTEXT),
            ROOT,logs,group=group,memory_specialist=True))
    watch=ActivityWatch(alive,idle=900)
    while True:
        watch.check('Distinct Memory '+lane+' startup')
        if not alive():raise RuntimeError('Distinct Memory worker exited during startup')
        try:
            health=request(port,'/health',token)
            pid=health.get('pid');cache=profile('memory')
            if (health.get('status')=='ok' and health.get('role')=='memory' and alive.member(pid)
                    and health.get('diagnostic_checkpoint_revision')==(MEMORY_PROFILE[2] if lane=='active' else CANDIDATE_REVISION)
                    and health.get('context_tokens')==cache.context and health.get('kv_blocks')==cache.blocks):
                return {'lane':lane,'pid':pid,'port':port,'key':token,'alive':alive}
        except (OSError,ValueError):pass
        time.sleep(1)

def cases(lane):
    session,prompt,packet=statement(lane)
    expected=[r['id'] for r in reversed(packet['records'])]
    reversed_packet={'query':packet['query'],'records':list(reversed(packet['records']))}
    reversed_prompt=prompt.replace(json.dumps(packet),json.dumps(reversed_packet))
    return [(session+'-distinct-1',prompt,packet,expected),
            (session+'-distinct-2',reversed_prompt,reversed_packet,expected)]

def validate_recall(expected,packet,events,answer):
    if len(events)!=1 or events[0]['mode']!='--rank-recall' or events[0]['data']!=packet:
        raise ValueError('Worker did not use exact scoped ranking inputs')
    if events[0]['result'].get('order')!=expected or strict_json(answer)!={'order':expected}:
        raise ValueError('Worker did not reproduce actual ranked record order')
    return True

def feasibility(record,build,proof):
    from deepthort_local.triad_job import model_group,verify_root_cap,MEMORY_SPECIALIST_LIMIT
    from deepthort_local.memory_instance_probe import sample
    from deepthort_local.client import LocalModelClient,MODEL_ID
    from deepthort_local.intelligence_runtime import invoke
    from deepthort_local.role_library import is_recall_selection
    from triad_server import request
    local=threading.local();guard=threading.Lock();intervals=[]
    def trace(mode,data,**kw):
        result=invoke(mode,data,**kw)
        local.events.append({'mode':mode,'data':data,'result':result})
        return result
    with ExitStack() as stack:
        group,budget=stack.enter_context(model_group())
        workers={lane:start_worker(stack,group,lane,build,proof) for lane in LANES}
        pids={w['pid'] for w in workers.values()}
        if len(pids)!=2:raise RuntimeError('Distinct native worker processes required')
        def transport(req,timeout):
            body=json.loads(req.data);lane=body.get('memory_lane');w=workers[lane]
            if body.get('model')!=MODEL_ID or body.get('triad_role')!='memory' or lane!=local.lane:
                raise ValueError('Wrong diagnostic memory lane')
            started=time.monotonic()
            response=request(w['port'],'/v1/chat/completions',w['key'],{
                'model':'memory','messages':body['messages'],'max_tokens':body['max_tokens'],
                'stream':False,'memory_final_retry':body.get('memory_final_retry',False)},timeout=900)
            if response.get('model')!='memory' or not w['alive']():raise RuntimeError('Unexpected native process response')
            answer=response['choices'][0]['message']['content']
            row={'lane':lane,'pid':w['pid'],'start':started,'end':time.monotonic(),
                 'selected':is_recall_selection(answer),'budget':body['max_tokens']}
            with guard:intervals.append(row)
            local.calls.append(row)
            return io.BytesIO(json.dumps({**response,'model':MODEL_ID,'triad_role':'memory'}).encode())
        def ask(lane):
            local.lane=lane;results=[]
            client=LocalModelClient(proof.parent/(proof.stem+'-'+lane+'.sqlite3'),timeout=None)
            for session,prompt,packet,expected in cases(lane):
                local.events=[];local.calls=[]
                answer=client.chat_as('memory',session,prompt,max_tokens=360,library_request=prompt)
                validate_recall(expected,packet,local.events,answer)
                if not any(c['selected'] for c in local.calls):raise ValueError('Native tool selection not observed')
                results.append({'lane':lane,'pid':workers[lane]['pid'],'expected':expected,
                                'order':strict_json(answer)['order'],'native_tool_selected':True})
            return results
        snapshot=[sample(list(workers.values()))]
        if snapshot[0]['slots']<1:raise RuntimeError('Existing resource policy did not admit even one diagnostic recall')
        parallel=snapshot[0]['slots']>=2
        with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)), \
             patch('deepthort_local.intelligence_runtime.invoke',side_effect=trace), \
             ThreadPoolExecutor(max_workers=2 if parallel else 1) as pool:
            futures=[pool.submit(ask,lane) for lane in LANES]
            while not all(f.done() for f in futures):
                snapshot.append(sample(list(workers.values())));time.sleep(.5)
            results=[r for f in futures for r in f.result()]
        snapshot.append(sample(list(workers.values())))
        if not all(w['alive']() for w in workers.values()):raise RuntimeError('Distinct worker stopped')
        peak={lane:max(s['workers'][str(w['pid'])]['peak_commit_bytes'] for s in snapshot) for lane,w in workers.items()}
        if any(v>MEMORY_SPECIALIST_LIMIT for v in peak.values()):raise RuntimeError('Memory child exceeded existing cap')
        overlap=sum(max(0,min(a['end'],b['end'])-max(a['start'],b['start']))
                    for a in intervals if a['lane']=='active' for b in intervals if b['lane']=='long_term')
        if parallel and overlap<=0:raise RuntimeError('Independent native requests did not overlap despite admitted parallel dispatch')
        cap,_,_,cpu=verify_root_cap(include_cpu=True)
        payload={'scope':'installed-distinct-memory-checkpoint-feasibility','platform':'win32',
                 'source_commit':record['source_commit'],'setup_sha256':record['setup_sha256'],
                 'runtime':RUNTIME_VERSION,'active_revision':MEMORY_PROFILE[2],'long_term_revision':CANDIDATE_REVISION,
                 'candidate_verified_bytes':CANDIDATE_BYTES,'worker_pids':{k:v['pid'] for k,v in workers.items()},
                 'memory_worker_limit':MEMORY_SPECIALIST_LIMIT,'peak_child_commit_bytes':peak,
                 'shared_worker_group_limit':budget,'root_cap_bytes':cap,'cpu_rate':cpu,
                 'parallel_admitted':parallel,'native_request_overlap_seconds':overlap,'recalls':results,
                 'peak_sampled_sum_private_commit_bytes':max(s['sum_private_commit_bytes'] for s in snapshot),
                 'production_broker_verified':False,'whole_release_verified':False,'owner_hardware_verified':False}
        with proof.open('x',encoding='utf-8') as file:json.dump(payload,file,indent=2)

def main():
    import subprocess
    from ci_hosted_model_download import download_command
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import run_capped,MAX_RAM_PERCENT
    p=argparse.ArgumentParser();p.add_argument('--phase',choices=('launch','provision'),default='launch')
    p.add_argument('build',type=Path);p.add_argument('proof',type=Path);a=p.parse_args()
    record,build,proof=hosted_paths(ROOT,a.build,a.proof,env=os.environ,platform=sys.platform)
    if a.phase=='provision':
        try:
            for arg in (['--runtime-only'],['--role','memory']):
                subprocess.run(download_command(arg,root=ROOT),cwd=ROOT,check=True)
            provision_candidate()
            feasibility(record,build,proof)
        except BaseException:
            # Only owned synthetic fixture logs. Retain bounded native failure
            # diagnostics instead of treating a missing result as a pass.
            for lane in LANES:
                log=proof.parent/(proof.stem+'-'+lane+'.log')
                if log.is_file():
                    with log.open('rb') as stream:
                        stream.seek(max(0,log.stat().st_size-12000))
                        print('Distinct Memory '+lane+' diagnostic:',stream.read(12000).decode('utf-8',errors='replace'),flush=True)
            raise
    else:
        raise SystemExit(run_capped([sys.executable,'-E',__file__,'--phase','provision',str(build),str(proof)],
            cwd=str(ROOT),percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,
            free_reserve_percent=HIGH_RESERVE,fixed_ram_ceiling=True,policy_event=lambda m:print(m,flush=True)))
if __name__=='__main__':main()
