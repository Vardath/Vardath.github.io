"""Exact installed public-model smoke probe, not a semantic acceptance pass."""
from __future__ import annotations
import argparse,hashlib,json,os,subprocess,sys
from pathlib import Path
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from ci_native_gemma_midi import hosted_paths
from ci_hosted_model_download import download_command
from ci_translation_pack_acquisition import installed_acquisition

CASES=(
    ('French','Nora placed seven red notebooks beside the eastern door. She did not lock it afterward.'),
    ('English','Mardi, Nora a laissé sept cahiers rouges près de la porte est. Elle ne l’a pas fermée à clé.'),
    ('Spanish','The engineer replaced only the damaged switch. The remaining three switches still work.'),
)
def main():
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('proof',type=Path);p.add_argument('--capped',action='store_true');a=p.parse_args()
    record,build,proof=hosted_paths(ROOT,a.build,a.proof,env=os.environ,platform=sys.platform)
    if not a.capped:
        from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
        from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
        raise SystemExit(run_capped([sys.executable,'-E',__file__,str(build),str(proof),'--capped'],cwd=ROOT,percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,fixed_ram_ceiling=True,policy_event=lambda m:print(m,flush=True)))
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import runtime_path
    from deepthort_local import translation_neural as n
    verify_root_cap(include_cpu=True)
    print('Provisioning exact installed inference runtime',flush=True)
    subprocess.run(download_command(['--runtime-only'],root=ROOT),cwd=ROOT,check=True)
    print('Installing Hy-MT3 through desktop chat',flush=True)
    acquired=installed_acquisition(('hymt3',))
    # An unauthenticated Google pack must remain absent; do not attempt to
    # accept terms, download gated data, or claim a Google inference pass.
    assert not (n.root_default()/'translategemma').exists()
    assert n.available_for_app('translategemma','French',CASES[0][1]) is None
    # Validate the actual runtime's network denial with a socket call in an
    # isolated process. This is a Python audit-hook test, not OS traffic proof.
    check="""import sys,socket;sys.path.insert(0,sys.argv[1]);from deepthort_local.translation_neural import private_environment,deny_inference_network;private_environment();deny_inference_network()
try: socket.getaddrinfo('example.com',443)
except PermissionError: print('offline network denied')
else: raise AssertionError('DNS unexpectedly permitted')
"""
    result=subprocess.run([str(runtime_path(ROOT)),'-I','-c',check,str(ROOT)],cwd=ROOT,capture_output=True,text=True,check=True)
    assert 'offline network denied' in result.stdout
    rows=[]
    for target,source in CASES:
        print('Actual pinned Hy-MT3 subprocess: '+target,flush=True)
        evidence=n.available_for_app('hymt3',target,source)
        if evidence is None:raise ValueError('Source language evidence did not admit route')
        result=n.invoke('hymt3',target,source)
        assert n.checked('hymt3',result,target,source)==result
        rows.append({'target':target,'source':source,'receipt':result})
    with proof.open('x',encoding='utf8') as f:
        json.dump(dict(platform='win32',scope='actual-installed-public-neural-specialist-diagnostic',source_commit=record['source_commit'],source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],installed_chat_acquisition=acquired,network_guard_test=True,translategemma='user acceptance and actual inference pending',cases=rows,semantic_cases_verified=0,whole_release_verified=False),f,indent=2,ensure_ascii=False)
if __name__=='__main__':main()
