"""Hosted installed Gemma MIDI gate; private owner data is never used."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from contextlib import ExitStack

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))

from ci_gemma_midi_evidence import BRIEF,verify
from ci_native_role_library import verify_receipt


def hosted_paths(root, build, proof, *, env, platform):
    if platform!='win32' or env.get('GITHUB_ACTIONS')!='true':
        raise RuntimeError('Use only with a disposable hosted Windows installation')
    work=Path(env['RUNNER_TEMP']).resolve(strict=True)
    build=build.resolve(strict=True)
    proof=proof.resolve()
    if (not Path(root).resolve().is_relative_to(work)
            or not build.is_relative_to(work) or not proof.is_relative_to(work)
            or not proof.parent.is_dir() or proof.exists()):
        raise ValueError('The exact installed root, build receipt and new proof must be in runner temp')
    record=verify_receipt(build)
    if record['source_commit']!=env.get('GITHUB_SHA'):
        raise ValueError('The build does not match the hosted checkout')
    return record,build,proof



CHAT_BRIEF=BRIEF.replace('60, 62, 64, 65','60, 62, 64, and 65')


def persisted_chat_probe(root, workspace, compose):
    from deepthort_local.conversation_workflow import ConversationStore
    from deepthort_local.team_delegation import TeamDelegationStore
    from deepthort_local.delegation import run_midi_turn,scope
    path=Path(workspace)/'conversation-proof.sqlite3'
    chats=ConversationStore(path)
    store=TeamDelegationStore(path,Path(root)/'state'/'creative-tasks')
    ident=chats.submit('audio-fixture','(general)','chat',CHAT_BRIEF)
    separate=chats.submit('separate-fixture','(general)','chat','Explain tempo in plain English.')
    candidate=store.next_candidate()
    other=store.next_foreground()
    if (not candidate or candidate['id']!=ident or candidate['prompt']!=CHAT_BRIEF
            or not other or other['id']!=separate or not store.start(ident)):
        raise RuntimeError('Exact ordinary prompt did not enter the original multimedia lane')
    bound=scope(chats.get(ident),1)
    folder,receipt,answer=run_midi_turn(store,ident,compose,
        lambda:not store.current(ident),lambda message:print(message,flush=True))
    result=verify(folder,receipt,scope=bound,brief=CHAT_BRIEF)
    reopened=ConversationStore(path)
    turn=reopened.get(ident)
    other_turn=reopened.get(separate)
    stages=store.summary(ident)
    if (turn['state']!='responded' or turn['response']!=answer or turn['prompt']!=CHAT_BRIEF
            or 'score.mid' not in answer or other_turn['state']!='pending'
            or stages['state']!='complete' or stages['attempt']!=1
            or {(s['role'],s['state']) for s in stages['stages']}
                !={('multimedia','complete'),('host','complete')}):
        raise RuntimeError('Verified score and separate chat did not persist correctly')
    result.update(through_conversation_store_verified=True,
                  exact_brief_preserved=True, separate_chat_left_pending=True)
    return result


def native_stage_evidence(staging,turn):
    """Only fixed markers and coarse error classes, no prompt, URL or raw log."""
    markers=('request.json','worker.log','worker-ready.json','admitted.flag',
             'native-result.json','score.mid','receipt.json','failure.json')
    folders=sorted(p for p in staging.glob('media-*') if p.is_dir() and not p.is_symlink())[:4]
    evidence=[]
    for folder in folders:
        observed={k:(folder/k).is_file() for k in markers}
        failure=folder/'failure.json'
        if observed['failure.json'] and not failure.is_symlink() and failure.stat().st_size<512:
            try:
                kind=json.loads(failure.read_text(encoding='utf-8')).get('error_type')
                if isinstance(kind,str) and kind.isascii() and kind.isidentifier() and len(kind)<45:
                    observed['error_class']=kind
            except (OSError,AttributeError,ValueError):
                pass
        evidence.append(observed)
    detail=(turn.get('detail') or '').casefold()[:400]
    categories=('creative memory','job object','headroom','checkpoint','runtime','membership',
                'not verified','native fourth worker failed','cancelled','native fourth-core result',
                'artifact','score','json','not serializable','no window','access is denied',
                'not found','importerror','modulenotfounderror','permissionerror')
    matches=[prefix for prefix in categories if prefix in detail]
    known_code=None
    for code in (2,3,5,32,87,126,127,193,206,740,995,1114,1455):
        if f'winerror {code}]' in detail:
            known_code=code
    return {'files':evidence,'reason_categories':matches,'windows_error':known_code}


def installed_composer_probe(progress):
    """Click the installed Tk composer while executing the real capped worker."""
    from time import monotonic,sleep
    from types import SimpleNamespace
    from unittest.mock import patch

    import desktop_app
    from deepthort_local.conversation_workflow import ConversationStore
    from deepthort_local.delegation import scope
    from deepthort_local.memory_observer import MemoryObserver
    # The installed worker rejects creative staging outside this exact root.
    # This clean hosted install has no user data; do not relocate production state.
    state=ROOT/'state'
    staging=state/'creative-tasks'
    if (state.is_symlink() or staging.is_symlink()
            or (staging.exists() and any(staging.iterdir()))):
        raise RuntimeError('Expected empty owned creative staging before the composer probe')
    progress('constructing installed Tk')
    with ExitStack() as stack:
        stack.enter_context(patch.object(MemoryObserver,'start_duty',lambda *a,**kw:None))
        for name in ('_refresh_inventory','_auto_start_if_installed','_start_sentinel','_start_approved_process_host',
                     '_scheduler','_automatic_tool_tick','_tool_probe_tick','_project_work_tick',
                     '_poll_server','_council_tick','_plain_model_status_tick','_process_snapshot','_refresh_janus_view'):
            stack.enter_context(patch.object(desktop_app.DeepThorTDesktop,name,lambda *a,**kw:None))
        def unexpected_dialog(*args,**kwargs):
            raise RuntimeError('Unexpected modal dialog in installed composer smoke test')
        for name in ('showerror','showwarning','showinfo','askyesno','askokcancel','askquestion'):
            stack.enter_context(patch.object(desktop_app.messagebox,name,unexpected_dialog))
        app=desktop_app.DeepThorTDesktop()
        stack.callback(app._quit)
        app.update()
        view=app._simple_view
        if not view.visible or not view.frame.winfo_ismapped():
            raise RuntimeError('Installed simple chat is not visible')
        # The test exercises Gemma in isolation, not a second live role.
        app.node=SimpleNamespace(poll=lambda:None,terminate=lambda:None)
        app.node_ready=True
        separate=app.conversations.submit('separate-fixture','(general)','chat','Explain tempo in plain English.')
        view.chat.composer.insert('1.0',CHAT_BRIEF)
        controls=view.chat.composer.master.winfo_children()
        send=next(w for w in controls if w.winfo_class()=='Button' and w.cget('text')=='Send')
        failures=[]
        def callback_error(kind,error,trace):
            failures.append(kind.__name__)
        app.report_callback_exception=callback_error
        send.invoke()
        if failures:
            raise RuntimeError('Composer callback raised: '+failures[0])
        app.update()
        rows=[row for row in app.conversations.thread(app.current_chat) if row['prompt']==CHAT_BRIEF]
        if len(rows)!=1 or rows[0]['state']!='pending':
            raise RuntimeError('Installed Send did not preserve the exact music request')
        turn=rows[0]
        ident=turn['id']
        progress('exact composer request saved; starting creative lane')
        app._creative_lane_tick()
        worker=app._creative_lane_thread
        if worker is None:
            raise RuntimeError('Installed composer did not start the multimedia lane')
        end=monotonic()+45*60
        while worker.is_alive() and monotonic()<end:
            app.update()
            sleep(.08)
        if worker.is_alive():
            app._creative_lane_stop.set()
            worker.join(8)
            raise RuntimeError('Installed multimedia gate exceeded its test window')
        progress('creative lane returned; checking transcript and receipt')
        app._handle_events()
        app.update()
        if failures:
            raise RuntimeError('Composer callback raised: '+failures[0])
        chat=ConversationStore(app.conversations.path)
        saved=chat.get(ident)
        other=chat.get(separate)
        summary=app.delegations.summary(ident)
        checks={
            'responded':saved['state']=='responded',
            'exact_prompt':saved['prompt']==CHAT_BRIEF,
            'has_reply':bool(saved['response']),
            'other_pending':bool(other) and other['state']=='pending',
            'batch_complete':bool(summary) and summary['state']=='complete',
            'first_attempt':bool(summary) and summary['attempt']==1,
            'stages_complete':bool(summary) and {(item['role'],item['state']) for item in summary['stages']}
                =={('multimedia','complete'),('host','complete')},
            'score_in_reply':'score.mid' in (saved['response'] or ''),
            'reply_painted':bool(saved['response']) and saved['response'] in view.chat.transcript.get('1.0','end-1c'),
            'composer_cleared':not view.chat.composer.get('1.0','end-1c'),
            'no_general_build':not app.jobs.items(app._project_key()),
        }
        progress('composer checks '+json.dumps(checks,sort_keys=True))
        if not all(checks.values()):
            progress('native stage evidence '+json.dumps(native_stage_evidence(staging,saved),sort_keys=True))
            raise RuntimeError('Installed window did not display the verified persisted music result')
        receipts=list(staging.glob('media-*/receipt.json'))
        if len(receipts)!=1:
            raise RuntimeError('Expected exactly one staged native music receipt')
        receipt=json.loads(receipts[0].read_text(encoding='utf-8'))
        result=verify(receipts[0].parent,receipt,scope=scope(turn,1),brief=CHAT_BRIEF)
        result.update(through_conversation_store_verified=True,exact_brief_preserved=True,
                      separate_chat_left_pending=True,through_desktop_chat_verified=True,
                      secondary_live_role_verified=False)
        return result


def native(record,proof,progress):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT
    from deepthort_local.creative_profile import installed
    verify_root_cap(include_cpu=True)
    if not installed(ROOT):
        raise RuntimeError('The exact pinned native Gemma checkpoint was not provisioned')
    result=installed_composer_probe(progress)
    result.update(platform='win32',source_commit=record['source_commit'],
                  setup_sha256=record['setup_sha256'],desktop_cpu_policy_percent=DESKTOP_CPU_PERCENT,
                  scope='installed-gemma-native-composer-midi')
    with proof.open('x',encoding='utf-8') as file:
        json.dump(result,file,indent=2)
    print(json.dumps(result),flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('build',type=Path)
    parser.add_argument('proof',type=Path)
    parser.add_argument('--phase',choices=('launch','provision','infer'),default='launch')
    args=parser.parse_args()
    record,build,proof=hosted_paths(ROOT,args.build,args.proof,env=os.environ,platform=sys.platform)
    phases=proof.with_name('Native-Gemma-progress.log')
    def progress(message):
        with phases.open('a',encoding='utf-8') as out:
            out.write(message+'\n')
    if args.phase=='infer':
        progress('starting installed model and window checks')
        try:
            return native(record,proof,progress)
        except Exception as exc:
            progress('installed composer failed: '+type(exc).__name__)
            raise
    if args.phase=='provision':
        from deepthort_local.triad_job import verify_root_cap
        verify_root_cap(include_cpu=True)
        for label,command in (
            ('native runtime',[sys.executable,'-E',str(ROOT/'download_model.py'),'--runtime-only']),
            ('pinned Gemma model',[sys.executable,'-E',str(ROOT/'download_creative.py')]),
            ('installed composer',[sys.executable,'-E',__file__,'--phase','infer',str(build),str(proof)]),
        ):
            progress(label+' started')
            try:
                subprocess.run(command,cwd=ROOT,check=True)
            except subprocess.CalledProcessError as exc:
                progress(label+' exit '+str(exc.returncode))
                raise
            progress(label+' finished')
        return
    if phases.exists() or phases.is_symlink():
        raise RuntimeError('Expected a new hosted phase log')
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
    raise SystemExit(run_capped(
        [sys.executable,'-E',__file__,'--phase','provision',str(build),str(proof)],
        cwd=str(ROOT),percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,
        free_reserve_percent=HIGH_RESERVE,fixed_ram_ceiling=True,
        policy_event=lambda message:print(message,flush=True)))


if __name__=='__main__':
    main()
