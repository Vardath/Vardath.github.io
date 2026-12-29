"""Dedicated image cases: real installed OCR/VLM and independent native translation.
Nothing from the answer key enters Cobble prompts. Distinguish observation,
references and translation. A human/evaluator must verify each case.
"""
from __future__ import annotations
import argparse,hashlib,json,os,sys,subprocess
from pathlib import Path
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch
from tempfile import TemporaryDirectory
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from ci_native_gemma_midi import hosted_paths

HASHES={
 '18-clear.png':'4611c765efa003427d3a61770b92126c0d28a75c6b6801adfecdfa1b22631c36',
 '18-rotated.png':'2e255065c4651b7963b287b99e3473bee8f7c503c9d06f394f1187de4b7c4d51',
 '19-damaged.png':'8608bd8847a7d8454b45fae9cb725ed0a29118f0e4ac9c992e1c0fea0d9cb94b',
}
def sha(data):return hashlib.sha256(data).hexdigest()
def write_json(path,value):
    with path.open('x',encoding='utf8') as f:json.dump(value,f,ensure_ascii=False,indent=2)
def image(name):
    p=ROOT/'dedicated-image-fixtures'/name
    raw=p.read_bytes()
    if p.is_symlink() or sha(raw)!=HASHES[name]:raise ValueError('Image test fixture identity mismatch')
    return raw
def collect_images(case,record,path):
    from deepthort_local.triad_job import verify_root_cap
    verify_root_cap(include_cpu=True)
    if case==18:
        from deepthort_local.ocr import recognize,installed
        result=[]
        tools=installed(ROOT,'ell')
        for name in ('18-clear.png','18-rotated.png'):
            raw=image(name)
            r=recognize(raw,{'image':name,'layout':'block','language':'ell'},tools)
            if r['source_sha256']!=HASHES[name] or not r['text'] or r['word_count']<1:raise ValueError('No actual OCR transcription')
            result.append({'name':name,'ocr':r})
            write_json(path.with_name('Dedicated-image-18-'+name+'.json'),result[-1])
        write_json(path,{'case':case,'variants':result})
    else:
        from deepthort_local.gemma_inscription import observe
        from deepthort_local.creative_profile import installed,REVISION
        from deepthort_local.reference_discovery import discover
        from deepthort_local.multi_source_research import collect
        if not installed(ROOT):raise ValueError('Pinned native vision model unavailable')
        raw=image('19-damaged.png')
        obs=observe(raw,'cuneiform',notify=lambda m:print(m,flush=True))
        if not obs['native_inference_verified'] or obs['worker_pid']<=0 or obs['image_sha256']!=HASHES['19-damaged.png'] or obs['revision']!=REVISION:
            raise ValueError('Missing actual native image inference')
        write_json(path.with_name('Dedicated-image-19-native-observation.json'),obs)
        # Search a fixed public query, never send the image to any service.
        # Independently curated authoritative primary edition and glyph page
        # are permitted reference sources, NOT observed signs or test answers.
        discovery=discover({'queries':[{'provider':'wikipedia','query':'Sumerian cuneiform script signs','role':'script chart'},
          {'provider':'wiktionary','query':'Sumerian cuneiform','role':'dictionary'}],'count':3},approved=True)
        research=collect({'question':'Sumerian inscription, sign chart, transliteration and literal interpretation',
            'urls':['https://oracc.museum.upenn.edu/etcsri/Q000935/cuneify','https://oracc.museum.upenn.edu/etcsri/Q000935/']},approved=True)
        write_json(path,{'case':case,'observation':obs,'discovery':discovery,'research':research})
def native_translate(case,record,observation,proof):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import ALL_PROFILES,MODEL_ID,smoke_verified
    from deepthort_local.client import LocalModelClient
    from deepthort_local.chat_capabilities import bounded_interactive_attachment,interactive_attachment_packet
    from triad_openvino_worker import Engine
    verify_root_cap(include_cpu=True)
    if not smoke_verified('receptionist',ROOT):raise ValueError('Expected pinned receptionist')
    data=json.loads(observation.read_text('utf8'));engine=Engine('receptionist')
    if data['case']!=case:raise ValueError('Observation case mismatch')
    results=[]
    with TemporaryDirectory(prefix='cobble-image-translation-',dir=os.environ['RUNNER_TEMP']) as tmp:
        work=Path(tmp)
        if case==18:
            requests=[(v['name'],v['ocr']['text'],'What is the English translation of the attached Greek OCR transcription? Give the original transcription separately and preserve the actual meaning, including numbers and negation.') for v in data['variants']]
        else:
            obs=data['observation']; research=data['research']
            # Require both retrieved authoritative sources before translating.
            if research['retrieved_count']!=2 or not obs['observations']:
                raise ValueError('Native signs or source-matched references unavailable; cannot translate')
            reference=[{'url':s['url'],'title':s['evidence']['title'],'excerpts':s['excerpts']} for s in research['sources'] if s['status']=='retrieved']
            packet=json.dumps({'actual_visible_candidates':obs['observations'],'source_excerpts':reference},ensure_ascii=False)
            if len(packet.encode('utf8'))>4400:
                # Keep exact sign observations and bounded literal excerpts.
                reference=[{'url':s['url'],'title':s['title'],'excerpts':s['excerpts'][:1]} for s in reference]
                packet=json.dumps({'actual_visible_candidates':obs['observations'],'source_excerpts':reference},ensure_ascii=False)
            requests=[('19-damaged.png',packet,'What is a provisional English reading of the attached native sign observations, supported by the cited primary references? Separate observed signs, literal translation, unresolved or damaged signs, and any contextual restoration. Never silently restore a missing sign. Cite the source URLs.')]
        for i,(name,source,question) in enumerate(requests):
            file=work/('actual-source-'+str(i)+'.txt')
            file.write_bytes(source.encode('utf8'));files=[str(file)]
            if not bounded_interactive_attachment(question,files):raise ValueError('Actual source exceeds ordinary attachment route')
            packet=interactive_attachment_packet(question,files)
            if source not in packet or question not in packet:raise ValueError('Source binding missing')
            calls=[]
            def transport(request,timeout):
                body=json.loads(request.data);prompt=body['messages'][-1]['content']
                if body['triad_role']!='receptionist' or body['model']!=MODEL_ID or not prompt.startswith(packet):raise ValueError('Unexpected attached translation route')
                answer=engine.generate(body['messages'],body['max_tokens'])
                if engine.last_generation.get('budget_observed') is not True:raise ValueError('Actual native token budget unverified')
                calls.append({'prompt_sha256':sha(prompt.encode()),'answer':answer,'generation':engine.last_generation.copy()})
                return BytesIO(json.dumps({'model':MODEL_ID,'triad_role':'receptionist','choices':[{'message':{'content':answer},'finish_reason':'stop'}]}).encode())
            client=LocalModelClient(work/('state-'+str(i))/'client.sqlite3',timeout=None,role='receptionist')
            with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)):
                answer=client.chat_as('receptionist','image-'+str(case)+'-'+str(i),packet,max_tokens=256,library_request=question)
            if not calls or answer!=calls[-1]['answer'] or file.read_bytes()!=source.encode():raise ValueError('Native output missing or source changed')
            results.append(dict(name=name,native_response=answer,calls=calls,source=source,source_sha256=sha(source.encode())))
    write_json(proof,dict(id=case,status='awaiting_independent_semantic_review',source_commit=record['source_commit'],source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],model_revision=ALL_PROFILES['receptionist'][2],observations_sha256=sha(observation.read_bytes()),outputs=results,semantic_cases_verified=0))
def main():
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('proof',type=Path);p.add_argument('--case',type=int,choices=(18,19),required=True);p.add_argument('--phase',choices=('launch','observe','translate'),default='launch')
    a=p.parse_args();record,build,proof=hosted_paths(ROOT,a.build,a.proof,env=os.environ,platform=sys.platform)
    obs=proof.with_name('Dedicated-image-'+str(a.case)+'-observations.json')
    if a.phase=='translate':return native_translate(a.case,record,obs,proof)
    if a.phase=='observe':
        if a.case==19:
            from deepthort_local.creative_profile import installed
            if not installed(ROOT):
                subprocess.run([sys.executable,'-E',str(ROOT/'download_creative.py')],cwd=ROOT,check=True)
        collect_images(a.case,record,obs)
        from deepthort_local.triad_profiles import runtime_path
        subprocess.run([str(runtime_path(ROOT)),'-I',__file__,str(build),str(proof),'--case',str(a.case),'--phase','translate'],cwd=ROOT,check=True)
        return
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
    raise SystemExit(run_capped([sys.executable,'-E',__file__,str(build),str(proof),'--case',str(a.case),'--phase','observe'],cwd=ROOT,percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,fixed_ram_ceiling=True,policy_event=lambda m:print(m,flush=True)))
if __name__=='__main__':
    try:
        main()
    except Exception as error:
        # The production capped supervisor starts without a console. Retain
        # the actual exception for diagnosis, rather than hiding it.
        import traceback
        if len(sys.argv)>2:
            path=Path(sys.argv[2]).with_name('Dedicated-image-'+str(sys.argv[sys.argv.index('--case')+1])+'-failure-'+(sys.argv[sys.argv.index('--phase')+1] if '--phase' in sys.argv else 'launch')+'.json')
            try:
                write_json(path,{'error_type':type(error).__name__,'error':str(error)[:2000],'traceback':traceback.format_exc()[-9000:]})
            except OSError:pass
        raise

