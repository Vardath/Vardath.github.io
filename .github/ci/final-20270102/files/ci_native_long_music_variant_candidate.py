"""Exact installed-broker instrumental composition with independent native review and measured stereo output."""
from __future__ import annotations
import json
import threading
from pathlib import Path
from tempfile import TemporaryDirectory

ROLES=('janus','sentinel')

VARIETY_BRIEFS={
    257:(2,120,"Compose an original 257 second instrumental song at 120 BPM with two instruments, resonant hammered strings and a mellow woodwind. Begin with an inquisitive motif, develop it into a contrasting procession, then return transformed. Make distinct melodic and rhythmic shapes. Export as MP3 and FLAC and MIDI."),
    668:(3,75,"Create an original 668 second instrumental track at 75 BPM for three instruments: a low bowed drone, wooden flute and soft struck bell. Use an evolving nocturnal chamber texture with rhythmic contrast, recurring motifs and a quiet resolved ending."),
    1273:(2,60,"Write an original 1273 second instrumental song at 60 BPM, using two instruments: a bright struck reed and a resonant low string. Shape it as a slow exploratory journey with several contrasting sections, a recognisable developed motif, rhythmic contrast and a considered final cadence."),
}
VARIETY_VOCAL=(42,2,60,"Compose an original 42 second song at 60 BPM with two instruments, soft plucked strings and a mellow bell, and a synthetic sung English voice. Write new words about a gardener returning after rain. Export as WAV and MIDI.")


def probe(process,health,temp,seconds,*,vocal=False,variant=False):
    from deepthort_local.client import LocalModelClient
    from deepthort_local.reasoning_council import ReasoningCouncil,sha
    from deepthort_local.specification_guard import inspect_proposal
    from deepthort_local.long_music import produce,requested_song_seconds,inspect_wave,RATE
    from deepthort_local.triad_job import verify_root_cap
    brief=(f"Compose a {seconds//60} minute instrumental song at 120 BPM in an atmospheric fantasy style, "
           "with two instruments: a plucked melody and soft bass. Develop a memorable theme through distinct "
           "musical sections into a resolved ending, with contrasting melodic contours and at least two rhythmic patterns.")
    if vocal:
        brief=(f"Compose a {seconds} second fantasy song at 120 BPM with two instruments, plucked melody and soft bass, and a synthetic sung English voice. "
               "Write original words about a night journey under the stars, with a resolved ending. Export as WAV and MIDI.")
    elif seconds==180:brief+=' Export as MP3 and FLAC and MIDI.'
    expected_parts=2
    expected_bpm=120
    export_required=seconds==180 and not vocal
    if variant:
        if vocal:
            target,expected_parts,expected_bpm,brief=VARIETY_VOCAL
            if target!=seconds:raise ValueError('Wrong varied vocal duration')
        else:
            expected_parts,expected_bpm,brief=VARIETY_BRIEFS[seconds]
            export_required=seconds==257
    if requested_song_seconds(brief)!=seconds:raise ValueError('Ordinary chat did not select exact duration')
    verify_root_cap(include_cpu=True)
    with TemporaryDirectory(prefix='cobble-native-long-music-',dir=temp) as directory:
        work=Path(directory);project=work/'project';project.mkdir()
        request={'id':1,'project':str(project),'chat_id':'synthetic-long-music','prompt':brief}
        calls=[]
        class Observed(LocalModelClient):
            def chat_as(self,role,session,prompt,max_tokens=96,**kwargs):
                if role not in ROLES:raise ValueError('Unexpected long music composition role')
                report=health()
                if report['pid']!=process.pid or process.poll() is not None:raise RuntimeError('Owned broker exited')
                pid=report['models'][role]['pid']
                done=threading.Event();seen=[]
                def observe():
                    while not done.is_set():
                        try:
                            h=health()
                            if h.get('pid')==process.pid and h.get('models',{}).get(role,{}).get('pid')==pid:
                                for row in h.get('active_generations',[]):
                                    if row.get('role')==role and row.get('max_tokens')==max_tokens:
                                        seen.append(row['request_id'])
                        except (OSError,ValueError,RuntimeError,KeyError):
                            pass
                        done.wait(.08)
                observer=threading.Thread(target=observe);observer.start()
                try:answer=super().chat_as(role,session,prompt,max_tokens=max_tokens,**kwargs)
                finally:
                    done.set();observer.join(timeout=5)
                if observer.is_alive() or health()['models'][role]['pid']!=pid:
                    raise RuntimeError('Model identity changed during observed music generation')
                receipt=dict(role=role,pid=pid,budget=max_tokens,observed=bool(seen),
                                  native_request_ids=sorted(set(seen)),prompt_sha256=sha(prompt),answer=answer)
                calls.append(receipt)
                # Only fixed owned synthetic fixtures: keep actual per-call
                # evidence immediately, including rejected opening scores.
                print('CI_NATIVE_MUSIC_RESPONSE '+json.dumps(receipt,ensure_ascii=False),flush=True)
                return answer

        client=Observed(work/'chat.sqlite3')
        db=work/'council.sqlite3';council=ReasoningCouncil(db)
        def reviewer(proposal,focus):
            return inspect_proposal(council,client,original=brief,project=str(project),session='synthetic-music-review',
                                    focus=focus,proposal=json.dumps(proposal,ensure_ascii=False),kind='plan')
        message=produce(work,request,client,council,review=reviewer,cancelled=lambda:False,stage=lambda s:print(s,flush=True))
        folders=list(work.glob('long-music/request-*/complete'))
        if len(folders)!=1:raise ValueError('No unique completed playable song')
        dest=folders[0];receipt=json.loads((dest/'receipt.json').read_text('utf8'))
        if receipt['target_seconds']!=seconds or receipt['frames']!=seconds*RATE or receipt['duration_seconds']!=seconds:
            raise ValueError('Actual rendered song length mismatch')
        if len(receipt['audio'])!=(expected_parts+1+int(vocal)):raise ValueError('Expected synchronized instruments, requested vocal track and stereo mix')
        for name,row in receipt['audio'].items():
            if inspect_wave(dest/name,seconds*RATE,require_signal=name=='mix.wav')!=row:
                raise ValueError('Complete sound file hash/samples disagree')
        stages=list(dest.parent.glob('Music phrase * composition.json'))+list(dest.parent.glob('Music phrase * variation.json'))+list(dest.parent.glob('Music phrase * selection.json'))
        if len(stages)!=receipt['segment_count']:raise ValueError('Unreviewed musical phrase')
        bar_receipts=[json.loads(p.read_text('utf8')) for p in sorted(dest.parent.glob('phrase-*/receipt.json'))]
        if sum(r['grid']['frames'] for r in bar_receipts)!=seconds*RATE:
            raise ValueError('Phrase timeline does not cover requested duration')
        if [r['grid']['start_frame'] for r in bar_receipts]!=[sum(q['grid']['frames'] for q in bar_receipts[:i]) for i in range(len(bar_receipts))]:
            raise ValueError('Phrase timeline not contiguous')
        if any(r['grid']['frames']*expected_bpm!=r['grid']['beats']*RATE*60 for r in bar_receipts):
            raise ValueError('Rendered phrase tempo differs from request')
        if len(bar_receipts)!=receipt['segment_count']:raise ValueError('Missing actual phrase receipt')
        if len({r['score_sha256'] for r in bar_receipts})!=len(bar_receipts):raise ValueError('Complete repeated scores are not original variations')
        form=json.loads((dest/'music-structure-audit.json').read_text('utf8'))
        form_phrases=[p for section in form['sections'] for p in section['phrases']]
        if (form['phrase_count']!=receipt['segment_count'] or
            [p['midi_sha256'] for p in form_phrases]!=[r['midi_sha256'] for r in bar_receipts] or
            form['aesthetic_or_listening_quality_verified'] is not False):
            raise ValueError('Actual score-structure audit was not bound to all rendered phrases')
        if seconds>=180 and (form['distinct_relative_pitch_timing_shapes']<2 or form['distinct_rhythm_shapes']<2):
            raise ValueError('Long musical form lacks actual relative melodic or rhythmic contrast')
        requested_export_evidence={}
        lyric_evidence=None
        if vocal:
            from deepthort_local.lyric_singing import SHA
            lyrics=json.loads((dest/'lyrics-and-vocal-score.json').read_text('utf8'))
            phrase_stages=list(dest.parent.glob('Music phrase * lyrics.json'))
            if len(phrase_stages)!=receipt['segment_count'] or len(lyrics['phrases'])!=receipt['segment_count']:
                raise ValueError('Actual model-created lyrics missing')
            if receipt['audio']['stem-03.wav']['peak_pcm']<32:raise ValueError('Vocal stem contains no audible signal')
            for bar,score in zip(bar_receipts,lyrics['phrases']):
                if score['dictionary_sha256']!=SHA or not score['notes'] or bar['voice_evidence']['synthetic_lyric_voice'] is not True or bar['voice_evidence']['frames']!=bar['grid']['frames']:
                    raise ValueError('Synthetic voice timing/pronunciation evidence missing')
            midi_record=json.loads((dest/'song.mid.receipt.json').read_text('utf8'))
            if midi_record['duration_seconds']!=seconds or midi_record['parts']!=3 or not midi_record['full_symbolic_roundtrip_verified']:
                raise ValueError('Full symbolic composition missing vocal notes')
            lyric_evidence={'actual_lyrics':lyrics,'voice_stage_receipts':[json.loads(p.read_text('utf8')) for p in phrase_stages],
                            'full_vocal_midi':midi_record,'natural_singer_quality_verified':False}

        if export_required:
            for fmt in ('mp3','flac'):
                path=dest/'exports'/('mix.'+fmt)
                r=json.loads((path.parent/(path.name+'.receipt.json')).read_text('utf8'))
                if not r['verification']['full_decode_verified'] or abs(r['verification']['decoded_seconds']-seconds)>.12:
                    raise ValueError('Requested audio format failed actual decode or duration')
                if fmt=='flac' and not r['verification']['lossless_pcm_verified']:raise ValueError('FLAC changed original samples')
                requested_export_evidence[fmt]=r
            midi_record=json.loads((dest/'song.mid.receipt.json').read_text('utf8'))
            if midi_record['duration_seconds']!=seconds or not midi_record['full_symbolic_roundtrip_verified']:
                raise ValueError('Requested MIDI does not contain the whole actual score')
            requested_export_evidence['midi']=midi_record
        for role in ROLES:
            matching=[c for c in calls if c['role']==role]
            if len(matching)<receipt['segment_count']+2 or len({c['pid'] for c in matching})!=1 or any(not c['observed'] or not c['answer'].strip() or c['pid']<=0 for c in matching):
                raise ValueError('Actual independent model generation missing')
        if set(c['role'] for c in calls)!=set(ROLES) or len({c['pid'] for c in calls})!=2:
            raise ValueError('Expected separately resident planner and reviewer')
        class Forbidden:
            def chat(self,*a,**k):raise RuntimeError('Accepted song regenerated')
            def chat_as(self,*a,**k):raise RuntimeError('Accepted song regenerated')
        def no_review(*args):raise RuntimeError('Accepted review regenerated')
        reopened=produce(work,request,Forbidden(),ReasoningCouncil(db),review=no_review,cancelled=lambda:False,stage=lambda s:None)
        if reopened!=message or json.loads((dest/'receipt.json').read_text('utf8'))!=receipt:
            raise ValueError('Accepted song did not reopen with exact receipt')
        return {'scope':'installed-broker-native-synthetic-lyric-song' if vocal else 'installed-broker-native-long-instrumental-song','broker_pid':process.pid,
                'role_pids':{role:next(c['pid'] for c in calls if c['role']==role) for role in ROLES},
                'native_receipts':calls,'rendered':receipt,'phrase_receipts':bar_receipts,'requested_exports':requested_export_evidence,
                'actual_score_structure':form,
                'target_seconds':seconds,'fixture_profile':'variety-v1' if variant else 'baseline-v1','brief_sha256':sha(brief),'expected_instruments':expected_parts,'expected_bpm':expected_bpm,'accepted_song_reopened_without_native_calls':True,
                'vocal_synthesis_verified':vocal,'lyric_evidence':lyric_evidence,'natural_singer_quality_verified':False,'whole_release_verified':False}


def main():
    import argparse, contextlib, os, secrets, sys, traceback
    from ci_native_gemma_midi import hosted_paths
    ROOT=Path(__file__).resolve().parent
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('proof',type=Path)
    p.add_argument('seconds',type=int);p.add_argument('--capped',action='store_true');p.add_argument('--variant',action='store_true');p.add_argument('--vocal-only',action='store_true');args=p.parse_args()
    if args.vocal_only and (not args.variant or args.seconds!=257):p.error('Vocal-only retry requires varied 257-second gate')
    if args.seconds not in (VARIETY_BRIEFS if args.variant else (180,480,1200)):p.error('Duration not in chosen acceptance profile')
    record,build,proof=hosted_paths(ROOT,args.build,args.proof,env=os.environ,platform=sys.platform)
    diagnostic=proof.with_suffix('.diagnostics.log')
    if not args.capped:
        from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
        from deepthort_local.win_cpu_cap import run_capped,MAX_RAM_PERCENT
        code=run_capped([sys.executable,'-E',__file__,str(build),str(proof),str(args.seconds),'--capped']+(['--variant'] if args.variant else [])+(['--vocal-only'] if args.vocal_only else []),cwd=str(ROOT),
                        percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,
                        fixed_ram_ceiling=True)
        if diagnostic.is_file():print(diagnostic.read_text('utf8')[-10000:],flush=True)
        raise SystemExit(code)
    from ci_live_broker_memory import owned_broker,wait_for_broker
    from deepthort_local.triad_profiles import ALL_PROFILES,smoke_verified
    from deepthort_local.triad_job import verify_root_cap
    from triad_server import request as broker_request
    verify_root_cap(include_cpu=True)
    if not all(smoke_verified(role,ROOT) for role in ALL_PROFILES):
        raise RuntimeError('All existing native broker models must already be provisioned and smoke verified')
    token=secrets.token_hex(32)
    def health():return broker_request(8765,'/health',token)
    def launched(process):
        wait_for_broker(health,pid=process.pid,alive=lambda:process.poll() is None)
        temp=Path(os.environ['RUNNER_TEMP'])
        if args.vocal_only:
            return probe(process,health,temp,42,vocal=True,variant=True)
        result=probe(process,health,temp,args.seconds,variant=args.variant)
        if args.seconds==(257 if args.variant else 180):
            # Reuse the existing exact model processes after the duration and
            # format proof, independently verify actual lyrics and two
            # consecutive rendered voice phrases in one additional scoped test.
            result['vocal_capability']=probe(process,health,temp,42 if args.variant else 40,vocal=True,variant=args.variant)
        return result
    with diagnostic.open('x',encoding='utf8',buffering=1) as log,contextlib.redirect_stdout(log),contextlib.redirect_stderr(log):
        try:
            result=owned_broker([sys.executable,'-E',str(ROOT/'triad_server.py')],ROOT,
                                proof.with_suffix('.broker.log'),token,launched)
            result.update(platform='win32',source_commit=record['source_commit'],source_tree=record['source_tree'],
                          setup_sha256=record['setup_sha256'],model_revisions={role:ALL_PROFILES[role][2] for role in ROLES})
            with proof.open('x',encoding='utf8') as f:json.dump(result,f,indent=2)
        except BaseException:
            traceback.print_exc(file=log);raise


if __name__=='__main__':main()
