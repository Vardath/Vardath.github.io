"""Install reviewed test-only harness beside a verified, disposable installation.

Never overwrite the product, its source marker, or an existing fixture. The
workflow must first verify the original downloaded installer hash and checkout.
"""
from __future__ import annotations
from pathlib import Path
import hashlib, json, os, re, sys

BASELINE_COMMIT='81e638fdebd0646433499ab2f3f8352e17c16602'
BASELINE_TREE='37deeca9ac45f5281fb06dd80852e5cf58748bd9'
BASELINE_RUN=53277542237
def sha(data):return hashlib.sha256(data).hexdigest()

def stage(install, harness, build, verify):
    install=Path(install).resolve(strict=True)
    harness=Path(harness).resolve(strict=True)
    build=Path(build).resolve(strict=True)
    assert install.is_dir() and harness.is_dir()
    assert install!=harness and install not in harness.parents and harness not in install.parents
    m=json.loads((harness/'manifest.json').read_text('utf-8'))
    b=json.loads(build.read_text('utf-8-sig'))
    assert m['baseline_commit']==b['source_commit']==BASELINE_COMMIT
    assert m['baseline_tree']==b['source_tree']==BASELINE_TREE
    assert m['baseline_setup_run_id']==BASELINE_RUN
    assert b['setup_sha256']=='caab90c4a37a0e62670259113ee2cff16955876e814e48ac77a7b54d39176239'
    marker=install/'Cobble-source-origin.json'
    marker_digest=sha(marker.read_bytes())
    assert marker_digest==b['source_origin_sha256']
    assert verify(install,expected_commit=BASELINE_COMMIT,expected_tree=BASELINE_TREE)
    files=m['files'];assert isinstance(files,dict) and len(files)==51
    assert len({n.casefold() for n in files})==len(files)
    root_files={p.name.casefold() for p in install.iterdir()}
    existing={p.name for p in (harness/'files').iterdir()}
    assert existing==set(files),'Harness has missing or extra members'
    staged={}
    for name,meta in files.items():
        assert re.fullmatch(r'[a-z0-9_]+\.py',name) and ('varied' in name or name.endswith('_candidate.py')),name
        assert name.casefold() not in root_files,'Existing installation path collision: '+name
        p=harness/'files'/name
        assert p.is_file() and not p.is_symlink()
        data=p.read_bytes()
        assert sha(data)==meta['sha256'],'Harness digest mismatch: '+name
        compile(data,name,'exec')
        staged[name]=data
    created=[]
    try:
        for name,data in staged.items():
            dst=install/name
            with dst.open('xb') as stream:
                created.append(dst)
                stream.write(data)
            assert sha(dst.read_bytes())==files[name]['sha256'],name
        assert sha(marker.read_bytes())==marker_digest
        assert verify(install,expected_commit=BASELINE_COMMIT,expected_tree=BASELINE_TREE)
    except BaseException:
        for p in created:p.unlink()
        raise
    return {'status':'passed','scope':'varied-test-only-harness-staging','source_commit':BASELINE_COMMIT,'source_tree':BASELINE_TREE,'setup_sha256':b['setup_sha256'],'original_source_origin_sha256':marker_digest,'harness_manifest_sha256':sha((harness/'manifest.json').read_bytes()),'staged_test_files':{n:sha(v) for n,v in staged.items()},'production_files_verified_before_and_after':True,'production_files_overwritten':0,'workflow_commit':os.environ.get('COBBLE_ACCEPTANCE_WORKFLOW_SHA'),'run_id':os.environ.get('GITHUB_RUN_ID'),'whole_release_verified':False}

def main():
    assert len(sys.argv)==5,'usage: stage_installed_variety.py INSTALL HARNESS BUILD OUT'
    install,harness,build,out=map(Path,sys.argv[1:])
    # CI-only. Never run against a user install.
    root=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    assert os.name=='nt' and install.resolve(strict=True).is_relative_to(root)
    assert out.resolve().is_relative_to(root) and not out.exists()
    sys.path.insert(0,str(install.resolve(strict=True)))
    from deepthort_local.github_self_workspace import verify_installed_source_origin
    result=stage(install,harness,build,verify_installed_source_origin)
    with out.open('x',encoding='utf-8') as f:json.dump(result,f,indent=2,sort_keys=True)
if __name__=='__main__':main()

