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

def _repeats(accepted,text):
    from difflib import SequenceMatcher
    first=re.findall(r"\w+(?:['’]\w+)?",accepted.casefold())
    later=re.findall(r"\w+(?:['’]\w+)?",text.casefold())
    if not later:return True
    a,b=' '.join(first),' '.join(later)
    return (f' {b} ' in f' {a} ' or f' {a} ' in f' {b} '
            or SequenceMatcher(None,first,later,autojunk=False).find_longest_match(0,len(first),0,len(later)).size>=8)

def _sentences(text):
    """Yield complete model-authored sentences; never cut arbitrary words."""
    start=0
    for match in re.finditer(r'[.!?](?:["”’)]*)?(?=\s|$)',text):
        segment=text[start:match.end()].strip()
        if re.search(r'(?i)(?:\b(?:mr|mrs|ms|dr|prof|st|vs|etc|e\.g|i\.e)|\b[a-z])\.$|\.\.\.$',segment):continue
        if segment:yield segment
        start=match.end()

def _complete_addition(text,minimum,maximum,accepted=''):
    """Select novel complete sentences, retaining the original speech exactly.

    If the model echoes a whole accepted sentence before providing new detail,
    discard only that duplicate. The selected model text is individually
    reviewed in the full scene. Never use invented words or partial sentences.
    """
    if minimum<=len(text.split())<=maximum and (not accepted or not _repeats(accepted,text)):
        return text
    parts=[]
    for sentence in _sentences(text):
        if accepted and _repeats(' '.join([accepted,*parts]),sentence):continue
        if len(' '.join([*parts,sentence]).split())>maximum:break
        parts.append(sentence)
    selected=' '.join(parts)
    return selected if minimum<=len(selected.split())<=maximum else text

def _condensation_candidates(original,minimum,maximum,goal):
    """Select whole, previously reviewed sentences, preserving source order.

    The independent scene review must still approve any omissions. This is
    a pacing fallback when a model repeatedly over-condenses; no audio
    manipulation, fabricated narration or arbitrary word truncation.
    """
    sentences=list(_sentences(original))
    if len(sentences)<2 or " ".join(sentences).split()!=original.split():
        return []
    # Keep up to four distinct paths per word count, without exponential search.
    paths={0:[()]}
    for index,sentence in enumerate(sentences):
        count=len(sentence.split())
        for total,choices in [(total,tuple(choices)) for total,choices in paths.items()]:
            if total+count>maximum:continue
            candidates=paths.setdefault(total+count,[])
            for choice in choices[:]:
                seq=(*choice,index)
                if seq not in candidates and len(candidates)<4:candidates.append(seq)
    options=[]
    for size,choices in paths.items():
        if not minimum<=size<=maximum:continue
        for choice in choices:
            if len(choice)==len(sentences):continue
            options.append((abs(size-goal),0 if choice[0]==0 else 1,choice))
    return [" ".join(sentences[i] for i in choice) for _,_,choice in sorted(options)[:4]]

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
        stage('Video timing: measured %.2fs, target %ss' % (narration['total_seconds'],plan['outline']['target_seconds']))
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
            # Preserve the accepted prefix in code; ask for new detail only.
            # Individually reviewed short additions survive subsequent requests.
            current=original
            focus=f'Video scene {row["scene"]} narration and imagery'
            for part in range(4):
                count_now=len(current.split())
                if ratio>1 and count_now>=lower:break
                extending=ratio>1
                minimum=min(lower-count_now,8) if extending else lower
                maximum=upper-count_now if extending else upper
                # A word count is only a pacing estimate: allow a complete
                # final sentence a small margin; actual synthesized duration
                # (not this estimate) decides whether the revision improves.
                if extending and maximum<=15:
                    maximum=min(170-count_now,maximum+3)
                goal=max(minimum,wanted-count_now) if extending else wanted
                if minimum>maximum:return None
                if extending:
                    prompt=('COBBLE_VIDEO_NARRATION_SUPPLEMENT\nActual synthesized speech was measured and needs more spoken content. '
                        f'Write ONLY new spoken sentences; about {goal} words (allowed {minimum}–{maximum}). Use short, complete sentences, preferably 8–15 words each. '
                        'Do not reproduce the accepted passage. New meaningful actions or details must continue the same scene. '
                        'No repetition, filler, invented factual claims or imagery changes. Return JSON {"addition":"new spoken text"}. ')
                else:
                    prompt=('COBBLE_VIDEO_MEASURED_NARRATION\nActual synthesized speech was measured and needs fewer spoken words. '
                        f'Condense the accepted passage to about {goal} words (allowed {minimum}–{maximum}). '
                        'Preserve meaning, essential actions, facts and any exact required phrase. '
                        'No repetition, filler or imagery changes. Return JSON {"narration":"revised spoken passage"}. ')
                prompt+=('\nOWNER BRIEF: '+request['prompt']+
                    '\nSCENE: '+v.canonical(plan['outline']['scenes'][i])+
                    '\nCURRENT NARRATION: '+current+'\nMEASURED SECONDS: '+str(narration['scenes'][i]['audio']['frames']/22050))
                def validated(candidate):
                    field='addition' if extending else 'narration'
                    if not isinstance(candidate,dict) or set(candidate)!={field}:raise ValueError('Return only '+field)
                    text=v.text_field(candidate[field],500 if extending else 1000).strip()
                    raw_size=len(text.split())
                    if extending and (raw_size>maximum or _repeats(current,text)):
                        text=_complete_addition(text,minimum,maximum,current)
                    if extending and _repeats(current,text):
                        raise ValueError('Do not repeat already accepted narration')
                    size=len(text.split())
                    if not minimum<=size<=maximum:
                        raise ValueError(f'{field} must have {minimum}–{maximum} words, received {size}')
                    new=current.rstrip()+' '+text if extending else text
                    out={k:x for k,x in row.items() if k!='scene'};out['narration']=new
                    v.validate_scene_binding(out,row['scene'],request['prompt'],plan['outline'])
                    return {field:text}
                def proposal(candidate):
                    script={k:x for k,x in row.items() if k!='scene'}
                    script['narration']=current.rstrip()+' '+candidate['addition'] if extending else candidate['narration']
                    return {'scene':row['scene'],'outline':plan['outline']['scenes'][i],'script':script,
                            'previous_accepted_narration':current,'measured_duration_repair':True}
                stage_id={**identity,'scene':row['scene'],'part':part,'prompt_sha':sha(prompt)}
                saved=journal.load(stage_id)
                if saved is not None:
                    candidate=validated(saved['candidate'])
                    if saved['proposal']!=proposal(candidate) or saved['focus']!=focus:raise ValueError('Saved pacing review changed')
                else:
                    candidate=None
                    feedback=''
                    for attempt in range(3):
                        if stop():raise ValueError('Measured narration revision cancelled')
                        actual=prompt
                        if attempt:
                            repair_hint=(f' Write ONE concise new complete sentence, between {minimum} and {maximum} words, preferably {min(maximum,max(minimum,12))} words. Do not write a paragraph.' if extending else '')
                            actual+='\nCorrect this error: '+feedback[:400]+repair_hint
                        if extending and attempt==2 and 'repeat' in feedback.casefold():
                            # A fresh view of the brief without the exact
                            # previous speech reduces literal prompt copying.
                            actual=('COBBLE_VIDEO_NARRATION_SUPPLEMENT\nContinue this scene with a fresh sensory detail, consequence or observation. '
                                'Begin after the described action, do not retell it. '
                                f'Write only one new complete spoken sentence of {minimum}–{maximum} words. '
                                'Preserve the tone and setting; no new factual claims or filler. Return JSON {"addition":"new spoken text"}. '
                                '\nOWNER BRIEF: '+request['prompt']+'\nSCENE: '+v.canonical(plan['outline']['scenes'][i])+
                                '\nACCEPTED VISUAL: '+row['visual'])
                        result=council._run(client,role='JANUS_VIDEO_SCENE',session='video-duration-'+str(request['id']),
                            prompt=actual,evidence_sha=sha(v.canonical([stage_id,attempt,feedback])),max_tokens=320 if extending else 512,stage=stage)
                        try:
                            value=validated(v.obj(result))
                            verdict=review(proposal(value),focus)
                            if not isinstance(verdict,dict) or verdict.get('accepted') is not True:
                                raise SpecificationRejected('Independent reviewer did not approve measured revision')
                        except (ValueError,SpecificationRejected) as exc:
                            feedback=str(exc)
                            stage(f'Video timing scene {row["scene"]}, part {part+1}, attempt {attempt+1}: {feedback[:180]}')
                            continue
                        candidate=value
                        journal.save(stage_id,candidate,proposal(candidate),focus,verdict);break
                    if candidate is None and not extending:
                        # The model can over-condense a previously accepted
                        # passage despite repeated word-budget instructions.
                        for excerpt in _condensation_candidates(current,minimum,maximum,goal):
                            if stop():raise ValueError('Measured narration revision cancelled')
                            try:
                                value=validated({'narration':excerpt})
                                verdict=review(proposal(value),focus)
                                if not isinstance(verdict,dict) or verdict.get('accepted') is not True:
                                    continue
                            except (ValueError,SpecificationRejected):
                                continue
                            candidate=value
                            journal.save(stage_id,candidate,proposal(candidate),focus,verdict)
                            stage(f'Video timing scene {row["scene"]}: independently reviewed complete-sentence reduction')
                            break
                    if candidate is None:
                        if extending and current!=original:
                            stage(f'Video timing scene {row["scene"]}: retaining reviewed partial revision for measurement')
                            break
                        return None
                current=proposal(candidate)['script']['narration']
                if not extending:break
            if not lower<=len(current.split())<=upper:
                stage(f'Video timing scene {row["scene"]} differs from estimated word budget; actual speech will decide')
                if not (ratio>1 and current!=original and len(current.split())<=min(170,upper+3)):
                    return None
            changed['scripts'][i]['narration']=current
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
        stage('Video timing: revised %.2fs, target %ss' % (new_audio['total_seconds'],target))
        if abs(new_audio['total_seconds']-target)>=abs(measured['total_seconds']-target):break
        best=(new_plan,new_audio,new_path,path)
    return best
