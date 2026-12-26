"""Exact installed-broker instrumental composition with independent native review and measured stereo output."""
from __future__ import annotations
import json
import threading
import hashlib, os, re, sqlite3, sys
from contextlib import nullcontext, closing
from pathlib import Path

ROLES=('janus','sentinel')
BASELINE='9983eac1c52b0a88bb46cd939213656be6db9fa8'
TREE='6b52a75f5616156275497da3f6c85eeb6c4d8f07'
SETUP='f8a3417da51d9c13205056368b90b4e9e58650d05901658bb2bbf80c7d21ae12'
from ci_native_long_music_variant_candidate import VARIETY_BRIEFS
PHASES={668:(20,35),1273:(20,40,60,64)}
def bounds(seconds,stop):
    ends=PHASES[seconds]
    i=ends.index(stop)
    return (ends[i-1] if i else 0),ends[-1],i

class CheckpointPause(Exception):
    """Hosted test ends only at the next verified phrase boundary."""

def digest(p):
    h=hashlib.sha256()
    with Path(p).open('rb') as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b''):h.update(chunk)
    return h.hexdigest()

def file_manifest(work):
    work=Path(work)
    result={}
    for p in sorted(work.rglob('*')):
        if p.is_symlink() or getattr(p.lstat(),'st_file_attributes',0)&0x400:
            raise ValueError('Linked checkpoint path')
        if p.is_dir():continue
        rel=p.relative_to(work).as_posix()
        # Only actual fixture-owned song state and persisted model exchanges.
        if not (rel.startswith('long-music/') or rel in ('chat.sqlite3','council.sqlite3') or re.fullmatch(r'logs/model_client\.jsonl(?:\.[1-3])?',rel)):
            raise ValueError('Unexpected file in public synthetic checkpoint: '+rel)
        result[rel]={'size':p.stat().st_size,'sha256':digest(p)}
    return result

def check_sqlite(work):
    for name in ('chat.sqlite3','council.sqlite3'):
        with closing(sqlite3.connect(Path(work)/name)) as db:
            if db.execute('PRAGMA integrity_check').fetchone()!=('ok',):
                raise ValueError('Corrupt synthetic exchange database')
            if db.execute('PRAGMA journal_mode').fetchone()[0]=='wal':
                if db.execute('PRAGMA wal_checkpoint(TRUNCATE)').fetchone()[0]!=0:
                    raise ValueError('Could not checkpoint synthetic exchange database')

def phrase_indices(work):
    roots=list(Path(work).glob('long-music/request-*'))
    if len(roots)!=1:raise ValueError('Expected exactly one synthetic song')
    root=roots[0]
    rows=sorted(root.glob('phrase-*/receipt.json'))
    indices=[json.loads(p.read_text('utf8'))['grid']['index'] for p in rows]
    if indices!=list(range(1,len(indices)+1)):
        raise ValueError('Discontinuous phrase checkpoint')
    return indices

def check_calls(calls, minimum):
    if set(c['role'] for c in calls)!=set(ROLES):
        raise ValueError('Missing independent native roles')
    pids={}
    for role in ROLES:
        matching=[c for c in calls if c['role']==role]
        if (len(matching)<minimum or len({c['pid'] for c in matching})!=1
            or any(not c['observed'] or not c['native_request_ids'] or not c['answer'].strip() or c['pid']<=0 for c in matching)):
            raise ValueError('Actual independent model generation missing')
        pids[role]=matching[0]['pid']
    if len(set(pids.values()))!=2:raise ValueError('Expected distinct native role processes')
    return pids

def binding(record,seconds):
    return {'source_commit':record['source_commit'],'source_tree':record['source_tree'],
            'setup_sha256':record['setup_sha256'],'workflow_sha':os.environ['COBBLE_ACCEPTANCE_WORKFLOW_SHA'],
            'workflow_run':os.environ['GITHUB_RUN_ID'],'target_seconds':seconds,'fixture_profile':'variety-v1'}

def load_prior(work,manifest,prior_sha,record,stop_at,seconds):
    preceding,total,i=bounds(seconds,stop_at)
    if not preceding:
        if work.exists() or manifest.exists() or prior_sha:
            raise ValueError('First phase must start empty')
        work.mkdir(parents=True)
        return []
    if not re.fullmatch(r'[0-9a-f]{64}',prior_sha) or digest(manifest)!=prior_sha:
        raise ValueError('Checkpoint manifest does not match preceding job output')
    data=json.loads(manifest.read_text('utf8'))
    if (data['binding']!=binding(record,seconds) or data['completed']!=preceding
        or data['files']!=file_manifest(work) or phrase_indices(work)!=list(range(1,preceding+1))):
        raise ValueError('Checkpoint state or exact source identity changed')
    sessions=data['sessions']
    if len(sessions)!=i:raise ValueError('Missing preceding broker session')
    from deepthort_local.triad_profiles import ALL_PROFILES
    for i,session in enumerate(sessions):
        last=PHASES[seconds][i];first=(PHASES[seconds][i-1] if i else 0)+1
        if session['first']!=first or session['last']!=last or session['role_pids']!=check_calls(session['calls'],last-first+1) or session['model_revisions']!={role:ALL_PROFILES[role][2] for role in ROLES} or session['prior_reopened_without_native_calls'] is not True:
            raise ValueError('Invalid previous native receipt')
    scope=json.loads(next(work.glob('long-music/request-*/scope.json')).read_text('utf8'))
    if scope['project']!=str(work/'project'):raise ValueError('The same synthetic project is required after restart')
    check_sqlite(work)
    return sessions

def save_checkpoint(work,manifest,record,stop_at,sessions,seconds):
    if phrase_indices(work)!=list(range(1,stop_at+1)):
        raise ValueError('Incomplete checkpoint phrase count')
    if list(work.glob('long-music/request-*/complete')):
        raise ValueError('A partial phase must not report a finished song')
    check_sqlite(work)
    data={'binding':binding(record,seconds),'completed':stop_at,'sessions':sessions,'files':file_manifest(work)}
    temp=manifest.with_suffix('.tmp')
    temp.write_text(json.dumps(data,sort_keys=True,ensure_ascii=False),encoding='utf8')
    os.replace(temp,manifest)
    return digest(manifest)


def probe(process,health,work,seconds,*,stop_at,sessions,record,manifest,status,vocal=False):
    from deepthort_local.client import LocalModelClient
    from deepthort_local.reasoning_council import ReasoningCouncil,sha
    from deepthort_local.specification_guard import inspect_proposal
    from deepthort_local.long_music import produce,requested_song_seconds,inspect_wave,RATE
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import ALL_PROFILES
    if vocal:raise ValueError('Vocal check belongs to short independent varied job')
    expected_parts,expected_bpm,brief=VARIETY_BRIEFS[seconds]
    from deepthort_local.long_music import grid
    prior,total,phase_index=bounds(seconds,stop_at)
    if len(grid(seconds,expected_bpm))!=total:raise ValueError('Varied exact phrase grid differs from independent expectation')
    if requested_song_seconds(brief)!=seconds:raise ValueError('Ordinary chat did not select exact duration')
    verify_root_cap(include_cpu=True)
    with nullcontext(work) as directory:
        work=Path(directory);project=work/'project';project.mkdir(exist_ok=True)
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
        entered_new=False
        latest=0
        def progress(s):
            nonlocal entered_new,latest
            print(s,flush=True)
            m=re.match(r'Music phrase (\d+)/(\d+): composing ',s)
            if m:
                idx,total=map(int,m.groups())
                if total!=bounds(seconds,stop_at)[1] or idx!=latest+1:raise ValueError('Unexpected phrase sequence')
                latest=idx
                with status.open('a',encoding='ascii') as f:f.write(f'phrase {idx}/{total}\n')
                if idx==prior+1:
                    if prior and (calls or phrase_indices(work)!=list(range(1,prior+1))):
                        raise ValueError('Previously approved phrases were not reopened without model calls')
                    entered_new=True
                if idx==stop_at+1:
                    raise CheckpointPause()
        try:
            message=produce(work,request,client,council,review=reviewer,cancelled=lambda:False,stage=progress)
        except CheckpointPause:
            if stop_at==total or not entered_new or latest!=stop_at+1:raise
            session={'first':prior+1,'last':stop_at,'broker_pid':process.pid,'role_pids':check_calls(calls,stop_at-prior),'calls':calls,
                     'prior_reopened_without_native_calls':True,'model_revisions':{role:ALL_PROFILES[role][2] for role in ROLES}}
            return {'partial':True,'whole_release_verified':False,'completed':stop_at,'checkpoint_sha256':save_checkpoint(work,manifest,record,stop_at,[*sessions,session],seconds)}
        if stop_at!=total or latest!=total or not entered_new:
            raise ValueError('Expected checkpoint boundary, not premature completion')
        session={'first':prior+1,'last':total,'broker_pid':process.pid,'role_pids':check_calls(calls,stop_at-prior),'calls':calls,
                 'prior_reopened_without_native_calls':True,'model_revisions':{role:ALL_PROFILES[role][2] for role in ROLES}}
        sessions=[*sessions,session]
        folders=list(work.glob('long-music/request-*/complete'))
        if len(folders)!=1:raise ValueError('No unique completed playable song')
        dest=folders[0];receipt=json.loads((dest/'receipt.json').read_text('utf8'))
        if receipt['target_seconds']!=seconds or receipt['frames']!=seconds*RATE or receipt['duration_seconds']!=seconds:
            raise ValueError('Actual rendered song length mismatch')
        if len(receipt['audio'])!=expected_parts+1:raise ValueError('Expected synchronized instruments, requested vocal track and stereo mix')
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

        if seconds==180:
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
        all_calls=[call for session in sessions for call in session['calls']]
        for role in ROLES:
            if len([c for c in all_calls if c['role']==role])<receipt['segment_count']+2:
                raise ValueError('Aggregate native generation missing')
        if len(sessions)!=len(PHASES[seconds]):raise ValueError('Expected all separate capped broker sessions')
        class Forbidden:
            def chat(self,*a,**k):raise RuntimeError('Accepted song regenerated')
            def chat_as(self,*a,**k):raise RuntimeError('Accepted song regenerated')
        def no_review(*args):raise RuntimeError('Accepted review regenerated')
        reopened=produce(work,request,Forbidden(),ReasoningCouncil(db),review=no_review,cancelled=lambda:False,stage=lambda s:None)
        if reopened!=message or json.loads((dest/'receipt.json').read_text('utf8'))!=receipt:
            raise ValueError('Accepted song did not reopen with exact receipt')
        return {'scope':'installed-broker-native-synthetic-lyric-song' if vocal else 'installed-broker-native-long-instrumental-song','broker_pid':process.pid,
                'role_pids':{role:next(c['pid'] for c in calls if c['role']==role) for role in ROLES},
                'native_receipts':all_calls,'native_sessions':sessions,'rendered':receipt,'phrase_receipts':bar_receipts,'requested_exports':requested_export_evidence,
                'actual_score_structure':form,
                'target_seconds':seconds,'fixture_profile':'variety-v1','brief_sha256':sha(brief),'expected_instruments':expected_parts,'expected_bpm':expected_bpm,'accepted_song_reopened_without_native_calls':True,
                'vocal_synthesis_verified':vocal,'lyric_evidence':lyric_evidence,'natural_singer_quality_verified':False,'whole_release_verified':False}


def main():
    import argparse, contextlib, os, secrets, sys, traceback
    ROOT=Path(os.environ['COBBLE_NATIVE_INSTALL']).resolve(strict=True)
    sys.path.insert(0,str(ROOT))
    from ci_native_gemma_midi import hosted_paths
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('proof',type=Path)
    p.add_argument('seconds',type=int,choices=tuple(PHASES));p.add_argument('--stop-at',type=int,required=True);p.add_argument('--prior-sha',default='');p.add_argument('--capped',action='store_true');args=p.parse_args()
    if args.stop_at not in PHASES[args.seconds]:p.error('Stop is not an approved phase boundary')
    record,build,proof=hosted_paths(ROOT,args.build,args.proof,env=os.environ,platform=sys.platform)
    if (record['source_commit'],record['source_tree'],record['setup_sha256'])!=(BASELINE,TREE,SETUP):
        raise ValueError('Unexpected original installer identity')
    diagnostic=proof.with_suffix('.diagnostics.log')
    status=proof.with_suffix('.progress.txt')
    if not args.capped:
        from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
        from deepthort_local.win_cpu_cap import run_capped,MAX_RAM_PERCENT
        seen=set()
        def observe(_job,_ram,_finished):
            try:rows=status.read_text('ascii').splitlines()
            except OSError:return
            for row in rows:
                if re.fullmatch(r'phrase [1-9][0-9]?/[1-9][0-9]?',row) and row not in seen:
                    seen.add(row);print('Exact song progress: '+row,flush=True)
        code=run_capped([sys.executable,'-E',__file__,str(build),str(proof),str(args.seconds),'--stop-at',str(args.stop_at),'--prior-sha',args.prior_sha or 'none','--capped'],cwd=str(ROOT),
                        percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,
                        fixed_ram_ceiling=True,observe=observe)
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
        cp=Path(os.environ['RUNNER_TEMP'])/f'cobble-varied-{args.seconds}-resume'
        work=cp/'state';manifest=cp/'manifest.json'
        prior=load_prior(work,manifest,'' if args.prior_sha=='none' else args.prior_sha,record,args.stop_at,args.seconds)
        result=probe(process,health,work,args.seconds,stop_at=args.stop_at,sessions=prior,record=record,manifest=manifest,status=status)
        return result
    with diagnostic.open('x',encoding='utf8',buffering=1) as log,contextlib.redirect_stdout(log),contextlib.redirect_stderr(log):
        try:
            result=owned_broker([sys.executable,'-E',str(ROOT/'triad_server.py')],ROOT,
                                proof.with_suffix('.broker.log'),token,launched)
            result.update(fixture_profile='variety-v1',target_seconds=args.seconds,platform='win32',source_commit=record['source_commit'],source_tree=record['source_tree'],
                          setup_sha256=record['setup_sha256'],workflow_sha=os.environ['COBBLE_ACCEPTANCE_WORKFLOW_SHA'],workflow_run=os.environ['GITHUB_RUN_ID'],model_revisions={role:ALL_PROFILES[role][2] for role in ROLES})
            with proof.open('x',encoding='utf8') as f:json.dump(result,f,indent=2)
        except BaseException:
            traceback.print_exc(file=log);raise


if __name__=='__main__':main()
