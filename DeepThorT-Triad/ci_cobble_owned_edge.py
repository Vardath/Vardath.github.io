"""Hosted-only baseline: render one built-in offline page in real Edge."""
import argparse
import json
import os
from pathlib import Path
import secrets
import sys
import time

from ci_cobble_render_fixture import MAX_HTML,fixture,verify_rendered_document


def hosted_output(path,env,platform):
    if platform!='win32' or env.get('GITHUB_ACTIONS')!='true':
        raise ValueError('Disposable hosted Windows required')
    base=Path(env['RUNNER_TEMP']).resolve(strict=True)
    path=path.absolute()
    parent=path.parent.resolve(strict=True)
    if parent!=base or path.name!='Cobble-owned-Edge-proof.json' or path.exists() or path.is_symlink():
        raise ValueError('New evidence file under runner temporary root required')
    return parent/path.name


def fixture_command(exe,profile,page):
    from deepthort_local.browser_devtools import command
    return [arg for arg in command(exe,profile)[:-1] if not arg.startswith('--remote-debugging-')]+[
        '--dump-dom',page.as_uri()]


def render(proof):
    from deepthort_local.action_guards import verify_guards
    from deepthort_local.browser_devtools import disposable_browser_directory,runtime
    from deepthort_local.triad_job import child_server,verify_root_cap

    verify_root_cap(include_cpu=True)
    guard=runtime(Path(__file__).resolve().parent,{'browser':'edge'})
    with disposable_browser_directory(prefix='cobble-offline-edge-',dir=proof.parent) as tmp:
        stage=Path(tmp)
        profile=stage/'profile'
        profile.mkdir()
        page=stage/'owned-fixture.html'
        page.write_text(fixture(secrets.token_hex(20)),encoding='utf-8')
        log=stage/'rendered.txt'
        verify_guards([guard])
        with child_server(fixture_command(guard['path'],profile,page),stage,log) as (pid,alive):
            deadline=time.monotonic()+45
            while alive():
                if time.monotonic()>=deadline or (log.exists() and log.stat().st_size>MAX_HTML):
                    raise RuntimeError('Offline Edge exceeded test limits')
                time.sleep(.15)
            if alive.code()!=0:
                raise RuntimeError('Offline Edge did not finish rendering')
            with log.open('rb') as stream:
                raw=stream.read(MAX_HTML+1)
            if len(raw)>MAX_HTML:
                raise RuntimeError('Offline Edge output exceeded test limit')
            document=raw.decode('utf-8',errors='strict')
            if '<html' not in document or '</html>' not in document:
                raise RuntimeError('Edge did not return a complete rendered document')
            start=document.index('<html')
            end=document.rindex('</html>')+len('</html>')
            observed=verify_rendered_document(document[start:end])
    result=dict(platform='win32',source_commit=os.environ['GITHUB_SHA'],browser='Microsoft Edge',
         observed_text=observed,owned_offline_fixture=True,disposable_profile_cleaned=True,
         external_accounts_used=False,from_cobble_chat=False,embedded_webview2=False,
         full_browser_feature_verified=False)
    with proof.open('x',encoding='utf-8') as f:
        json.dump(result,f,indent=2)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('proof',type=Path)
    parser.add_argument('--capped',action='store_true')
    args=parser.parse_args()
    proof=hosted_output(args.proof,os.environ,sys.platform)
    if args.capped:
        render(proof)
    else:
        from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
        from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
        return run_capped([sys.executable,'-E',__file__,str(proof),'--capped'],
            cwd=str(Path(__file__).resolve().parent),percent=DESKTOP_CPU_PERCENT,
            ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,fixed_ram_ceiling=True,
            policy_event=lambda line:print(line,flush=True))
    return 0


if __name__=='__main__':
    raise SystemExit(main())
