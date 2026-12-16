"""Hosted installed Gemma MIDI gate; private owner data is never used."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
from functools import partial
from tempfile import TemporaryDirectory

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


def native(record,proof):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT
    from deepthort_local.creative_profile import installed
    from deepthort_local.creative_core import create_midi
    verify_root_cap(include_cpu=True)
    if not installed(ROOT):
        raise RuntimeError('The exact pinned native Gemma checkpoint was not provisioned')
    with TemporaryDirectory(prefix='original-midi-chat-',dir=proof.parent) as temp:
        result=persisted_chat_probe(ROOT,temp,partial(create_midi,root=ROOT))
    result.update(platform='win32',source_commit=record['source_commit'],
                  setup_sha256=record['setup_sha256'],desktop_cpu_policy_percent=DESKTOP_CPU_PERCENT,
                  scope='installed-gemma-ordinary-midi-chat',through_desktop_chat_verified=False)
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
    if args.phase=='infer':
        return native(record,proof)
    if args.phase=='provision':
        from deepthort_local.triad_job import verify_root_cap
        from deepthort_local.triad_profiles import runtime_path
        verify_root_cap(include_cpu=True)
        for command in (
            [sys.executable,'-E',str(ROOT/'download_model.py'),'--runtime-only'],
            [sys.executable,'-E',str(ROOT/'download_creative.py')],
            [str(runtime_path(ROOT)),'-I',__file__,'--phase','infer',str(build),str(proof)],
        ):
            subprocess.run(command,cwd=ROOT,check=True)
        return
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
    raise SystemExit(run_capped(
        [sys.executable,'-E',__file__,'--phase','provision',str(build),str(proof)],
        cwd=str(ROOT),percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,
        free_reserve_percent=HIGH_RESERVE,fixed_ram_ceiling=True,
        policy_event=lambda message:print(message,flush=True)))


if __name__=='__main__':
    main()
