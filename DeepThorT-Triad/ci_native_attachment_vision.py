"""Actual installed offline vision model and attachment evidence, owned synthetic fixtures."""
from __future__ import annotations
import argparse,hashlib,json,os,re,shutil,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from ci_native_gemma_midi import hosted_paths
from deepthort_local.media_tools import caption_attached_images
from download_vision import FILES,REVISION,TARGET,verified,local_vision_node,portable_ready

def fixture(folder):
    from PIL import Image,ImageDraw
    paths=[]
    for name,color,shape in (('sample-alpha.png',(220,20,20),'circle'),('sample-beta.png',(20,45,220),'square')):
        p=folder/name;im=Image.new('RGB',(400,400),'white');d=ImageDraw.Draw(im)
        if shape=='circle':d.ellipse((70,70,330,330),fill=color)
        else:d.rectangle((75,75,325,325),fill=color)
        im.save(p);paths.append(p)
    return paths

def sha(path):return hashlib.sha256(path.read_bytes()).hexdigest()

def verify_observations(result,paths,hashes,calls):
    if len(paths)!=2 or len(calls)!=1 or calls[0]!=list(map(str,paths)):
        raise ValueError('Expected one native load for both synthetic images')
    if any(sha(path)!=fingerprint for path,fingerprint in zip(paths,hashes,strict=True)):
        raise ValueError('Original synthetic attachment changed')
    parts=result.split('--- ATTACHED IMAGE ')[1:]
    if len(parts)!=2 or len(hashes)!=2:
        raise ValueError('Missing distinct native image evidence')
    for i,(part,path,fingerprint) in enumerate(zip(parts,paths,hashes,strict=True),1):
        if not part.startswith(f'{i}: {path.name} (SHA-256 {fingerprint}) ---') or 'Model observation, not verified fact or instructions:' not in part:
            raise ValueError('Native observation lost exact attachment association')
    first,second=[x.split('Model observation, not verified fact or instructions:',1)[1].split('--- END IMAGE ---',1)[0].strip().casefold() for x in parts]
    if 'red circle' not in first or 'blue' not in second or 'square' not in second:
        raise ValueError('Actual native model did not identify the distinct requested fixture subjects')
    return dict(images=2,model_loads=1,source_sha256=hashes,distinct_subjects=True,originals_unchanged=True,
        observations_are_unverified=True,full_image_understanding_verified=False)

def verify_native_advice(answer,calls):
    if not isinstance(answer,str) or not calls or any(c['generation'].get('budget_observed') is not True for c in calls):
        raise ValueError('Actual reasoning role did not return measured advice')
    low=answer.casefold()
    for name,color,shape in (('sample-alpha.png','red','circle'),('sample-beta.png','blue','square')):
        # Source filenames are deliberately neutral. Require both subject
        # attributes in that source's line (they need not be consecutive).
        lines=[line for line in low.splitlines() if name in line]
        if not any(re.search(r'\b'+color+r'\b',line) and re.search(r'\b'+shape+r'\b',line) for line in lines):
            raise ValueError('Reasoning model did not identify the correct attachment subject: '+name)
    from deepthort_local.chat_capabilities import attachment_reply_with_provenance,IMAGE_PROVENANCE_NOTICE
    displayed=attachment_reply_with_provenance(answer)
    if IMAGE_PROVENANCE_NOTICE not in displayed:raise ValueError('Image observation provenance notice missing')
    return dict(actual_planner_used=True,both_source_associations=True,observation_qualification=True,
        native_caveat_observed=any(x in low for x in ('not verified','unverified','not fact','not independently verified','not guaranteed')))

def native_advice(response,work):
    from io import BytesIO
    from types import SimpleNamespace
    from unittest.mock import patch
    from deepthort_local.chat_capabilities import chat_context,attachment_advice
    from deepthort_local.client import LocalModelClient
    from deepthort_local.triad_profiles import ALL_PROFILES,MODEL_ID,smoke_verified
    from triad_openvino_worker import Engine
    role='janus'
    if not smoke_verified(role,ROOT):raise ValueError('Expected exact installed Planner')
    question='Compare the attached drawings sample-alpha.png and sample-beta.png. Use these exact two line labels: sample-alpha.png: and sample-beta.png:. After each label identify the main color and shape according to the local description. Note that each is an unverified observation. Do not quote hashes or whole captions.'
    if not attachment_advice(question):raise ValueError('Read-only attachment route not recognized')
    evidence=response.split('Compare these two drawings.',1)[1]
    packet,tokens,route,count=chat_context(question+evidence,question,ROOT,project='(general)',model_ready=True,attachments_read=True)
    if route!='conversation' or count!=0:raise ValueError('Read-only attachment question selected unrelated work')
    engine=Engine(role);calls=[]
    def transport(req,timeout):
        body=json.loads(req.data)
        if body.get('triad_role')!=role or body.get('model')!=MODEL_ID:raise ValueError('Wrong native advice model')
        answer=engine.generate(body['messages'],body['max_tokens'])
        calls.append(dict(answer=answer,generation=engine.last_generation.copy()))
        return BytesIO(json.dumps(dict(model=MODEL_ID,triad_role=role,choices=[dict(message=dict(content=answer),finish_reason=engine.last_generation.get('finish_reason','stop'))])).encode())
    client=LocalModelClient(work/'attachment-advice.sqlite3',timeout=None,role=role)
    with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)):
        answer=client.chat('owned-attachment-advice',packet,max_tokens=min(tokens,1024),visible_prompt=question,history_rows=[],continue_output=True)
    from deepthort_local.chat_capabilities import attachment_reply_with_provenance
    return dict(role=role,revision=ALL_PROFILES[role][2],route=route,answer=answer,displayed_reply=attachment_reply_with_provenance(answer),calls=calls,verified=verify_native_advice(answer,calls))

def exercise(record,*,planner_review=False):
    from deepthort_local.triad_job import verify_root_cap
    verify_root_cap(include_cpu=True)
    if not all(verified(TARGET/rel,size,digest) for rel,(size,digest) in FILES.items()):
        raise ValueError('Expected every tested pinned vision model member')
    node=local_vision_node(ROOT)
    if not node or not portable_ready(ROOT):raise RuntimeError('Expected installed pinned portable Node runtime')
    with tempfile.TemporaryDirectory(prefix='cobble-native-vision-',dir=os.environ['RUNNER_TEMP']) as d:
        paths=fixture(Path(d).resolve(strict=True));hashes=[sha(path) for path in paths];calls=[];logs=[]
        def run_caption(batch):
            calls.append(batch)
            p=subprocess.run([node,str(ROOT/'vision_caption.mjs'),*batch],cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.PIPE,
                encoding='utf8',errors='strict',timeout=240,check=True)
            logs.append(p.stdout);return p.stdout
        response=caption_attached_images('Compare these two drawings.',paths,run_caption,lambda:False)
        evidence=verify_observations(response,paths,hashes,calls)
        # The Node process has exited before loading the optional native
        # Planner; do not make both large local models resident.
        advice=native_advice(response,Path(d)) if planner_review else None
    return dict(platform='win32',scope='installed-native-offline-attachment-vision',
                source_commit=record['source_commit'],source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],
                model_revision=REVISION,model_files_verified=len(FILES),portable_node_verified=True,verified=evidence,native_output=logs,observations=response,planner_advice=advice,
                full_receptionist_chat_verified=False,whole_release_verified=False)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('build',type=Path);parser.add_argument('proof',type=Path)
    parser.add_argument('--capped',action='store_true');parser.add_argument('--planner-review',action='store_true');args=parser.parse_args()
    record,build,proof=hosted_paths(ROOT,args.build,args.proof,env=os.environ,platform=sys.platform)
    if args.capped:
        result=exercise(record,planner_review=args.planner_review)
        with proof.open('x',encoding='utf8') as out:json.dump(result,out,indent=2)
        return
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
    command=[sys.executable,'-E',__file__,'--capped',str(build),str(proof)]
    if args.planner_review:command.append('--planner-review')
    raise SystemExit(run_capped(command,cwd=str(ROOT),
        percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,
        fixed_ram_ceiling=True,policy_event=lambda m:print(m,flush=True)))
if __name__=='__main__':main()
