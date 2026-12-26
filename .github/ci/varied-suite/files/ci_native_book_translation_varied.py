"""Held hosted smoke gate for installed Cobble with real capped model inference.

Only the fixture chooser and local transport boundary are substituted. The
OpenVINO model, installed controller, book index and report renderer are real.
This is not a test of production broker connectivity or full-book quality.
"""
import argparse
from contextlib import ExitStack, redirect_stderr, redirect_stdout
from io import BytesIO
import json
import os
from pathlib import Path
import sys
import re
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
from unittest.mock import patch

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from ci_book_translation_evidence_varied import CASES, VARIED_CASES, OUTSIDE_FIXTURE, verify
from ci_native_gemma_midi import hosted_paths

PROMPT='Translate the attached books into French'


def ensure_fixture_chat(app,frame):
    # A fresh simplified workspace deliberately opens with no chat. Use
    # the real New chat control before seeding the unselected fixture.
    if app.current_chat is None:
        pending=[frame]
        matches=[]
        while pending:
            widget=pending.pop()
            if widget.winfo_class() in ('Button','TButton') and widget.cget('text')=='New chat':
                matches.append(widget)
            pending.extend(widget.winfo_children())
        if len(matches)!=1:
            raise RuntimeError('Cannot find the installed New chat control')
        matches[0].invoke()
        app.update()
    if not isinstance(app.current_chat,str) or not app.current_chat:
        raise RuntimeError('The installed New chat control did not create a chat')
    return app.current_chat


def composer_probe(work, transport, *, cases, prompt):
    import desktop_app
    from deepthort_local.book_library import BookLibrary
    from deepthort_local.conversation_workflow import ConversationStore
    from deepthort_local.memory_observer import MemoryObserver

    state=desktop_app.STATE.resolve()
    if state != ROOT/'state' or any(
        (state/name).exists() for name in ('book-library.sqlite3','book-translation-drafts')
    ):
        raise RuntimeError('Need a clean hosted app with no existing book data')
    paths=[]
    for case in cases:
        file=(work/case.filename).resolve()
        file.write_bytes(case.source.encode('utf-8'))
        paths.append(str(file))
    unrelated=work/'Unselected.txt'
    unrelated.write_bytes(OUTSIDE_FIXTURE.encode('utf-8'))
    with ExitStack() as stack:
        stack.enter_context(patch.object(MemoryObserver,'start_duty',lambda *a,**kw:None))
        for name in ('_refresh_inventory','_auto_start_if_installed','_start_sentinel','_start_approved_process_host',
                     '_scheduler','_automatic_tool_tick','_tool_probe_tick','_project_work_tick','_poll_server',
                     '_council_tick','_plain_model_status_tick','_process_snapshot','_refresh_janus_view'):
            stack.enter_context(patch.object(desktop_app.DeepThorTDesktop,name,lambda *a,**kw:None))
        stack.enter_context(patch.object(desktop_app.filedialog,'askopenfilenames',return_value=tuple(paths)))
        stack.enter_context(patch('deepthort_local.client.local_opener',
                                  return_value=SimpleNamespace(open=transport)))
        errors=[]
        app=desktop_app.DeepThorTDesktop()
        stack.callback(app._quit)
        app.report_callback_exception=lambda kind,*_:errors.append(kind.__name__)
        app.update()
        view=app._simple_view
        if not view.visible or not view.frame.winfo_ismapped():
            raise RuntimeError('Installed chat is not visible')
        app.node=SimpleNamespace(poll=lambda:None,terminate=lambda:None)
        app.node_ready=True
        chat=ensure_fixture_chat(app,view.frame)
        BookLibrary(state/'book-library.sqlite3').ingest(chat,unrelated)
        separate=app.conversations.submit('separate-translation-fixture','(general)','chat','What is a glossary?')
        app._add_attachments()  # Real validated attach handler, fixture dialog only.
        if app.attachments != paths:
            raise RuntimeError('The desktop did not attach the requested synthetic editions')
        view.chat.composer.insert('1.0',prompt)
        send=next(w for w in view.chat.composer.master.winfo_children()
                  if w.winfo_class()=='Button' and w.cget('text')=='Send')
        send.invoke()
        rows=[r for r in app.conversations.thread(app.current_chat) if r['prompt']==prompt]
        if errors or len(rows)!=1 or rows[0]['state']!='pending':
            raise RuntimeError('Installed Send did not queue exactly one synthetic translation')
        start=rows[0]
        ident=start['id']
        app._execute_conversation(start)
        deadline=time.monotonic()+45*60
        while time.monotonic()<deadline:
            app.update()
            current=app.conversations.get(ident)
            if current and current['state'] not in ('pending','running'):
                break
            time.sleep(.08)
        app.update()
        store=ConversationStore(app.conversations.path)
        turn=store.get(ident)
        reports=list((state/'book-translation-drafts').glob('*.html'))
        attachments=json.loads(turn.get('attachments') or '[]')
        text=turn.get('response') or ''
        if (errors or turn['state']!='responded' or turn['prompt']!=prompt or attachments!=paths
                or len(reports)!=1 or str(reports[0]) not in text
                or text not in view.chat.transcript.get('1.0','end-1c')
                or app.jobs.items(app._project_key()) or store.get(separate)['state']!='pending'):
            raise RuntimeError('Installed GUI failed to retain and paint the scoped translation result')
        return verify(reports[0],work,cases=cases)


def native(build,proof,variant=False):
    cases=VARIED_CASES if variant else CASES
    target="Spanish" if variant else "French"
    request="Please translate the attached books into Spanish" if variant else PROMPT
    if not re.fullmatch(r'[0-9a-f]{40}',str(build.get('source_tree',''))):
        raise ValueError("Need an exact installed source tree")
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import ALL_PROFILES, MODEL_ID, smoke_verified
    from triad_openvino_worker import Engine
    verify_root_cap(include_cpu=True)
    if not smoke_verified('janus',ROOT):
        raise RuntimeError('The exact installed planner checkpoint must be provisioned first')
    engine=None
    observed=[]
    selected={}
    from deepthort_local.book_translation import NAME_PREFIX,TRANSLATION_PREFIX,name_candidates
    from deepthort_local.structured_source import strict_json
    def transport(request,timeout):
        nonlocal engine
        body=json.loads(request.data)
        if (body.get('triad_role')!='janus' or body.get('model')!=MODEL_ID
                or len(body.get('messages',[]))!=2):
            raise ValueError('Unexpected route or context for the held translation case')
        prompt=body['messages'][-1]['content']
        if prompt.startswith(NAME_PREFIX):
            if body.get('max_tokens')!=192:raise ValueError('Wrong name-selection budget')
            evidence=json.loads(prompt.split('\nNAME INPUT:\n',1)[1])
            source=evidence.get('source')
            if source not in {case.source for case in cases} or evidence.get('candidates')!=name_candidates(source):
                raise ValueError('Unexpected exact selected source/candidates')
            if source in selected:raise ValueError('Repeated native name selection')
            if engine is None:engine=Engine('janus')
            answer=engine.generate(body['messages'],body['max_tokens'])
            value=strict_json(answer)
            names=value.get('names')
            if not isinstance(names,list) or any(name not in evidence['candidates'] for name in names):
                raise ValueError('Native model did not return bounded source name choices')
            selected[source]=names
        elif prompt.startswith(TRANSLATION_PREFIX):
            if body.get('max_tokens')!=900:raise ValueError('Wrong translation budget')
            packet=prompt.split('\nTRANSLATION INPUT:\n',1)[1]
            evidence=json.loads(packet.split('\nCheck the required',1)[0])
            source=evidence.get('source')
            names=selected.get(source)
            if (evidence.get('target')!=target or names is None or
                    (json.dumps(names,ensure_ascii=False) not in prompt and
                    (('not a word to translate: ' if len(names)==1 else 'not words to translate: ')+', '.join(names)+'.') not in prompt)):
                raise ValueError('The model should translate the exact selected source with actual protected-name choices')
            answer=engine.generate(body['messages'],body['max_tokens'])
            observed.append(source)
        else:raise ValueError('Unexpected translation tool route')
        return BytesIO(json.dumps({'model':MODEL_ID,'triad_role':'janus',
                                   'choices':[{'message':{'content':answer},'finish_reason':'stop'}]}
                                  ).encode('utf-8'))
    with TemporaryDirectory(dir=os.environ['RUNNER_TEMP'],prefix='cobble-translation-') as work:
        result=composer_probe(Path(work),transport,cases=cases,prompt=request)
    expected={cases[0].source:['Nora' if variant else 'Mira'],cases[1].source:['Leo' if variant else 'Lea']}
    if (selected!=expected or set(observed)!=set(expected) or not 2<=len(observed)<=4):
        raise RuntimeError('Both exact synthetic passages and names must have reached native inference')
    result.update(platform='win32',scope='installed-short-book-translation',
                  source_commit=build['source_commit'],source_tree=build['source_tree'],
                  setup_sha256=build['setup_sha256'],native_generation_calls=len(observed)+len(selected),
                  native_name_selection_calls=len(selected),native_translation_calls=len(observed),
                  protected_names_verified=True,fixture_profile="varied" if variant else "baseline",target_language=target,
                  model_revision=ALL_PROFILES['janus'][2],
                  installed_desktop_verified=True,production_broker_verified=False,
                  whole_release_verified=False)
    with proof.open('x',encoding='utf-8') as handle:
        json.dump(result,handle,indent=2)


def main():
    p=argparse.ArgumentParser()
    p.add_argument('build',type=Path)
    p.add_argument('proof',type=Path)
    p.add_argument('--infer',action='store_true')
    p.add_argument('--variant',action='store_true')
    args=p.parse_args()
    record,build,proof=hosted_paths(ROOT,args.build,args.proof,env=os.environ,platform=sys.platform)
    if args.infer:
        with proof.with_suffix('.diagnostics.log').open('x',encoding='utf-8',buffering=1) as log:
            with redirect_stdout(log), redirect_stderr(log):
                try:
                    native(record,proof,args.variant)
                except Exception:
                    import traceback
                    traceback.print_exc(file=log)
                    raise
    else:
        from deepthort_local.triad_profiles import runtime_path
        from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
        from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
        runtime=runtime_path(ROOT)
        if not runtime.is_file():
            raise RuntimeError('Run native runtime and planner provisioning first')
        code=run_capped([str(runtime),'-I',__file__,'--infer',str(build),str(proof)]+(['--variant'] if args.variant else []),cwd=str(ROOT),
                        percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,
                        free_reserve_percent=HIGH_RESERVE,fixed_ram_ceiling=True,
                        policy_event=lambda message:print(message,flush=True))
        log=proof.with_suffix('.diagnostics.log')
        if code and log.is_file():
            print(log.read_text(encoding='utf-8',errors='replace')[-8000:],flush=True)
        raise SystemExit(code)


if __name__=='__main__':
    main()

