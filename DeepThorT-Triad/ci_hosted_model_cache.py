"""Optional public, immutable model cache for disposable hosted tests only.

A restored file is merely a download candidate. The normal installed downloader
still fetches the pinned publisher manifest, hashes bytes and runs native smoke.
Never preserve an installed runtime, receipt, user data or authentication.
"""
import hashlib
import json
import os
from pathlib import Path
import shutil
import tempfile
from urllib.request import Request, urlopen

ROLE = 'implementation'
REVISION = '25d797085dbbe41b1aa8d32bc9ab1e35b7ac10f4'
REPO = 'OpenVINO/Qwen2.5-Coder-7B-Instruct-int4-ov'
WEIGHT = 'openvino_model.bin'
SIZE = 4_482_074_192
CACHE_FOLDER = 'cobble-public-qwen-coder-v1'
LICENSE_URL = ('https://huggingface.co/Qwen/Qwen2.5-Coder-7B-Instruct/resolve/'
               'c03e6d358207e414f1eca0bb1891e29f1db0e242/LICENSE')
LICENSE_SHA = '832dd9e00a68dd83b3c3fb9f5588dad7dcf337a0db50f7d9483f310cd292e92e'
REPO_NAME = 'Vardath/Vardath.github.io'
BUDGET = 9_000_000_000


def plain(path):
    return path.is_file() and not path.is_symlink() and path.resolve() == path.absolute()


def cache_directory(root):
    from ci_hosted_model_download import require_hosted
    require_hosted(root)
    if os.environ.get('GITHUB_REPOSITORY') != REPO_NAME:
        raise ValueError('Unexpected cache repository')
    return Path(os.environ['RUNNER_TEMP']).resolve(strict=True) / CACHE_FOLDER


def public_usage():
    url = 'https://api.github.com/repos/' + REPO_NAME + '/actions/cache/usage'
    with urlopen(Request(url, headers={'User-Agent':'Cobble-CI'}), timeout=15) as response:
        result = json.loads(response.read(100_000))
    usage = result['active_caches_size_in_bytes']
    if type(usage) is not int or usage < 0:
        raise ValueError('Invalid cache size')
    return usage


def can_save(size, usage):
    return type(size) is int and 0 < size <= SIZE + 1_000_000 and 0 <= usage <= BUDGET-size


def restore(root):
    from deepthort_local.triad_profiles import model_path
    cache = cache_directory(root)
    source = cache / WEIGHT
    target = model_path(ROLE, root) / WEIGHT
    if not plain(source) or source.stat().st_size != SIZE or target.exists():
        return False
    if target.resolve() != target.absolute():
        return False
    target.parent.mkdir(parents=True, exist_ok=True)
    # Atomic candidate copy: a failed copy is never accepted as a model.
    temp = target.with_suffix('.cache-copy')
    try:
        with temp.open('xb') as out, source.open('rb') as inp:
            shutil.copyfileobj(inp, out, 4*1024*1024)
        temp.replace(target)
    finally:
        temp.unlink(missing_ok=True)
    print('Restored public model candidate; pinned publisher hash verification still required.', flush=True)
    return True


def seed(root):
    from deepthort_local.triad_profiles import model_path, smoke_verified
    from ci_hosted_model_download import HostedTransferGate
    import download_model
    cache = cache_directory(root)
    if cache.exists():
        return False  # Immutable key; do not overwrite restored cache entries.
    if not can_save(SIZE + 1_000_000, public_usage()):
        return False
    model = model_path(ROLE, root)
    receipt = json.loads((model/'verified-install.json').read_text('utf8'))
    if receipt['repo'] != REPO or receipt['revision'] != REVISION or not smoke_verified(ROLE,root):
        return False
    manifest = download_model.manifest(ROLE)
    if manifest != receipt:
        return False
    gate = HostedTransferGate()
    weight,readme = model/WEIGHT,model/'README.md'
    if (not plain(weight) or not plain(readme) or
            manifest['files'][WEIGHT]['size'] != SIZE or
            not download_model.verify(weight,manifest['files'][WEIGHT],gate) or
            not download_model.verify(readme,manifest['files']['README.md'],gate)):
        return False
    with urlopen(Request(LICENSE_URL,headers={'User-Agent':'Cobble-CI'}),timeout=30) as response:
        license_bytes = response.read(100_000)
    if hashlib.sha256(license_bytes).hexdigest() != LICENSE_SHA:
        return False
    with tempfile.TemporaryDirectory(dir=cache.parent) as td:
        staging = Path(td)/CACHE_FOLDER
        staging.mkdir()
        shutil.copyfile(weight,staging/WEIGHT)
        shutil.copyfile(readme,staging/'README.md')
        (staging/'LICENSE').write_bytes(license_bytes)
        (staging/'PROVENANCE.txt').write_text(f'{REPO}@{REVISION}\nBase Apache-2.0 license: {LICENSE_URL}\n',encoding='utf8')
        staging.replace(cache)
    # This marker is deliberately outside the cache payload and only written
    # after this run's genuine verification; cache restore cannot supply it.
    (cache.parent/(CACHE_FOLDER+'.ready')).write_text('verified\n',encoding='ascii')
    print('Verified public model prepared for bounded CI cache.',flush=True)
    return True


def optional(operation,root):
    try:
        return operation(root)
    except Exception as exc:
        print('Optional public model cache skipped:',type(exc).__name__,flush=True)
        return False
