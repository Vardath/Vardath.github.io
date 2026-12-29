"""Staged original-song extension, reusing the installed music toolchain.

Host must supply a verified, completed ConversationStore source and actual independent
native author/reviewer adapters. No external audio ingestion or model fallback.
"""
from __future__ import annotations
import math, os, re
from pathlib import Path
from .source_binding import canonical,digest,json_file,safe,source_directory
from .semantic_source import verify_original,verify_pcm_prefix
from .retained_prefix import copy_verified_prefix
from .extension_grid import additional_rows
from .extension_score import score_for_added_phrase


class ExtensionStageExhausted(ValueError):
    """Fresh native candidates failed validation or independent review."""


def _sha(x):return digest(canonical(x).encode('utf8'))

def run_extension(state,request,source,prior_request,ledger_evidence,target_seconds,*,author,review,cancelled,stage):
    from .extension_request import recognize
    intent=recognize(request.get("prompt",""))
    if intent is None or intent.target(source.seconds)!=target_seconds:raise ValueError("Extension duration must match the actual owner request")
    from deepthort_local import long_music as c
    from deepthort_local.music_structure_audit import build_audit,score_shapes
    from deepthort_local.media_exports import requested_formats,export,join_song_midi
    from deepthort_local.intelligence_mode_readiness import _file_guard
    from deepthort_local.specification_guard import SpecificationRejected
    if request.get('project')!=source.project or request.get('chat_id')!=source.chat_id or type(request.get('id')) is not int or request['id']<=source.request_id:
        raise ValueError('Extension must be a new job in the source conversation')
    if request.get('attachments') not in (None,[], '[]'):raise ValueError('Uploaded music requires its separate authorized intake path')
    original,scope=source_directory(state,source,prior_request)
    original_cells=[]
    verified,plan,old_rows,old_receipts=verify_original(original,scope,source,composer=c,audit_builder=build_audit,verified_cells=original_cells)
    if verified!=ledger_evidence:raise ValueError('Original composition no longer matches trusted completed-job ledger')
    tempo=verified['tempo'];new_rows=additional_rows(old_rows,source.seconds,target_seconds,tempo,rate=c.RATE,ppq=c.PPQ,max_segment_seconds=c.MAX_SEGMENT_SECONDS,max_ticks=c.arrangement.MAX_TICKS)
    ext_scope={'schema':'cobble-song-extension-v1','id':request['id'],'project':source.project,'chat_id':source.chat_id,
               'prompt_sha256':digest(request['prompt'].encode('utf8')),'target_seconds':target_seconds,'source_request_id':source.request_id,
               'source_scope_sha256':source.scope_sha256,'source_receipt_sha256':source.receipt_sha256,
               'source_evidence_sha256':_sha(verified)}
    base=Path(state)/'long-music-extensions';base.mkdir(exist_ok=True);safe(base,directory=True)
    root=base/('request-'+str(request['id'])+'-'+_sha(ext_scope)[:20]);root.mkdir(exist_ok=True);safe(root,directory=True)
    lock=root/'.owner.lock'
    if os.path.lexists(lock):safe(lock)
    def stop():
        if cancelled():raise ValueError('Extension cancelled; approved stages retained')
    def accepted(name,prompt,check,proposal,budget,attempts=4):
        stop();path=root/(name+'.json');identity={'scope':ext_scope,'name':name,'prompt_sha256':digest(prompt.encode('utf8'))}
        if path.exists() or path.is_symlink():
            saved,_=json_file(path)
            if (saved.get('identity')!=identity or saved.get('candidate_sha256')!=_sha(saved.get('candidate')) or saved.get('review',{}).get('accepted') is not True):
                raise ValueError('Extension approval differs from current source or request')
            candidate=saved['candidate'];check(candidate)
            if saved.get('reviewed_proposal_sha256')!=_sha(proposal(candidate)):raise ValueError('Actual reviewed extension score differs')
            return candidate
        feedback=''
        for attempt in range(attempts):
            stop();actual=prompt+(f'\nRejected: {feedback[:350]}. Correct this stage.' if attempt else '')
            try:
                candidate=author(name,identity,attempt,actual,budget)
                check(candidate);p=proposal(candidate)
                verdict=review(p,name)
                if not isinstance(verdict,dict) or verdict.get('accepted') is not True:
                    raise ValueError(verdict.get('reason','Independent review did not accept') if isinstance(verdict,dict) else 'Missing independent review')
            except (ValueError,TypeError,KeyError,SpecificationRejected) as e:feedback=str(e);continue
            stop();c.write_once(path,{'identity':identity,'candidate':candidate,'candidate_sha256':_sha(candidate),
               'reviewed_proposal_sha256':_sha(p),'review':verdict});return candidate
        raise ExtensionStageExhausted('Extension stage did not pass: '+name+': '+feedback[:350])
    with _file_guard(lock):
        c.write_once(root/'scope.json',ext_scope)
        copy_verified_prefix(original,root,verified,cancelled=cancelled,stage=stage)
        # Force stable existing instruments, theme and tempo. Native author
        # plans only the new material, not a replacement arrangement.
        instrumentation={k:plan[k] for k in ('title','theme','parts')}
        count=len(new_rows);lo=min(count,3 if count<36 else 4);hi=min(count,8)
        old_context=[{k:s[k] for k in ('name','development')} for s in plan['sections']]
        prompt=('COBBLE_LONG_MUSIC_SECTION_WEIGHTS\nPlan genuinely new continuation sections for the finished original song. Retain theme, instrumentation and tempo. '
                'Develop a fresh musical idea, with a natural continuation and resolved ending; do not loop or rewrite earlier parts. Choose '+str(lo)+' to '+str(hi)+' sections. '
                'Return JSON {sections:[{name,development,weight}]} with weights 1–10.\nORIGINAL: '+canonical(instrumentation)+'\nEARLIER STRUCTURE: '+canonical(old_context)+'\nOWNER BRIEF: '+request['prompt'])
        def allocated(v):return c.allocate_sections(instrumentation,v,new_rows)
        selection=accepted('Music extension structure',prompt,allocated,lambda v:{'original':old_context,'new':allocated(v),'target_seconds':target_seconds},1024)
        new_plan=allocated(selection)
        combined_plan={**plan,'sections':plan['sections']+[{**s,'name':'Extension: '+s['name']} for s in new_plan['sections']]}
        used=set();relative=set();last=None;first=None
        for row,r in zip(old_rows,old_receipts):
            raw=(root/f"phrase-{row['index']:04d}"/'section.mid').read_bytes();value=c.arrangement.inspect(raw)
            used.add(r['score_sha256']);relative.add(score_shapes(value)['transposition_invariant']);last=value
            if first is None:first=value
        def motif(score,tail=False):
            return [{'name':p['name'],'notes':p['notes'][-8:] if tail else p['notes'][:8]} for p in score['parts']]
        vocal_requested=any('vocal_score_sha256' in r for r in old_receipts)
        lexicon=None;previous_line='';used_lyrics=set()
        if vocal_requested:
            from deepthort_local.lyric_singing import ensure_dictionary,read_lexicon,allocate_lyrics
            lexicon=read_lexicon(ensure_dictionary(state,cancelled))
            for row in old_rows:
                vocal,_=json_file(root/f"phrase-{row['index']:04d}"/'vocal-score.json');previous_line=vocal['line'];used_lyrics.add(previous_line.casefold())
        receipts=list(old_receipts);new_approvals=[];previous_cells=original_cells[-1];theme_cells=original_cells[0]
        for row in new_rows:
            stop();idx=row['index'];group=c.segment_structure(combined_plan,idx);name=f'Music extension phrase {idx}'
            parts=[{'name':p['name'],'program':p['program']} for p in plan['parts']]
            context=motif(last,True);opening=motif(first)
            prompt=('COBBLE_LONG_MUSIC_CELLS\nCompose NEW musical cells continuing this actual finished original. Retain compatible musical identity, develop the theme, do not repeat or merely transpose the previous phrase. '
                    'Return JSON {parts:[{name,A,B,C,velocity,rhythm}],progression}. Each cell exactly four note names (e.g. C4, D4, E4, G4). Use distinct cells and an A/B/C progression exactly BAR COUNT characters, velocity 45–110, rhythm quarters/eighths/held/syncopated. '
                    '\nPARTS: '+canonical(parts)+'\nBAR COUNT: '+str(math.ceil(row['beats']/4))+'\nBPM: '+str(tempo)+'\nTHEME: '+plan['theme']+'\nORIGINAL OPENING MOTIF: '+canonical(opening)+'\nPRECEDING ENDED NOTES: '+canonical(context)+'\nSECTION DEVELOPMENT: '+group['development']+'\nEXACT NEW PHRASE TICKS: '+str(row['ticks'])+'\nOWNER BRIEF: '+request['prompt'])
            def measures(v):
                raw,spec,h=score_for_added_phrase(v,plan,tempo,row,composer=c);score=c.arrangement.inspect(raw);shape=score_shapes(score)['transposition_invariant']
                if h in used or shape in relative:raise ValueError('New phrase repeats an existing exact or transposed musical shape')
                return raw,spec,h,score,shape
            def proposal(v):
                raw,spec,h,score,shape=measures(v)
                return {'source_theme':plan['theme'],'original_opening':opening,'previous_end':context,'section':group,
                        'actual_new_score':score,'actual_new_score_sha256':h,'instruments':plan['parts'],'source_tempo':tempo,
                        'exact_new_phrase_frames':row['frames'],'final_phrase':idx==len(old_rows)+len(new_rows)}
            selection_name=name+' selection'
            approved_name=name
            direct_path=root/(name+'.json');selection_path=root/(selection_name+'.json')
            if os.path.lexists(direct_path) and os.path.lexists(selection_path):
                raise ValueError('Extension phrase has conflicting approvals')
            try:
                # Preserve strict identity checks on any existing direct approval.
                # A model-selected tool variation is a separate durable stage.
                if os.path.lexists(selection_path):
                    raise ExtensionStageExhausted('Resume approved musical variation')
                value=accepted(name,prompt,measures,proposal,768,attempts=2)
            except ExtensionStageExhausted:
                # Use the original composer's existing composition tools on
                # actual approved original cells, not invented or copied audio.
                # For a fractional final beat, build options on the whole-beat
                # grid but validate and review the exact clipped score.
                full_row=dict(row,ticks=row['beats']*c.PPQ,frames=row['beats']*(c.RATE*60//tempo))
                options=[];seen=set()
                def continuation_seed(v):
                    # A one-bar original may have only 'A' in its progression.
                    # Its other approved cells remain available; offer a
                    # contrasting progression for the longer new phrase.
                    return {**v,'progression':'ABC'} if len(set(v['progression']))<2 else v
                previous_seed=continuation_seed(previous_cells);theme_seed=continuation_seed(theme_cells)
                for a,b in ((previous_seed,theme_seed),(theme_seed,previous_seed)):
                    try:offered=c.variation_candidates(a,b,plan,tempo,full_row,used)
                    except ValueError:continue
                    for option in offered:
                        try:_,_,h,_,shape=measures(option['score'])
                        except ValueError:continue
                        if shape in seen:continue
                        seen.add(shape);options.append({**option,'id':str(len(options)+1)})
                        if len(options)==4:break
                    if len(options)==4:break
                if not options:raise ValueError('No distinct source-based continuation passed the exact musical score checks')
                choices={x['id']:x for x in options}
                choice_prompt=('COBBLE_LONG_MUSIC_CHOICE\nChoose which exact original musical variation best extends the actual theme without repeating it. '
                    'These are different checked compositional developments of previously approved original cells, not copied audio. '
                    'Keep the source instruments and musical identity, develop the section and resolve the ending where appropriate. '
                    'Return ONLY JSON {"choice":"id"}.\nCHOICES: '+canonical(options)+'\nSECTION DEVELOPMENT: '+group['development']+
                    '\nOWNER BRIEF: '+request['prompt']+'\nPHRASE: '+str(idx)+' of '+str(len(old_rows)+len(new_rows)))
                def checked_choice(v):
                    if not isinstance(v,dict) or set(v)!={'choice'} or not isinstance(v['choice'],str) or v['choice'] not in choices:
                        raise ValueError('Choose an offered verified musical variation')
                    return measures(choices[v['choice']]['score'])
                def choice_proposal(v):
                    checked_choice(v);chosen=choices[v['choice']]
                    return {**proposal(chosen['score']),'compositional_development':chosen['development'],'chosen_option':v['choice']}
                selected=accepted(selection_name,choice_prompt,checked_choice,choice_proposal,128)
                value=choices[selected['choice']]['score'];approved_name=selection_name
            raw,spec,h,score,shape=measures(value)
            used.add(h);relative.add(shape);last=score;previous_cells=value
            vocal=None
            if vocal_requested:
                lp=('COBBLE_LONG_MUSIC_LYRICS\nWrite a new short original English lyric continuing the theme and prior line, with a singable melody of four to eight note names. Do not repeat earlier lyrics. '
                    'Return JSON {line,melody}.\nTHEME: '+plan['theme']+'\nPRIOR LINE: '+previous_line+'\nSECONDS: '+str(row['frames']/c.RATE)+'\nOWNER BRIEF: '+request['prompt'])
                def lyric_check(v):
                    a=allocate_lyrics(v,lexicon,row,tempo,c.PITCH_NAMES)
                    if a['line'].casefold() in used_lyrics:raise ValueError('Write a new lyric line')
                    return a
                name_l=name+' lyrics';v=accepted(name_l,lp,lyric_check,lambda v:{'source_theme':plan['theme'],'prior_line':previous_line,'new_lyric':lyric_check(v)},512)
                vocal=lyric_check(v);previous_line=vocal['line'];used_lyrics.add(previous_line.casefold())
                new_approvals.append(name_l)
            receipts.append(c.render_phrase(root,row,raw,spec,h,cancelled=cancelled,stage=stage,vocal=vocal,bpm=tempo));new_approvals.append(approved_name)
        rows=old_rows+new_rows;report,dest=c.assemble(root,rows,receipts,len(plan['parts'])+int(vocal_requested),target_seconds,cancelled=cancelled,stage=stage)
        actual_prefix={name:verify_pcm_prefix(original/'complete'/name,dest/name,source.seconds*c.RATE,target_seconds*c.RATE) for name in verified['audio']}
        audit=build_audit(root,combined_plan,rows,receipts);c.write_once(dest/'music-structure-audit.json',audit)
        outputs=[]
        for fmt in requested_formats(request['prompt'],'audio'):
            stop()
            if fmt=='midi':output,_=join_song_midi(root,rows,receipts,target_seconds,tempo,cancelled=cancelled)
            elif fmt=='wav':output=dest/'mix.wav'
            else:output,_=export(dest/'mix.wav',fmt,'audio',cancelled=cancelled)
            outputs.append(str(output))
        # Check the original again after output, not just a copied file name.
        final_verified,*_=verify_original(original,scope,source,composer=c,audit_builder=build_audit)
        if final_verified!=verified:raise ValueError('Original changed while extension was produced')
        extension_report={'schema':'cobble-song-extension-receipt-v1','scope':ext_scope,'original_preserved':True,'original_pcm_prefix_sha256':actual_prefix,'new_phrase_count':len(new_rows),'new_approvals':new_approvals,'completed_receipt_sha256':_sha(report),'output_paths':outputs,'aesthetic_or_listening_quality_verified':False}
        c.write_once(dest/'extension-receipt.json',extension_report)
        return extension_report,dest
