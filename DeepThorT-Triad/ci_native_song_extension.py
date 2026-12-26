"""Native installed Windows acceptance for the original-song extension lane.

Run through the same owned-broker/test-only harness as the installed music
probe after the extension code is built into the actual installer. All source
music is composed from an original synthetic test brief in this run.
"""
from __future__ import annotations
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import threading

ROLES=('janus','sentinel')
def probe(process,health,temp):
    from deepthort_local.client import LocalModelClient
    from deepthort_local.reasoning_council import ReasoningCouncil,sha
    from deepthort_local.specification_guard import inspect_proposal
    from deepthort_local.conversation_workflow import ConversationStore
    from deepthort_local.long_music import produce,requested_song_seconds,inspect_wave,RATE
    from deepthort_local.verified_music.conversation_adapter import register_completed_original,produce_extension
    from deepthort_local.verified_music.source_binding import hash_file
    from deepthort_local.verified_music.semantic_source import verify_pcm_prefix
    from deepthort_local.triad_job import verify_root_cap
    verify_root_cap(include_cpu=True)
    durations=(37,59)
    original='Compose a 37 second original instrumental song at 120 BPM with two instruments, a wooden reed melody and soft bass. An isolated floating garden wakes in twilight. Develop a contrasting original theme and resolve the ending. Export WAV and MIDI.'
    extended='Extend my original song to 59 seconds, preserve the instruments, mood and theme, continue with fresh musical development. Export WAV, FLAC and MIDI.'
    if requested_song_seconds(original)!=durations[0]:raise ValueError('Original chat request route rejected exact duration')
    with TemporaryDirectory(prefix='cobble-native-song-extension-',dir=temp) as directory:
        work=Path(directory);project=work/'project';project.mkdir()
        conversations=ConversationStore(work/'conversations.sqlite3')
        ids=[];calls=[];phase='original'
        class Observed(LocalModelClient):
            def chat_as(self,role,session,prompt,max_tokens=96,**kwargs):
                if role not in ROLES:raise ValueError('Unexpected native music role')
                h=health()
                if h['pid']!=process.pid or process.poll() is not None:raise RuntimeError('Owned broker exited')
                pid=h['models'][role]['pid'];done=threading.Event();seen=[]
                def observe():
                    while not done.is_set():
                        try:
                            h=health()
                            if h.get('pid')==process.pid and h.get('models',{}).get(role,{}).get('pid')==pid:
                                for row in h.get('active_generations',[]):
                                    if row.get('role')==role and row.get('max_tokens')==max_tokens:
                                        seen.append(row['request_id'])
                        except (OSError,KeyError,ValueError,RuntimeError):pass
                        done.wait(.08)
                observer=threading.Thread(target=observe);observer.start()
                try:answer=super().chat_as(role,session,prompt,max_tokens=max_tokens,**kwargs)
                finally:
                    done.set();observer.join(timeout=5)
                if observer.is_alive() or health()['models'][role]['pid']!=pid:raise RuntimeError('Native process identity changed')
                receipt=dict(phase=phase,role=role,pid=pid,budget=max_tokens,observed=bool(seen),native_request_ids=sorted(set(seen)),prompt_sha256=sha(prompt),answer=answer)
                calls.append(receipt);print('CI_NATIVE_EXTENSION_RESPONSE '+json.dumps(receipt,ensure_ascii=False),flush=True);return answer
        client=Observed(work/'chat.sqlite3');council_path=work/'council.sqlite3';council=ReasoningCouncil(council_path)
        def create(prompt):
            ident=conversations.submit('native-extension',str(project),'chat',prompt);ids.append(ident)
            if not conversations.change(ident,'running','Native test processing',allowed=('pending',)):raise ValueError('Actual conversation not running')
            return conversations.get(ident)
        def stopped():return False
        def stage(message):print(message,flush=True)
        def reviewer(request):
            def review(proposal,focus):
                return inspect_proposal(council,client,original=request['prompt'],project=str(project),session='native-extension-review-'+str(request['id']),
                    focus=focus,proposal=json.dumps(proposal,ensure_ascii=False),kind='plan')
            return review
        src=create(original);message=produce(work,src,client,council,review=reviewer(src),cancelled=stopped,stage=stage)
        source=register_completed_original(work,conversations,src,stage=stage,cancelled=stopped)
        if not conversations.change(src['id'],'responded','Original verified and registered',response=message,allowed=('running',)):raise ValueError('Original response not committed')
        roots=list(work.glob('long-music/request-*/complete'))
        if len(roots)!=1:raise ValueError('Expected exactly one original composition')
        old=roots[0];prior=json.loads((old/'receipt.json').read_text('utf8'))
        hashes={str(p.relative_to(old.parent)):hash_file(p) for p in old.parent.rglob('*') if p.is_file()}
        phase='extension';req=create(extended)
        answer=produce_extension(work,conversations,req,client,council,review=reviewer(req),cancelled=stopped,stage=stage)
        roots=list(work.glob('long-music-extensions/request-*/complete'))
        if len(roots)!=1:raise ValueError('Expected one independent extension output')
        new=roots[0];result=json.loads((new/'receipt.json').read_text('utf8'));proof=json.loads((new/'extension-receipt.json').read_text('utf8'))
        if prior['frames']!=durations[0]*RATE or result['frames']!=durations[1]*RATE or proof['scope']['source_request_id']!=source.request_id or not proof['original_preserved']:
            raise ValueError('Source identity or exact extended duration differs')
        if result['segment_count']<=prior['segment_count'] or proof['new_phrase_count']!=result['segment_count']-prior['segment_count']:
            raise ValueError('No genuine new scored phrases')
        if set(prior['audio'])!=set(result['audio']):raise ValueError('Instrument stem inventory changed')
        for name,r in result['audio'].items():
            if inspect_wave(new/name,durations[1]*RATE,require_signal=name=='mix.wav')!=r:raise ValueError('Extended PCM mismatch')
            if verify_pcm_prefix(old/name,new/name,durations[0]*RATE,durations[1]*RATE)!=proof['original_pcm_prefix_sha256'][name]:raise ValueError('Original finished source PCM was modified')
        if hashes!={str(p.relative_to(old.parent)):hash_file(p) for p in old.parent.rglob('*') if p.is_file()}:raise ValueError('Original files changed')
        old_form=json.loads((old/'music-structure-audit.json').read_text('utf8'))
        form=json.loads((new/'music-structure-audit.json').read_text('utf8'))
        flatten=lambda r:[p for sec in r['sections'] for p in sec['phrases']]
        before=flatten(old_form);after=flatten(form)
        if after[:len(before)]!=before:raise ValueError('Original score prefix changed')
        shapes={p['transposition_invariant'] for p in before}
        for p in after[len(before):]:
            if p['transposition_invariant'] in shapes:raise ValueError('Extension repeats or transposes an earlier phrase')
            shapes.add(p['transposition_invariant'])
        midi=json.loads((new/'song.mid.receipt.json').read_text('utf8'))
        flac=json.loads((new/'exports/mix.flac.receipt.json').read_text('utf8'))
        if midi['duration_seconds']!=durations[1] or not midi['full_symbolic_roundtrip_verified'] or not flac['verification']['lossless_pcm_verified'] or abs(flac['verification']['decoded_seconds']-durations[1])>.01:raise ValueError('Requested export verification failed')
        for segment in ('original','extension'):
            for role in ROLES:
                found=[c for c in calls if c['phase']==segment and c['role']==role]
                if not found or any(not c['observed'] or not c['answer'].strip() or c['pid']<=0 for c in found):raise ValueError('Native model participation missing: '+segment+' '+role)
        if len({x['pid'] for x in calls})!=2:raise ValueError('Native author and reviewer did not use separate stable resident processes')
        class Forbidden:
            def __getattr__(self,name):raise RuntimeError('Approved extension re-entered native model: '+name)
        def forbidden(*args):raise RuntimeError('Approved extension re-entered reviewer')
        reopened=produce_extension(work,conversations,req,Forbidden(),ReasoningCouncil(council_path),review=forbidden,cancelled=stopped,stage=lambda _:None)
        if reopened!=answer or json.loads((new/'extension-receipt.json').read_text('utf8'))!=proof:raise ValueError('Extension repeat did not reuse verified stages')
        if not conversations.change(req['id'],'responded','Extension verified',response=answer,allowed=('running',)):raise ValueError('Extension response not committed')
        # Independently exercise the owner-attachment route using only synthetic
        # music created by this same installed app, as an external PCM file.
        # Different sample rate/channel count and fractional remaining length.
        phase='owner-attachment'
        from deepthort_local.verified_music.new_segment_pcm import convert
        from deepthort_local.verified_music.conversation_adapter import submission_audio_capture
        from deepthort_local.verified_music.wav_intake import _inspect
        fixture=work/'external-fixture';fixture.mkdir()
        source_profile={'sample_rate':44100,'channels':1,'bits':16}
        source_frames=36*44100+33075
        attachment,_=convert(old/'mix.wav',fixture,source_profile,source_frames,cancelled=stopped,stage=stage)
        before_hash=hash_file(attachment)
        attach_prompt='Extend this attached song to 43 seconds. Add new original atmospheric material, not a reproduction. Export WAV and FLAC.'
        paths=[str(attachment)]
        rid=conversations.submit('native-extension',str(project),'chat',attach_prompt,attachments=paths,
                                 owner_audio_capture=submission_audio_capture(attach_prompt,paths))
        if not conversations.change(rid,'running','Native attachment test',allowed=('pending',)):raise ValueError('Attachment request not running')
        attached=conversations.get(rid)
        snapshot,intake=conversations.verified_attached_song(attached)
        if hash_file(snapshot)!=before_hash or intake['audio']['frames']!=source_frames:raise ValueError('Owner attachment capture differs')
        attached_answer=produce_extension(work,conversations,attached,client,council,review=reviewer(attached),cancelled=stopped,stage=stage)
        output=list(work.glob('attached-audio-extensions/request-*/extended.wav'))
        if len(output)!=1:raise ValueError('Expected one owner attachment output')
        output=output[0];receipt=json.loads((output.parent/'extension-receipt.json').read_text('utf8'))
        a=_inspect(output,max_bytes=2**32+7)
        if (a['sample_rate'],a['channels'],a['bits'],a['frames'])!=(44100,1,16,43*44100):raise ValueError('Owner extension length or PCM profile differs')
        if verify_pcm_prefix(snapshot,output,source_frames,43*44100)!=intake['audio']['pcm_sha256'] or hash_file(attachment)!=before_hash:raise ValueError('Owner source was modified')
        if not receipt['proof']['new_segment_verified'] or not receipt['proof']['source_prefix_verified']:raise ValueError('Owner exact assembly receipt differs')
        flac2=json.loads((output.parent/'exports/extended.flac.receipt.json').read_text('utf8'))
        if not flac2['verification']['lossless_pcm_verified'] or flac2['verification']['decoded_frames']!=43*44100:raise ValueError('Owner FLAC decode differs')
        for role in ROLES:
            found=[c for c in calls if c['phase']=='owner-attachment' and c['role']==role]
            if not found or any(not c['observed'] or not c['answer'].strip() or c['pid']<=0 for c in found):raise ValueError('Missing native owner-extension role: '+role)
        reopened2=produce_extension(work,conversations,attached,Forbidden(),ReasoningCouncil(council_path),review=forbidden,cancelled=stopped,stage=lambda _:None)
        if reopened2!=attached_answer or hash_file(attachment)!=before_hash:raise ValueError('Owner extension was regenerated or original modified')
        if not conversations.change(rid,'responded','Owner attachment extension verified',response=attached_answer,allowed=('running',)):raise ValueError('Owner extension response not committed')
        owner_attachment_proof={'source_frames':source_frames,'target_frames':a['frames'],'sample_rate':a['sample_rate'],
           'original_sha256':before_hash,'exact_source_preserved':True,'new_generated_segment_verified':True,
           'reopened_without_native_calls':True,'receipt':receipt,'flac':flac2,
           'instrument_and_theme_similarity_verified':False}
        return dict(scope='installed-broker-original-song-extension',source_request_id=source.request_id,extension_request_id=req['id'],
                    owner_attachment_extension=owner_attachment_proof,
                    original=prior,extended=result,extension_receipt=proof,exact_source_preserved=True,distinct_new_scores=True,
                    actual_score_structure=form,requested_exports={'midi':midi,'flac':flac},native_receipts=calls,
                    accepted_extension_reopened_without_native_calls=True,aesthetic_or_listening_quality_verified=False,whole_release_verified=False)

def main():
    import argparse,contextlib,os,secrets,sys,traceback
    from ci_native_gemma_midi import hosted_paths
    root=Path(__file__).resolve().parent
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('proof',type=Path);p.add_argument('--capped',action='store_true');args=p.parse_args()
    record,build,proof=hosted_paths(root,args.build,args.proof,env=os.environ,platform=sys.platform)
    diagnostic=proof.with_suffix('.diagnostics.log')
    if not args.capped:
        from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
        from deepthort_local.win_cpu_cap import run_capped,MAX_RAM_PERCENT
        code=run_capped([sys.executable,'-E',__file__,str(build),str(proof),'--capped'],cwd=str(root),
            percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,fixed_ram_ceiling=True)
        if diagnostic.is_file():print(diagnostic.read_text('utf8')[-10000:],flush=True)
        raise SystemExit(code)
    from ci_live_broker_memory import owned_broker,wait_for_broker
    from deepthort_local.triad_profiles import ALL_PROFILES,smoke_verified
    from deepthort_local.triad_job import verify_root_cap
    from triad_server import request as broker_request
    verify_root_cap(include_cpu=True)
    if not all(smoke_verified(role,root) for role in ALL_PROFILES):raise RuntimeError('Actual installed native model smoke evidence missing')
    token=secrets.token_hex(32)
    def health():return broker_request(8765,'/health',token)
    def launched(process):
        wait_for_broker(health,pid=process.pid,alive=lambda:process.poll() is None)
        return probe(process,health,Path(os.environ['RUNNER_TEMP']))
    with diagnostic.open('x',encoding='utf8',buffering=1) as log,contextlib.redirect_stdout(log),contextlib.redirect_stderr(log):
        try:
            result=owned_broker([sys.executable,'-E',str(root/'triad_server.py')],root,proof.with_suffix('.broker.log'),token,launched)
            result.update(platform='win32',source_commit=record['source_commit'],source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],
                          model_revisions={role:ALL_PROFILES[role][2] for role in ROLES})
            with proof.open('x',encoding='utf8') as f:json.dump(result,f,indent=2)
        except BaseException:traceback.print_exc(file=log);raise

if __name__=='__main__':main()
