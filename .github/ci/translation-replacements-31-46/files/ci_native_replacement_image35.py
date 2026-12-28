"""Held-out Greek OCR -> actual attached-book translation, both real image variants."""
from __future__ import annotations
import argparse,hashlib,json,os,sys,subprocess
from pathlib import Path
from types import SimpleNamespace
from io import BytesIO
from tempfile import TemporaryDirectory
from unittest.mock import patch
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from ci_native_gemma_midi import hosted_paths
from ci_book_translation_evidence import ReportReader
HASHES={'35-clear.png':'8ebcdc237d076855a6a8f0221f37299856d7546fdf9e48edb2dd78c5eebb75f4','35-rotated.png':'551eacc5fb2f55abddf471cbff99440d7d01553bd8c97a182dc6b9e8ede1f59e'}
def sha(b):return hashlib.sha256(b).hexdigest()
def save(p,data):
    with p.open('x',encoding='utf8') as f:json.dump(data,f,ensure_ascii=False,indent=2)
def observe(proof):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.ocr import installed,recognize
    verify_root_cap(include_cpu=True)
    tools=installed(ROOT,'ell');rows=[]
    for name,digest in HASHES.items():
        image=ROOT/'dedicated-image-fixtures'/name
        if image.is_symlink() or sha(image.read_bytes())!=digest:raise ValueError('Unexpected image fixture')
        r=recognize(image.read_bytes(),{'image':name,'layout':'block','language':'ell'},tools)
        if r['source_sha256']!=digest or not r['source_unchanged'] or not r['text'] or not r['words']:raise ValueError('No actual OCR evidence')
        rows.append({'name':name,'ocr':r});save(proof.with_name('Dedicated-image-35-'+name+'.json'),rows[-1])
    save(proof.with_suffix('.observation.json'),{'case':35,'variants':rows})
def execute(record,proof):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import ALL_PROFILES,MODEL_ID,smoke_verified
    from deepthort_local.book_library import BookLibrary,run_turn,intent
    from deepthort_local.book_translation import TRANSLATION_PREFIX,NAME_PREFIX,_parse,_fragments,_aligned_sentences
    from deepthort_local import translation_specialist as specialist
    from deepthort_local.client import LocalModelClient
    from triad_openvino_worker import Engine
    verify_root_cap(include_cpu=True)
    if not all(smoke_verified(role,ROOT) for role in ('janus','receptionist')):raise ValueError('Expected two independently pinned native roles')
    observed=json.loads(proof.with_suffix('.observation.json').read_text('utf8'))
    if observed['case']!=35 or len(observed['variants'])!=2:raise ValueError('Image evidence mismatch')
    engines={};results=[]
    with TemporaryDirectory(prefix='cobble-ocr-translation-',dir=os.environ['RUNNER_TEMP']) as folder:
        for i,row in enumerate(observed['variants']):
            work=Path(folder)/str(i);work.mkdir()
            source=row['ocr']['text'];src=work/'source.txt';src.write_bytes(source.encode('utf8'))
            if row['ocr']['source_sha256']!=HASHES[row['name']]:raise ValueError('Incorrect image/source binding')
            db=work/'state'/'book.sqlite3';client=LocalModelClient(work/'state'/'model.sqlite3',timeout=None,role='janus')
            calls=[];receipts=[]
            def transport(request,timeout):
                body=json.loads(request.data);role=body['triad_role'];prompt=body['messages'][-1]['content']
                if role not in ('janus','receptionist') or body['model']!=MODEL_ID:raise ValueError('Unexpected native role')
                if prompt.startswith(TRANSLATION_PREFIX):kind,marker='translation','\nTRANSLATION INPUT:\n'
                elif prompt.startswith(NAME_PREFIX):kind,marker='names','\nNAME INPUT:\n'
                elif prompt.startswith(specialist.PREFIX):kind,marker='selection','SOURCE DATA: '
                else:raise ValueError('Incorrect translation path')
                data=json.JSONDecoder().raw_decode(prompt.split(marker,1)[1])[0]
                if kind=='selection':data={'source':data}
                if data['source']!=source and not (data.get('parent_source')==source and data['source'] in _aligned_sentences(source)):raise ValueError('Recognized text was not preserved')
                if kind=='translation' and data.get('target')!='English':raise ValueError('Incorrect target language')
                if (role=='receptionist')!=(kind=='translation' and 'machine_draft' in data):raise ValueError('Unexpected reviewer route')
                if role not in engines:engines[role]=Engine(role)
                e=engines[role];reply=e.generate(body['messages'],body['max_tokens'])
                if e.last_generation.get('budget_observed') is not True:raise ValueError('Missing actual native model evidence')
                calls.append({'role':role,'model_revision':ALL_PROFILES[role][2],'kind':kind,'data':data,'answer':reply,'generation':e.last_generation.copy()})
                return BytesIO(json.dumps({'model':MODEL_ID,'triad_role':role,'choices':[{'message':{'content':reply},'finish_reason':'stop'}]}).encode('utf8'))
            actual=specialist.invoke
            def use(pair,text):
                if pair!='el-en' or text!=source:raise ValueError('Incorrect OCR translation specialist')
                result=actual(pair,text);receipts.append(result);return result
            item={'name':row['name'],'id':35,'status':'execution_failed','ocr':row['ocr'],'calls':calls,'specialist_receipts':receipts}
            try:
                question='Please translate this attached text into English'
                if not intent(question,[str(src)]):raise ValueError('No ordinary attachment translation path')
                with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)),patch.object(specialist,'invoke',side_effect=use):
                    run_turn(db,client,'image-'+str(i),question,[str(src)],lambda:False,lambda _:None)
                reports=list((db.parent/'book-translation-drafts').glob('*.html'))
                if len(reports)!=1:raise ValueError('No rendered translation report')
                raw=reports[0].read_bytes()
                reader=ReportReader();reader.feed(raw.decode('utf8'));reader.close()
                if len(reader.rows)!=1 or reader.rows[0]['pre'][0]!=source or reader.rows[0]['code']!=sha(source.encode()) or '1 draft fragments, 0 uncertain, 0 untranslated.' not in raw.decode('utf8'):raise ValueError('Rendered report lost exact OCR source or uncertainty remains')
                draft=reader.rows[0]['pre'][1];valid=False;aligned={}
                for c in calls:
                    if c['kind']!='translation' or c['role']!='receptionist':continue
                    try:st,translation,note=_parse(c['answer'])
                    except ValueError:continue
                    if st=='draft' and c['data'].get('independent_draft'):
                        if translation==draft and c['data']['source']==source:valid=True
                        elif c['data'].get('parent_source')==source:
                            index=c['data'].get('sentence_index');parts=_aligned_sentences(source)
                            if isinstance(index,int) and 0<=index<len(parts) and parts[index]==c['data']['source']:aligned.setdefault(index,[]).append(translation)
                if not valid:
                    pieces=_aligned_sentences(draft);originals=_aligned_sentences(source)
                    valid=len(pieces)==len(originals) and all(piece in aligned.get(i,[]) for i,piece in enumerate(pieces))
                if not valid or len(receipts)!=1 or receipts[0]['source_sha256']!=sha(source.encode()) or src.read_bytes()!=source.encode():raise ValueError('Exact specialist and independent reviewer evidence missing')
                item.update(status='awaiting_independent_semantic_review',transcription=source,draft=draft,report_sha256=sha(raw))
            except (ValueError,RuntimeError,OSError,TypeError,KeyError) as error:item['error']=str(error)[:500]
            save(proof.with_name('Dedicated-image-35-'+row['name']+'.translation.json'),item)
            results.append({'name':row['name'],'status':item['status']})
    save(proof,{'case':35,'parent':33,'source_commit':record['source_commit'],'source_tree':record['source_tree'],'setup_sha256':record['setup_sha256'],'scope':'actual-image-ocr-to-installed-specialist-translation','variants':results,'semantic_cases_verified':0})
def main():
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('proof',type=Path);p.add_argument('--native',action='store_true');p.add_argument('--capped',action='store_true');a=p.parse_args()
    record,build,proof=hosted_paths(ROOT,a.build,a.proof,env=os.environ,platform=sys.platform)
    if a.native:execute(record,proof);return
    from deepthort_local.triad_profiles import runtime_path
    if a.capped:
        from ci_translation_pack_acquisition import installed_acquisition
        save(proof.with_suffix('.acquisition.json'),installed_acquisition(['el-en']))
        observe(proof)
        raise SystemExit(subprocess.run([str(runtime_path(ROOT)),'-I',__file__,str(build),str(proof),'--native'],cwd=ROOT).returncode)
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
    raise SystemExit(run_capped([sys.executable,'-E',__file__,str(build),str(proof),'--capped'],cwd=ROOT,percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,fixed_ram_ceiling=True,policy_event=lambda m:print(m,flush=True)))
if __name__=='__main__':
    try:main()
    except Exception as e:
        import traceback
        if len(sys.argv)>2:save(Path(sys.argv[2]).with_suffix('.failure.json'),{'error':str(e)[:1000],'traceback':traceback.format_exc()[-6000:]})
        raise
