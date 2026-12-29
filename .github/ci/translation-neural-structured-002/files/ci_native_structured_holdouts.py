"""Actual installed, native, same-format translation. Not a semantic oracle."""
import argparse,base64,hashlib,io,json,os,sys,subprocess,zipfile
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from structured_source_cases import CASES
from ci_native_gemma_midi import hosted_paths

def digest(raw):return hashlib.sha256(raw).hexdigest()

def shape(raw,extension,request,target):
    from deepthort_local.document_translation import transform,PLACEHOLDER
    if extension=='.pdf':
        from deepthort_local.document_pdf_layout import isolated_inspect
        pages=isolated_inspect(raw)
        return [[p['width'],p['height'],[[r['x'],r['y'],r['font']] for r in p['rows']]] for p in pages], [r['source'] for p in pages for r in p['rows']]
    slots=[]
    def mask(value,locator):
        if not isinstance(value,str) or not any(c.isalpha() for c in value) or PLACEHOLDER.fullmatch(value.strip()):return value
        slots.append(value.strip())
        head=value[:len(value)-len(value.lstrip())];tail=value[len(value.rstrip()):]
        return head+'SLOT'+''.join(PLACEHOLDER.findall(value))+tail
    neutral=transform(raw,extension,mask,request,target)
    if extension in ('.docx','.epub'):
        with zipfile.ZipFile(io.BytesIO(neutral)) as z:
            return {name:digest(z.read(name)) for name in z.namelist()}, slots
    return digest(neutral),slots

def execute(record,proof,first,last):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import smoke_verified,ALL_PROFILES,MODEL_ID
    from deepthort_local.book_library import run_turn,intent
    from deepthort_local.document_translation import intent as format_intent,_short_document_context
    from deepthort_local.book_translation import TRANSLATION_PREFIX,NAME_PREFIX,_fragments,_aligned_sentences
    from deepthort_local import translation_specialist as specialist,translation_multilingual as broad,translation_indic as indic,translation_neural as neural,translation_modern_morphology as grammar
    from deepthort_local.client import LocalModelClient
    from triad_openvino_worker import Engine
    verify_root_cap(include_cpu=True)
    if not all(smoke_verified(role,ROOT) for role in ('janus','receptionist')):raise ValueError('Expected pinned native translation roles')
    engines={};results=[]
    def engine_for(role):
        if role not in engines:engines[role]=Engine(role)
        return engines[role]
    with TemporaryDirectory(prefix='cobble-structured-translation-',dir=os.environ['RUNNER_TEMP']) as td:
        for case in CASES[first-1:last]:
            work=Path(td)/str(case.id);work.mkdir();path=work/case.name;path.write_bytes(case.source)
            calls=[];receipts=[];stages=[];grammars=[]
            item=dict(id=case.id,parent=case.parent,source_language=case.source_language,target=case.target,source_name=case.name,
                      source_sha256=digest(case.source),status='execution_failed',calls=calls,specialist_receipts=receipts,grammar_receipts=grammars)
            try:
                old_shape,old_slots=shape(case.source,path.suffix,case.request,case.target)
                exact_context=_short_document_context(case.source,path.suffix,case.request,case.target,lambda:False)
                receipt_contexts={}
                fragments={part[2] for s in old_slots for part in _fragments(s)}
                sentences={s for f in fragments for s in _aligned_sentences(f)}
                allowed=fragments|sentences
                if not old_slots or not allowed:raise ValueError('No actual source slots')
                def transport(request,timeout):
                    body=json.loads(request.data);role=body['triad_role']
                    if role not in ('janus','receptionist') or body['model']!=MODEL_ID:raise ValueError('Unexpected native role')
                    prompt=body['messages'][-1]['content']
                    if prompt.startswith((TRANSLATION_PREFIX,NAME_PREFIX)):
                        is_name=prompt.startswith(NAME_PREFIX)
                        marker='\nNAME INPUT:\n' if is_name else '\nTRANSLATION INPUT:\n'
                        data=json.JSONDecoder().raw_decode(prompt.split(marker,1)[1])[0]
                        if data.get('source') not in allowed:raise ValueError('Unexpected document source scope')
                        parent=data.get('parent_source')
                        approved_parents=fragments|({exact_context}|{exact_context+'\n'+f for f in fragments} if exact_context else set())
                        if parent is not None and parent not in approved_parents:raise ValueError('Unexpected parent source scope')
                        if data.get('document_context') is not None and data['document_context']!=exact_context:raise ValueError('Unexpected document context')
                        if not is_name and data.get('target')!=case.target:raise ValueError('Wrong document target')
                        kind='names' if is_name else 'translation'
                    elif prompt.startswith(specialist.PREFIX):
                        data={'source':json.loads(prompt.split('SOURCE DATA: ',1)[1])}
                        if data['source'] not in fragments:raise ValueError('Unexpected specialist scope')
                        kind='specialist-selection'
                    else:raise ValueError('Unexpected model route')
                    engine=engine_for(role);reply=engine.generate(body['messages'],body['max_tokens'])
                    if engine.last_generation.get('budget_observed') is not True:raise ValueError('Missing native generation')
                    calls.append(dict(kind=kind,role=role,model_revision=ALL_PROFILES[role][2],data=data,answer=reply,generation=engine.last_generation.copy()))
                    return io.BytesIO(json.dumps({'model':MODEL_ID,'triad_role':role,'choices':[{'message':{'content':reply},'finish_reason':'stop'}]}).encode())
                def observed(module):
                    original=module.invoke
                    def observe(*args,**kwargs):
                        ctx=kwargs.get('source_context')
                        if ctx is not None and ctx!=exact_context:raise ValueError('Unexpected specialist context')
                        output=original(*args,**kwargs);receipts.append(output)
                        if output.get('source_context_sha256'):
                            if ctx is None or digest(ctx.encode())!=output['source_context_sha256']:raise ValueError('Unbound contextual receipt')
                            receipt_contexts[output['source_context_sha256']]=ctx
                        return output
                    return observe
                actual_grammar=grammar.evidence_for_app
                def observe_grammar(source,code=None):
                    row=actual_grammar(source,code)
                    if row:
                        grammars.append(grammar.checked_evidence(row,source,row['source_language']))
                    return row
                if not format_intent(case.request,[str(path)]) or not intent(case.request,[str(path)]):raise ValueError('Ordinary same-format request did not route')
                db=work/'state'/'book.sqlite3';client=LocalModelClient(work/'state'/'model.sqlite3',timeout=None,role='janus')
                with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)),patch.object(broad,'invoke',side_effect=observed(broad)),patch.object(indic,'invoke',side_effect=observed(indic)),patch.object(specialist,'invoke',side_effect=observed(specialist)),patch.object(neural,'invoke',side_effect=observed(neural)),patch.object(grammar,'evidence_for_app',side_effect=observe_grammar):
                    response=run_turn(db,client,'structured-'+str(case.id),case.request,[str(path)],lambda:False,stages.append)
                item['response']=response;item['stages']=stages
                outputs=list((db.parent/'document-translation-drafts').glob('*'))
                if path.read_bytes()!=case.source:raise ValueError('Original source changed')
                if len(outputs)!=1 or outputs[0].suffix!=path.suffix:raise ValueError('No complete same-format draft published')
                if not calls or not any(c['kind']=='translation' for c in calls):raise ValueError('No actual native translation calls')
                raw=outputs[0].read_bytes()
                new_shape,new_slots=shape(raw,path.suffix,case.request,case.target)
                if old_shape!=new_shape or len(old_slots)!=len(new_slots):raise ValueError('Document structure or slot count differs')
                if not any(a!=b for a,b in zip(old_slots,new_slots,strict=True)):raise ValueError('No translated text')
                for receipt in receipts:
                    source=next((f for f in fragments if digest(f.encode())==receipt.get('source_sha256')),None)
                    if source is None:raise ValueError('Uncorrelated specialist receipt')
                    kind=receipt.get('pair')
                    ctx=receipt_contexts.get(receipt.get('source_context_sha256'))
                    kwargs={'source_context':ctx} if ctx else {}
                    if kind in neural.PACKS and neural.checked(kind,receipt,case.target,source,**kwargs)!=receipt:raise ValueError('Neural receipt differs')
                    if kind==broad.PACK and broad.checked(receipt,case.target,source,**kwargs)!=receipt:raise ValueError('Broad receipt differs')
                    if kind==indic.PACK and indic.checked(receipt,case.target,source)!=receipt:raise ValueError('Indic receipt differs')
                if not receipts:raise ValueError('No genuine local specialist receipt')
                item.update(status='awaiting_independent_semantic_review',source_unchanged=True,structure_preserved=True,
                    output_sha256=digest(raw),output_b64=base64.b64encode(raw).decode('ascii'),source_slots=old_slots,translated_slots=new_slots,
                    native_roles=sorted({c['role'] for c in calls}),context_source_sha256=digest(exact_context.encode()) if exact_context else None)
            except (ValueError,RuntimeError,OSError,TypeError,KeyError,ImportError) as exc:item['error']=str(exc)[:500]
            with proof.with_name('Dedicated-translation-'+str(case.id)+'.json').open('x',encoding='utf8') as f:
                json.dump(dict(source_commit=record['source_commit'],source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],case=item),f,ensure_ascii=False,indent=2)
            results.append({'id':case.id,'status':item['status']})
            print('CI_DEDICATED_STRUCTURED_CASE '+json.dumps(results[-1]),flush=True)
    with proof.open('x',encoding='utf8') as f:json.dump(dict(source_commit=record['source_commit'],source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],platform='win32',scope='dedicated-structured-translation-execution',cases=results,semantic_cases_verified=0),f,indent=2)

def main():
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('proof',type=Path);p.add_argument('--native',action='store_true');p.add_argument('--capped',action='store_true');p.add_argument('--first',type=int,default=1);p.add_argument('--last',type=int,default=len(CASES))
    a=p.parse_args();record,build,proof=hosted_paths(ROOT,a.build,a.proof,env=os.environ,platform=sys.platform)
    if not 1<=a.first<=a.last<=len(CASES):raise ValueError('Invalid case range')
    if a.native:execute(record,proof,a.first,a.last);return
    from deepthort_local.triad_profiles import runtime_path
    if a.capped:
        from ci_translation_pack_acquisition import installed_acquisition
        packs=list(dict.fromkeys(('modern-morphology','hymt3','multilingual',*(c.pack for c in CASES[a.first-1:a.last]))))
        acquisition=installed_acquisition(packs)
        with proof.with_suffix('.acquisition.json').open('x',encoding='utf8') as f:json.dump(acquisition,f,indent=2)
        raise SystemExit(subprocess.run([str(runtime_path(ROOT)),'-I',__file__,str(build),str(proof),'--native','--first',str(a.first),'--last',str(a.last)],cwd=ROOT).returncode)
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
    raise SystemExit(run_capped([sys.executable,'-E',__file__,str(build),str(proof),'--capped','--first',str(a.first),'--last',str(a.last)],cwd=ROOT,percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,fixed_ram_ceiling=True,policy_event=lambda m:print(m,flush=True)))
if __name__=='__main__':main()
