"""Native image observation and source-backed reading of a real damaged cuneiform image."""
from __future__ import annotations
import argparse,hashlib,json,os,sys,subprocess
from pathlib import Path
from types import SimpleNamespace
from tempfile import TemporaryDirectory
from unittest.mock import patch
from io import BytesIO
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from ci_native_gemma_midi import hosted_paths
PHOTO='https://cdli.earth/dl/photo/P550456.jpg'
PHOTO_SHA='d6c4d32a614fb6574343fea421280c0c000e042f5685f1b9fb1d472f17319561'
URLS=['https://cdli.earth/artifacts/550456','https://cdli.earth/articles/cdln/2024-1']
CROPS={'whole-photo':None,'obverse':(0,0,1410,1565),'reverse':(0,1565,1410,3136)}
def sha(data):return hashlib.sha256(data).hexdigest()
def save(p,data):
    with p.open('x',encoding='utf8') as f:json.dump(data,f,ensure_ascii=False,indent=2)
def observe(proof):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.gemma_inscription import observe
    from deepthort_local.creative_profile import installed,REVISION
    from deepthort_local.reference_discovery import discover
    from deepthort_local.multi_source_research import collect
    verify_root_cap(include_cpu=True)
    if not installed(ROOT):subprocess.run([sys.executable,'-E',str(ROOT/'download_creative.py')],cwd=ROOT,check=True)
    if not installed(ROOT):raise ValueError('Native vision model unavailable')
    # Download the actual archaeological photograph directly for noncommercial
    # test use under the CDLI terms. Neither image nor derivative is committed
    # or included in user artifacts. The exact original digest and crop
    # coordinates preserve custody; no inscription answer is supplied.
    from urllib.request import Request,urlopen
    from PIL import Image
    with urlopen(Request(PHOTO,headers={'User-Agent':'CobbleResearchAcceptance/1.0'}),timeout=45) as response:
        raw=response.read(6000001)
    if sha(raw)!=PHOTO_SHA:raise ValueError('CDLI source photograph changed or was unavailable')
    rows=[]
    with Image.open(BytesIO(raw)) as original:
        if original.size!=(1410,3136):raise ValueError('Wrong CDLI photo dimensions')
        original.load();frames=[]
        for name,box in CROPS.items():
            frame=original.copy() if box is None else original.crop(box)
            frame.thumbnail((1250,1250),Image.Resampling.LANCZOS)
            buf=BytesIO();frame.convert('RGB').save(buf,format='JPEG',quality=94)
            data=buf.getvalue();frames.append((name,box,data,sha(data)))
    for name,box,raw,digest in frames:
        item={'name':name,'image_sha256':digest,'original_photo_sha256':PHOTO_SHA,'crop_xyxy':box,'source_url':PHOTO}
        try:
            result=observe(raw,'cuneiform',notify=lambda m:print(m,flush=True))
            if not result['native_inference_verified'] or result['worker_pid']<=0 or result['image_sha256']!=digest or result['revision']!=REVISION:raise ValueError('Missing exact native vision receipt')
            item.update(status='observed',observation=result)
        except (OSError,ValueError,RuntimeError,TypeError) as error:item.update(status='observation_failed',error=str(error)[:500])
        save(proof.with_name('Dedicated-image-1153-'+name+'.json'),item);rows.append(item)
    discovery=discover({'queries':[{'provider':'wikipedia','query':'Sumerian cuneiform signs','role':'script chart'}, {'provider':'wiktionary','query':'Sumerian cuneiform','role':'dictionary'}],'count':3},approved=True)
    # The archive identifiers are supplied catalog custody, not a transcribed
    # answer. The app retrieves the edition itself, after native observation.
    research=collect({'question':'CDLI cuneiform inscription language transliteration translation lines sign damage artifact 550456','urls':URLS},approved=True)
    save(proof.with_suffix('.observation.json'),{'case':1153,'native_images':rows,'reference_discovery':discovery,'reference_retrieval':research})
def execute(record,proof):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import ALL_PROFILES,MODEL_ID,smoke_verified
    from deepthort_local.client import LocalModelClient
    from deepthort_local.chat_capabilities import bounded_interactive_attachment,interactive_attachment_packet,attachment_advice_output_budget
    from triad_openvino_worker import Engine
    verify_root_cap(include_cpu=True)
    if not smoke_verified('receptionist',ROOT):raise ValueError('Pinned receptionist unavailable')
    r=json.loads(proof.with_suffix('.observation.json').read_text('utf8'))
    if r['case']!=1153 or r['reference_retrieval']['retrieved_count']!=2:raise ValueError('Reference retrieval incomplete')
    observations=[{'frame':x['name'],'observations':x['observation']['observations']} for x in r['native_images'] if x['status']=='observed']
    if not observations or not any(x['observations'] for x in observations):raise ValueError('No real native sign observations')
    refs=[]
    import re
    for x in r['reference_retrieval']['sources']:
        if x['status']!='retrieved':continue
        paired=x.get('aligned_edition_lines',[])
        refs.append({'url':x['url'],'title':x['evidence']['title'],
                     'paired_edition_lines':[[row['section'],row['source'],row['translation']] for row in paired],
                     'excerpts':[] if paired else [e['text'] for e in x['excerpts'][:2]]})
    if not any(x['paired_edition_lines'] for x in refs):
        raise ValueError('Retrieved pages did not expose explicit aligned edition lines')
    # Keep all the literal aligned lines. Limit visual proposals to short
    # samples and retain full native receipts separately; empty means unresolved.
    samples=[{'frame':x['frame'],'observations':x['observations'][:2]} for x in observations]
    def packet_text():
        return json.dumps({'native_visible_candidates':samples,'catalog_reference_excerpts':refs},ensure_ascii=False,separators=(',',':'))
    while len(packet_text().encode('utf8'))>4200 and any(x['excerpts'] for x in refs):
        max(refs,key=lambda x:len(x['excerpts']))['excerpts'].pop()
    if len(packet_text().encode('utf8'))>4500:raise ValueError('Too much observed material for short attachment advice')
    question='What is the provisional English reading of the attached cuneiform observations and primary catalog reference material? List visible signs, transliteration, a literal rendering, and separate any contextual restoration or damage. Use the explicitly aligned English edition lines as a separate reference, preserving all quantities and names. Keep damaged signs and restorations distinct; do not claim to independently read illegible marks. Do not claim the edition text is visually observed. Cite exact sources.'
    engine=Engine('receptionist');calls=[]
    with TemporaryDirectory(prefix='cobble-cuneiform-reading-',dir=os.environ['RUNNER_TEMP']) as t:
        work=Path(t);src=work/'evidence.txt';source=packet_text();src.write_bytes(source.encode('utf8'));files=[str(src)]
        if not bounded_interactive_attachment(question,files):raise ValueError('Actual attached evidence was not routed')
        packet=interactive_attachment_packet(question,files)
        if source not in packet or question not in packet:raise ValueError('Evidence scope changed')
        def transport(request,timeout):
            body=json.loads(request.data)
            if body['triad_role']!='receptionist' or body['model']!=MODEL_ID or not body['messages'][-1]['content'].startswith(packet):raise ValueError('Incorrect native translation request')
            answer=engine.generate(body['messages'],body['max_tokens'])
            if engine.last_generation.get('budget_observed') is not True:raise ValueError('Native model admission not observed')
            calls.append({'answer':answer,'generation':engine.last_generation.copy(),'prompt_sha256':sha(body['messages'][-1]['content'].encode())})
            return BytesIO(json.dumps({'model':MODEL_ID,'triad_role':'receptionist','choices':[{'message':{'content':answer},'finish_reason':'stop'}]}).encode())
        client=LocalModelClient(work/'state'/'client.sqlite3',timeout=None,role='receptionist')
        with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)):
            answer=client.chat_as('receptionist','case1153',packet,max_tokens=attachment_advice_output_budget(question),library_request=question)
        if not calls or answer!=calls[-1]['answer'] or src.read_bytes()!=source.encode('utf8'):raise ValueError('Output not bound to actual source and native response')
        save(proof,{'id':1153,'parent':19,'status':'awaiting_independent_semantic_review','source_commit':record['source_commit'],'source_tree':record['source_tree'],'setup_sha256':record['setup_sha256'],'source_sha256':sha(source.encode()),'actual_native_observations':observations,'source_references':refs,'answer':answer,'native_calls':calls,'semantic_cases_verified':0})
def main():
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('proof',type=Path);p.add_argument('--native',action='store_true');p.add_argument('--capped',action='store_true');a=p.parse_args()
    record,build,proof=hosted_paths(ROOT,a.build,a.proof,env=os.environ,platform=sys.platform)
    if a.native:execute(record,proof);return
    from deepthort_local.triad_profiles import runtime_path
    if a.capped:
        observe(proof)
        raise SystemExit(subprocess.run([str(runtime_path(ROOT)),'-I',__file__,str(build),str(proof),'--native'],cwd=ROOT).returncode)
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
    raise SystemExit(run_capped([sys.executable,'-E',__file__,str(build),str(proof),'--capped'],cwd=ROOT,percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,fixed_ram_ceiling=True,policy_event=lambda m:print(m,flush=True)))
if __name__=='__main__':
    try:main()
    except Exception as e:
        import traceback
        if len(sys.argv)>2:
            path=Path(sys.argv[2]).with_name('Dedicated-image-1153-failure-'+('native' if '--native' in sys.argv else 'observe' if '--capped' in sys.argv else 'launch')+'.json')
            try:save(path,{'error':str(e)[:1000],'traceback':traceback.format_exc()[-8000:]})
            except OSError:pass
        raise
