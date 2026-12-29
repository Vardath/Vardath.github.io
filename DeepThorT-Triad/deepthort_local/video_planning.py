"""Durable, reviewed script/storyboard drafts. No network, media or executable work."""
from __future__ import annotations
import json
import os
import tempfile
import sqlite3
from contextlib import closing
from pathlib import Path
from .reasoning_council import sha
from .structured_source import strict_json,StageError

SCHEMA='deepthort-video-plan-v1'
MAX_BRIEF=3200
SCENE_SECONDS=45
PAGE_SCENES=6
CORRECTIONS_PER_STAGE=3

def requested_seconds(brief):
    """Recognize explicit long hour/minute targets; ordinary short plans stay compatible."""
    import re
    words={'one':1,'two':2,'three':3,'four':4,'five':5,'six':6,'seven':7,'eight':8,'nine':9,'ten':10,'eleven':11,'twelve':12,'twenty':20}
    match=re.search(r'\b(\d+(?:\.\d+)?|'+ '|'.join(words)+r')\s*[- ]?\s*(hours?|hrs?|h|minutes?|mins?)\b',brief,re.I)
    if not match:return None
    value=match.group(1).lower();number=words[value] if value in words else float(value)
    result=round(number*(3600 if match.group(2).lower().startswith('h') else 60))
    return result if result>300 else None

# Only unambiguous duration/aspect/scene-count directives are enforced here.
# The model and reviewer still interpret narrative details and ambiguous briefs.
def explicit_short_constraints(brief):
    import re
    # The ordinary chat router accepts courteous creation requests. Apply
    # identical leading intent normalization before checking exact timing.
    from .chat_action_router import request_text
    brief=request_text(re.sub(r'^\s*@?(?:cobble|receptionist)\s*[,!:]\s*','',brief,flags=re.I))
    words={'one':1,'two':2,'three':3,'four':4,'five':5,'six':6,'seven':7,'eight':8,
           'nine':9,'ten':10,'eleven':11,'twelve':12,'twenty':20,'thirty':30,'sixty':60}
    number=r'(\d+(?:\.\d+)?|'+ '|'.join(words)+r')'
    # Anchor to a creation verb and the video noun, never to time mentioned
    # inside a plot or to a duration belonging to an individual scene.
    duration=re.search(r'^(?:/video\s+)?(?:please\s+)?(?:create|make|produce|generate|render)\s+(?:me\s+)?(?:a[n]?\s+)?'+number+
        r'\s*[- ]?\s*(seconds?|secs?|minutes?|mins?)\s+(?:[\w-]+\s+|(?:16:9|9:16|1:1)\s+){0,4}(?:video|movie|film|documentary)\b',
        brief.strip(),re.I)
    result={}
    if duration:
        raw=duration.group(1).lower()
        n=words[raw] if raw in words else float(raw)
        seconds=round(n*(60 if duration.group(2).lower().startswith('m') else 1))
        if 0<seconds<=300:result['target_seconds']=seconds
    # A single unambiguous named aspect; do not infer when alternatives occur.
    # Only an aspect within the leading creation directive or a direct
    # 'aspect ratio' directive is a hard constraint; narrative ratios are not.
    lead=re.match(r'^(?:/video\s+)?(?:please\s+)?(?:create|make|produce|generate|render)\b.{0,100}?\b(?:video|movie|film|documentary)\b',brief.strip(),re.I)
    ratios=re.findall(r'\baspect(?: ratio)?\s*(?:of|:|=)?\s*(16:9|9:16|1:1)\b',brief,re.I)
    if lead:ratios+=re.findall(r'(?<![\d:])(16:9|9:16|1:1)(?![\d:])',lead[0])
    all_ratios=set(re.findall(r'(?<![\d:])(16:9|9:16|1:1)(?![\d:])',brief))
    aspects=set(ratios) if len(all_ratios)==1 else set()
    if len(aspects)==1:result['aspect']=aspects.pop()
    requested=re.findall(r'\bexactly\s+(\d+|'+ '|'.join(words)+r')\s+scenes?\b',brief,re.I)
    counts={words[x.lower()] if x.lower() in words else int(x) for x in requested}
    if len(counts)==1 and not requested_seconds(brief):result['scene_count']=counts.pop()
    return result


def explicit_scene_phrases(brief):
    """Conservative literal bindings for owner-assigned scene noun phrases."""
    import re
    if not re.search(r'\b(?:use|include|repeat)\s+(?:those|these|the exact)\s+phrases?\b',brief,re.I):
        return {}
    if not re.search(r'\bnarration\b',brief,re.I) or not re.search(r'\b(?:imagery|visuals?)\b',brief,re.I):
        return {}
    ordinals={'first':1,'second':2,'third':3,'fourth':4,'fifth':5,'sixth':6,'seventh':7,'eighth':8}
    rows={}
    for match in re.finditer(r'\bin\s+the\s+('+'|'.join(ordinals)+r')\s+scene\s+([^.!?]+)[.!?]',brief,re.I):
        clauses=re.findall(r'\b(?:a|an)\s+([A-Za-z][\w-]*(?:[ \t]+[A-Za-z][\w-]*){0,5})\s*$',match[2],re.I)
        if len(clauses)!=1:continue
        n=ordinals[match[1].casefold()]
        if n in rows:return {}  # ambiguous repeated instruction
        rows[n]=clauses[0]
    return rows


def short_scene_word_budget(brief,draft):
    """A modest approximate English narration budget; actual audio is measured later."""
    import re
    target=explicit_short_constraints(brief).get('target_seconds')
    if not target or draft['language'].casefold() not in ('english','en'):return None
    if len(re.findall(r'\b(?:\d+(?:\.\d+)?|one|two|three|four|five|six|seven|eight|nine|ten|eleven|twelve|twenty|thirty|sixty)\s*[- ]?\s*(?:seconds?|minutes?|secs?|mins?)\b',brief,re.I))!=1:return None
    seconds=target/len(draft['scenes'])
    return max(1,round(seconds*2.1)),max(1,round(seconds*2.9)),max(1,round(seconds*2.5))


def validate_scene_binding(script,number,brief,draft,*,check_words=False):
    value=scene_script(script)
    phrase=explicit_scene_phrases(brief).get(number)
    if phrase and any(phrase.casefold() not in value[k].casefold() for k in ('narration','visual')):
        raise ValueError('Scene '+str(number)+' must contain the exact requested phrase '+repr(phrase)+' in both narration and imagery')
    budget=short_scene_word_budget(brief,draft) if check_words else None
    if budget:
        length=len(value['narration'].split())
        if not budget[0]<=length<=budget[1]:
            raise ValueError(f'Scene {number} narration has {length} words; target about {budget[2]} ({budget[0]}–{budget[1]}) for approximate requested duration')
    return value


def check_outline_constraints(draft,brief):
    constraints=explicit_short_constraints(brief)
    for key,expected in constraints.items():
        actual=len(draft['scenes']) if key=='scene_count' else draft[key]
        if actual!=expected:raise ValueError(f'Video outline changed explicit {key}: expected {expected}, received {actual}')
    return draft


def canonical(value):
    return json.dumps(value,ensure_ascii=False,sort_keys=True,separators=(',',':'),allow_nan=False)

def binding(request):
    ident=request['id']
    original=request['prompt']
    from .chat_action_router import is_video_production_request
    explicit=isinstance(original,str) and original.strip().lower().startswith('/video ')
    if type(ident) is not int or ident<1 or not (explicit or is_video_production_request(original)):
        raise ValueError('Expected an explicit video creation or planning request')
    if request['project']=='(general)' or not request['project'] or not request['chat_id']:
        raise ValueError('Video planning requires a selected project and chat')
    brief=original.strip()[7:].strip() if explicit else original.strip()
    if not 1<=len(brief)<=MAX_BRIEF:
        raise ValueError('Video brief must contain 1–3200 characters; longer-form planning is not yet implemented')
    return {'request_id':ident,'project':request['project'],'chat_id':request['chat_id'],'prompt_sha256':sha(original)}

def obj(text):
    if not isinstance(text,str):raise ValueError('Missing video planning response')
    text=text.strip()
    if text.startswith('```json\n') and text.endswith('\n```'):text=text[8:-4].strip()
    value=strict_json(text)
    if not isinstance(value,dict):raise ValueError('Expected a video planning JSON object')
    return value

def text_field(value,limit):
    if not isinstance(value,str) or not value.strip() or len(value)>limit or '\x00' in value:
        raise ValueError('Invalid video planning text field')
    return value

def outline(value):
    if set(value)!={'title','audience','language','style','aspect','target_seconds','scenes'}:
        raise ValueError('Invalid video outline fields')
    for name,limit in [('title',140),('audience',120),('language',60),('style',180)]:
        text_field(value[name],limit)
    if value['aspect'] not in ('16:9','9:16','1:1'):
        raise ValueError('Unsupported video aspect')
    if type(value['target_seconds']) is not int or value['target_seconds']<15:
        raise ValueError('Video target duration must be at least 15 seconds')
    if not isinstance(value['scenes'],list) or not value['scenes']:
        raise ValueError('Video requires ordered scenes')
    for scene in value['scenes']:
        if not isinstance(scene,dict) or set(scene)!={'title','intent'}:
            raise ValueError('Invalid scene outline')
        text_field(scene['title'],100);text_field(scene['intent'],180)
    return value

def scene_script(value):
    if set(value)!={'narration','visual','asset_source','research_needed'}:
        raise ValueError('Invalid scene script fields')
    text_field(value['narration'],1000);text_field(value['visual'],450)
    if value['asset_source'] not in ('stock','generate','either','provided'):
        raise ValueError('Invalid visual sourcing intent')
    if not isinstance(value['research_needed'],list) or len(value['research_needed'])>4:
        raise ValueError('Invalid research needs')
    for item in value['research_needed']:text_field(item,180)
    return value

class _AcceptedPlanning:
    """Durable, exact accepted-stage evidence; no executable authority."""
    def __init__(self,path):
        self.path=Path(path)
        self.path.parent.mkdir(parents=True,exist_ok=True)
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute("""CREATE TABLE IF NOT EXISTS accepted_video_stage_v1(
                identity_sha TEXT PRIMARY KEY, body TEXT NOT NULL, body_sha TEXT NOT NULL)""")
            db.execute("""CREATE TABLE IF NOT EXISTS rejected_video_stage_v1(
                identity_sha TEXT NOT NULL, attempt INTEGER NOT NULL,
                feedback TEXT NOT NULL, feedback_sha TEXT NOT NULL,
                PRIMARY KEY(identity_sha,attempt))""")

    def load(self,identity):
        key=sha(canonical(identity))
        with closing(sqlite3.connect(self.path)) as db:
            row=db.execute('SELECT body,body_sha FROM accepted_video_stage_v1 WHERE identity_sha=?',(key,)).fetchone()
        if row is None:return None
        body=strict_json(row[0])
        if (sha(canonical(body))!=row[1] or not isinstance(body,dict)
                or body.get('identity')!=identity or not isinstance(body.get('candidate'),dict)
                or not isinstance(body.get('review'),dict) or body['review'].get('accepted') is not True
                or not isinstance(body.get('proposal'),dict) or not isinstance(body.get('focus'),str)):
            raise ValueError('Saved accepted video stage evidence changed')
        return body

    def rejected(self,identity):
        key=sha(canonical(identity))
        with closing(sqlite3.connect(self.path)) as db:
            row=db.execute('SELECT attempt,feedback,feedback_sha FROM rejected_video_stage_v1 WHERE identity_sha=? ORDER BY attempt DESC LIMIT 1',(key,)).fetchone()
        if row is None:return 0,''
        attempt,feedback,digest=row
        if type(attempt) is not int or attempt<1 or sha(canonical([key,attempt,feedback]))!=digest:
            raise ValueError('Saved video rejection evidence changed')
        return attempt,feedback

    def reject(self,identity,attempt,feedback):
        key=sha(canonical(identity))
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute('INSERT INTO rejected_video_stage_v1 VALUES(?,?,?,?)',
                       (key,attempt,feedback,sha(canonical([key,attempt,feedback]))))

    def save(self,identity,candidate,proposal,focus,review):
        body={'identity':identity,'candidate':candidate,'proposal':proposal,'focus':focus,'review':review}
        payload=canonical(body);key=sha(canonical(identity))
        with closing(sqlite3.connect(self.path)) as db,db:
            db.execute('INSERT INTO accepted_video_stage_v1 VALUES(?,?,?)',(key,payload,sha(payload)))


def create_plan(client,council,request,*,review,cancelled=None,stage=None):
    source=binding(request)
    # Both existing production entry points supply the real persisted council.
    # A lightweight injected test council without a database remains supported.
    db_path=getattr(council,'db_path',None)
    if not isinstance(db_path,(str,Path)):
        return _create_plan(client,council,request,review=review,cancelled=cancelled,stage=stage,journal=None)
    root=Path(db_path).parent/'video-planning-progress'
    root.mkdir(parents=True,exist_ok=True)
    from .source_security import linked
    from .intelligence_mode_readiness import _file_guard
    lock=root/f"request-{source['request_id']}.lock"
    journal_path=root/f"request-{source['request_id']}.sqlite3"
    if linked(root) or any(os.path.lexists(path) and linked(path) for path in (lock,journal_path)):
        raise ValueError('Linked video planning progress path')
    with _file_guard(lock):
        journal=_AcceptedPlanning(journal_path)
        return _create_plan(client,council,request,review=review,cancelled=cancelled,stage=stage,journal=journal)


def _create_plan(client,council,request,*,review,cancelled,stage,journal):
    source=binding(request); original=request['prompt']
    from .specification_guard import SpecificationRejected
    from .chat_action_router import is_video_production_request,allows_video_stock
    source_policy=('Use generate for local images; do not select stock or either without an explicit request for online images. '
        if is_video_production_request(original) and not allows_video_stock(original) else '')
    def check():
        if cancelled and cancelled():raise ValueError('Video planning cancelled')
    def accepted_stage(role,prompt,key,tokens,validate,proposal_for,focus):
        check()
        if len(prompt)>7500:raise ValueError('Video planning input exceeds local context budget')
        # Keep the accepted identity compatible with earlier checkpoints.
        identity={'schema':'video-accepted-stage-v1','source':source,'role':role,
                  'key':key,'prompt_sha':sha(prompt),'tokens':tokens}
        saved=journal.load(identity) if journal else None
        if saved is not None:
            candidate=validate(saved['candidate'])
            if saved['proposal']!=proposal_for(candidate) or saved['focus']!=focus:
                raise ValueError('Saved video review no longer matches the validated proposal')
            if stage:stage('Reuse accepted '+focus)
            check()
            return candidate
        attempt,feedback=journal.rejected(identity) if journal else (0,'')
        # Bound consecutive failed proposals, not productive pages or project
        # lifetime. A later explicit retry starts from the saved correction.
        for _ in range(CORRECTIONS_PER_STAGE+1):
            check()
            instruction=prompt
            evidence=sha(canonical([source,key,prompt]))
            if attempt:
                correction='\\nCORRECT THE PREVIOUS REJECTED RESPONSE. Preserve every original requirement and return the required JSON. Feedback: '
                room=7500-len(prompt)-len(correction)
                if room<1:raise ValueError('Video correction cannot fit the exact local context')
                instruction+=correction+feedback[:room]
                evidence=sha(canonical([source,key,prompt,'correction',attempt,feedback]))
                if stage:stage('Correct '+focus+' (attempt '+str(attempt+1)+')')
            # Transport/resource failures are not malformed candidates.
            reply=council._run(client,role=role,session='video-'+str(source['request_id']),
                                evidence_sha=evidence,prompt=instruction,stage=stage,max_tokens=tokens)
            check()
            try:
                candidate=validate(obj(reply))
            except (ValueError,StageError) as error:
                feedback='Invalid structured proposal: '+str(error)[:700]
            else:
                proposal=proposal_for(candidate)
                try:
                    result=review(proposal,focus)
                except SpecificationRejected as error:
                    feedback='Sentinel rejected proposal: '+str(error)[:700]
                else:
                    if isinstance(result,dict) and result.get('accepted') is True:
                        if journal:journal.save(identity,candidate,proposal,focus,result)
                        check()
                        return candidate
                    feedback='Sentinel did not accept proposal: '+str(result.get('reason','No accepted verdict') if isinstance(result,dict) else 'No accepted verdict')[:700]
            check()
            attempt+=1
            if journal:journal.reject(identity,attempt,feedback)
        raise ValueError(f'{focus}: consecutive invalid or rejected proposals; accepted work retained for retry. {feedback}')
    long_target=requested_seconds(original)
    import math
    count=math.ceil(long_target/SCENE_SECONDS) if long_target else None
    page_size=min(count,PAGE_SCENES) if count else None
    def first_page(candidate):
        draft=check_outline_constraints(outline(candidate),original)
        if long_target and (draft['target_seconds']!=long_target or len(draft['scenes'])!=page_size):
            raise ValueError('First storyboard page does not match the requested long-video duration and scene count')
        return draft
    draft=accepted_stage('JANUS_VIDEO_OUTLINE',
        'Create a storyboard outline for the exact video brief below. No rendering or factual research has happened. '
        'Preserve stated language, target duration, aspect, audience and visual style. If unspecified use a 60 second 16:9 draft. '+
        (f'Exact target_seconds={long_target}; return only the first {page_size} scene outlines of {count} total. Subsequent pages will continue the same story. ' if long_target else 'For a short draft use 1–8 scenes. Do not silently change a requested duration. ')+
        'Return ONLY JSON with title, audience, language, style, aspect, target_seconds (integer), scenes (list of objects each with title and intent). '
        'Keep scene titles and intents short; do not include source URLs or unsupported factual claims.\nEXACT USER BRIEF:\n'+original,
        'outline',640,first_page,lambda value:value,'Video production outline')
    if long_target:
        header={k:v for k,v in draft.items() if k!='scenes'}
        while len(draft['scenes'])<count:
            offset=len(draft['scenes']);size=min(PAGE_SCENES,count-offset)
            check()
            def validate_page(page):
                if set(page)!={'scenes'} or not isinstance(page['scenes'],list) or len(page['scenes'])!=size:
                    raise ValueError('Incomplete long-video storyboard page')
                outline({**header,'scenes':page['scenes']})
                return page
            page=accepted_stage('JANUS_VIDEO_OUTLINE',
                f'Continue the same long-form storyboard. Return ONLY JSON with scenes: exactly {size} objects each with title and intent for scenes {offset+1}–{offset+size} of {count}. Each scene is approximately {SCENE_SECONDS} seconds. Build a coherent, nonrepetitive progression toward the brief; do not restart or summarize the earlier scenes.\nBRIEF:\n'+original+'\nVIDEO:\n'+canonical(header)+'\nRECENT SCENES:\n'+canonical(draft['scenes'][-PAGE_SCENES:]),
                ['outline-page',offset,sha(canonical(draft))],1000,validate_page,
                lambda page:{'outline':header,'first_scene':offset+1,'scenes':page['scenes']},
                f'Video storyboard page beginning at scene {offset+1}')
            draft['scenes'].extend(page['scenes'])
    scripts=[]
    outline_sha=sha(canonical(draft))
    prefix_sha=outline_sha
    for number,entry in enumerate(draft['scenes'],1):
        previous=scripts[-1]['narration'][-300:] if scripts else ''
        context=draft if not long_target else {**{k:v for k,v in draft.items() if k!='scenes'},
            'total_scenes':count,'first_context_scene':max(1,number-2),
            'scenes':draft['scenes'][max(0,number-3):min(count,number+2)]}
        prompt=('Write spoken narration and visual directions for just this numbered scene of the accepted storyboard. '
                'Use the user-requested language and style. Match the intended approximate duration; actual timings will come from synthesized audio later. '+(f'Aim for about {SCENE_SECONDS} seconds of spoken narration, 90–115 words if speaking English. Continue the same story; do not repeat previous narration. ' if long_target else '')+
                'Distinguish claims needing research from fictional or illustrative content. Do not invent sources, licenses or assert images have been acquired. '+source_policy+
                'Return ONLY JSON with narration (spoken text), visual (specific shot description), asset_source (stock, generate, either, or provided), '
                'research_needed (list of unresolved claims or empty list). No markdown.\n'
                'EXACT USER BRIEF:\n'+original+'\nSTORYBOARD:\n'+canonical(context)
                +'\nSCENE '+str(number)+': '+canonical(entry)+'\nPREVIOUS NARRATION END:\n'+previous)
        literal=explicit_scene_phrases(original).get(number)
        budget=short_scene_word_budget(original,draft)
        if literal or budget:
            prompt+=('\nNOW WRITE ONLY SCENE '+str(number)+': '+canonical(entry)+
                     '. Previous narration is continuity context only; do not repeat that scene. ')
            if literal:prompt+='Include the exact phrase '+repr(literal)+' in BOTH the narration and visual fields. '
            if budget:prompt+=f'For this short video aim for about {budget[2]} spoken English words (allowed {budget[0]}–{budget[1]}), not a lengthy description. '
        def validate_initial(candidate):
            result=validate_scene_binding(candidate,number,original,draft)
            if budget and len(result['narration'].split())>budget[1]:
                raise ValueError('Narration exceeds the approximate scene word budget')
            return result
        script=accepted_stage('JANUS_VIDEO_SCENE',prompt,['scene',number,outline_sha,prefix_sha],640,
            validate_initial,
            lambda value:{'scene':number,'outline':entry,'script':value},
            f'Video scene {number} narration and imagery')
        # Preserve the actual accepted creative scene. A shorter stylistically
        # valid script needs new narrative detail, not wholesale regeneration.
        extension_round=0
        while budget and len(script['narration'].split())<budget[0]:
            if extension_round>=4:
                raise ValueError('Scene narration remains too short after four independently reviewed additions; accepted work retained')
            prefix=script['narration'];words=len(prefix.split())
            remaining=budget[0]-words;maximum=budget[1]-words;wanted=budget[2]-words
            # A model can add a useful shorter sentence without making the
            # whole scene too short. Review it, retain it and ask for the
            # remaining new detail instead of repeating an identical failure.
            minimum=min(remaining,8)
            supplement_prompt=('COBBLE_VIDEO_NARRATION_SUPPLEMENT\nWrite ONLY one or two new spoken sentences that continue the accepted scene. '
                f'Add about {wanted} words (allowed {minimum}–{maximum}). The full scene still needs at least {remaining} additional words; shorter meaningful additions can be followed by another. No repeated text, filler, scene change or new unresolved factual claims. '
                'Return JSON {"addition":"new spoken text"}. Keep original wording unchanged; add a new detail or action that advances the scene. '
                '\nOWNER BRIEF: '+original+'\nSCENE: '+canonical(entry)+'\nALREADY ACCEPTED SPOKEN TEXT: '+prefix)
            def validate_supplement(value):
                if set(value)!={'addition'}:raise ValueError('Return only new narration in addition')
                text=text_field(value['addition'],500).strip()
                if not minimum<=len(text.split())<=maximum:
                    raise ValueError(f'New narration must be {minimum}–{maximum} words, received {len(text.split())}')
                from difflib import SequenceMatcher
                import re
                first=re.findall(r"\w+(?:['’]\w+)?",prefix.casefold())
                later=re.findall(r"\w+(?:['’]\w+)?",text.casefold())
                if (text.casefold() in prefix.casefold() or prefix.casefold() in text.casefold()
                    or SequenceMatcher(None,first,later,autojunk=False).find_longest_match(0,len(first),0,len(later)).size>=8):
                    raise ValueError('Do not repeat already accepted narration')
                complete={**script,'narration':prefix.rstrip()+' '+text}
                # Intermediate segments keep exact requested scene/phrases.
                # The final full scene is still checked against the entire
                # word budget and will later undergo actual measured speech.
                validate_scene_binding(complete,number,original,draft)
                return {'addition':text}
            supplement=accepted_stage('JANUS_VIDEO_SCENE',supplement_prompt,
                ['scene-narration-supplement',number,sha(canonical(script)),outline_sha,prefix_sha,extension_round],320,
                validate_supplement,
                lambda value:{'scene':number,'outline':entry,'script':{**script,'narration':prefix.rstrip()+' '+value['addition']}},
                f'Video scene {number} narration and imagery')
            script={**script,'narration':prefix.rstrip()+' '+supplement['addition']}
            extension_round+=1
        script=validate_scene_binding(script,number,original,draft,check_words=True)
        scripts.append({'scene':number,**script})
        prefix_sha=sha(canonical([prefix_sha,scripts[-1]]))
    check()
    return {'schema':SCHEMA,'binding':source,'outline':draft,'scripts':scripts,
            'status':'reviewed_draft','rendered':False,'assets_acquired':False,'audio_generated':False}

def validate_plan(request,plan):
    if (not isinstance(plan,dict) or set(plan)!={'schema','binding','outline','scripts','status','rendered','assets_acquired','audio_generated'}
        or plan['schema']!=SCHEMA or plan['binding']!=binding(request) or plan['status']!='reviewed_draft'
        or any(plan[k] is not False for k in ('rendered','assets_acquired','audio_generated'))):
        raise ValueError('Video plan identity or state changed')
    check_outline_constraints(outline(plan['outline']),request['prompt'])
    target=requested_seconds(request['prompt'])
    if target and plan['outline']['target_seconds']!=target:raise ValueError('Long video target duration changed')
    if not isinstance(plan['scripts'],list) or len(plan['scripts'])!=len(plan['outline']['scenes']):
        raise ValueError('Incomplete scene scripts')
    for n,row in enumerate(plan['scripts'],1):
        if not isinstance(row,dict) or type(row.get('scene')) is not int or row['scene']!=n:
            raise ValueError('Video scene sequence changed')
        validate_scene_binding({k:v for k,v in row.items() if k!='scene'},n,request['prompt'],plan['outline'])
    return plan

def save_plan(folder,request,plan):
    validate_plan(request,plan)
    folder=Path(folder);folder.mkdir(parents=True,exist_ok=True)
    dest=folder/f"request-{request['id']}.json"
    payload=canonical({'plan':plan,'sha256':sha(canonical(plan))}).encode('utf-8')
    from .workspace import materialization_budget
    if len(payload)>materialization_budget():raise ValueError('Video manifest exceeds available text materialization budget')
    if dest.exists():
        if dest.read_bytes()!=payload:raise ValueError('Existing video plan differs; use a new request')
        return dest
    fd,temp=tempfile.mkstemp(prefix='.video-',suffix='.tmp',dir=folder)
    try:
        with os.fdopen(fd,'wb') as f:f.write(payload);f.flush();os.fsync(f.fileno())
        os.replace(temp,dest)
    finally:
        if os.path.exists(temp):os.unlink(temp)
    return dest

def load_plan(path,request):
    path=Path(path)
    from .workspace import materialization_budget
    if path.stat().st_size>materialization_budget():raise ValueError('Video plan exceeds available text materialization budget')
    data=strict_json(path.read_text('utf-8'))
    if not isinstance(data,dict) or set(data)!={'plan','sha256'} or data['sha256']!=sha(canonical(data['plan'])):
        raise ValueError('Video plan integrity check failed')
    return validate_plan(request,data['plan'])

def describe(plan,path):
    o=plan['outline']
    lines=['Reviewed video planning draft — NOT a rendered video.',o['title'],
           f"{o['target_seconds']}s target (not measured), {o['aspect']}, {o['language']}",
           'Saved local manifest: '+str(path),'']
    for entry,row in zip(o['scenes'],plan['scripts']):
        lines.extend([f"Scene {row['scene']}: {entry['title']}",'Narration: '+row['narration'],
            'Visual: '+row['visual'],'Asset sourcing intent: '+row['asset_source']])
        if row['research_needed']:lines.append('Research needed: '+ '; '.join(row['research_needed']))
        lines.append('')
    lines.append('No images, narration audio or video have been generated; factual claims and asset rights still need verification.')
    return '\n'.join(lines)
