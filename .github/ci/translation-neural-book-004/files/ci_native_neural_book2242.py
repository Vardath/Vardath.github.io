"""Native multi-format indexed-book translation, interruption/resume and source fidelity.
No expected translation is included. The final text requires independent review.
"""
from __future__ import annotations
from pathlib import Path
from hashlib import sha256
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from io import BytesIO
from unittest.mock import patch
import argparse,json,os,sys,subprocess
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from ci_native_gemma_midi import hosted_paths
from book_case2242 import corpus,write_sources
from ci_book_translation_evidence import ReportReader
class Reader(ReportReader):
    def handle_starttag(self,tag,attrs):
        super().handle_starttag(tag,attrs)
        if self.article is not None and tag=='h3':
            self.article.setdefault(tag,[]).append('');self.field=tag
    def handle_data(self,data):
        if self.article is not None and self.field=='h3':self.article[self.field][-1]+=data
        else:super().handle_data(data)
def digest(s):
    return sha256(s.encode('utf8')).hexdigest()
def execute(record,proof):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import smoke_verified,ALL_PROFILES,MODEL_ID
    from deepthort_local.book_translation import NAME_PREFIX,TRANSLATION_PREFIX,_fragments,_parse,_aligned_sentences
    from deepthort_local.book_library import BookLibrary,run_turn,intent
    from deepthort_local.client import LocalModelClient
    from deepthort_local import translation_specialist as specialist
    from deepthort_local import translation_multilingual as broad
    from deepthort_local import translation_indic as indic
    from deepthort_local import translation_neural as neural
    from triad_openvino_worker import Engine
    verify_root_cap(include_cpu=True)
    if not all(smoke_verified(role,ROOT) for role in ('janus','receptionist')):raise ValueError('Expected both pinned native roles')
    engines={}
    calls=[];tools=[];outputs=[]
    result=dict(id=2242,status='execution_failed',source_commit=record['source_commit'],source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],platform='win32',
                calls=calls,specialist_receipts=tools,outputs=outputs,semantic_cases_verified=0)
    with TemporaryDirectory(prefix='cobble-neural-book-',dir=os.environ['RUNNER_TEMP']) as t:
        work=Path(t);paths=write_sources(work);db=work/'state'/'book.sqlite3';clientdb=work/'state'/'model.sqlite3'
        before={p.name:sha256(p.read_bytes()).hexdigest() for p in paths}
        result['editions']=before
        library=BookLibrary(db);chat='fresh-book-2242'
        for path in paths:library.ingest(chat,path)
        ids=library.attachment_ids(chat,paths)
        expected=[(row,start,end,text) for batch in library.batches(chat,ids) for row in batch for start,end,text in _fragments(row['body'])]
        for p in paths:
            original='\n'.join(x.source for x in corpus() if x.anchor.startswith('C'+p.name[1]))
            actual='\n'.join(row['body'] for batch in library.batches(chat,ids) for row in batch if row['name']==p.name)
            if ' '.join(actual.split())!=' '.join(original.split()):raise ValueError('Source chapter indexing differs in actual words or order')
        allowed={f[3] for f in expected}
        gap_spans={}
        for text in allowed:
            if specialist.GAP.search(text):
                for span in specialist.GAP.split(text):
                    span=span.strip()
                    if span and any(ch.isalpha() for ch in span):gap_spans[span]=text
        admissible=allowed|set(gap_spans)
        units={s for text in admissible for s in _aligned_sentences(text)}
        hashed={digest(s):s for s in admissible}
        def append(kind,value):
            p=proof.with_suffix('.'+kind+'.jsonl')
            with p.open('a',encoding='utf8') as f:
                f.write(json.dumps(value,ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())
        def transport(request,timeout):
            body=json.loads(request.data);prompt=body['messages'][-1]['content'];role=body['triad_role']
            if role not in ('janus','receptionist') or body['model']!=MODEL_ID:raise ValueError('Unexpected native role')
            if prompt.startswith((NAME_PREFIX,TRANSLATION_PREFIX)):
                names=prompt.startswith(NAME_PREFIX);kind='names' if names else 'translation'
                marker='\nNAME INPUT:\n' if names else '\nTRANSLATION INPUT:\n'
                data=json.JSONDecoder().raw_decode(prompt.split(marker,1)[1])[0]
                isolated=(not names and data.get('source') in units and 'candidate_a' in data and 'candidate_b' in data
                          and 'parent_source' not in data and 'sentence_index' not in data)
                parent=data.get('parent_source')
                aligned=parent in admissible and data.get('source') in _aligned_sentences(parent)
                if data.get('source') not in admissible and not (isolated or aligned):raise ValueError('Unexpected source scope')
                if not names and data.get('target')!='English':raise ValueError('Unexpected target')
            elif prompt.startswith(specialist.PREFIX):
                data={'source':json.loads(prompt.split('SOURCE DATA: ',1)[1])};kind='specialist-selection';isolated=False
                if data['source'] not in admissible:raise ValueError('Unexpected specialist source')
            else:raise ValueError('Unexpected native route')
            if role=='receptionist' and kind!='translation':raise ValueError('Unexpected reviewer route')
            if role not in engines:engines[role]=Engine(role)
            e=engines[role];answer=e.generate(body['messages'],body['max_tokens'])
            if e.last_generation.get('budget_observed') is not True:raise ValueError('Missing native generation evidence')
            receipt={'kind':kind,'role':role,'model_revision':ALL_PROFILES[role][2],'data':data,'isolated':isolated,
                     'translation_memory_cue_used':'Source-language lexical cues (context-dependent; not target candidates)' in prompt,'prompt_sha256':digest(prompt),'answer':answer,'generation':e.last_generation.copy()}
            calls.append(receipt);append('native-calls',receipt)
            return BytesIO(json.dumps({'model':MODEL_ID,'triad_role':role,'choices':[{'message':{'content':answer},'finish_reason':'stop'}]}).encode('utf8'))
        def observation(module):
            actual=module.invoke
            def observe(*args,**kwargs):
                r=actual(*args,**kwargs);source=hashed.get(r.get('source_sha256'));kind=r.get('pair')
                context=kwargs.get('source_context')
                check_context={'source_context':context} if context else {}
                if source is None:raise ValueError('Specialist source hash not drawn from indexed book')
                if kind in neural.PACKS:
                    if neural.checked(kind,r,'English',source,**check_context)!=r:raise ValueError('Neural receipt differs')
                elif kind in (broad.PACK,indic.PACK):
                    verifier=broad if kind==broad.PACK else indic
                    if verifier.checked(r,'English',source,**(check_context if verifier is broad else {}))!=r:raise ValueError('Specialist receipt differs')
                elif kind in specialist.PACKS:
                    pinned=specialist.PACKS[kind]
                    if r.get('archive_sha256')!=pinned['archive_sha256'] or r.get('model_sha256')!=pinned['files']['model.bin']['sha256'] or r.get('human_reviewed') is not False or r.get('target_language')!='English':raise ValueError('Exact pair receipt differs')
                else:raise ValueError('Unknown specialist receipt')
                tools.append(r);append('specialist-calls',r);return r
            return observe
        prompt='Please translate all three attached books into English'
        try:
            if not intent(prompt,paths):raise ValueError('Ordinary book translation intent missing')
            with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)),patch.object(specialist,'invoke',side_effect=observation(specialist)),patch.object(neural,'invoke',side_effect=observation(neural)),patch.object(broad,'invoke',side_effect=observation(broad)),patch.object(indic,'invoke',side_effect=observation(indic)):
                client=LocalModelClient(clientdb,timeout=None,role='janus')
                try:
                    stages=[]
                    # Interrupt after a completed indexed passage, not merely
                    # after the first specialist call before local review.
                    def stage(msg):
                        if msg.startswith('Translating indexed passage'):stages.append(msg)
                    run_turn(db,client,chat,prompt,[str(p) for p in paths],lambda:len(stages)>=2 and bool(tools) and bool(calls),stage)
                    raise ValueError('Cancellation did not interrupt')
                except InterruptedError:pass
                recovered=list(calls);first_tool=tools[0] if tools else None
                if first_tool is None or not recovered or list((db.parent/'book-translation-drafts').glob('*.html')):raise ValueError('Unexpected cancellation state')
                # Re-open persistent library and client; no fixture reconstructs app state.
                client=LocalModelClient(clientdb,timeout=None,role='janus')
                run_turn(db,client,chat,prompt,[str(p) for p in paths],lambda:False,lambda _:None)
            if sum((t.get('pair'),t.get('source_sha256'))==(first_tool.get('pair'),first_tool.get('source_sha256')) for t in tools)!=1:raise ValueError('Completed specialist receipt was re-executed')
            if any(c['prompt_sha256']==p['prompt_sha256'] for c in calls[len(recovered):] for p in recovered):raise ValueError('Completed native exchange was re-executed')
            result.update(interruption_verified=True,completed_exchanges_reused=len(recovered),completed_specialist_reused=True)
            reports=list((db.parent/'book-translation-drafts').glob('*.html'))
            if len(reports)!=1:raise ValueError('Expected single completed report')
            raw=reports[0].read_bytes();proof.with_suffix('.html').write_bytes(raw)
            reader=Reader();reader.feed(raw.decode('utf8'));reader.close()
            if len(reader.rows)!=len(expected):raise ValueError('Source coverage mismatch')
            counts={'draft':0,'uncertain':0,'untranslated':0}
            for row,(orig,start,end,source) in zip(reader.rows,expected,strict=True):
                if row['id']!=f"p{orig['id']}-{start}" or len(row['pre'])!=2 or row['pre'][0]!=source or row['code']!=before[orig['name']]:raise ValueError('Source or edition anchor differs')
                draft=row['pre'][1];heading=row.get('h3',[])
                if len(heading)!=2 or heading[0]!='Source' or not heading[1].startswith('English: '):raise ValueError('Report language/status missing')
                status=heading[1].split(': ',1)[1];counts[status]+=1
                outputs.append({'edition':orig['name'],'anchor':row['id'],'source':source,'draft':draft,'status':status})
                actual=[];aligned=set()
                for c in calls:
                    if c['kind']!='translation':continue
                    try:state,out,_=_parse(c['answer'])
                    except ValueError:continue
                    if c['data'].get('source')==source and state==status:actual.append(out)
                    if (c['data'].get('parent_source')==source or c['isolated']) and state=='draft':aligned.add((c['data'].get('source'),out))
                if draft not in actual and status=='draft':
                    ss=_aligned_sentences(source);tt=_aligned_sentences(draft)
                    if len(ss)!=len(tt) or not all(x in aligned for x in zip(ss,tt,strict=True)):raise ValueError('Rendered target not exact source-aligned output')
                if status=='draft' and (not draft or draft==source):raise ValueError('Empty or unchanged purported translation')
                if '[illegible]' in source:
                    if status!='uncertain' or draft.count('[illegible]')!=1 or '⟨untranslated readable span' in draft:raise ValueError('Uncertainty or explicit gap not preserved or readable span missing')
                    source_spans=[span.strip() for span in specialist.GAP.split(source) if any(ch.isalpha() for ch in span)]
                    draft_spans=[span.strip() for span in specialist.GAP.split(draft) if any(ch.isalpha() for ch in span)]
                    if len(source_spans)!=len(draft_spans):raise ValueError('Readable-span coverage mismatch')
                    for span,translated in zip(source_spans,draft_spans,strict=True):
                        if span==translated:raise ValueError('Readable span was left untranslated')
                        candidates=[]
                        for c in calls:
                            if c['kind']!='translation' or c['data'].get('source')!=span:continue
                            try:state,out,_=_parse(c['answer'])
                            except ValueError:continue
                            if state in ('draft','uncertain'):candidates.append(out)
                        if translated not in candidates:
                            aligned_span=set()
                            for c in calls:
                                if c['kind']!='translation':continue
                                if not (c['data'].get('parent_source')==span or c['isolated']):continue
                                try:state,out,_=_parse(c['answer'])
                                except ValueError:continue
                                if state=='draft':aligned_span.add((c['data'].get('source'),out))
                            ss=_aligned_sentences(span);tt=_aligned_sentences(translated)
                            if len(ss)!=len(tt) or not all(v in aligned_span for v in zip(ss,tt,strict=True)):raise ValueError('Readable span not aligned to independently reviewed target output')
            result.update(counts=counts,report_sha256=sha256(raw).hexdigest(),source_paragraphs=len(corpus()),source_word_count=sum(len(x.source.split()) for x in corpus()),complete_coverage_verified=True)
            if counts['uncertain']!=1 or counts['untranslated']:raise ValueError('Unexpected unresolvable fragment')
            if any(sha256(p.read_bytes()).hexdigest()!=before[p.name] for p in paths):raise ValueError('Source edition changed')
            if not any(r.get('pair')=='hymt3' for r in tools) or not any(c['role']=='receptionist' for c in calls):raise ValueError('No actual dedicated translator or independent review')
            result['status']='awaiting_independent_semantic_review'
        except (ValueError,RuntimeError,TypeError,OSError,KeyError) as e:result['error']=str(e)[:500]
        with proof.open('x',encoding='utf8') as f:json.dump(result,f,ensure_ascii=False,indent=2)
def main():
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('proof',type=Path);p.add_argument('--native',action='store_true');p.add_argument('--capped',action='store_true')
    a=p.parse_args();record,build,proof=hosted_paths(ROOT,a.build,a.proof,env=os.environ,platform=sys.platform)
    if a.native:execute(record,proof);return
    from deepthort_local.triad_profiles import runtime_path
    if a.capped:
        from ci_translation_pack_acquisition import installed_acquisition
        with proof.with_suffix('.acquisition.json').open('x',encoding='utf8') as f:json.dump(installed_acquisition(['modern-morphology','hymt3','multilingual']),f,indent=2)
        raise SystemExit(subprocess.run([str(runtime_path(ROOT)),'-I',__file__,str(build),str(proof),'--native'],cwd=ROOT).returncode)
    from deepthort_local.resource_policy import HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_CPU_PERCENT,MAX_RAM_PERCENT,run_capped
    raise SystemExit(run_capped([sys.executable,'-E',__file__,str(build),str(proof),'--capped'],cwd=ROOT,
        percent=MAX_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,fixed_ram_ceiling=True,policy_event=lambda m:print(m,flush=True)))
if __name__=='__main__':main()
