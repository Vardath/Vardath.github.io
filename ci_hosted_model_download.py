"""CI-only model transfer pacing override.

Keep the exact installed downloader, publisher manifests, byte hashes,
disk-space checks, native smoke runs and inherited CPU/RAM caps unchanged.
Only the artificial sleep between controlled model-transfer bytes is removed
on explicitly selected disposable GitHub-hosted Windows installations.
"""
from pathlib import Path
import os
import sys
from unittest.mock import patch

from deepthort_local.disk_gate import DiskGate

ROOT=Path(__file__).resolve().parent
FLAG='COBBLE_CI_FAST_MODEL_IO'


def fast_requested(env=None):
    return (os.environ if env is None else env).get(FLAG)=='1'


def require_hosted(root=ROOT, *, env=None, platform=None):
    env=os.environ if env is None else env
    platform=sys.platform if platform is None else platform
    if (not fast_requested(env) or platform!='win32' or
            env.get('GITHUB_ACTIONS')!='true' or
            env.get('RUNNER_ENVIRONMENT')!='github-hosted' or
            env.get('RUNNER_OS')!='Windows' or not env.get('RUNNER_TEMP')):
        raise RuntimeError('Fast model IO is restricted to opted-in hosted Windows tests')
    temp=Path(env['RUNNER_TEMP']).resolve(strict=True)
    target=Path(root).resolve(strict=True)
    if target==temp or not target.is_relative_to(temp):
        raise RuntimeError('Fast model IO requires a disposable installed root under runner temp')


class HostedTransferGate(DiskGate):
    def pace(self,total_io_bytes):
        if total_io_bytes<0:
            raise ValueError('I/O byte count must not be negative')
        self.wait_for_non_game()


def model_gate(*args,**kwargs):
    if not fast_requested():
        return DiskGate(*args,**kwargs)
    require_hosted()
    return HostedTransferGate(*args,**kwargs)


def download_command(arguments, *, root=ROOT, env=None, executable=None):
    script='ci_hosted_model_download.py' if fast_requested(env) else 'download_model.py'
    return [executable or sys.executable,'-E',str(Path(root)/script),*arguments]


def main():
    require_hosted()
    import download_model
    # Patch only the installed downloader's gate constructor in this child;
    # never the shared production DiskGate or other live runtime paths.
    print('Hosted test model IO: no artificial disk pacing; publisher verification retained.',flush=True)
    cache_model = sys.argv[1:]==['--role','implementation'] and os.environ.get('COBBLE_CI_MODEL_CACHE')=='1'
    if cache_model:
        from ci_hosted_model_cache import optional, restore, seed
        optional(restore,ROOT)
    with patch.object(download_model,'DiskGate',HostedTransferGate):
        download_model.main()
    if cache_model:
        optional(seed,ROOT)


if __name__=='__main__':
    main()
