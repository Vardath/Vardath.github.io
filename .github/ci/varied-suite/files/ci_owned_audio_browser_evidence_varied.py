"""Independent verification of the owned browser model/receipt artifact."""
import hashlib,json
from pathlib import Path
from owned_audio_browser_workflow_varied import choice
from owned_audio_service_fixture_varied import Request,verify_download
REVISION='2fa313c463ddcaac532d0ddfc6daa76b08991573'

def verify(proof,wav,*,source=None,require_windows=False):
    r=proof;receipt=r['receipt'];reviewed=r['reviewed'];native=r['native']
    req=Request('Single short gate latch impact','One-shot',1,reviewed['request_id']).validate()
    if (r.get('variant')!='one-shot-latch-v1' or r.get('unapproved_submit_blocked') is not True or r['schema']!='owned-model-browser-audio-proof-v1'
            or reviewed!={'prompt':req.prompt,'kind':req.kind,'credits':1,'request_id':req.request_id}
            or not 1<=len(native)<=3 or native[-1]['answer']!=r['raw_model_plan']
            or any(n['role']!='janus' or n['revision']!=REVISION or n['generation'].get('budget_observed') is not True for n in native)
            or receipt.get('request_id')!=req.request_id or receipt.get('prompt')!=req.prompt
            or receipt.get('kind')!=req.kind or receipt.get('credits_used')!=1
            or r.get('live_service_used') is not False or r.get('real_credits_used') is not False
            or any(r.get(k) is not True for k in ('approved','actual_browser','restart_reused_receipt','actual_wav_verified'))):
        raise ValueError('Missing exact native, browser, review or receipt evidence')
    choice(r['raw_model_plan'],r['observed'],req)
    rejected=r.get('rejected_model_plans',[])
    if rejected!=[n['answer'] for n in native[:-1]]:raise ValueError('Rejected answers not bound to native evidence')
    for raw in rejected:
        try:choice(raw,r['observed'],req)
        except (ValueError,TypeError,KeyError):pass
        else:raise ValueError('Valid earlier plan mislabeled as rejected')
    if receipt!=dict(request_id=req.request_id,prompt=req.prompt,kind=req.kind,credits_used=1,
                     sha256='6fde56220d24f304bd37270879473bcdf775b9968df2d7a4e4e679bd504c38e7',bytes=8044,
                     provenance='owned synthetic fixture; no provider rights claimed'):
        raise ValueError('Wrong synthetic audio')
    verify_download(wav,receipt)
    snapshots=r['browser_process_observations']
    if len(snapshots)!=4:raise ValueError('Missing observed browser process identity')
    for rows in snapshots:
        if not rows or sum(x.get('type')=='browser' for x in rows)!=1 or any(type(x.get('pid')) is not int or x['pid']<=0 for x in rows):
            raise ValueError('Invalid browser process identity')
        if require_windows and any(x.get('root_job_verified') is not True for x in rows):
            raise ValueError('Browser process not verified inside shared cap')
    if require_windows:
        if not source or any(r.get(k)!=source[k] for k in ('source_commit','source_tree','setup_sha256')) or r.get('platform')!='win32':
            raise ValueError('Wrong exact installed source')
        if (r.get('whole_release_verified') is not False or r.get('production_broker_verified') is not False
                or r.get('synthetic_approval_only') is not True):raise ValueError('Incorrect scope')
    return {'actual_model_plan':True,'actual_browser':True,'restart_no_duplicate':True,
            'wav_sha256':receipt['sha256'],'browser_process_checks':len(snapshots),'windows_root_cap_verified':require_windows,
            'live_provider_verified':False,'whole_release_verified':False}
