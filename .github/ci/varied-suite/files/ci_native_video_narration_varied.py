"""Narrate the exact previously accepted native storyboard using installed SAPI.

No model replay, simulated voice, image generation or claimed rendered movie.
"""
from pathlib import Path
import json
from ci_native_video_plan_varied import BRIEF,verify_plan,check_calls,ROLES
from deepthort_local.reasoning_council import sha
from deepthort_local.video_planning import canonical

def bound_storyboard(record,receipt):
    if (receipt.get('fixture_profile')!='varied' or receipt.get('platform')!='win32' or receipt.get('scope')!='installed-broker-native-video-plan'
            or any(receipt.get(k)!=record[k] for k in ('source_commit','source_tree','setup_sha256'))
            or receipt.get('accepted_plan_reopened_without_native_calls') is not True
            or receipt.get('local_visual_plan_verified') is not True
            or receipt.get('whole_release_verified') is not False):
        raise ValueError('Narration requires the exact successful installed native storyboard receipt')
    from deepthort_local.triad_profiles import ALL_PROFILES
    if receipt.get('model_revisions')!={role:ALL_PROFILES[role][2] for role in ROLES}:
        raise ValueError('Story model revisions differ from installed profiles')
    if check_calls(receipt['native_receipts'])!=receipt['native_calls']:
        raise ValueError('Native storyboard role receipts changed')
    plan=receipt['plan'];b=plan['binding']
    request={'id':b['request_id'],'project':b['project'],'chat_id':b['chat_id'],'prompt':BRIEF}
    verify_plan(request,plan)
    if sha(canonical(plan))!=receipt['plan_sha256']:
        raise ValueError('Native storyboard digest changed')
    return request,plan

def audit_audio(plan,manifest,manifest_path):
    from deepthort_local.local_speech import inspect_audio,BACKEND,language_code
    if (manifest['identity']['backend']!=BACKEND or manifest['identity']['plan_sha256']!=sha(canonical(plan))
            or manifest['identity']['binding']!=plan['binding']
            or manifest['identity_sha256']!=sha(canonical(manifest['identity']))
            or manifest['target_seconds']!=plan['outline']['target_seconds']
            or len(manifest['scenes'])!=len(plan['scripts'])
            or manifest['rendered'] is not False or manifest['intelligibility_verified'] is not False):
        raise ValueError('Narration does not bind the exact native plan')
    voice=manifest['identity']['voice'];lang=language_code(plan['outline']['language'])
    if not (voice['culture'].casefold()==lang or voice['culture'].casefold().startswith(lang+'-')):
        raise ValueError('Installed narration used a different language')
    rows=[]
    for script,receipt in zip(plan['scripts'],manifest['scenes']):
        index=script['scene'];file=manifest_path.parent/f'scene-{index:02d}'/'speech.wav'
        actual=inspect_audio(file)
        if receipt!={'scene':index,'identity_sha256':manifest['identity_sha256'],
                     'text_sha256':sha(script['narration']),'audio':actual}:
            raise ValueError('Narration text, voice identity or actual WAV changed')
        rows.append({'scene':index,'text_sha256':receipt['text_sha256'],'audio':actual})
    seconds=sum(row['audio']['frames'] for row in rows)/22050
    if round(seconds,6)!=manifest['total_seconds'] or len({row['audio']['sha256'] for row in rows})!=len(rows):
        raise ValueError('Distinct actual speech clips or exact sample duration not verified')
    return {'voice':voice,'scenes':rows,'measured_seconds':manifest['total_seconds'],
            'target_seconds':manifest['target_seconds'],'manifest_sha256':sha(canonical(manifest))}

def main():
    import argparse,os,sys
    from ci_native_gemma_midi import hosted_paths
    from deepthort_local.local_speech import narrate,WindowsSpeech,json_read
    from deepthort_local.triad_job import verify_root_cap
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('storyboard',type=Path)
    p.add_argument('proof',type=Path);p.add_argument('--capped',action='store_true');a=p.parse_args()
    root=Path(__file__).resolve().parent
    record,build,proof=hosted_paths(root,a.build,a.proof,env=os.environ,platform=sys.platform)
    storyboard=a.storyboard.resolve(strict=True)
    if not storyboard.is_relative_to(Path(os.environ['RUNNER_TEMP']).resolve(strict=True)):
        raise ValueError('Expected synthetic native storyboard in runner temp')
    request,plan=bound_storyboard(record,json_read(storyboard,2*1024**2))
    if not a.capped:
        from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
        from deepthort_local.win_cpu_cap import run_capped,MAX_RAM_PERCENT
        raise SystemExit(run_capped([sys.executable,'-E',__file__,str(build),str(storyboard),str(proof),'--capped'],
            cwd=str(root),percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,
            fixed_ram_ceiling=True))
    verify_root_cap(include_cpu=True)
    folder=proof.with_name('Varied-video-narration-audio')
    if folder.exists():raise ValueError('Expected fresh narration output')
    manifest,path=narrate(folder,request,plan,stage=lambda s:print(s,flush=True))
    evidence=audit_audio(plan,manifest,path)
    # Reopen via the production resume path with live installed voice inventory.
    class NoRegenerate(WindowsSpeech):
        def synthesize(self,*a,**kw):raise RuntimeError('Accepted narration unexpectedly regenerated')
    reopened,second=narrate(folder,request,plan,backend=NoRegenerate())
    if second!=path or reopened!=manifest or audit_audio(plan,reopened,second)!=evidence:
        raise ValueError('Accepted native narration did not reopen exactly')
    result={'fixture_profile':'varied','scope':'installed-native-storyboard-sapi-narration','platform':'win32',
            **{k:record[k] for k in ('source_commit','source_tree','setup_sha256')},
            'storyboard_sha256':sha(canonical(plan)),**evidence,'actual_windows_speech':True,
            'reopened_without_regeneration':True,'intelligibility_verified':False,
            'images_acquired':False,'rendered_video_verified':False,'whole_release_verified':False}
    with proof.open('x',encoding='utf8') as f:json.dump(result,f,indent=2)

if __name__=='__main__':main()

