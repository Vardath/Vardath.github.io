"""Stage only exact owned fixture bytes and a separate test driver."""
from pathlib import Path
import hashlib,os,sys,json
def sha(p):return hashlib.sha256(p.read_bytes()).hexdigest()
def main():
    install,harness,build,output=map(Path,sys.argv[1:])
    temporary=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    install=install.resolve(strict=True);harness=harness.resolve(strict=True)
    if os.name!='nt' or os.environ.get('GITHUB_ACTIONS')!='true' or not install.is_relative_to(temporary) or not output.resolve().is_relative_to(temporary):raise ValueError('Hosted Windows disposable install required')
    b=json.loads(build.read_text('utf-8-sig'));m=json.loads((harness/'manifest.json').read_text('utf8'))
    if (m['source_commit'],m['source_tree'],m['setup_sha256'])!=(b['source_commit'],b['source_tree'],b['setup_sha256']):raise ValueError('Incorrect build identity')
    sys.path.insert(0,str(install))
    from deepthort_local.github_self_workspace import verify_installed_source_origin
    def check():
        if not verify_installed_source_origin(install,expected_commit=b['source_commit'],expected_tree=b['source_tree']) or sha(install/'Cobble-source-origin.json')!=b['source_origin_sha256']:raise ValueError('Installed production identity changed')
    check()
    if {p.name for p in (harness/'files').iterdir()}!=set(m['files']):raise ValueError('Missing or extra fixture files')
    target=install/'dedicated-image-fixtures';target.mkdir(exist_ok=False)
    for name,digest in m['files'].items():
        if Path(name).name!=name or not name.endswith(('.png','.py')):raise ValueError('Unsafe fixture name')
        p=harness/'files'/name
        if p.is_symlink() or sha(p)!=digest:raise ValueError('Wrong reviewed file')
        dest=(target if name.endswith('.png') else install)/name
        if name.endswith('.py'):compile(p.read_bytes(),name,'exec')
        elif p.read_bytes()[:8]!=b'\x89PNG\r\n\x1a\n':raise ValueError('Wrong fixture format')
        with dest.open('xb') as f:f.write(p.read_bytes())
        if sha(dest)!=digest:raise ValueError('Staged bytes differ')
    check()
    with output.open('x',encoding='utf8') as f:json.dump(dict(status='passed',source_commit=b['source_commit'],source_tree=b['source_tree'],setup_sha256=b['setup_sha256'],files=m['files'],production_files_overwritten=0,workflow_commit=os.environ['GITHUB_SHA'],run_id=os.environ['GITHUB_RUN_ID']),f,indent=2)
if __name__=='__main__':main()
