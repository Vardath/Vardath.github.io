"""Explicit review and activation of trusted releases in a separate portable trial."""
from pathlib import Path
from zipfile import BadZipFile
import json
import os
import subprocess
import sys

from .release_deploy import HASH, deploy, read_bundle, rollback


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
    supplied=Path(path).absolute()
    if supplied.resolve()!=supplied or not supplied.parent.is_dir():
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
    install=actions.add_parser('install',help='Smoke-test and activate the owner-approved bundle in a trial')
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
        if args.action=='review':
            manifest,_=read_bundle(args.bundle,args.sha256)
            result={'version':manifest['version'],'archive_sha256':args.sha256,
                    'launcher_sha256':manifest['members'][manifest['launcher']],
                    'members':manifest['members'],'candidate_executed':False}
        elif args.action=='install':
            if not HASH.fullmatch(args.sha256) or args.approve_sha256!=args.sha256:
                raise ValueError('Approval must match the exact reviewed SHA-256')
            result=deploy(args.bundle,args.sha256,trial_root(args.trial_folder),staged_status)
        else:
            result=rollback(trial_root(args.trial_folder),staged_status)
    except (ValueError,OSError,BadZipFile,subprocess.SubprocessError) as error:
        parser.exit(1,f'Cobble did not switch the trial: {error}\n')
    print(json.dumps(result))
    return 0
