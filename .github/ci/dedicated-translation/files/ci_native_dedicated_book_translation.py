"""Dedicated case 20: source-complete native translation with interrupted/resumed work.
The acceptance evaluator must review meaning against book_case.corpus() after execution.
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
from book_case import corpus,write_sources
from ci_book_specialist_evidence_varied import SpecialistReportReader

def execute(record,proof):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import smoke_verified,ALL_PROFILES,MODEL_ID
    from deepthort_local.book_translation import NAME_PREFIX,TRANSLATION_PREFIX,_fragments,_parse
    from deepthort_local.book_library import BookLibrary,run_turn,intent
    from deepthort_local.client import LocalModelClient
    from triad_openvino_worker import Engine
    verify_root_cap(include_cpu=True)
    if not smoke_verified('janus',ROOT):raise ValueError('Expected verified installed native planner')
    engine=Engine('janus')
    with TemporaryDirectory(prefix='cobble-dedicated-book-',dir=os.environ['RUNNER_TEMP']) as t:
        work=Path(t);paths=write_sources(work);db=work/'state'/'book.sqlite3';clientdb=work/'state'/'model.sqlite3'
        before={p.name:sha256(p.read_bytes()).hexdigest() for p in paths}
        library=BookLibrary(db);chat='dedicated-case-20'
        for path in paths:library.ingest(chat,path)
        ids=library.attachment_ids(chat,paths)
        expected=[(row,start,end,text) for batch in library.batches(chat,ids) for row in batch for start,end,text in _fragments(row['body'])]
        # Ensure extracted exact source coverage against the original generated text,
        # not merely against an already-truncated index.
        for p in paths:
            original='\n'.join(x.spanish for x in corpus() if x.anchor.startswith('C'+p.name[1]))
            actual='\n'.join(row['body'] for batch in library.batches(chat,ids) for row in batch if row['name']==p.name)
            if actual!=original:raise ValueError('Original chapter was not completely indexed')
        allowed={f[3] for f in expected}
        calls=[];part=proof.with_suffix('.native-calls.jsonl')
        def transport(request,timeout):
            body=json.loads(request.data);prompt=body['messages'][-1]['content']
            if body['triad_role']!='janus' or body['model']!=MODEL_ID:raise ValueError('Unexpected native model')
            if prompt.startswith(NAME_PREFIX):kind,marker='names','\nNAME INPUT:\n'
            elif prompt.startswith(TRANSLATION_PREFIX):kind,marker='translation','\nTRANSLATION INPUT:\n'
            else:raise ValueError('Unexpected translation role')
            data=json.JSONDecoder().raw_decode(prompt.split(marker,1)[1])[0]
            if data['source'] not in allowed or (kind=='translation' and data.get('target')!='English'):raise ValueError('Incorrect source or translation target')
            answer=engine.generate(body['messages'],body['max_tokens'])
            if engine.last_generation.get('budget_observed') is not True:raise ValueError('Native token evidence unverified')
            receipt={'kind':kind,'data':data,'prompt_sha256':sha256(prompt.encode()).hexdigest(),'answer':answer,'generation':engine.last_generation.copy()}
            calls.append(receipt)
            with part.open('a',encoding='utf8') as f:
                f.write(json.dumps(receipt,ensure_ascii=False)+'\n');f.flush();os.fsync(f.fileno())
            return BytesIO(json.dumps({'model':MODEL_ID,'triad_role':'janus','choices':[{'message':{'content':answer},'finish_reason':'stop'}]}).encode())
        question='Please translate all three attached books into English'
        if not intent(question,paths):raise ValueError('Requested indexed book route not found')
        def completed():
            for c in calls:
                if c['kind']=='translation':
                    try: status,_,_=_parse(c['answer'])
                    except ValueError:continue
                    if status=='draft':return True
            return False
        with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)):
            client=LocalModelClient(clientdb,timeout=None,role='janus')
            try:
                run_turn(db,client,chat,question,[str(p) for p in paths],completed,lambda _:None)
                raise ValueError('Cancellation did not interrupt')
            except InterruptedError:pass
            recovered=list(calls)
            if not completed() or list((db.parent/'book-translation-drafts').glob('*.html')):raise ValueError('Incorrect cancellation state')
            # Recreate client and library state from on-disk databases; no state
            # is reconstructed by the test harness.
            client=LocalModelClient(clientdb,timeout=None,role='janus')
            run_turn(db,client,chat,question,[str(p) for p in paths],lambda:False,lambda m:print(m,flush=True))
        if any(c['prompt_sha256']==previous['prompt_sha256'] for c in calls[len(recovered):] for previous in recovered):
            raise ValueError('Completed native exchange was regenerated after resume')
        reports=list((db.parent/'book-translation-drafts').glob('*.html'))
        if len(reports)!=1:raise ValueError('Expected one completed report')
        raw=reports[0].read_bytes()
        reader=SpecialistReportReader();reader.feed(raw.decode('utf8'));reader.close()
        if len(reader.rows)!=len(expected):raise ValueError('Source coverage differs')
        counts={'draft':0,'uncertain':0,'untranslated':0}
        outputs=[]
        for row,(original,start,end,text) in zip(reader.rows,expected,strict=True):
            if row['id']!=f"p{original['id']}-{start}" or row['pre'][0]!=text or row['code']!=before[original['name']]:raise ValueError('Source anchor or edition differs')
            target=row['pre'][1];gap='[illegible]' in text;status='uncertain' if gap else 'draft'
            if row.get('h3')!=['Source','English: '+status] or not target or target==text or (gap and '[illegible]' not in target):raise ValueError('Incorrect translation status or missing source gap')
            match=False
            for c in calls:
                if c['kind']!='translation' or c['data']['source']!=text:continue
                try:st,draft,_=_parse(c['answer'])
                except ValueError:continue
                if st==status and draft==target:match=True;break
            if not match:raise ValueError('Rendered target is not the exact actual native output')
            counts[status]+=1;outputs.append({'edition':original['name'],'anchor':row['id'],'source':text,'draft':target,'status':status})
        if counts['uncertain']!=1 or counts['untranslated'] or any(sha256(p.read_bytes()).hexdigest()!=before[p.name] for p in paths):raise ValueError('Unexpected uncertainty or changed edition')
        proof.with_suffix('.html').write_bytes(raw)
        result=dict(id=20,status='awaiting_independent_semantic_review',source_commit=record['source_commit'],source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],
                    model_revision=ALL_PROFILES['janus'][2],platform='win32',source_word_count=sum(len(x.spanish.split()) for x in corpus()),editions=before,
                    source_paragraphs=len(corpus()),counts=counts,complete_coverage_verified=True,completed_exchanges_reused=len(recovered),
                    report_sha256=sha256(raw).hexdigest(),outputs=outputs,semantic_cases_verified=0)
        with proof.open('x',encoding='utf8') as f:json.dump(result,f,ensure_ascii=False,indent=2)

def main():
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('proof',type=Path);p.add_argument('--native',action='store_true')
    a=p.parse_args();record,build,proof=hosted_paths(ROOT,a.build,a.proof,env=os.environ,platform=sys.platform)
    if a.native:execute(record,proof);return
    from deepthort_local.triad_profiles import runtime_path
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
    raise SystemExit(run_capped([str(runtime_path(ROOT)),'-I',__file__,str(build),str(proof),'--native'],cwd=ROOT,
        percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,fixed_ram_ceiling=True,
        policy_event=lambda m:print(m,flush=True)))
if __name__=='__main__':main()
