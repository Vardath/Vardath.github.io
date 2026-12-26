"""Exact installed native model drafts and reopens a small canon-linked manuscript."""
from __future__ import annotations
import argparse,json,os,subprocess,sys
from contextlib import redirect_stdout,redirect_stderr
from io import BytesIO
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from ci_native_gemma_midi import hosted_paths
from ci_canon_series_evidence_varied import fixture,request,verify_drafts,verify_manuscript,verify_scene_specificity,sha
from deepthort_local.triad_profiles import ALL_PROFILES,MODEL_ID,runtime_path
from deepthort_local import canon_chapter as chapter,canon_series_assemble as assembly

def native_saga_extension(project,client,transport,calls,ledger,plan):
    """Exercise actual native design routing and source-bound carry-forward."""
    from deepthort_local.chat_action_router import resolve,prepare_typed
    from deepthort_local import canon_saga_audit as saga,canon_chapter_rebase as rebase,canon_ledger as edit
    original={p.name:p.read_bytes() for p in project.iterdir() if p.is_file()}
    second=json.loads(plan);second['title']='A second fictional volume'
    second['chapters']=second['chapters'][:1];second['chapters'][0]['id']='next-volume-chapter'
    (project/'second-plan.json').write_text(json.dumps(second),'utf8')
    def choose(ident,request,paths):
        calls.clear()
        with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)):
            result=prepare_typed(client,ident,resolve(request),request,project,paths=paths)
        return result,list(calls)
    req='Audit canon saga using chronicle.json, series-plan.json and second-plan.json, in that reader order. Include origin-chapter.json, alternate-chapter.json and volume.txt for the first volume. Save saga.json.'
    selected,audit_calls=choose('saga',req,['chronicle.json','series-plan.json','second-plan.json','origin-chapter.json','alternate-chapter.json','volume.txt'])
    if selected['output']!='saga.json':raise ValueError('Unexpected saga destination')
    (project/'saga-spec.json').write_text(json.dumps(selected['spec']),'utf8')
    reviewed,_=saga.review(project,'saga-spec.json','saga.json');audit=saga.execute(project,reviewed)
    if (audit['planned_volumes'],audit['assembled_compatible_volumes'],audit['drafted_units'])!=(2,1,2) or audit['source_bound_complete']:
        raise ValueError('Saga audit did not distinguish assembled material and future planned volume')
    branches,events=__import__('deepthort_local.canon_audit',fromlist=['ledger']).ledger(ledger)
    latest=max(e['year'] for rows in events.values() for e in rows)
    new_ledger,_=edit.merge(dict(base='chronicle.json',add_branches=[],add_events=[dict(
        id='saga-later-event',branch='first',year=latest+500,kind='fact',subject='traveller',property='body',value='medic')],retrospective=False),ledger)
    (project/'later-chronicle.json').write_bytes(new_ledger)
    revised=json.loads(plan);revised['canon']='later-chronicle.json'
    (project/'revised-plan.json').write_text(json.dumps(revised),'utf8')
    req='Carry forward canon chapter origin-chapter from series-plan.json and origin-chapter.json to revised-plan.json. Save carried.json.'
    carry,carry_calls=choose('carry',req,['series-plan.json','origin-chapter.json','revised-plan.json','later-chronicle.json'])
    if carry['output']!='carried.json':raise ValueError('Unexpected carry-forward destination')
    (project/'carry-spec.json').write_text(json.dumps(carry['spec']),'utf8')
    reviewed,_=rebase.review(project,'carry-spec.json','carried.json');receipt=rebase.execute(project,reviewed)
    req='Assemble canon manuscript from series-plan.json using all verified chapter drafts. Save verified-manifest.txt.'
    compact,compact_calls=choose('verified-manifest',req,[p.name for p in project.iterdir() if p.is_file()])
    if compact['output']!='verified-manifest.txt':raise ValueError('Unexpected verified-manifest destination')
    (project/'verified-manifest-spec.json').write_text(json.dumps(compact['spec']),'utf8')
    reviewed,_=assembly.review(project,'verified-manifest-spec.json','verified-manifest.txt')
    compact_receipt=assembly.execute(project,reviewed)
    if (project/'verified-manifest.txt').read_bytes()!=(project/'volume.txt').read_bytes():
        raise ValueError('Automatic verified manifest did not preserve exact assembled manuscript')
    if not receipt['prose_unchanged'] or not all((project/n).read_bytes()==b for n,b in original.items()):
        raise ValueError('Saga operation changed original source')
    return dict(audit=audit,audit_calls=audit_calls,audit_design=selected,carry=receipt,carry_calls=carry_calls,
        carry_design=carry,compact=compact_receipt,compact_calls=compact_calls,compact_design=compact,original_sources_verified=True)

def native_edition_extension(project,client,transport,calls):
    """Real native choice of exact manuscript and publication metadata; local export."""
    from deepthort_local.chat_action_router import resolve,prepare_typed
    from deepthort_local import canon_epub_export as epub,canon_docx_export as docx
    original=(project/'volume.txt').read_bytes();outputs=[]
    for tool,ext in ((epub,'epub'),(docx,'docx')):
        calls.clear()
        req=f'Export canon {ext.upper()} from series-plan.json and volume.txt, author "Tarin Fixture", language en-GB, Letter page size. Save novel.{ext}.'
        with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)):
            candidate=prepare_typed(client,'edition-'+ext,resolve(req),req,project,paths=['series-plan.json','volume.txt'])
        if candidate['output']!='novel.'+ext or any(candidate['spec'].get(k)!=v for k,v in {'author':'Tarin Fixture','language':'en-GB','page_size':'Letter'}.items()):raise ValueError('Unexpected edition output or requested metadata')
        name='edition-'+ext+'-spec.json';(project/name).write_text(json.dumps(candidate['spec']),'utf8')
        plan,_=tool.review(project,name,candidate['output']);receipt=tool.execute(project,plan)
        if receipt['source_sha256']!=sha(original) or not receipt['source_text_verified'] or not receipt['reading_order_verified'] or receipt['published']:
            raise ValueError('Edition did not preserve the exact source manuscript')
        outputs.append(dict(receipt=receipt,design=candidate,calls=list(calls)))
    if (project/'volume.txt').read_bytes()!=original:raise ValueError('Edition export rewrote original')
    return outputs

def native_design(project,work):
    from deepthort_local.client import LocalModelClient
    from deepthort_local.chat_action_router import resolve,prepare_typed
    from triad_openvino_worker import Engine
    role='implementation';engine=Engine(role);calls=[];results=[]
    def transport(req,timeout):
        body=json.loads(req.data)
        if body.get('triad_role')!=role or body.get('model')!=MODEL_ID:raise ValueError('Wrong native writing role')
        answer=engine.generate(body['messages'],body['max_tokens'])
        calls.append({'answer':answer,'generation':engine.last_generation.copy()})
        return BytesIO(json.dumps({'model':MODEL_ID,'triad_role':role,'choices':[{'message':{'content':answer},'finish_reason':'stop'}]}).encode())
    # Use the original Planner client, proving the actual writing action's
    # scoped implementation-role dispatch rather than overriding its default.
    client=LocalModelClient(work/'role.sqlite3',timeout=None,role='janus')
    ledger,plan=fixture()
    try:
        for chapter_id in ('origin-chapter','alternate-chapter'):
            calls.clear();req=request(chapter_id)
            with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)):
                draft=prepare_typed(client,chapter_id,resolve(req),req,project,paths=['series-plan.json','chronicle.json'])
            source=chapter_id+'-spec.json';(project/source).write_text(json.dumps(draft['spec']),encoding='utf8')
            reviewed,_=chapter.review(project,source,chapter_id+'.json');receipt=chapter.execute(project,reviewed)
            results.append({'draft':draft['spec'],'calls':list(calls),'proof':json.loads((project/(chapter_id+'.json')).read_text('utf8')),'receipt':receipt})
        proofs=verify_drafts(ledger,plan,results);specific=verify_scene_specificity(proofs)
        calls.clear();req='Assemble canon manuscript from series-plan.json, origin-chapter.json and alternate-chapter.json. Save volume.txt.'
        with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)):
            draft=prepare_typed(client,'assemble',resolve(req),req,project,paths=['series-plan.json','origin-chapter.json','alternate-chapter.json'])
        if draft['output']!='volume.txt':raise ValueError('Unexpected manuscript destination')
        (project/'assemble-spec.json').write_text(json.dumps(draft['spec']),encoding='utf8')
        reviewed,_=assembly.review(project,'assemble-spec.json','volume.txt');receipt=assembly.execute(project,reviewed)
        exact=verify_manuscript((project/'volume.txt').read_bytes(),proofs,ledger,plan)
        assembly_calls=list(calls)
        saga=native_saga_extension(project,client,transport,calls,ledger,plan)
        editions=native_edition_extension(project,client,transport,calls)
    except Exception:
        print('Rejected native canon chapter',json.dumps({'previous':results,'active':calls}),flush=True);raise
    return dict(role=role,revision=ALL_PROFILES[role][2],pid=os.getpid(),chapters=results,assembly_draft=draft,assembly_calls=assembly_calls,
                receipt=receipt,verified=exact,specificity=specific,saga=saga,editions=editions)

def native_large_plan(project,work):
    from deepthort_local.client import LocalModelClient
    from deepthort_local.chat_action_router import resolve,prepare_typed
    from deepthort_local import canon_series_plan as series
    from ci_canon_series_evidence_varied import LARGE_PLAN_REQUEST,large_plan_fixture,verify_large_plan
    from triad_openvino_worker import Engine
    role='janus';engine=Engine(role);calls=[]
    def transport(req,timeout):
        body=json.loads(req.data)
        if body.get('triad_role')!=role or body.get('model')!=MODEL_ID:raise ValueError('Wrong native planning role')
        answer=engine.generate(body['messages'],body['max_tokens'])
        calls.append(dict(answer=answer,generation=engine.last_generation.copy()))
        return BytesIO(json.dumps(dict(model=MODEL_ID,triad_role=role,choices=[dict(message=dict(content=answer),finish_reason='stop')])).encode())
    raw=large_plan_fixture();(project/'master.json').write_bytes(raw)
    client=LocalModelClient(work/'planner.sqlite3',timeout=None,role=role)
    try:
        with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)):
            candidate=prepare_typed(client,'large-plan',resolve(LARGE_PLAN_REQUEST),LARGE_PLAN_REQUEST,project,paths=['master.json'])
        exact=verify_large_plan(raw,candidate,calls)
        (project/'large-plan-spec.json').write_text(json.dumps(candidate['spec']),'utf8')
        reviewed,_=series.review(project,'large-plan-spec.json',candidate['output']);receipt=series.execute(project,reviewed)
        if (project/'master.json').read_bytes()!=raw:raise ValueError('Large master was changed')
        return dict(role=role,revision=ALL_PROFILES[role][2],pid=os.getpid(),candidate=candidate,calls=calls,verified=exact,receipt=receipt)
    except Exception:
        print('Rejected native large plan',json.dumps(calls),flush=True);raise

def child(project,output,*,large=False):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import smoke_verified
    verify_root_cap(include_cpu=True)
    temp=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    if (sys.platform!='win32' or os.environ.get('GITHUB_ACTIONS')!='true' or not ROOT.is_relative_to(temp)
            or not project.resolve(strict=True).is_relative_to(temp) or not output.resolve().is_relative_to(temp)
            or output.exists() or not smoke_verified('janus' if large else 'implementation',ROOT)):
        raise ValueError('Expected exact installed hosted writer role')
    r=native_large_plan(project,output.parent) if large else native_design(project,output.parent)
    with output.open('x',encoding='utf8') as f:json.dump(r,f,indent=2)

def exercise(record,proof):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.chat_action_router import typed_model_json
    verify_root_cap(include_cpu=True)
    with TemporaryDirectory(prefix='cobble-canon-series-',dir=os.environ['RUNNER_TEMP']) as folder:
        work=Path(folder);project=work/'project';project.mkdir()
        ledger,plan=fixture();(project/'chronicle.json').write_bytes(ledger);(project/'series-plan.json').write_bytes(plan)
        out=work/'native.json'
        p=subprocess.run([str(runtime_path(ROOT)),'-I',__file__,'--child',str(project),str(out)],cwd=ROOT,
            stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8',errors='replace',timeout=1500)
        print(p.stdout[-22000:],flush=True)
        if p.returncode!=0:raise RuntimeError('Native canon series writing failed')
        r=json.loads(out.read_text('utf8'))
        if r['role']!='implementation' or r['revision']!=ALL_PROFILES['implementation'][2] or type(r['pid']) is not int or r['pid']<=0:
            raise ValueError('Native writer role identity mismatch')
        proofs=verify_drafts(ledger,plan,r['chapters']);specific=verify_scene_specificity(proofs)
        for row,proofrow in zip(r['chapters'],proofs,strict=True):
            path=project/(proofrow['chapter']['id']+'.json')
            raw=path.read_bytes()
            if json.loads(raw)!=proofrow or sha(raw)!=row['receipt']['sha256']:raise ValueError('Draft artifact receipt mismatch')
        calls=r['assembly_calls']
        if len(calls)!=1 or calls[0]['generation'].get('budget_observed') is not True or typed_model_json(calls[0]['answer'])!=r['assembly_draft']:
            raise ValueError('Assembly model receipt mismatch')
        raw=(project/'volume.txt').read_bytes()
        exact=verify_manuscript(raw,proofs,ledger,plan)
        if (exact!=r['verified'] or specific!=r['specificity'] or sha(raw)!=r['receipt']['sha256']
                or (project/'chronicle.json').read_bytes()!=ledger or (project/'series-plan.json').read_bytes()!=plan):
            raise ValueError('Independent series evidence mismatch')
        saga=r['saga']
        for key,name in (('audit','saga.json'),('carry','carried.json')):
            if sha((project/name).read_bytes())!=saga[key]['sha256']:raise ValueError('Saga receipt hash mismatch')
            if not saga[key+'_calls'] or not all(c['generation'].get('budget_observed') is True for c in saga[key+'_calls']):
                raise ValueError('Saga native receipt missing')
            if typed_model_json(saga[key+'_calls'][-1]['answer'])!=saga[key+'_design']:raise ValueError('Saga model design receipt mismatch')
        compact=saga['compact'];compact_calls=saga['compact_calls']
        if (sha((project/'verified-manifest.txt').read_bytes())!=compact['sha256'] or
                (project/'verified-manifest.txt').read_bytes()!=raw or not compact_calls or
                not all(c['generation'].get('budget_observed') is True for c in compact_calls)):
            raise ValueError('Automatic manifest receipt failed')
        compact_choice=typed_model_json(compact_calls[-1]['answer'])
        if (compact_choice!={'spec':{'series_plan':'series-plan.json','selection':'all_verified_in_plan_order','chapter_count':2},
            'output':'verified-manifest.txt'} or saga['compact_design']['spec']!=r['assembly_draft']['spec']):
            raise ValueError('Automatic manifest model selection mismatch')
        if not saga['original_sources_verified'] or not saga['carry']['prose_unchanged'] or saga['audit']['source_bound_complete']:
            raise ValueError('Saga completion or source scope is inaccurate')
        with proof.with_name('Native-canon-series.txt').open('xb') as f:f.write(raw)
        # Preserve actual saga and chapter evidence before TemporaryDirectory
        # closes. The workflow independently hashes these exact artifacts.
        for key,source,name in (('audit','saga.json','Native-canon-saga-audit.json'),
                                ('carry','carried.json','Native-canon-carried-chapter.json')):
            payload=(project/source).read_bytes()
            if sha(payload)!=saga[key]['sha256']:raise ValueError('Saga artifact changed before evidence export')
            with proof.with_name(name).open('xb') as stream:stream.write(payload)
        from deepthort_local.book_formats import extracted_rows
        from deepthort_local.canon_book_export import source_sections,expected_rows
        title,chapters,_=source_sections(plan,raw)
        if len(r['editions'])!=2:raise ValueError('Missing exact book edition receipts')
        for row,ext in zip(r['editions'],('epub','docx'),strict=True):
            receipt=row['receipt'];payload=(project/('novel.'+ext)).read_bytes()
            if (receipt['sha256']!=sha(payload) or receipt['source_sha256']!=sha(raw) or
                    not receipt['source_text_verified'] or not receipt['reading_order_verified'] or receipt['published'] or
                    not row['calls'] or any(c['generation'].get('budget_observed') is not True for c in row['calls']) or
                    typed_model_json(row['calls'][-1]['answer'])!=row['design'] or
                    [v for _,v in extracted_rows(payload,'.'+ext)]!=expected_rows(title,chapters,'Tarin Fixture')):
                raise ValueError('Independent edition source or model evidence mismatch')
            with proof.with_name('Native-canon-edition.'+ext).open('xb') as f:f.write(payload)
        # Separate native child: release the writing model before loading
        # the planning role to preserve the installed resource ceiling.
        from ci_canon_series_evidence_varied import large_plan_fixture,verify_large_plan
        master_project=work/'large-master';master_project.mkdir();large_out=work/'large-native.json'
        p=subprocess.run([str(runtime_path(ROOT)),'-I',__file__,'--large-child',str(master_project),str(large_out)],cwd=ROOT,
            stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8',errors='replace',timeout=360)
        print(p.stdout[-12000:],flush=True)
        if p.returncode!=0:raise RuntimeError('Native large master canon plan failed')
        large=json.loads(large_out.read_text('utf8'));master=(master_project/'master.json').read_bytes();artifact=(master_project/'series-plan.json').read_bytes()
        if (large['role']!='janus' or large['revision']!=ALL_PROFILES['janus'][2] or type(large['pid']) is not int or large['pid']<=0
            or large['verified']!=verify_large_plan(master,large['candidate'],large['calls']) or sha(artifact)!=large['receipt']['sha256']
            or json.loads(artifact)!=large['candidate']['spec'] or master!=large_plan_fixture()):
            raise ValueError('Independent large master model/source receipt mismatch')
        with proof.with_name('Native-large-canon-plan.json').open('xb') as stream:stream.write(artifact)
        return dict(platform='win32',fixture_profile='varied',scope='installed-native-canon-series',source_commit=record['source_commit'],
            source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],native=r,large_master=large,verified=exact,specificity=specific,
            artifact_sha256=sha(raw),ledger_sha256=sha(ledger),plan_sha256=sha(plan),original_sources_verified=True,
            production_broker_verified=False,whole_release_verified=False)

def main():
    if len(sys.argv)>1 and sys.argv[1] in ('--child','--large-child'):
        if len(sys.argv)!=4:raise ValueError('Expected child project and proof')
        child(Path(sys.argv[2]),Path(sys.argv[3]),large=sys.argv[1]=='--large-child');return
    parser=argparse.ArgumentParser();parser.add_argument('build',type=Path);parser.add_argument('proof',type=Path)
    parser.add_argument('--capped',action='store_true');args=parser.parse_args()
    record,build,proof=hosted_paths(ROOT,args.build,args.proof,env=os.environ,platform=sys.platform)
    log=proof.with_suffix('.diagnostics.log')
    if args.capped:
        import traceback
        with log.open('x',encoding='utf8',buffering=1) as f,redirect_stdout(f),redirect_stderr(f):
            try:
                result=exercise(record,proof)
                with proof.open('x',encoding='utf8') as out:json.dump(result,out,indent=2)
            except BaseException:
                traceback.print_exc(file=f);raise
        return
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
    if log.exists():raise RuntimeError('Expected new diagnostics')
    code=run_capped([sys.executable,'-E',__file__,'--capped',str(build),str(proof)],cwd=ROOT,
        percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,
        fixed_ram_ceiling=True,policy_event=lambda m:print(m,flush=True))
    if log.is_file():
        with log.open('rb') as f:
            f.seek(max(0,log.stat().st_size-22000));print(f.read().decode('utf8',errors='replace'),flush=True)
    raise SystemExit(code)
if __name__=='__main__':main()
