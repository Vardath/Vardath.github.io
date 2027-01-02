"""Live online-first source-only tests; no expected answers in model inputs."""
import argparse,json,os,subprocess,sys,traceback,faulthandler
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch
from types import SimpleNamespace
from io import BytesIO
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from ci_native_gemma_midi import hosted_paths
CASES=(('es-en-online-final', 'Spanish', 'English', 'api.mymemory.translated.net', 'Si la puerta sigue cerrada al mediodía, deja las dos llaves debajo de la maceta azul.'), ('fr-en-offline-final', 'French', 'English', None, 'Nadia n’a pas envoyé les invitations avant vendredi, car les adresses étaient incomplètes.'), ('en-de-online-final', 'English', 'German', 'api.mymemory.translated.net', 'The children should not enter the workshop until the glass has cooled.'), ('ar-en-offline-final', 'Arabic', 'English', None, 'أرسل سامر ثلاث رسائل إلى المكتبة أمس، لكنه لم يتلق أي رد.'), ('ja-en-online-final', 'Japanese', 'English', 'api.mymemory.translated.net', '昨日、駅の前で青い傘を拾ったが、持ち主はまだ見つかっていない。'), ('hi-en-offline-final', 'Hindi', 'English', None, 'कृपया सोमवार से पहले दोनों किताबें वापस कर दें और रसीद अपने पास रखें।'), ('sw-en-online-final', 'Swahili', 'English', 'api.mymemory.translated.net', 'Mgeni alifika kabla ya mvua kuanza, lakini hakubaki mpaka asubuhi.'), ('ceb-en-offline-final', 'Cebuano', 'English', None, 'Ayaw ablihi ang bintana hangtod mobalik ang duha ka bata.'), ('mg-en-online-final', 'Malagasy', 'English', 'api.mymemory.translated.net', 'Tsy niala tao an-tanàna i Soa omaly, fa nitsidika ny namany.'), ('en-ro-offline-final', 'English', 'Romanian', None, 'Put the three notebooks on the shelf, not inside the drawer.'))


def execute(record,proof):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local import book_translation as books,translation_online_verification as online
    from deepthort_local import translation_specialist as specialist,translation_neural as neural,translation_multilingual as broad
    from deepthort_local.client import LocalModelClient
    from triad_openvino_worker import Engine
    verify_root_cap(include_cpu=True)
    if (ROOT/'models'/'translation-reference').exists():raise ValueError('Unexpected large reference collection')
    engine=None
    results=[]
    online.PATH.parent.mkdir(parents=True,exist_ok=True)
    with TemporaryDirectory(dir=os.environ['RUNNER_TEMP']) as temp:
        for case_id,src,tgt,host,source in CASES:
            row={'id':case_id,'source_language':src,'target':tgt,'host':host,'source':source,'status':'execution_failed','remote':[],'local':[],'specialists':[],'general_calls':[]}
            def transport(request,timeout):
                nonlocal engine
                payload=json.loads(request.data)
                row['general_calls'].append(payload['triad_role'])
                if payload['triad_role']!='receptionist':raise ValueError('Unexpected role')
                if engine is None:engine=Engine('receptionist')
                reply=engine.generate(payload['messages'],payload['max_tokens'])
                return BytesIO(json.dumps({'model':payload['model'],'triad_role':'receptionist','choices':[{'message':{'content':reply},'finish_reason':'stop'}]}).encode())
            def observe(fn,dest):
                def wrapped(*a,**k):
                    r=fn(*a,**k);dest.append(r);return r
                return wrapped
            try:
                # Approved public test text; no live account or key.
                online.save({'mode':'internet-first','host':host} if host else {'mode':'off','host':''},approval=True)
                request=books.inline_request(f'Translate from {src} to {tgt}: {source}' if src else f'Translate to {tgt}: {source}')
                client=LocalModelClient(Path(temp)/(case_id+'.sqlite3'),timeout=None,role='receptionist')
                if request!=((tgt,source,src) if src else (tgt,source)):raise ValueError('Source chat route mismatch')
                with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)),patch.object(online,'internet_only',side_effect=observe(online.internet_only,row['remote'])),patch.object(books,'_translate_fragment_local',side_effect=observe(books._translate_fragment_local,row['local'])),patch.object(specialist,'invoke',side_effect=observe(specialist.invoke,row['specialists'])),patch.object(neural,'invoke',side_effect=observe(neural.invoke,row['specialists'])),patch.object(broad,'invoke',side_effect=observe(broad.invoke,row['specialists'])):
                    row['result']=books.translate_inline(client,case_id,request,lambda:False)
                row['status']='awaiting_independent_semantic_review'
            except Exception as e:row['error']=type(e).__name__+': '+str(e)[:400]
            results.append(row)
            with proof.with_name('Lean-'+case_id+'.json').open('x',encoding='utf8') as f:json.dump(row,f,ensure_ascii=False,indent=2)
            print('LEAN_CASE '+case_id+' '+row['status'],flush=True)
    online.save({'mode':'off','host':''},approval=True)
    with proof.open('x',encoding='utf8') as f:json.dump({'source_commit':record['source_commit'],'source_tree':record['source_tree'],'setup_sha256':record['setup_sha256'],'semantic_cases_verified':0,'cases':[{'id':r['id'],'status':r['status']} for r in results]},f,indent=2)
def main():
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('proof',type=Path);p.add_argument('--capped',action='store_true');p.add_argument('--native',action='store_true');a=p.parse_args()
    record,build,proof=hosted_paths(ROOT,a.build,a.proof,env=os.environ,platform=sys.platform)
    if a.native:
        with proof.with_suffix('.native-fault.log').open('w',encoding='utf8') as fault:
            faulthandler.enable(file=fault)
            try:return execute(record,proof)
            except BaseException as e:
                proof.with_suffix('.native-error.json').write_text(json.dumps({'type':type(e).__name__,'error':str(e),'trace':traceback.format_exc()},ensure_ascii=False),encoding='utf8')
                raise
            finally:faulthandler.disable()
    if a.capped:
        from deepthort_local.triad_profiles import runtime_path
        from ci_translation_pack_acquisition import installed_acquisition
        acquired=installed_acquisition(['modern-morphology','hymt3','multilingual'])
        with proof.with_suffix('.acquisition.json').open('x',encoding='utf8') as f:json.dump(acquired,f,indent=2)
        # The Windows Job Object intentionally does not inherit console handles.
        # Capture phase diagnostics to artifacts even if the child dies abruptly.
        def run_phase(name,command):
            with proof.with_suffix('.'+name+'.log').open('wb') as log:
                result=subprocess.run(command,cwd=ROOT,stdout=log,stderr=subprocess.STDOUT)
            proof.with_suffix('.'+name+'.json').write_text(json.dumps({'phase':name,'returncode':result.returncode}),encoding='utf8')
            result.check_returncode()
        try:
            run_phase('lid',[str(runtime_path(ROOT)),'-I',str(ROOT/'install_translation_specialist.py'),'--verify-language-identifier'])
            run_phase('native',[str(runtime_path(ROOT)),'-I',__file__,str(build),str(proof),'--native'])
        except BaseException as e:
            proof.with_suffix('.capped-error.json').write_text(json.dumps({'type':type(e).__name__,'error':str(e),'trace':traceback.format_exc()},ensure_ascii=False),encoding='utf8')
            raise
        return
    from deepthort_local.resource_policy import HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_CPU_PERCENT,MAX_RAM_PERCENT,run_capped
    raise SystemExit(run_capped([sys.executable,'-E',__file__,str(build),str(proof),'--capped'],cwd=ROOT,percent=MAX_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,fixed_ram_ceiling=True,policy_event=lambda m:print(m,flush=True)))
if __name__=='__main__':main()
