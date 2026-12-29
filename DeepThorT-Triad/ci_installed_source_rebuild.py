"""Disposable installed-Windows proof of exact source provenance and checkout."""
from pathlib import Path
import json,os,sys,tempfile
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from deepthort_local import github_self_workspace as checkout

def verify(root,receipt):
    root=Path(root).resolve(strict=True)
    marker=root/checkout.SOURCE_ORIGIN
    if checkout.sha(marker.read_bytes())!=receipt['source_origin_sha256']:
        raise ValueError('Installed source marker differs from exact installer receipt')
    origin=checkout.verify_installed_source_origin(root,expected_commit=receipt['source_commit'],expected_tree=receipt['source_tree'])
    state=root/'state'
    if not state.is_dir():raise ValueError('Expected booted installed state')
    with tempfile.TemporaryDirectory(prefix='cobble-owned-exact-rebuild-',dir=root.parent) as folder:
        target=Path(folder)
        result=checkout.prepare_direct(root,state,root,target)
        if (result['commit'],result['tree'],result['files'])!=(origin['source_commit'],origin['source_tree'],origin['files']):
            raise ValueError('Rebuild pinned a different source than the running app')
        if any((target/name).exists() for name in ('state','models','runtime','.git')):
            raise ValueError('Live state or runtime leaked into source-only workspace')
        actual={name:checkout.sha((target/name).read_bytes()) for name in origin['files']}
        if actual!=origin['files'] or checkout.verify_installed_source_origin(root)!=origin:
            raise ValueError('Original or copied source bytes changed')
        return {'schema':'cobble-installed-source-rebuild-proof-v1','source_commit':result['commit'],
                'source_tree':result['tree'],'source_files':len(actual),'exact_source_bytes':True,
                'original_unchanged':True,'source_only_workspace':True,'whole_app_self_upgrade_verified':False}

if __name__=='__main__':
    temp=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    if sys.platform!='win32' or os.environ.get('GITHUB_ACTIONS')!='true' or not ROOT.is_relative_to(temp):
        raise ValueError('Disposable installed Windows runner required')
    receipt_path=Path(sys.argv[1]).resolve(strict=True)
    if not receipt_path.is_relative_to(temp):raise ValueError('Expected owned exact build receipt')
    # CI may share a rate-limited public IP. The read-only Actions token is
    # used only for the exact GitHub API repository, never for raw-file URLs
    # or redirects, and does not enter installed user state or logs.
    token=os.environ.pop('COBBLE_CI_GITHUB_READ_TOKEN','')
    if token:
        from urllib.request import Request,urlopen
        from urllib.parse import urlsplit
        from unittest.mock import patch
        public_fetch=checkout._fetch
        def authenticated_fetch(url):
            parts=urlsplit(url)
            if (parts.scheme,parts.netloc)!=('https','api.github.com') or not parts.path.startswith('/repos/'+checkout.REPO+'/'):
                return public_fetch(url)
            request=Request(url,headers={'User-Agent':'DeepThorTriad-CI-source-proof','Accept':'application/vnd.github+json'})
            request.add_unredirected_header('Authorization','Bearer '+token)
            with urlopen(request,timeout=90) as response:return response.read()
        with patch.object(checkout,'_fetch',authenticated_fetch):
            proof=verify(ROOT,json.loads(receipt_path.read_text('utf8')))
    else:
        proof=verify(ROOT,json.loads(receipt_path.read_text('utf8')))
    print(json.dumps(proof,sort_keys=True),flush=True)
