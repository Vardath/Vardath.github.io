"""Measured, independently reviewed short-video narration revisions.

Reuses the original speech and rendering tools. Does not stretch audio,
insert silence, alter the accepted visual plan, or claim an exact duration.
"""
from __future__ import annotations
from copy import deepcopy
from pathlib import Path
import math,os,re
from . import video_planning as v
from .reasoning_council import sha

def eligible(request,plan,narration):
    target=v.explicit_short_constraints(request['prompt']).get('target_seconds')
    if not target or target!=plan['outline']['target_seconds']:return False
    if plan['outline']['language'].casefold() not in ('en','english'):return False
    if request.get('attachments') not in (None,[], '[]'):return False
    if re.search(r'\b(?:verbatim|word for word|do not change (?:the )?(?:script|narration)|exact transcript)\b',request['prompt'],re.I):return False
    measured=narration['total_seconds']
    return isinstance(measured,(int,float)) and math.isfinite(measured) and measured>0 and abs(measured-target)>max(1.5,target*.10)

def _actual_identity(request,plan,narration):
    if (narration['identity']['binding']!=plan['binding'] or
        narration['identity']['plan_sha256']!=sha(v.canonical(plan)) or
        narration['identity_sha256']!=sha(v.canonical(narration['identity'])) or
        narration['target_seconds']!=plan['outline']['target_seconds'] or
        len(narration['scenes'])!=len(plan['scripts'])):
        raise ValueError('Measured narration is not bound to the accepted storyboard')
    frames=0
    for script,receipt in zip(plan['scripts'],narration['scenes']):
        audio=receipt['audio']
        if (receipt['scene']!=script['scene'] or receipt['text_sha256']!=sha(script['narration']) or
          receipt['identity_sha256']!=narration['identity_sha256'] or type(audio['frames']) is not int or
          audio['frames']<=0 or audio['sample_rate']!=22050 or not re.fullmatch('[a-f0-9]{64}',audio['sha256'])):
            raise ValueError('Measured scene evidence differs from accepted narration')
        frames+=audio['frames']
    if round(frames/22050,6)!=narration['total_seconds']:raise ValueError('Measured narration total differs from samples')
    return {'binding':v.binding(request),'plan_sha256':sha(v.canonical(plan)),
            'measured_receipt_sha256':sha(v.canonical(narration))}

def revised_plan(state,request,plan,narration,client,council,*,review,cancelled,stage):
    """Return a new reviewed plan and exact file path, or None if protected/unrepairable."""
    v.validate_plan(request,plan)
    if not eligible(request,plan,narration):return None
    identity=_actual_identity(request,plan,narration)
    from .source_security import linked
    from .intelligence_mode_readiness import _file_guard
    from .specification_guard import SpecificationRejected
    from .long_music import write_once
    stop=lambda:cancelled and cancelled()
    root=Path(state)/'video-measured-timing'/('request-'+str(request['id'])+'-'+sha(v.canonical(identity))[:20])
    if any(os.path.lexists(p) and linked(p) for p in (root.parent,root)):
        raise ValueError('Linked measured-timing path')
    root.mkdir(parents=True,exist_ok=True)
    if linked(root.parent) or linked(root):raise ValueError('Linked measured-timing path')
    lock=root/'owner.lock';journal_file=root/'revisions.sqlite3';result_path=root/'reviewed-plan.json'
    if any(os.path.lexists(p) and linked(p) for p in (lock,journal_file,result_path)):
        raise ValueError('Linked measured-timing revision')
    with _file_guard(lock):
        journal=v._AcceptedPlanning(journal_file)
        ratio=plan['outline']['target_seconds']/narration['total_seconds']
        changed=deepcopy(plan)
        for i,row in enumerate(plan['scripts']):
            if stop():raise ValueError('Measured narration revision cancelled')
            original=row['narration'];count=len(original.split())
            wanted=round(count*ratio)
            if ratio>1:wanted=max(count+2,wanted)
            else:wanted=min(count-2,wanted)
            if wanted<2 or wanted>170:return None
            lower=max(2,round(wanted*.9));upper=min(170,round(wanted*1.1))
            if ratio>1:lower=max(count+1,lower);upper=max(lower,upper)
            else:upper=min(count-1,upper);lower=min(lower,upper)
            if lower>upper:return None
            direction=('Preserve the exact existing spoken passage as the beginning and add genuinely new meaningful context that advances this scene. '
                       if ratio>1 else 'Condense the existing spoken passage, preserving its essential actions, meaning and facts. ')
            prompt=('COBBLE_VIDEO_MEASURED_NARRATION\nThe actual synthesized scene was measured, not estimated. '
                    +direction+'Do not repeat sentences, add filler, invent factual claims or change imagery. '
                    +f'Use about {wanted} words (allowed {lower}–{upper}). Return JSON {{"narration":"revised spoken passage"}}. '
                    +'Retain any owner-required exact phrase.\nOWNER BRIEF: '+request['prompt']+
                    '\nSCENE: '+v.canonical(plan['outline']['scenes'][i])+
                    '\nCURRENT NARRATION: '+original+'\nMEASURED SECONDS: '+str(narration['scenes'][i]['audio']['frames']/22050))
            focus=f'Video scene {row["scene"]} narration and imagery'
            def validated(candidate):
                if not isinstance(candidate,dict) or set(candidate)!={'narration'}:raise ValueError('Return only revised narration')
                new=v.text_field(candidate['narration'],1000).strip()
                if not lower<=len(new.split())<=upper:raise ValueError('Revised narration outside measured word budget')
                if ratio>1:
                    if not new.startswith(original.rstrip()+' '):raise ValueError('Preserve the accepted passage verbatim before new detail')
                    addition=new[len(original.rstrip()):].strip()
                    if addition.casefold() in original.casefold():raise ValueError('Repeated text is not new narrative detail')
                out={k:x for k,x in row.items() if k!='scene'};out['narration']=new
                v.validate_scene_binding(out,row['scene'],request['prompt'],plan['outline'])
                return {'narration':new}
            def proposal(candidate):
                script={k:x for k,x in row.items() if k!='scene'};script['narration']=candidate['narration']
                return {'scene':row['scene'],'outline':plan['outline']['scenes'][i],'script':script,
                        'previous_accepted_narration':original,'measured_duration_repair':True}
            stage_id={**identity,'scene':row['scene'],'prompt_sha':sha(prompt)}
            saved=journal.load(stage_id)
            if saved is not None:
                candidate=validated(saved['candidate'])
                if saved['proposal']!=proposal(candidate) or saved['focus']!=focus:raise ValueError('Saved pacing review changed')
            else:
                candidate=None
                feedback=''
                for attempt in range(3):
                    if stop():raise ValueError('Measured narration revision cancelled')
                    actual=prompt+('\nCorrect this error: '+feedback[:400] if attempt else '')
                    result=council._run(client,role='JANUS_VIDEO_SCENE',session='video-duration-'+str(request['id']),
                        prompt=actual,evidence_sha=sha(v.canonical([stage_id,attempt,feedback])),max_tokens=512,stage=stage)
                    try:
                        value=validated(v.obj(result))
                        verdict=review(proposal(value),focus)
                        if not isinstance(verdict,dict) or verdict.get('accepted') is not True:
                            raise SpecificationRejected('Independent reviewer did not approve measured revision')
                    except (ValueError,SpecificationRejected) as exc:
                        feedback=str(exc);continue
                    candidate=value
                    journal.save(stage_id,candidate,proposal(candidate),focus,verdict);break
                if candidate is None:return None
            changed['scripts'][i]['narration']=candidate['narration']
        v.validate_plan(request,changed)
        write_once(result_path,{'plan':changed,'sha256':sha(v.canonical(changed))})
        return changed,result_path

def correct(state,request,plan,narration,audio_path,client,council,*,review,cancelled,stage,narrate):
    """Measure up to two corrective plans, keep the closest genuinely rendered result."""
    best=(plan,narration,audio_path,None)
    for _ in range(2):
        previous,measured,_,_=best
        if not eligible(request,previous,measured):break
        stage('Video: actual narration duration differs; independently reviewing meaningful pacing revision')
        candidate=revised_plan(state,request,previous,measured,client,council,review=review,cancelled=cancelled,stage=stage)
        if candidate is None:break
        new_plan,path=candidate
        new_audio,new_path=narrate(Path(state)/'video-audio',request,new_plan,cancelled=cancelled,stage=stage)
        _actual_identity(request,new_plan,new_audio)
        target=previous['outline']['target_seconds']
        # Changed voice would invalidate the measured calibration.
        if new_audio['identity']['voice']!=measured['identity']['voice']:
            raise ValueError('Narration voice changed during measured repair')
        if abs(new_audio['total_seconds']-target)>=abs(measured['total_seconds']-target):break
        best=(new_plan,new_audio,new_path,path)
    return best
