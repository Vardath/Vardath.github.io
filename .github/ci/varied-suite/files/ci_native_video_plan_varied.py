"""Real installed broker storyboard and independent specification review.

Synthetic short video only. Does not claim acquired images or a rendered movie.
"""
from __future__ import annotations
import json
import threading
from pathlib import Path
from tempfile import TemporaryDirectory

BRIEF=("Create a 36 second narrated 9:16 video in English, with exactly two scenes. "
       "It is a fictional visual story, not a factual documentary. In the first scene the narrator "
       "discovers a violet kite. In the second scene the narrator repairs a broken compass. "
       "Actually use those phrases in the respective narration and corresponding imagery. "
       "Use local generated images only, no stock, no sources or unresolved factual research.")
ROLES=('janus','sentinel')


def verify_plan(request,plan):
    from deepthort_local.video_planning import validate_plan
    validate_plan(request,plan)
    draft=plan['outline']
    if (draft['target_seconds']!=36 or draft['aspect']!='9:16' or draft['language'].casefold() not in ('english','en')
            or len(draft['scenes'])!=2 or len(plan['scripts'])!=2):
        raise ValueError('Actual video outline did not preserve short duration, language, aspect and scene count')
    for row,phrase in zip(plan['scripts'],('violet kite','broken compass')):
        if (phrase not in row['narration'].casefold() or phrase not in row['visual'].casefold()
                or row['asset_source']!='generate' or row['research_needed']):
            raise ValueError('Actual scene missed requested narration/visual evidence or local-only sourcing')
    return plan


def check_calls(calls):
    for role in ROLES:
        matching=[c for c in calls if c['role']==role]
        if len(matching)<3 or len({c['pid'] for c in matching})!=1 or any(not c['observed'] or not c['answer'].strip() or c['pid']<=0 for c in matching):
            raise ValueError('Actual planner/reviewer generation was not independently observed')
    if set(c['role'] for c in calls)!=set(ROLES) or len({c['pid'] for c in calls})!=2:
        raise ValueError('Expected separate actual planner and reviewer processes')
    return {role:sum(c['role']==role for c in calls) for role in ROLES}


def probe(process,health,temp):
    from deepthort_local.client import LocalModelClient
    from deepthort_local.reasoning_council import ReasoningCouncil,sha
    from deepthort_local.specification_guard import inspect_proposal
    from deepthort_local.video_planning import create_plan,load_plan,save_plan,canonical
    from deepthort_local.chat_action_router import is_video_production_request
    from deepthort_local.triad_job import verify_root_cap
    if not is_video_production_request(BRIEF):raise ValueError('Ordinary video request did not select production lane')
    verify_root_cap(include_cpu=True)
    with TemporaryDirectory(prefix='cobble-native-video-draft-',dir=temp) as directory:
        work=Path(directory);project=work/'project';project.mkdir()
        req={'id':1,'project':str(project),'chat_id':'synthetic-video','prompt':BRIEF}
        calls=[]
        class Observed(LocalModelClient):
            def chat_as(self,role,session,prompt,max_tokens=96,**kwargs):
                if role not in ROLES:raise ValueError('Unexpected video planning role')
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
                    raise RuntimeError('Model identity changed during observed video generation')
                calls.append(dict(role=role,pid=pid,budget=max_tokens,observed=bool(seen),
                                  native_request_ids=sorted(set(seen)),prompt_sha256=sha(prompt),answer=answer))
                return answer
        client=Observed(work/'chat.sqlite3')
        db=work/'council.sqlite3';council=ReasoningCouncil(db)
        def reviewer(proposal,focus):
            return inspect_proposal(council,client,original=BRIEF,project=str(project),session='synthetic-video-review',
                                    focus=focus,proposal=json.dumps(proposal,ensure_ascii=False),kind='plan')
        plan=create_plan(client,council,req,review=reviewer)
        verify_plan(req,plan);counts=check_calls(calls)
        dest=save_plan(work/'plans',req,plan)
        raw=dest.read_bytes()
        # Reopen accepted stages without asking either model again or rewriting the plan.
        class Forbidden:
            def chat(self,*a,**k):raise RuntimeError('Accepted stage regenerated after reopen')
            def chat_as(self,*a,**k):raise RuntimeError('Accepted stage regenerated after reopen')
        def no_review(*args):raise RuntimeError('Accepted review regenerated after reopen')
        reopened=create_plan(Forbidden(),ReasoningCouncil(db),req,review=no_review)
        if load_plan(dest,req)!=plan or reopened!=plan or save_plan(work/'plans',req,reopened).read_bytes()!=raw:
            raise ValueError('Accepted storyboard did not reopen with exact bytes')
        # Separate deliberately short synthetic spoken passages exercise the
        # *actual measured* timing-repair path, even when the primary native
        # storyboard already happens to be close. This is not a claim that
        # the native model authored the deliberately short starting draft.
        from copy import deepcopy
        from deepthort_local import local_speech,video_timing_repair
        short=deepcopy(plan)
        short['scripts'][0]['narration']='I found a violet kite caught in a tree and carefully freed it from the branches.'
        short['scripts'][1]['narration']='I repaired a broken compass, fitting its needle back inside the case before heading home.'
        verify_plan(req,short)
        timing=work/'timing'
        before,before_path=local_speech.narrate(timing/'video-audio',req,short,stage=lambda s:print(s,flush=True))
        if not video_timing_repair.eligible(req,short,before):
            raise ValueError('Deliberately short measured narration fixture failed to exercise correction')
        start=len(calls)
        revised,after,after_path,revision=video_timing_repair.correct(timing,req,short,before,before_path,client,council,
             review=reviewer,cancelled=lambda:False,stage=lambda s:print(s,flush=True),narrate=local_speech.narrate)
        verify_plan(req,revised)
        if (revision is None or revised==short or abs(after['total_seconds']-36)>=abs(before['total_seconds']-36)
                or abs(after['total_seconds']-36)>3.6):
            raise ValueError('Actual independently revised narration did not reach the requested approximate video timing')
        if any(a['visual']!=b['visual'] or a['asset_source']!=b['asset_source']
               for a,b in zip(short['scripts'],revised['scripts'])):
            raise ValueError('Measured narration repair modified the visual plan')
        timing_calls=calls[start:]
        if set(c['role'] for c in timing_calls)!=set(ROLES):raise ValueError('Actual author and reviewer timing calls missing')
        no_rewrite=video_timing_repair.correct(timing,req,short,before,before_path,Forbidden(),ReasoningCouncil(db),
             review=no_review,cancelled=lambda:False,stage=lambda _:None,narrate=local_speech.narrate)
        if no_rewrite!=(revised,after,after_path,revision):raise ValueError('Accepted measured timing revision did not reopen exactly')
        counts=check_calls(calls)
        timing_proof={'scope':'installed-sapi-actual-native-reviewed-timing-repair','starting_text_is_fixture':True,
                      'before_seconds':before['total_seconds'],'after_seconds':after['total_seconds'],
                      'target_seconds':36,'actual_speech':True,'native_calls':timing_calls,
                      'starting_plan':short,'revised_plan':revised,'starting_audio':before,'revised_audio':after,
                      'reopened_without_native_generation':True,'rendered_video_verified':False}
        return {'fixture_profile':'varied','scope':'installed-broker-native-video-plan','broker_pid':process.pid,'role_pids':{role:next(c['pid'] for c in calls if c['role']==role) for role in ROLES},
                'native_calls':counts,'native_receipts':calls,'scenes':2,'target_seconds':36,'aspect':'9:16','local_visual_plan_verified':True,
                'plan_sha256':sha(canonical(plan)),'plan':plan,'accepted_plan_reopened_without_native_calls':True,'measured_timing_repair':timing_proof,
                'images_acquired':False,'narration_generated':False,'rendered_video_verified':False,'whole_release_verified':False}


def main():
    import argparse, contextlib, os, secrets, sys, traceback
    from ci_native_gemma_midi import hosted_paths
    ROOT=Path(__file__).resolve().parent
    p=argparse.ArgumentParser();p.add_argument('build',type=Path);p.add_argument('proof',type=Path)
    p.add_argument('--capped',action='store_true');args=p.parse_args()
    record,build,proof=hosted_paths(ROOT,args.build,args.proof,env=os.environ,platform=sys.platform)
    diagnostic=proof.with_suffix('.diagnostics.log')
    if not args.capped:
        from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
        from deepthort_local.win_cpu_cap import run_capped,MAX_RAM_PERCENT
        code=run_capped([sys.executable,'-E',__file__,str(build),str(proof),'--capped'],cwd=str(ROOT),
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
        return probe(process,health,Path(os.environ['RUNNER_TEMP']))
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

