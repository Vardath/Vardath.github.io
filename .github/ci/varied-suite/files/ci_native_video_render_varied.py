"""Render actual native authored story + SAPI audio + generated local images.

This test only runs in a disposable exact hosted Windows build. A green
receipt proves actual decoded audiovisual content, not artistic quality,
intelligibility, full motion/film capability, or publication rights.
"""
import argparse,hashlib,json,os,subprocess,sys
from pathlib import Path
from ci_native_gemma_midi import hosted_paths
from ci_native_video_narration_varied import bound_storyboard,audit_audio
from deepthort_local.reasoning_council import sha
from deepthort_local.video_planning import canonical


def bound_narration(record,plan,receipt,audio_root):
    from deepthort_local.local_speech import json_read
    if (receipt.get('fixture_profile')!='varied' or receipt.get('scope')!='installed-native-storyboard-sapi-narration'
            or receipt.get('platform')!='win32'
            or any(receipt.get(k)!=record[k] for k in ('source_commit','source_tree','setup_sha256'))
            or receipt.get('storyboard_sha256')!=sha(canonical(plan))
            or receipt.get('actual_windows_speech') is not True
            or receipt.get('reopened_without_regeneration') is not True
            or receipt.get('whole_release_verified') is not False):
        raise ValueError('Actual same-install native narration receipt required')
    paths=list(Path(audio_root).glob('request-*/narration.json'))
    if len(paths)!=1:raise ValueError('Expected one exact native narration manifest')
    manifest=json_read(paths[0],2*1024**2)
    observed=audit_audio(plan,manifest,paths[0])
    if any(receipt.get(k)!=v for k,v in observed.items()):
        raise ValueError('Narration audio no longer matches the measured native receipt')
    return paths[0].parent,manifest


def audit_images(plan,manifest):
    from deepthort_local.multimedia_profile import REVISION
    if (manifest['plan_sha256']!=sha(canonical(plan)) or manifest['binding']!=plan['binding']
            or manifest['missing'] or manifest['rendered'] is not False
            or manifest['publication_rights_verified'] is not False or len(manifest['scenes'])!=len(plan['scripts'])):
        raise ValueError('Generated scene manifest is incomplete or unrelated')
    for row,asset in zip(plan['scripts'],manifest['scenes']):
        source=asset['source']
        if (asset['scene']!=row['scene'] or source.get('type')!='generate'
                or source.get('engine')!='pinned OpenVINO SD1.5 INT8 CPU'
                or source.get('model_revision')!=REVISION or source.get('prompt_sha256')!=sha(row['visual'])
                or not isinstance(source.get('model_receipt_sha256'),str) or len(source['model_receipt_sha256'])!=64
                or (asset['image']['width'],asset['image']['height'])!=(384,384)):
            raise ValueError('Actual native generated scene evidence mismatch')
    if len({x['image']['sha256'] for x in manifest['scenes']})!=len(manifest['scenes']):
        raise ValueError('Distinct scenes reused an identical image')
    return manifest['scenes']


def verify_captions(plan,text,manifest):
    import re
    parts=[]
    previous=0
    def milliseconds(label):
        h,m,s,ms=map(int,re.split('[:,]',label))
        if m>=60 or s>=60:raise ValueError('Invalid rendered subtitle time')
        return ((h*60+m)*60+s)*1000+ms
    for index,block in enumerate(text.strip().split('\n\n'),1):
        lines=block.splitlines()
        if len(lines)<3 or lines[0]!=str(index) or not re.fullmatch(r'\d{2,}:\d{2}:\d{2},\d{3} --> \d{2,}:\d{2}:\d{2},\d{3}',lines[1]):
            raise ValueError('Invalid rendered subtitle cue')
        start,end=map(milliseconds,lines[1].split(' --> '))
        if start!=previous or end<=start:raise ValueError('Rendered subtitle timeline has a gap or overlap')
        previous=end
        parts.extend(lines[2:])
    expected_ms=sum(row['audio']['frames'] for row in manifest['scenes'])*1000//22050
    if previous!=expected_ms:raise ValueError('Rendered subtitle duration differs from measured speech')
    observed=' '.join(' '.join(parts).split())
    expected=' '.join(' '.join(row['narration'] for row in plan['scripts']).replace('-->','—>').split())
    if observed!=expected:raise ValueError('Rendered captions lost actual authored narration')
    return True


def exercise(record,plan,request,narration_proof,audio_root,output):
    from deepthort_local import video_visuals,video_render,multimedia_profile
    from deepthort_local.local_speech import json_read
    from deepthort_local.triad_job import verify_root_cap
    verify_root_cap(include_cpu=True)
    root=Path(__file__).resolve().parent
    audio,manifest=bound_narration(record,plan,narration_proof,audio_root)
    if output.exists():raise ValueError('Fresh rendered evidence directory required')
    video_render.tools()
    if not multimedia_profile.installed(root):
        # Same already-reviewed public model installer, in the existing cap.
        subprocess.run([sys.executable,'-E',str(root/'download_multimedia.py')],cwd=root,check=True)
    if not multimedia_profile.installed(root):raise ValueError('Pinned local image model not verified')
    output.mkdir()
    visuals=output/'visuals';renders=output/'renders'
    def stage(s):print(s,flush=True)
    for row in plan['scripts']:
        video_visuals.assign(visuals,request,plan,row['scene'],'generate',wait_for_resources=True,notify=stage)
    assets,_=video_visuals.status(visuals,request,plan)
    rows=audit_images(plan,assets)
    model_receipt=multimedia_profile.model_path(root)/'verified-install.json'
    installed_digest=hashlib.sha256(model_receipt.read_bytes()).hexdigest()
    if any(row['source']['model_receipt_sha256']!=installed_digest for row in rows):
        raise ValueError('Scene model receipt differs from exact installed pinned image model')
    result,folder=video_render.render(renders,request,plan,audio,visuals,
                                      wait_for_resources=True,stage=stage)
    v=result['verification'];total=manifest['total_seconds']
    if not v['full_decode'] or (v['width'],v['height'],v['fps'])!=(1080,1920,24) or abs(v['audio_seconds']-total)>.15:
        raise ValueError('Rendered actual model-authored video did not match measured narration')
    if not 26<=v['duration_seconds']<=46:
        raise ValueError('Rendered duration substantially differs from the 36-second brief')
    verify_captions(plan,(folder/'captions.srt').read_text('utf8'),manifest)
    # Reopen the same accepted image and render receipts without new synthesis.
    for row,asset in zip(plan['scripts'],rows):
        def forbidden(*a,**k):raise RuntimeError('Accepted image unexpectedly regenerated')
        if video_visuals.assign(visuals,request,plan,row['scene'],'generate',generator=forbidden)!=asset:
            raise ValueError('Generated image checkpoint changed')
    reopened,path=video_render.render(renders,request,plan,audio,visuals,wait_for_resources=True)
    if reopened!=result or path!=folder:raise ValueError('Rendered MP4 did not reopen with exact evidence')
    from deepthort_local.media_exports import export
    requested_formats={}
    for fmt in ('mkv','webm'):
        rendered,receipt=export(folder/'video.mp4',fmt,'video')
        evidence=receipt['verification']
        if not evidence['full_decode_verified'] or (evidence['width'],evidence['height'])!=(1080,1920) or abs(evidence['decoded_seconds']-v['duration_seconds'])>.25:
            raise ValueError('Requested native video codec export failed')
        requested_formats[fmt]=receipt
    return {'fixture_profile':'varied','scope':'actual-installed-native-images-speech-rendered-video' ,'platform':'win32',
            **{k:record[k] for k in ('source_commit','source_tree','setup_sha256')},
            'storyboard_sha256':sha(canonical(plan)),'narration_manifest_sha256':sha(canonical(manifest)),
            'image_revision':multimedia_profile.REVISION,'images':rows,'verification':v,'requested_format_exports':requested_formats,
            'target_seconds':36,'reopened_without_regeneration':True,'actual_generated_images':True,
            'actual_windows_speech':True,'rendered_video_verified':True,'creative_quality_verified':False,
            'intelligibility_verified':False,'publication_rights_verified':False,'whole_release_verified':False}


def main():
    from deepthort_local.local_speech import json_read
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('storyboard',type=Path)
    p.add_argument('narration',type=Path);p.add_argument('proof',type=Path);p.add_argument('--capped',action='store_true');a=p.parse_args()
    root=Path(__file__).resolve().parent
    record,build,proof=hosted_paths(root,a.build,a.proof,env=os.environ,platform=sys.platform)
    story=a.storyboard.resolve(strict=True);narration=a.narration.resolve(strict=True)
    if any(not x.is_relative_to(Path(os.environ['RUNNER_TEMP']).resolve(strict=True)) for x in (story,narration)):
        raise ValueError('Expected synthetic evidence in runner temp')
    request,plan=bound_storyboard(record,json_read(story,2*1024**2))
    receipt=json_read(narration,2*1024**2)
    if not a.capped:
        from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
        from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
        raise SystemExit(run_capped([sys.executable,'-E',__file__,str(build),str(story),str(narration),str(proof),'--capped'],
            cwd=str(root),percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,
            fixed_ram_ceiling=True))
    result=exercise(record,plan,request,receipt,narration.with_name('Varied-video-narration-audio'),
                    proof.with_name('Varied-video-rendered-assets'))
    with proof.open('x',encoding='utf8') as f:json.dump(result,f,indent=2)


if __name__=='__main__':main()

