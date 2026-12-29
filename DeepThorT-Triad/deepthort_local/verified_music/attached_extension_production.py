"""Staged owner-provided PCM extension, using independent native original composition.

The supplied recording is retained verbatim, never transcribed or reconstructed.
A private child production scope is distinct from the user's conversation record.
Only a verified independent native original segment can enter final assembly.
"""
from __future__ import annotations
import array, math, sys, wave
from pathlib import Path
from .source_binding import canonical,digest,hash_file,safe,source_directory
from .extension_request import Source
from .semantic_source import approved,verify_original
from .exact_prefix_assembly import assemble
from .wav_intake import _inspect

def _stop(cancelled):
    if cancelled():raise ValueError('Attached song extension cancelled; verified stages retained')

def broad_profile(path):
    """Non-reproducing aggregate acoustic measurements, not notes or motifs."""
    count=0; energy=0; peak=0; crossings=0; last=None
    with wave.open(str(path),'rb') as f:
        channels,width=f.getnchannels(),f.getsampwidth()
        if channels not in (1,2) or width not in (1,2,3,4):
            raise ValueError('Unexpected PCM profile')
        full_scale=1<<(width*8-1)
        while raw:=f.readframes(8192):
            if width==2:
                data=array.array('h',raw)
                if sys.byteorder!='little':data.byteswap()
            elif width==1:data=[x-128 for x in raw]
            else:data=[int.from_bytes(raw[i:i+width],'little',signed=True) for i in range(0,len(raw),width)]
            for i in range(0,len(data),channels):
                vals=data[i:i+channels];m=sum(vals)//channels
                if last is not None and (m>=0)!=(last>=0):crossings+=1
                last=m;energy+=m*m;peak=max(peak,*(abs(v) for v in vals));count+=1
    if not count or not peak:raise ValueError('Attached recording contains no measured signal')
    return {'rms_dbfs':round(20*math.log10(max(1,math.sqrt(energy/count))/full_scale),1),
        'peak_dbfs':round(20*math.log10(peak/full_scale),1),
        'mean_zero_crossings_per_frame':round(crossings/max(1,count-1),4)}

def _scope_child(state,request,source_receipt,profile,seconds):
    from deepthort_local import long_music as c
    if not isinstance(request.get('prompt'),str) or len(request['prompt'])>2400:
        raise ValueError('Attached extension brief is too long for this native composer')
    # Receipt hash includes the private source nonce and exact owner request.
    binding={'schema':'cobble-attached-extension-v1','request_id':request['id'],
        'source_receipt_sha256':digest(canonical(source_receipt).encode('utf8')),
        'project':request['project'],'chat_id':request['chat_id'],'new_seconds':seconds,
        'profile':profile}
    base=Path(state)/'attached-audio-extensions';base.mkdir(exist_ok=True);safe(base,directory=True)
    root=base/('request-'+str(request['id'])+'-'+digest(canonical(binding).encode('utf8'))[:20])
    root.mkdir(exist_ok=True);safe(root,directory=True)
    c.write_once(root/'scope.json',binding)
    # Only the synthetic production instruction carries a duration; the
    # original brief remains separately bound, not embedded as a second
    # competing time request. Explicit style in it is supplied via review.
    child={**{k:request[k] for k in ('id','project','chat_id')},'mode':'chat','attachments':[],
        'prompt':f'Compose an original instrumental song of {seconds} seconds, without vocals. Create a new musical development with a compatible atmosphere and a deliberate ending. '
            + 'Do not transcribe or reproduce any recording, song, melody, hook, lyrics or missing music. '
            + 'Broad source audio observations: '+canonical(profile)+'.'}
    return root,binding,child

def run(state,conversations,request,client,council,*,review,cancelled,stage):
    from deepthort_local import long_music as c
    from deepthort_local.music_structure_audit import build_audit
    from deepthort_local.media_exports import requested_formats,export
    from deepthort_local.intelligence_mode_readiness import _file_guard
    _stop(cancelled)
    src,receipt=conversations.verified_attached_song(request)
    a=receipt['audio'];delta=receipt['target_frames']-a['frames']
    if delta<=0:raise ValueError('New development must be longer than zero')
    seconds=(delta+a['sample_rate']-1)//a['sample_rate']
    if seconds<=0:raise ValueError('New development must be longer than zero')
    formats=requested_formats(request['prompt'],'audio')
    if 'midi' in formats:
        raise ValueError('The attached waveform has no verified original MIDI score; a complete MIDI version cannot be made without reconstructing it.')
    if a['bits']!=16 and any(f!='wav' for f in formats):
        raise ValueError('Non-16-bit attached recordings currently retain exact original PCM in WAV; requested additional export requires separate verified codec support.')
    profile=broad_profile(src)
    root,binding,child=_scope_child(state,request,receipt,profile,seconds)
    lock=root/'.owner.lock'
    if lock.exists() or lock.is_symlink():safe(lock)
    with _file_guard(lock):
        _stop(cancelled)
        stage('Compose independent new material using the installed native music workflow')
        def independent_review(proposal,focus):
            return review({'new_original_music':proposal,'broad_audio_profile':profile,
                'owner_extension_request':request['prompt'],'source_notes_or_melody_provided':False,
                'retained_source_frames':a['frames'],'new_segment_target_frames':delta,
                'target_total_frames':receipt['target_frames'],'target_sample_rate':a['sample_rate'],
                'generated_new_segment_seconds_before_exact_tail_trim':seconds},
                'Attached extension (new section only; original recording retained unchanged): '+focus)
        c.produce(root,child,client,council,review=independent_review,cancelled=cancelled,stage=stage)
        scope={'id':child['id'],'project':child['project'],'chat_id':child['chat_id'],
            'prompt_sha256':digest(child['prompt'].encode('utf8')),'seconds':seconds}
        sh=digest(canonical(scope).encode('utf8'))
        folder=root/'long-music'/('request-'+str(child['id'])+'-'+sh[:20])
        safe(folder,directory=True);safe(folder/'complete',directory=True)
        plan,_=approved(folder,scope,'Music song structure' if (folder/'Music song structure.json').exists() else 'Music instrumentation')
        source=Source(child['id'],child['project'],child['chat_id'],plan['title'],
            'cobble-original',seconds,sh,hash_file(folder/'complete'/'receipt.json'))
        verified_folder,verified_scope=source_directory(root,source,child)
        evidence,*_=verify_original(verified_folder,verified_scope,source,composer=c,audit_builder=build_audit)
        native_segment=verified_folder/'complete'/'mix.wav'
        from .new_segment_pcm import convert
        segment,audio=convert(native_segment,root,a,delta,cancelled=cancelled,stage=stage)
        segment_receipt={'provenance':'cobble-original-new-segment','native_generation_verified':True,
            'sha256':hash_file(segment),'audio':audio,'native_mix_sha256':hash_file(native_segment),
            'verified_native_evidence':evidence}
        c.write_once(root/'new-segment-receipt.json',segment_receipt)
        _stop(cancelled)
        # Revalidate original owner receipt after independent generation.
        again,actual=conversations.verified_attached_song(request)
        if again!=src or actual!=receipt:raise ValueError('Authorized source changed')
        stage('Assemble original recording and independently generated new material')
        output=root/'extended.wav'
        proof=assemble(src,receipt,segment,segment_receipt,output,cancel=cancelled)
        outputs=[]
        for fmt in formats:
            _stop(cancelled)
            if fmt=='wav':outputs.append(str(output))
            else:
                p,_=export(output,fmt,'audio',cancelled=cancelled);outputs.append(str(p))
        _stop(cancelled)
        c.write_once(root/'extension-receipt.json',{'scope':binding,'proof':proof,
             'segment_evidence_sha256':digest(canonical(segment_receipt).encode('utf8')),
             'outputs':outputs,'musical_similarity_or_instrument_match_verified':False})
        return f"Preserved the exact supplied PCM recording and added {delta/a['sample_rate']:.6g} seconds of independently composed original material. Verified total: {proof['seconds']} seconds. Output(s): {', '.join(outputs)}. Instrument and thematic similarity require listening; no source notes were reconstructed."
