"""Actual desktop/mobile conversation adapter for verified original music.

Completed in-app original recordings or explicitly captured owner attachments.
No arbitrary filesystem source nor third-party composition reconstruction.
"""
from __future__ import annotations
import re
from pathlib import Path
from .extension_request import Source, recognize, select_source
from .source_binding import canonical,digest,hash_file,safe,source_directory
from .semantic_source import approved,verify_original
from .completed_source_ledger import register,candidates
from .extension_production import run_extension

def extension_command(text):
    """Keep ambiguous extension requests out of the new-song router."""
    try:return recognize(text) is not None
    except ValueError:return True

def music_work_command(text):
    """Only explicit new/extension production, never ordinary music advice."""
    if extension_command(text):return True
    from deepthort_local.long_music import requested_song_seconds
    try:return requested_song_seconds(text) is not None
    except ValueError:return True

def submission_audio_capture(prompt, attachments):
    """Host submission marker; never accepts an arbitrary source path from text.

    Actual transactional capture validates all source bytes and intent again.
    Keep replay free of filesystem reads.
    """
    if not attachments:
        return False
    if not extension_command(prompt):
        return False
    if len(attachments)!=1 or Path(attachments[0]).suffix.casefold()!='.wav':
        raise ValueError('Attach exactly one PCM WAV for an attached song extension.')
    from .wav_intake import _binding
    import json
    _binding({'id':1,'project':'submission','chat_id':'submission','mode':'chat',
              'prompt':prompt,'attachments':json.dumps(list(attachments))},recognize)
    return True

def register_completed_original(state, conversations, request, *, stage, cancelled):
    from deepthort_local import long_music as c
    from deepthort_local.music_structure_audit import build_audit
    seconds=c.requested_song_seconds(request['prompt'])
    if not seconds or request.get('mode')!='chat':raise ValueError('Not an original song request')
    if cancelled():raise ValueError('Original registration cancelled')
    scope={'id':request['id'],'project':request['project'],'chat_id':request['chat_id'],
           'prompt_sha256':digest(request['prompt'].encode('utf8')),'seconds':seconds}
    sh=digest(canonical(scope).encode('utf8'))
    base=Path(state);safe(base,directory=True);base=base/'long-music';safe(base,directory=True)
    root=base/('request-'+str(request['id'])+'-'+sh[:20]);safe(root,directory=True)
    safe(root/'complete',directory=True)
    plan,_=approved(root,scope,'Music song structure' if (root/'Music song structure.json').exists() else 'Music instrumentation')
    source=Source(request['id'],request['project'],request['chat_id'],plan['title'],'cobble-original',
                  seconds,sh,hash_file(root/'complete'/'receipt.json'))
    original,actual_scope=source_directory(state,source,request)
    stage('Verify original score and outputs; register exact completed song for future extensions')
    evidence,*_=verify_original(original,actual_scope,source,composer=c,audit_builder=build_audit)
    if cancelled():raise ValueError('Original registration cancelled')
    with conversations._db() as db:register(db,request,source,evidence)
    return source

def resolve_completed_original(conversations, request):
    if request.get('mode')!='chat':raise ValueError('Extensions require a chat request')
    if request.get('attachments') not in (None,[], '[]'):
        raise ValueError('Uploaded audio requires a separate verified intake; no existing song was chosen.')
    intent=recognize(request['prompt'])
    if intent is None:raise ValueError('Specify a song extension and desired total or added duration')
    current=conversations.get(request['id'])
    if not current or any(current.get(k)!=request.get(k) for k in ('project','chat_id','prompt','mode')) or current.get('state')!='running':
        raise ValueError('Current extension request is not the active matching conversation')
    if re.search(r'(?i)(?:[a-z]:[\\/]|\b(?:from|using)\s+(?:the\s+)?(?:file|uploaded|attached)\b|\b[^\s]+\.(?:wav|mp3|flac|midi?|ogg|aac|m4a)\b)',intent.source_hint):
        raise ValueError('An explicit external audio source needs its separate authorized intake path. No local original was substituted.')
    named=re.findall(r'["“]([^"”]+)["”]',intent.source_hint)
    if len(named)>1:raise ValueError('Identify one original composition title')
    explicit=re.findall(r'\brequest\s*#\s*([1-9]\d*)\b',request['prompt'],re.I)
    if len(explicit)>1:raise ValueError('Identify one completed original request number')
    with conversations._db() as db:
        rows=candidates(db,request['project'],request['chat_id'],before_id=request['id'])
    if not rows:raise ValueError('No verified completed original song in this conversation. Create and finish one here first.')
    eligible=[s for s,_ in rows if not named or s.title.casefold()==named[0].strip().casefold()]
    try:source=select_source(eligible,project=request['project'],chat_id=request['chat_id'],
                             explicit_request_id=int(explicit[0]) if explicit else None)
    except ValueError as exc:
        choices='; '.join(f'request #{s.request_id}: {s.title} ({s.seconds} seconds)' for s,_ in rows)
        raise ValueError(str(exc)+'. Available originals: '+choices) from exc
    prior=conversations.get(source.request_id)
    if not prior or prior['state']!='responded':raise ValueError('Original request is no longer completed')
    evidence=next(e for s,e in rows if s==source)
    return source,prior,evidence,intent.target(source.seconds)

def produce_extension(state,conversations,request,client,council,*,review,cancelled,stage):
    if request.get('attachments') not in (None,[], '[]'):
        from .attached_extension_production import run
        return run(state,conversations,request,client,council,review=review,cancelled=cancelled,stage=stage)
    from deepthort_local.chat_action_router import typed_model_json
    source,prior,evidence,target=resolve_completed_original(conversations,request)
    def author(name,identity,attempt,prompt,budget):
        if cancelled():raise ValueError('Extension cancelled')
        response=council._run(client,role='JANUS_LONG_MUSIC_'+name.upper(),
            session='long-music-extension-'+str(request['id']),
            evidence_sha=digest(canonical([identity,attempt,prompt]).encode('utf8')),
            prompt=prompt,stage=stage,max_tokens=budget)
        return typed_model_json(response)
    receipt,dest=run_extension(state,request,source,prior,evidence,target,author=author,
        review=review,cancelled=cancelled,stage=stage)
    return (f"Extended {source.title} from {source.seconds} to {target} seconds. "
            f"Preserved the original decoded mix and all stems exactly; added {receipt['new_phrase_count']} newly reviewed musical phrases. "
            f"Requested output(s): {', '.join(receipt['output_paths'])}. "
            f"Playable mix: {dest/'mix.wav'}. The original was not changed. "
            "Exact length and retained source were verified; musical quality requires listening.")
