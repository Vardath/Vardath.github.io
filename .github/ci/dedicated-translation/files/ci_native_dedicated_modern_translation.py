"""Dedicated acceptance: actual installed native book translation, 15 distinct modern cases.
No semantic reference is sent to the product, no model response is scripted.
The output is deliberately labelled 'awaiting independent semantic review'.
An external evidence verifier must adjudicate every fact before counting a pass.
"""
from __future__ import annotations
import argparse,hashlib,json,os,sys,subprocess
from pathlib import Path
from types import SimpleNamespace
from io import BytesIO
from tempfile import TemporaryDirectory
from unittest.mock import patch

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from modern_cases import CASES
from ci_book_translation_evidence import ReportReader
from ci_native_gemma_midi import hosted_paths

def digest(s):
    return hashlib.sha256(s.encode('utf8')).hexdigest()

def execute(record,proof,first,last):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import ALL_PROFILES,MODEL_ID,smoke_verified
    from deepthort_local.book_library import BookLibrary,run_turn,intent
    from deepthort_local.book_translation import TRANSLATION_PREFIX,NAME_PREFIX,_parse,_fragments
    from deepthort_local import translation_specialist as specialist
    from deepthort_local.client import LocalModelClient
    from triad_openvino_worker import Engine
    verify_root_cap(include_cpu=True)
    if not smoke_verified('janus',ROOT):raise RuntimeError('Pinned native planner not provisioned')
    if not 1<=first<=last<=15:raise ValueError('Unexpected case range')
    engine=Engine('janus')
    with TemporaryDirectory(prefix='cobble-dedicated-translation-',dir=os.environ['RUNNER_TEMP']) as folder:
        base=Path(folder)
        results=[]
        for case in CASES[first-1:last]:
            work=base/str(case.id);work.mkdir()
            path=work/'source.txt';path.write_bytes(case.source.encode('utf8'))
            db=work/'state'/'book.sqlite3'
            calls=[];tools=[]
            def transport(request,timeout):
                body=json.loads(request.data)
                if body['triad_role']!='janus' or body['model']!=MODEL_ID:
                    raise ValueError('Unexpected native role')
                prompt=body['messages'][-1]['content']
                if prompt.startswith((TRANSLATION_PREFIX,NAME_PREFIX)):
                    prefix=NAME_PREFIX if prompt.startswith(NAME_PREFIX) else TRANSLATION_PREFIX
                    marker='\nNAME INPUT:\n' if prefix==NAME_PREFIX else '\nTRANSLATION INPUT:\n'
                    data=json.JSONDecoder().raw_decode(prompt.split(marker,1)[1])[0]
                    if data.get('source') not in (case.source,*[f[2] for f in _fragments(case.source)]):
                        if data.get('parent_source')!=case.source:raise ValueError('Unexpected translated source scope')
                    if prefix==TRANSLATION_PREFIX and data.get('target')!=case.target:
                        raise ValueError('Unexpected target language')
                    kind='names' if prefix==NAME_PREFIX else 'translation'
                elif prompt.startswith(specialist.PREFIX):
                    data={'source':json.loads(prompt.split('SOURCE DATA: ',1)[1])}
                    if data['source']!=case.source:raise ValueError('Unexpected specialist source')
                    kind='specialist-selection'
                else:raise ValueError('Unexpected model route')
                reply=engine.generate(body['messages'],body['max_tokens'])
                calls.append({'kind':kind,'data':data,'answer':reply,'generation':engine.last_generation.copy()})
                return BytesIO(json.dumps({'model':MODEL_ID,'triad_role':'janus','choices':[{'message':{'content':reply},'finish_reason':'stop'}]}).encode('utf8'))
            actual= specialist.invoke
            def observe(pair,source):
                output=actual(pair,source);tools.append(output);return output
            prompt='Please translate this attached text into '+case.target
            result={'id':case.id,'source_language':case.source_language,'target':case.target,'source_sha256':digest(case.source),
                    'status':'execution_failed','calls':calls,'specialist_receipts':tools}
            try:
                if not intent(prompt,[str(path)]):raise ValueError('Ordinary translation intent not routed')
                client=LocalModelClient(work/'state'/'model.sqlite3',timeout=None,role='janus')
                with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)),patch.object(specialist,'invoke',side_effect=observe):
                    run_turn(db,client,'case-'+str(case.id),prompt,[str(path)],lambda:False,lambda _:None)
                reports=list((db.parent/'book-translation-drafts').glob('*.html'))
                if len(reports)!=1:raise ValueError('Expected a single exact rendered translation report')
                raw=reports[0].read_bytes();reader=ReportReader();reader.feed(raw.decode('utf8'));reader.close()
                if f'<h3>{case.target}: draft</h3>' not in raw.decode('utf8') or '1 draft fragments, 0 uncertain, 0 untranslated.' not in raw.decode('utf8'):
                    raise ValueError('Translation was uncertain, unresolved or incomplete')
                if len(reader.rows)!=1:raise ValueError('Unexpected passage count')
                row=reader.rows[0]
                if len(row['pre'])!=2 or row['pre'][0]!=case.source or row['code']!=digest(case.source):raise ValueError('Source or edition provenance differs')
                if path.read_bytes()!=case.source.encode('utf8'):raise ValueError('Source changed')
                draft=row['pre'][1]
                if not draft or draft==case.source:raise ValueError('No translated content')
                if any(c['generation'].get('budget_observed') is not True for c in calls):raise ValueError('Missing actual native model evidence')
                native=[]
                for call in calls:
                    if call['kind']!='translation':continue
                    try:status,translated,note=_parse(call['answer'])
                    except ValueError:continue
                    if status=='draft':native.append(translated)
                if draft not in native:
                    # The aligned specialist route assembles exact sentence
                    # responses. Check full ordered source-bound replay.
                    from deepthort_local.book_translation import _aligned_sentences
                    originals=_aligned_sentences(case.source);parts=_aligned_sentences(draft)
                    if len(originals)!=len(parts):raise ValueError('Missing actual translated sentence')
                    for i,(original,part) in enumerate(zip(originals,parts,strict=True)):
                        found=False
                        for c in calls:
                            if c['kind']!='translation' or c['data'].get('source')!=original or c['data'].get('parent_source')!=case.source or c['data'].get('sentence_index')!=i:continue
                            try:status,translated,note=_parse(c['answer'])
                            except ValueError:continue
                            if status=='draft' and translated==part:found=True;break
                        if not found:raise ValueError('Rendered sentence lacks exact native response')
                if case.id<=2:
                    pair='en-fr' if case.id==1 else 'it-fr'
                    if len(tools)!=1 or tools[0]['pair']!=pair or tools[0]['source_sha256']!=digest(case.source):
                        raise ValueError('Actual expected specialist not used')
                result.update(status='awaiting_independent_semantic_review',draft=draft,
                              report_sha256=hashlib.sha256(raw).hexdigest(),source_unchanged=True,native_role='janus')
            except (ValueError,RuntimeError,OSError,TypeError,KeyError) as exc:
                result['error']=str(exc)[:500]
            results.append(result)
            # Atomic per-case receipt even if later case fails or timeouts.
            output=proof.with_name(f'Dedicated-translation-{case.id:02}.json')
            with output.open('x',encoding='utf8') as f:
                json.dump(dict(source_commit=record['source_commit'],source_tree=record['source_tree'],
                               setup_sha256=record['setup_sha256'],model_revision=ALL_PROFILES['janus'][2],case=result),f,ensure_ascii=False,indent=2)
            print('CI_DEDICATED_TRANSLATION_CASE '+json.dumps({'id':case.id,'state':result['status']},ensure_ascii=True),flush=True)
        with proof.open('x',encoding='utf8') as f:
            json.dump(dict(source_commit=record['source_commit'],source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],
                           platform='win32',scope='dedicated-modern-translation-execution',
                           cases=[{'id':r['id'],'status':r['status']} for r in results],semantic_cases_verified=0),f,indent=2)

def main():
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('proof',type=Path)
    p.add_argument('--first',type=int,default=1);p.add_argument('--last',type=int,default=15);p.add_argument('--native',action='store_true');p.add_argument('--capped',action='store_true')
    a=p.parse_args();record,build,proof=hosted_paths(ROOT,a.build,a.proof,env=os.environ,platform=sys.platform)
    if a.native:
        execute(record,proof,a.first,a.last);return
    from deepthort_local.triad_profiles import runtime_path
    if a.capped:
        from deepthort_local.triad_job import verify_root_cap
        verify_root_cap(include_cpu=True)
        if a.first<=2:
            from ci_native_book_specialist_varied import installed_acquisition_composer
            acquisition=installed_acquisition_composer()
            with proof.with_suffix('.acquisition.json').open('x',encoding='utf8') as f:
                json.dump(acquisition,f,indent=2)
        # The pinned model runtime, not the desktop Python, hosts OpenVINO.
        result=subprocess.run([str(runtime_path(ROOT)),'-I',__file__,str(build),str(proof),'--native','--first',str(a.first),'--last',str(a.last)],cwd=ROOT)
        raise SystemExit(result.returncode)
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
    code=run_capped([sys.executable,'-E',__file__,str(build),str(proof),'--capped','--first',str(a.first),'--last',str(a.last)],cwd=ROOT,
                    percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,
                    fixed_ram_ceiling=True,policy_event=lambda m:print(m,flush=True))
    raise SystemExit(code)
if __name__=='__main__':main()
