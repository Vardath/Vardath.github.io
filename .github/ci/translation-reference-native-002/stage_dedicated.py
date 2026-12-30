"""Stage reviewed dedicated test harness into exact disposable Windows installation."""
from pathlib import Path
from hashlib import sha256
import json,os,sys
def digest(p):return sha256(p.read_bytes()).hexdigest()
def main():
    install,harness,build,output=map(Path,sys.argv[1:])
    temporary=Path(os.environ['RUNNER_TEMP']).resolve(strict=True)
    install=install.resolve(strict=True);harness=harness.resolve(strict=True)
    if not (os.name=='nt' and os.environ.get('GITHUB_ACTIONS')=='true' and install.is_relative_to(temporary) and output.resolve().is_relative_to(temporary) and not output.exists()):raise ValueError('Hosted Windows disposable install required')
    b=json.loads(build.read_text('utf-8-sig'));m=json.loads((harness/'manifest.json').read_text('utf8'))
    if (m['source_commit'],m['source_tree'],m['setup_sha256'])!=(b['source_commit'],b['source_tree'],b['setup_sha256']):raise ValueError('Incorrect build identity')
    sys.path.insert(0,str(install))
    from deepthort_local.github_self_workspace import verify_installed_source_origin
    def check():
        if not verify_installed_source_origin(install,expected_commit=b['source_commit'],expected_tree=b['source_tree']):raise ValueError('Production source origin verification failed')
        if digest(install/'Cobble-source-origin.json')!=b['source_origin_sha256']:raise ValueError('Source identity changed')
    check()
    from deepthort_local.translation_memory import MEMORY, reviewed_cues, handling_cues
    memory_hash=digest(MEMORY)
    memory_data=json.loads(MEMORY.read_text('utf8'))
    rule_count=sum(len(v) for v in memory_data['languages'].values())
    handling_count=sum(len(v) for v in memory_data['handling'].values())
    if handling_count!=m["memory"]["handling_rules"] or sum(len(handling_cues(scope)) for scope in memory_data['handling'])!=handling_count:raise ValueError('Shipped translation handling memory missing or different')
    if not MEMORY.is_relative_to(install) or memory_hash!=m["memory"]["sha256"] or rule_count!=m["memory"]["reviewed_rules"] or sum(len(reviewed_cues(code)) for code in memory_data['languages'])!=rule_count:
        raise ValueError('Shipped translation memory missing or different')
    expected=m['files']
    if {p.name for p in (harness/'files').iterdir()}!=set(expected):raise ValueError('Missing or extra dedicated files')
    original_names={p.name.casefold() for p in install.iterdir()}
    for name,hash_value in expected.items():
        if Path(name).name!=name or (not name.endswith('.py') and name not in ('35-clear.png','35-rotated.png')) or name.casefold() in original_names:raise ValueError('Unsafe or colliding test name')
        source=harness/'files'/name
        if source.is_symlink() or digest(source)!=hash_value:raise ValueError('Different reviewed test bytes')
        if name.endswith('.py'):compile(source.read_bytes(),name,'exec');destination=install/name
        else:
            image_dir=install/'dedicated-image-fixtures';image_dir.mkdir(exist_ok=True);destination=image_dir/name
            if image_dir.is_symlink():raise ValueError('Unexpected linked image folder')
        with destination.open('xb') as dest:dest.write(source.read_bytes())
        if digest(destination)!=hash_value:raise ValueError('Test staging integrity failed')
    check()
    receipt={'status':'passed','source_commit':b['source_commit'],'source_tree':b['source_tree'],'setup_sha256':b['setup_sha256'],'files':expected,'installed_memory_sha256':memory_hash,'installed_memory_rules':rule_count,'installed_handling_rules':handling_count,'production_files_overwritten':0,'production_files_verified_before_and_after':True,'workflow_commit':os.environ['GITHUB_SHA'],'run_id':os.environ['GITHUB_RUN_ID']}
    with output.open('x',encoding='utf8') as f:json.dump(receipt,f,indent=2)
if __name__=='__main__':main()

