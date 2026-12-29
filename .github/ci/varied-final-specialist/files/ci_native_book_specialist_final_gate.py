"""Exact installed hosted Windows translation specialists, real native model choices."""
from __future__ import annotations
import argparse,json,os,subprocess,sys
from pathlib import Path
from contextlib import redirect_stdout,redirect_stderr
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
from io import BytesIO
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from ci_native_gemma_midi import hosted_paths
from ci_book_specialist_evidence_final_gate import SOURCES,indexed_expected,verify
from deepthort_local import translation_specialist as specialist
from deepthort_local.triad_profiles import ALL_PROFILES,MODEL_ID,runtime_path
from deepthort_local.book_library import BookLibrary,run_turn,intent

def child(root,out):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import smoke_verified
    from triad_openvino_worker import Engine
    from deepthort_local.client import LocalModelClient
    verify_root_cap(include_cpu=True)
    temp=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    if (sys.platform!='win32' or os.environ.get('GITHUB_ACTIONS')!='true' or not ROOT.is_relative_to(temp)
         or not root.resolve(strict=True).is_relative_to(temp) or not out.resolve().is_relative_to(temp)
         or out.exists() or not all(smoke_verified(role,ROOT) for role in ('janus','receptionist'))):
        raise ValueError('Expected exact installed hosted role')
    if specialist.available(specialist.root_default(),'French')!=('en-fr','it-fr'):
        raise ValueError('Exact specialist packs missing')
    # Exercise the exact installed independent identifier on unseen controls,
    # including a language without an installed specialist and mixed text.
    english='The carpenter repaired the old cupboard before the children came home.'
    italian='Il vecchio contadino lavora nella sua vigna e raccoglie le mele.'
    diagnostics=[(english,'en'),(italian,'it'),('Die Kinder sind gestern mit dem Zug nach Berlin gefahren.','de'),
                 ('908 175',None),(english+' '+italian,None)]
    actual=[specialist.detect_source(text) for text,_ in diagnostics]
    if actual!=[expected for _,expected in diagnostics]:raise ValueError('Installed source-language evidence controls failed')
    print('CI_SOURCE_LANGUAGE_CONTROLS '+json.dumps(actual),flush=True)
    for name,source in SOURCES.items():(root/name).write_bytes(source.encode())
    outside=root/'unrelated.txt';outside.write_text('PRIVATE-UNRELATED-SYNTHETIC-MARKER',encoding='utf8')
    db=root/'state'/'book.sqlite3';library=BookLibrary(db);library.ingest('fixture',outside)
    paths=[str(root/name) for name in SOURCES];question='Please translate both attached manuscripts into French'
    if not intent(question,paths):raise ValueError('Ordinary book translation intent missing')
    engines={};calls=[];tools=[];reviews=[]
    def transport(req,timeout):
        body=json.loads(req.data)
        role=body['triad_role']
        if role not in ('janus','receptionist') or body['model']!=MODEL_ID:raise ValueError('Unexpected model')
        if role not in engines:engines[role]=Engine(role)
        engine=engines[role]
        prompt=body['messages'][-1]['content']
        from deepthort_local.book_translation import NAME_PREFIX,TRANSLATION_PREFIX
        if prompt.startswith((NAME_PREFIX,TRANSLATION_PREFIX)):
            answer=engine.generate(body['messages'],body['max_tokens'])
            marker='\nNAME INPUT:\n' if prompt.startswith(NAME_PREFIX) else '\nTRANSLATION INPUT:\n'
            data=json.JSONDecoder().raw_decode(prompt.split(marker,1)[1])[0]
            kind='names' if prompt.startswith(NAME_PREFIX) else ('postedit' if 'machine_draft' in data else 'blind')
            if (kind=='postedit')!=(role=='receptionist') or (kind=='postedit' and 'independent_draft' not in data):raise ValueError('Wrong native review role')
            reviews.append(dict(kind=kind,role=role,revision=ALL_PROFILES[role][2],data=data,
                answer=answer,generation=engine.last_generation.copy()))
            return BytesIO(json.dumps({'model':MODEL_ID,'triad_role':role,'choices':[{'message':{'content':answer},'finish_reason':'stop'}]}).encode())
        if role!='janus' or not prompt.startswith(specialist.PREFIX):raise ValueError('Missing actual specialist selection')
        source=json.loads(prompt.split('SOURCE DATA: ',1)[1])
        answer=engine.generate(body['messages'],body['max_tokens'])
        pair=specialist.choice(answer,('en-fr','it-fr'))
        choice_options=json.loads(prompt.split('OPTIONS: ',1)[1].split('\nSOURCE DATA:',1)[0])
        if pair!='general' and pair not in [x['pair'] for x in choice_options]:raise ValueError('Model contradicted independent source-language evidence')
        print('CI_NATIVE_SPECIALIST_SELECTION '+json.dumps({'source_chars':len(source),'pair':pair,'raw_choice':answer if len(answer)<180 else '[oversize]'}),flush=True)
        if pair=='general':raise ValueError('Native model declined supported specialist')
        calls.append(dict(source=source,answer=answer,pair=pair,generation=engine.last_generation.copy()))
        return BytesIO(json.dumps({'model':MODEL_ID,'triad_role':role,'choices':[{'message':{'content':answer},'finish_reason':'stop'}]}).encode())
    actual_invoke=specialist.invoke
    def observe(pair,source):
        result=actual_invoke(pair,source);tools.append(result);return result
    client=LocalModelClient(root/'state'/'model.sqlite3',timeout=None,role='janus')
    with patch('deepthort_local.client.local_opener',return_value=SimpleNamespace(open=transport)),patch.object(specialist,'invoke',side_effect=observe):
        try:
            run_turn(db,client,'fixture',question,paths,lambda:len(tools)>=1,lambda _:None)
            raise ValueError('Cancellation did not interrupt report')
        except InterruptedError:pass
        if len(tools)!=1 or len(calls)!=1 or reviews or list((db.parent/'book-translation-drafts').glob('*.html')):
            raise ValueError('Interrupted translation published or duplicate execution')
        first_call=calls[0];first_tool=tools[0]
        client=LocalModelClient(root/'state'/'model.sqlite3',timeout=None,role='janus')
        run_turn(db,client,'fixture',question,paths,lambda:False,lambda _:None)
    reports=list((db.parent/'book-translation-drafts').glob('*.html'))
    if len(reports)!=1 or calls[0]!=first_call or tools[0]!=first_tool or sum(c['source']==first_call['source'] for c in calls)!=1 or sum(t['source_sha256']==first_tool['source_sha256'] for t in tools)!=1:
        raise ValueError('Completed fragment was not reused')
    raw=reports[0].read_bytes();expected=indexed_expected(library,'fixture',paths)
    try:
        checked=verify(root,raw,calls,tools,expected,reviews)
    except ValueError:
        # Only this fixed, owned CI fixture is printed on a failed check.
        # Never expose general application translation content or user files.
        print('CI_OWNED_TRANSLATION_DRAFTS '+json.dumps([
            {'fixture':row['name'],'offset':start,'draft':tool['draft']}
            for (row,start,end,source),tool in zip(expected,tools,strict=True)
            if row['name'] in SOURCES and isinstance(tool.get('draft'),str)
            and len(tool['draft'])<=2600],ensure_ascii=True),flush=True)
        print('CI_OWNED_POSTEDITS '+json.dumps(reviews,ensure_ascii=True),flush=True)
        raise
    (root/'report.html').write_bytes(raw)
    with out.open('x',encoding='utf8') as f:json.dump(dict(native_pid=os.getpid(),role='janus',revision=ALL_PROFILES['janus'][2],reviewer_revision=ALL_PROFILES['receptionist'][2],
        calls=calls,tools=tools,reviews=reviews,verified=checked,first_completed_fragment_reused=True),f)

def installed_acquisition_composer():
    """Actual installed Tk Send and capped child; synthetic dialog choices only."""
    from contextlib import ExitStack
    from time import monotonic,sleep
    import desktop_app
    from deepthort_local import translation_specialist_dialog as dialog
    from deepthort_local.memory_observer import MemoryObserver
    base=specialist.root_default()
    if any((base/p).exists() for p in ('en-fr','it-fr')):
        raise ValueError('Expected fresh specialist pack directories')
    actual=dialog.supervised
    decisions=[False,True,True,True];reviews=[];receipts=[];responses=[]
    def approve(title,text,**kwargs):
        if title!='Review local translation pack' or not decisions:raise RuntimeError('Unexpected approval')
        reviews.append({'accepted':decisions[0],'text':text})
        return decisions.pop(0)
    def observe(*args):
        try:result=actual(*args)
        except Exception as error:
            # Owned synthetic fixed-pack test: bounded known stage error only.
            detail=str(error)
            if not __import__('re').fullmatch(r'Approved installation failed at [a-z_]+ \(exit -?[0-9]+\)',detail):
                detail=type(error).__name__
            print('CI_PACK_ACQUISITION_FAILURE '+json.dumps({'pair':args[2],'detail':detail}),flush=True)
            raise
        receipts.append(result);return result
    with ExitStack() as stack:
        stack.enter_context(patch.object(MemoryObserver,'start_duty',lambda *a,**kw:None))
        for name in ('_refresh_inventory','_auto_start_if_installed','_start_sentinel','_start_approved_process_host',
                     '_scheduler','_automatic_tool_tick','_tool_probe_tick','_project_work_tick','_poll_server','_council_tick',
                     '_plain_model_status_tick','_process_snapshot','_refresh_janus_view'):
            stack.enter_context(patch.object(desktop_app.DeepThorTDesktop,name,lambda *a,**kw:None))
        stack.enter_context(patch.object(desktop_app.messagebox,'askyesno',approve))
        stack.enter_context(patch.object(dialog,'supervised',side_effect=observe))
        app=desktop_app.DeepThorTDesktop();stack.callback(app._quit)
        app.update();view=app._simple_view
        if not view.visible or not view.frame.winfo_ismapped():raise RuntimeError('Installed simple chat is not visible')
        unrelated=app.conversations.submit('separate-specialist-fixture','(general)','chat','Unrelated synthetic prompt')
        send=next(w for w in view.chat.composer.master.winfo_children() if w.winfo_class()=='Button' and w.cget('text')=='Send')
        callback_errors=[]
        app.report_callback_exception=lambda kind,error,trace:callback_errors.append(kind.__name__)
        for i,brief in enumerate(('Install an English-French translation pack','Install an English to French translation pack',
                                  'Install translation pack en-fr','Cobble, install an Italian-French translation pack')):
            view.chat.composer.insert('1.0',brief);send.invoke();app.update()
            end=monotonic()+40*60
            while app.installing and monotonic()<end:
                app.update();sleep(.1)
            if app.installing:
                if app.install_process:app.install_process.terminate()
                raise RuntimeError('Installed acquisition did not finish')
            app._handle_events();app.update()
            rows=[r for r in app.conversations.thread(app.current_chat) if r['prompt']==brief]
            if callback_errors or len(rows)!=1 or rows[0]['state']!='responded' or not rows[0]['response'] or rows[0]['response'] not in view.chat.transcript.get('1.0','end-1c'):
                raise RuntimeError('Pack result was not persisted and displayed')
            responses.append(rows[0]['response'])
            if i==0 and ((base/'en-fr').exists() or receipts or 'declined' not in responses[-1]):
                raise ValueError('Declined install mutated pack state')
        print('CI_PACK_ACQUISITION_SUMMARY '+json.dumps({
            'remaining_approvals':len(decisions),'decisions':[r['accepted'] for r in reviews],
            'pairs':[r['pair'] for r in receipts],'downloaded':[r['downloaded'] for r in receipts],
            'verified_responses':['Verified' in text for text in responses],
            'unrelated_state':app.conversations.get(unrelated)['state'],
            'jobs':len(app.jobs.items(app._project_key()))}),flush=True)
        if (decisions or len(receipts)!=3 or [r['pair'] for r in receipts]!=['en-fr','en-fr','it-fr']
                or [r['downloaded'] for r in receipts]!=[True,False,True] or any('Verified' not in text for text in responses[1:])
                or app.conversations.get(unrelated)['state']!='pending' or app.jobs.items(app._project_key())):
            raise ValueError('Installed pack approval, reuse, or queue isolation failed')
        if specialist.available_for_app('French')!=('en-fr','it-fr'):
            raise ValueError('Desktop runtime could not discover private translator')
    return {'decisions':[r['accepted'] for r in reviews],'pairs':[r['pair'] for r in receipts],
            'receipts':receipts,'responses':responses,'private_runtime_pairs':['en-fr','it-fr'],
            'declined_unmodified':True,'same_pack_reused':True,'unrelated_queue_untouched':True,
            'composer_results_persisted_and_painted':True,'live_accounts_used':False}


def exercise(record,proof):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local import triad_profiles
    verify_root_cap(include_cpu=True)
    acquisition=installed_acquisition_composer()
    with TemporaryDirectory(prefix='cobble-book-specialist-',dir=os.environ['RUNNER_TEMP']) as folder:
        work=Path(folder);root=work/'project';root.mkdir();out=work/'native.json'
        p=subprocess.run([str(runtime_path(ROOT)),'-I',__file__,'--child',str(root),str(out)],cwd=ROOT,
            stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8',errors='replace',timeout=7200)
        print(p.stdout[-16000:],flush=True)
        if p.returncode:raise RuntimeError('Native specialist book test failed')
        r=json.loads(out.read_text('utf8'))
        if r['role']!='janus' or r['revision']!=ALL_PROFILES['janus'][2] or r['reviewer_revision']!=ALL_PROFILES['receptionist'][2] or r['first_completed_fragment_reused'] is not True:
            raise ValueError('Native role or recovery mismatch')
        library=BookLibrary(root/'state'/'book.sqlite3')
        raw=(root/'report.html').read_bytes()
        checked=verify(root,raw,r['calls'],r['tools'],indexed_expected(library,'fixture',[str(root/name) for name in SOURCES]),r['reviews'])
        if checked!=r['verified']:raise ValueError('Independent installed evidence mismatch')
        with proof.with_name('Varied-native-book-specialist.html').open('xb') as f:f.write(raw)
        return dict(variant='winter-depot-archive-v1',platform='win32',scope='installed-native-book-specialist',source_commit=record['source_commit'],
            source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],native=r,verified=checked,acquisition=acquisition,
            production_specialist_tool_executed=True,production_broker_verified=False,whole_release_verified=False)

def main():
    if len(sys.argv)>1 and sys.argv[1]=='--child':
        child(Path(sys.argv[2]),Path(sys.argv[3]));return
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('proof',type=Path);p.add_argument('--capped',action='store_true');a=p.parse_args()
    record,build,proof=hosted_paths(ROOT,a.build,a.proof,env=os.environ,platform=sys.platform)
    log=proof.with_suffix('.diagnostics.log')
    if a.capped:
        import traceback
        with log.open('x',encoding='utf8',buffering=1) as f,redirect_stdout(f),redirect_stderr(f):
            try:
                result=exercise(record,proof)
                with proof.open('x',encoding='utf8') as o:json.dump(result,o,indent=2)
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
            f.seek(max(0,log.stat().st_size-16000));print(f.read().decode('utf8',errors='replace'),flush=True)
    raise SystemExit(code)
if __name__=='__main__':main()
