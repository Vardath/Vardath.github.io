"""Capped hosted wrapper for the owned offline WebView2 acceptance host."""
import argparse
import json
import os
from pathlib import Path
import re
import sys
import time

MAX_LOG=8192
FIELDS={'source_commit','runtime_version','observed_text','embedded_webview2',
        'owned_offline_fixture','separate_profile','personal_tabs_used',
        'from_cobble_chat','full_browser_feature_verified'}


def verified(data,commit):
    if (not isinstance(data,dict) or set(data)!=FIELDS or not re.fullmatch('[a-f0-9]{40}',commit)
            or data['source_commit']!=commit or not isinstance(data['runtime_version'],str)
            or not re.fullmatch(r'[0-9]+(?:\.[0-9]+){3}',data['runtime_version'])
            or data['observed_text']!='Preview length: 42 seconds'
            or any(data[key] is not True for key in ('embedded_webview2','owned_offline_fixture','separate_profile'))
            or any(data[key] is not False for key in ('personal_tabs_used','from_cobble_chat','full_browser_feature_verified'))):
        raise ValueError('Unexpected embedded smoke evidence')
    return data


def hosted_paths(env,platform,*,installed=False):
    if platform!='win32' or env.get('GITHUB_ACTIONS')!='true':
        raise ValueError('Only disposable hosted Windows is permitted')
    temp=Path(env['RUNNER_TEMP']).resolve(strict=True)
    if installed:
        from deepthort_local.source_security import linked
        root=Path(env['COBBLE_WEBVIEW_INSTALL']).absolute()
        if (root.parent!=temp or not re.fullmatch(r'cobble webview [0-9a-f]{32}',root.name)
                or root.resolve(strict=True)!=root or linked(root)):
            raise ValueError('Expected the disposable clean WebView install root')
        build=root/'runtime'/'cobble-webview'
        if build.resolve(strict=True)!=build or linked(build) or linked(build.parent):
            raise ValueError('Unexpected installed WebView runtime directory')
    else:
        build=temp/'cobble-webview-smoke-build'
    executable=build/'CobbleWebViewSmoke.exe'
    if (build.is_symlink() or executable.is_symlink() or not executable.is_file()
            or executable.resolve(strict=True).parent!=build):
        raise ValueError('Expected the exact hosted smoke executable')
    proof=temp/'Cobble-capped-WebView-proof.json'
    if proof.exists() or proof.is_symlink():
        raise ValueError('Expected a new proof destination')
    return temp,executable,proof


def run_child(temp,exe,proof):
    from deepthort_local.browser_devtools import disposable_browser_directory
    from deepthort_local.triad_job import child_server,verify_root_cap
    verify_root_cap(include_cpu=True)
    with disposable_browser_directory(prefix='cobble-webview-output-',dir=temp) as owned:
        output=Path(owned)/'stdout'
        with child_server([str(exe)],Path(owned),output) as (pid,alive):
            if not alive.member(pid):
                raise RuntimeError('WebView host is outside the supervised job')
            deadline=time.monotonic()+65
            while alive():
                if time.monotonic()>=deadline or (output.exists() and output.stat().st_size>MAX_LOG):
                    raise RuntimeError('WebView smoke exceeded its inspection bound')
                time.sleep(.15)
            with output.open('rb') as stream:
                log=stream.read(MAX_LOG+1)
            if len(log)>MAX_LOG or alive.code()!=0:
                raise RuntimeError('Supervised WebView did not finish its owned fixture')
            data=verified(json.loads(log.decode('utf-8-sig')),os.environ['GITHUB_SHA'])
    if Path(owned).exists():
        raise RuntimeError('Hosted WebView profile cleanup did not complete')
    data.update(supervised=True,separate_profile_cleaned=True)
    with proof.open('x',encoding='utf-8') as stream:
        json.dump(data,stream)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--capped',action='store_true')
    parser.add_argument('--installed',action='store_true')
    args=parser.parse_args()
    temp,exe,proof=hosted_paths(os.environ,sys.platform,installed=args.installed)
    if args.capped:
        run_child(temp,exe,proof)
        return 0
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
    result=run_capped([sys.executable,'-E',__file__,'--capped']+(['--installed'] if args.installed else []),
        cwd=str(Path(__file__).resolve().parent),percent=DESKTOP_CPU_PERCENT,
        ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,fixed_ram_ceiling=True,
        policy_event=lambda line:print(line,flush=True))
    return result


if __name__=='__main__':
    raise SystemExit(main())
