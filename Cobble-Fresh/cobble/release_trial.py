"""Explicit review and activation of trusted releases in a separate portable trial."""
from pathlib import Path
from zipfile import BadZipFile
import json
import os
import subprocess
import sys
from tempfile import TemporaryDirectory

from .release_deploy import HASH, active_trial, deploy, read_bundle, rollback


def staged_status(launcher, stage):
    # The approved publisher can run arbitrary Python code. This is disposable
    # application state, not a security sandbox or a verifier for untrusted code.
    state=stage/'candidate.sqlite'
    result=subprocess.run(
        [sys.executable, '-I', str(launcher), '--state', str(state), '--ask', 'Status?'],
        cwd=stage, text=True, encoding='utf-8', capture_output=True, timeout=60,
        env={key:value for key,value in os.environ.items()
             if key.upper() in {'SYSTEMROOT','SYSTEMDRIVE','WINDIR','PATH','TEMP','TMP','LANG','LC_ALL'}})
    if result.returncode:
        raise ValueError('The staged Cobble did not start and answer the verification question')
    response=json.loads(result.stdout)
    if (not state.is_file() or type(response) is not dict or
            'no recorded work' not in str(response.get('response','')).casefold()):
        raise ValueError('The staged Cobble did not answer from its fresh local state')


def trial_root(path):
    requested=Path(path).absolute()
    # Windows TEMP can use a DOS short-name alias. Normalize the existing parent
    # before we check the final leaf or test whether this is inside a live install.
    parent=requested.parent.resolve(strict=True)
    supplied=parent/requested.name
    if (not requested.name or requested.name in {'.','..'} or not parent.is_dir() or
            supplied.is_symlink() or supplied.resolve()!=supplied):
        raise ValueError('Use a direct new trial folder path with an existing parent')
    if any((parent/'Launch-Cobble.cmd').exists() or
           (parent/'cobble-install.json').exists() for parent in supplied.parents):
        raise ValueError('A trial must be outside any existing Cobble installation')
    if ((supplied/'Launch-Cobble.cmd').exists() or
            (supplied/'Cobble.pyz').exists() or (supplied/'state.sqlite').exists()):
        raise ValueError('Refusing to use a live Cobble folder as a trial')
    return supplied


def cli(argv):
    import argparse

    parser=argparse.ArgumentParser(prog='Cobble --release-trial')
    actions=parser.add_subparsers(dest='action',required=True)
    review=actions.add_parser('review',help='Read a trusted bundle manifest without executing it')
    prepare=actions.add_parser('prepare-source',help='Package a trusted local checkout without running it')
    prepare.add_argument('--source',required=True,type=Path)
    prepare.add_argument('--output',required=True,type=Path)
    prepare.add_argument('--version',required=True)
    install=actions.add_parser('install',help='Smoke-test and activate the owner-approved bundle in a trial')
    launch=actions.add_parser('open',help='Open the active verified trial, not your regular Cobble install')
    launch.add_argument('--trial-folder',required=True,type=Path)
    checks=launch.add_mutually_exclusive_group()
    checks.add_argument('--status',action='store_true',help='Ask the active trial for status without opening its window')
    checks.add_argument('--window-check',action='store_true',help='Open and close the active trial in disposable state')
    previous=actions.add_parser('rollback',help='Return a trial to the previously smoke-tested version')
    for command in (review,install):
        command.add_argument('bundle',type=Path)
        command.add_argument('--sha256',required=True,help='Expected SHA-256 from the trusted publisher')
    install.add_argument('--trial-folder',required=True,type=Path)
    install.add_argument('--approve-sha256',required=True,
                         help='Repeat the reviewed, trusted publisher SHA-256 to approve execution')
    previous.add_argument('--trial-folder',required=True,type=Path)
    previous.add_argument('--approve-rollback',required=True,action='store_true')
    args=parser.parse_args(argv)
    try:
        if args.action=='prepare-source':
            from .source_trial import prepare_checkout
            baseline=Path(__file__).parents[1]
            if not baseline.is_file() or baseline.suffix.lower()!='.pyz':
                raise ValueError('Launch the installed or packaged Cobble to prepare a source trial')
            result=prepare_checkout(args.source,baseline,args.output,args.version)
        elif args.action=='review':
            manifest,_=read_bundle(args.bundle,args.sha256)
            result={'version':manifest['version'],'archive_sha256':args.sha256,
                    'launcher_sha256':manifest['members'][manifest['launcher']],
                    'members':manifest['members'],'candidate_executed':False}
        elif args.action=='install':
            if not HASH.fullmatch(args.sha256) or args.approve_sha256!=args.sha256:
                raise ValueError('Approval must match the exact reviewed SHA-256')
            result=deploy(args.bundle,args.sha256,trial_root(args.trial_folder),staged_status)
        elif args.action=='open':
            launcher,state=active_trial(trial_root(args.trial_folder))
            command=[sys.executable,'-I',str(launcher),'--state']
            if args.window_check:
                with TemporaryDirectory(prefix='cobble-trial-window-') as temp:
                    command.extend((str(Path(temp)/'window-test.sqlite'),'--gui-smoke'))
                    return subprocess.run(command,cwd=temp,timeout=60).returncode
            command.append(str(state))
            if args.status:
                command.extend(('--ask','Status?'))
            return subprocess.run(command,cwd=state.parent,timeout=60 if args.status else None).returncode
        else:
            result=rollback(trial_root(args.trial_folder),staged_status)
    except (ValueError,OSError,SyntaxError,BadZipFile,subprocess.SubprocessError) as error:
        parser.exit(1,f'Cobble did not switch the trial: {error}\n')
    print(json.dumps(result))
    return 0
