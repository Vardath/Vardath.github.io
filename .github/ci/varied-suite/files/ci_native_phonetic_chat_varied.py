"""Hosted-only acceptance for invoking the published phonetics replay from installed Tk chat."""
import argparse
from contextlib import ExitStack
from hashlib import sha256
import json
from collections import Counter
import math
import os
from pathlib import Path
import sys
import time
from unittest.mock import patch

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from ci_native_gemma_midi import hosted_paths

PROMPT='Could you replay Vardath website phonetics test?'
PUBLISHED='dc1d498cffac302fb8aea33616716d9dbb0d25a97b26af09cbfc84d5884e9c92'


def pinned_website():
    from deepthort_local.phonetic_replay import BASELINE, INPUTS, RESULT
    site=Path(os.environ['GITHUB_WORKSPACE']).absolute()
    if site.resolve(strict=True)!=site or site==ROOT or BASELINE!=PUBLISHED:
        raise ValueError('Need the exact hosted checkout, separate from the installed app')
    members={**{name:digest for name,(_,digest) in INPUTS.items()},RESULT:PUBLISHED}
    return site,members


def verify_sources(site,members):
    for member,digest in members.items():
        path=site/member
        if path.resolve(strict=True)!=path or path.stat().st_size>56_000_000:
            raise ValueError('Website fixture was not an ordinary bounded file')
        if sha256(path.read_bytes()).hexdigest()!=digest:
            raise ValueError('Website fixture bytes changed')


def difference_profile(expected, actual):
    """Describe structure and numeric drift only; never emit fixture values."""
    counts=Counter()
    groups=Counter()
    def visit(left,right,group):
        if type(left) is not type(right):
            label='type'
        elif isinstance(left,dict):
            if left.keys()!=right.keys():
                counts['keys']+=1
                groups[group]+=1
            elif tuple(left)!=tuple(right):
                counts['key_order']+=1
                groups[group]+=1
            for key in left.keys() & right.keys():
                visit(left[key],right[key],group)
            return
        elif isinstance(left,list):
            if len(left)!=len(right):
                counts['length']+=1
                groups[group]+=1
            for a,b in zip(left,right):
                visit(a,b,group)
            return
        elif left==right:
            return
        elif isinstance(left,float):
            label='tiny_float' if math.isclose(left,right,rel_tol=1e-12,abs_tol=1e-15) else 'other_float'
        elif isinstance(left,int) and not isinstance(left,bool):
            label='integer'
        else:
            label='value'
        counts[label]+=1
        groups[group]+=1
    allowed=('ranking','heldout_family_ranking','focal_languages','romance_enrichment','interpretation')
    if isinstance(expected,dict) and isinstance(actual,dict) and expected.keys()==actual.keys():
        if tuple(expected)!=tuple(actual):
            counts['key_order']+=1
        for key in expected:
            visit(expected[key],actual[key],key if key in allowed else 'other')
    else:
        visit(expected,actual,'other')
    return {'differences':dict(counts),'groups':dict(groups)}


def native(build,proof,progress):
    import desktop_app
    from deepthort_local.memory_observer import MemoryObserver
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.conversation_workflow import ConversationStore
    verify_root_cap(include_cpu=True)
    progress("checking pinned input bytes")
    site,members=pinned_website()
    verify_sources(site,members)
    if desktop_app.STATE.resolve()!=ROOT/'state':
        raise RuntimeError('Need the disposable installed Cobble state')
    from deepthort_local import phonetic_replay
    from deepthort_local.phonetic_replay import RESULT, WINDOWS_31216_BASELINE
    reference=(site/RESULT).read_bytes()
    if sha256(reference).hexdigest()!=PUBLISHED:
        raise ValueError('The reviewed comparison reference changed')
    canonical=phonetic_replay._canonical_result

    if phonetic_replay.intent(PROMPT)!='run' or phonetic_replay.intent('Cancel Vardath website phonetics test.')!='cancel' or phonetic_replay.intent('Do not replay Vardath website phonetics test') is not None:
        raise ValueError('Positive, cancellation and negated requests were not distinguished')
    observation={}
    def observed_canonical(raw):
        result=canonical(raw)
        digest=sha256(result).hexdigest()
        observation.update(digest=digest, profile=difference_profile(json.loads(reference),json.loads(result)))
        if digest!=PUBLISHED:
            summary={'observed_sha256':sha256(result).hexdigest(),
                     'bytes':len(result),'python':list(sys.version_info[:3])}
            try:
                summary.update(difference_profile(json.loads(reference),json.loads(result)))
            except (ValueError,RecursionError):
                summary['comparison']='invalid_json_structure'
            progress('PHONETICS_RESULT_DIFF '+json.dumps(summary,sort_keys=True))
        return result

    with ExitStack() as stack:
        stack.enter_context(patch.object(phonetic_replay,'_canonical_result',observed_canonical))
        stack.enter_context(patch.object(MemoryObserver,'start_duty',lambda *a,**kw:None))
        for name in ('_refresh_inventory','_auto_start_if_installed','_start_sentinel','_start_approved_process_host',
                     '_scheduler','_automatic_tool_tick','_tool_probe_tick','_project_work_tick','_poll_server',
                     '_council_tick','_plain_model_status_tick','_process_snapshot','_refresh_janus_view'):
            stack.enter_context(patch.object(desktop_app.DeepThorTDesktop,name,lambda *a,**kw:None))
        stack.enter_context(patch('deepthort_local.client.local_opener',
                                  side_effect=AssertionError('Benchmark must not enter the inference transport')))
        progress("creating installed chat")
        app=desktop_app.DeepThorTDesktop()
        stack.callback(app._quit)
        errors=[]
        app.report_callback_exception=lambda kind,*_:errors.append(kind.__name__)
        app.update()
        if not app._simple_view.visible or not app._simple_view.frame.winfo_ismapped():
            raise ValueError('The installed chat was not visible')
        app._set_project(site)
        app.update()
        view=app._simple_view.chat
        if not app.current_chat or app.current_chat not in dict(app.chats.list(str(site))):
            raise RuntimeError('The visible chat was not registered to the website workspace')
        if app.attachments or app.imported_spec_source:
            raise RuntimeError('The hosted chat must not have attachments')
        other=app.conversations.submit('separate-phonetic-fixture','(general)','chat','What distinguishes a phoneme from an allophone?')
        previous={r['id'] for r in app.conversations.thread(app.current_chat)}
        view.composer.insert('1.0',PROMPT)
        button=next(w for w in view.composer.master.winfo_children()
                    if w.winfo_class()=='Button' and w.cget('text')=='Send')
        progress("sending benchmark request")
        button.invoke()
        task=getattr(app,'_background_phonetic_task',None)
        if errors or task is None:
            raise RuntimeError('Send did not start the website replay: '+', '.join(errors))
        ident,worker=task
        if ident in previous:
            raise RuntimeError('Send did not start a new scoped request')
        progress("waiting for exact replay")
        deadline=time.monotonic()+31*60
        while worker.is_alive() and time.monotonic()<deadline:
            app.update()
            time.sleep(.08)
        if worker.is_alive():
            raise TimeoutError('Website replay did not exit')
        # The worker posts its terminal event before exiting; let the normal
        # Tk timer persist and display it rather than starting another chain.
        event_deadline=time.monotonic()+10
        while time.monotonic()<event_deadline:
            app.update()
            current=app.conversations.get(ident)
            if current and current['state'] not in ('pending','running'):
                break
            time.sleep(.08)
        reopened=ConversationStore(app.conversations.path)
        row=reopened.get(ident)
        display=view.transcript.get('1.0','end-1c')
        reply=row.get('response') or ''
        detail=row.get('detail') or ''
        for marker,label in (
            ('did not reproduce a reviewed benchmark checksum','canonical result mismatch'),
            ('mixed or invalid line endings','invalid output line endings'),
            ('reviewed benchmark failed','benchmark subprocess failed'),
            ('does not match the reviewed website version','pinned input mismatch'),
            ('test budget','replay timed out'),
        ):
            if marker in detail:
                progress(label)
                break
        progress("checking saved and visible result")
        digest=observation.get('digest')
        profile=observation.get('profile')
        published=digest==PUBLISHED and profile=={'differences':{},'groups':{}}
        reviewed_win=(digest==WINDOWS_31216_BASELINE and tuple(sys.version_info[:3])==(3,12,16)
                      and profile=={'differences':{'tiny_float':4},'groups':{'ranking':4}})
        label='published checksum' if published else 'reviewed Windows checksum'
        if (not (published or reviewed_win) or errors or row['state']!='responded' or row['project']!=str(site) or row['prompt']!=PROMPT
                or '20 shards, 12,000 entries, 348 profiles and 143 held-out families' not in reply
                or digest not in reply or digest not in display or label not in reply
                or reopened.get(other)['state']!='pending' or app.jobs.items(app._project_key())):
            raise RuntimeError('Installed Send, scope or persisted website receipt was not verified: '+str(row.get('detail')))
    verify_sources(site,members)
    result={'platform':'win32','scope':'installed-website-phonetics-chat','source_commit':build['source_commit'],
            'source_tree':build['source_tree'],'setup_sha256':build['setup_sha256'],'result_sha256':digest,
            'published_result_sha256':PUBLISHED,'matches_published_bytes':published,
            'result_basis':'published' if published else 'windows-3.12.16',
            'comparison':profile,
            'shards':20,'entries':12000,'profiles':348,'held_out_families':143,
            'fixture_profile':'varied','alternate_prompt_verified':True,'cancel_intent_verified':True,'negative_intent_rejected':True,'installed_send_verified':True,'persisted_reply_verified':True,'website_fixture_unchanged':True,
            'separate_chat_left_pending':True,'live_model_tool_selection_verified':False,
            'historical_ancestry_proven':False,'whole_release_verified':False}
    progress("writing proof")
    with proof.open('x',encoding='utf-8') as handle:
        json.dump(result,handle,indent=2)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('build',type=Path)
    parser.add_argument('proof',type=Path)
    parser.add_argument('--inner',action='store_true')
    args=parser.parse_args()
    record,build,proof=hosted_paths(ROOT,args.build,args.proof,env=os.environ,platform=sys.platform)
    phases=proof.with_name('Native-website-phonetics-progress.log')
    if args.inner:
        def progress(message):
            with phases.open('a',encoding='utf-8') as handle:
                handle.write(message+'\n')
        try:
            native(record,proof,progress)
        except (OSError,RuntimeError,ValueError):
            progress('installed phonetics check failed')
            raise
        return
    if phases.exists():
        raise ValueError('Expected a new phonetics progress file')
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
    code=run_capped([sys.executable,'-I',__file__,'--inner',str(build),str(proof)],cwd=str(ROOT),
                    percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,
                    free_reserve_percent=HIGH_RESERVE,fixed_ram_ceiling=True,
                    policy_event=lambda message:print(message,flush=True))
    if phases.is_file() and phases.stat().st_size<=4096:
        print(phases.read_text('utf-8'),flush=True)
    raise SystemExit(code)


if __name__=='__main__':
    main()

