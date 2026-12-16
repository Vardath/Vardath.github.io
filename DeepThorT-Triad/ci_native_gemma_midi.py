"""Hosted installed Gemma MIDI gate; private owner data is never used."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))

from ci_gemma_midi_evidence import BRIEF,SCOPE,verify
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


def native(record,proof):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT
    from deepthort_local.creative_profile import installed
    from deepthort_local.creative_core import create_midi
    verify_root_cap(include_cpu=True)
    if not installed(ROOT):
        raise RuntimeError('The exact pinned native Gemma checkpoint was not provisioned')
    folder,receipt=create_midi(requester='acceptance',scope=SCOPE,brief=BRIEF,root=ROOT)
    result=verify(folder,receipt)
    result.update(platform='win32',source_commit=record['source_commit'],
                  setup_sha256=record['setup_sha256'],desktop_cpu_policy_percent=DESKTOP_CPU_PERCENT,
                  scope=SCOPE,through_desktop_chat_verified=False)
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
