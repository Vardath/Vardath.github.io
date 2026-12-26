"""Actual installed, capped codec acceptance independent of model provisioning."""
from __future__ import annotations
import argparse
from contextlib import redirect_stdout,redirect_stderr
import json,os,sys,traceback,unittest
from pathlib import Path
from unittest.mock import patch
ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from ci_native_gemma_midi import hosted_paths

def exercise(record,variant=False):
    if variant:
        import test_media_exports_varied as test_media_exports, test_lyric_singing_varied as test_lyric_singing
    else:
        from tests import test_media_exports,test_lyric_singing
    from deepthort_local import media_exports,video_render
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.video_tools import find_pair
    verify_root_cap(include_cpu=True)
    for module in (test_media_exports,test_lyric_singing,media_exports):
        if not Path(module.__file__).resolve().is_relative_to(ROOT):
            raise RuntimeError('Codec acceptance did not import the exact installed source')
    pair=find_pair()
    if not pair:raise RuntimeError('Verified FFmpeg and FFprobe required')
    actual=media_exports.export
    receipts={}
    def observe(source,fmt,kind,**kwargs):
        path,receipt=actual(source,fmt,kind,**kwargs)
        verified=receipt.get('verification')
        if isinstance(verified,dict) and verified.get('full_decode_verified') is True:
            key=kind+':'+fmt
            receipts.setdefault(key,verified)  # Retain first natural export, not injected recovery exercise.
            print('Verified codec '+key,flush=True)
        return path,receipt
    loader=unittest.defaultTestLoader
    suite=unittest.TestSuite([loader.loadTestsFromModule(test_media_exports),loader.loadTestsFromModule(test_lyric_singing)])
    with patch.object(test_media_exports,'native',video_render.native_runner),patch.object(media_exports,'export',observe):
        results=unittest.TextTestRunner(stream=sys.stderr,verbosity=2).run(suite)
    expected={'audio:'+x for x in media_exports.AUDIO if x!='wav'}|{'video:'+x for x in media_exports.VIDEO if x!='mp4'}
    if not results.wasSuccessful() or results.skipped or set(receipts)!=expected:
        raise RuntimeError('Actual installed codec acceptance incomplete or failed')
    return {'platform':'win32','scope':'installed-capped-codec-exports',
            'fixture_profile':'varied-v1' if variant else 'baseline-v1',
            'source_commit':record['source_commit'],'source_tree':record['source_tree'],'setup_sha256':record['setup_sha256'],
            'tool_sha256':[video_render.file_hash(Path(x),limit=None) for x in pair],
            'actual_exports':receipts,'tests_run':results.testsRun,'tests_skipped':0,
            'model_provisioning_required':False,'whole_release_verified':False}

def main():
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('proof',type=Path);p.add_argument('--capped',action='store_true');p.add_argument('--variant',action='store_true');a=p.parse_args()
    record,build,proof=hosted_paths(ROOT,a.build,a.proof,env=os.environ,platform=sys.platform)
    log=proof.with_suffix('.diagnostics.log')
    if a.capped:
        with log.open('x',encoding='utf8',buffering=1) as out:
            with redirect_stdout(out),redirect_stderr(out):
                try:
                    result=exercise(record,a.variant)
                    with proof.open('x',encoding='utf8') as f:json.dump(result,f,indent=2)
                except Exception:
                    traceback.print_exc(file=out)
                    raise
        return
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
    code=run_capped([sys.executable,'-E',__file__,str(build),str(proof),'--capped']+(['--variant'] if a.variant else []),cwd=str(ROOT),
        percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,
        fixed_ram_ceiling=True,policy_event=lambda m:print(m,flush=True))
    if log.is_file():print(log.read_text('utf8',errors='replace')[-16000:],flush=True)
    raise SystemExit(code)

if __name__=='__main__':main()
