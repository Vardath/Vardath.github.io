"""Hosted-only baseline: render one built-in offline page in real Edge."""
import argparse
import json
import os
from pathlib import Path
import sys

from deepthort_local.owned_browser_preview import fixture_command,render as render_preview


def hosted_output(path,env,platform):
    if platform!='win32' or env.get('GITHUB_ACTIONS')!='true':
        raise ValueError('Disposable hosted Windows required')
    base=Path(env['RUNNER_TEMP']).resolve(strict=True)
    path=path.absolute()
    parent=path.parent.resolve(strict=True)
    if parent!=base or path.name!='Cobble-owned-Edge-proof.json' or path.exists() or path.is_symlink():
        raise ValueError('New evidence file under runner temporary root required')
    return parent/path.name


def render(proof):
    from deepthort_local.browser_devtools import disposable_browser_directory
    root=Path(__file__).resolve().parent
    with disposable_browser_directory(prefix='cobble-browser-state-',dir=root) as workspace:
        observed=render_preview(root,workspace)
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
