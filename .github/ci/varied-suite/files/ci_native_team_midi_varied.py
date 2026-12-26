"""Installed native team score design, independent review and actual Gemma MIDI."""
from __future__ import annotations
import argparse,json,os,subprocess,sys,tempfile
from contextlib import redirect_stdout,redirect_stderr
from pathlib import Path
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from ci_native_gemma_midi import hosted_paths
from deepthort_local.team_plan import parse_plan,parse_midi_design,parse_review,score_review_prompt
from deepthort_local.creative_core import inspect_midi,parse_score,digest
from deepthort_local.creative_profile import MODEL_NAME,REVISION
from deepthort_local.triad_profiles import ALL_PROFILES
from deepthort_local.agent_contract import validate_creative_assignment
from deepthort_local.team_delegation import TeamDelegationStore,run_team
from deepthort_local.conversation_workflow import ConversationStore
from deepthort_local.triad_profiles import runtime_path

BRIEF=('Ask the team to design a MIDI melody at 96 BPM with precisely five pitch-duration pairs '
       '[55,720], [59,240], [62,480], [64,240], [67,960], then compose a staged MIDI from that design.')
EXPECTED={'bpm':96,'notes':[[55,720],[59,240],[62,480],[64,240],[67,960]]}

def verify(calls,raw,receipt,packet,native,summary):
    if [c['role'] for c in calls]!=['janus','sentinel','implementation','sentinel']:
        raise ValueError('Required distinct team roles did not complete in dependency order')
    if len({c['pid'] for c in calls})!=len(calls):raise ValueError('Independent role processes were not distinct')
    for c in calls:
        if c['revision']!=ALL_PROFILES[c['role']][2] or type(c['pid']) is not int or c['pid']<=0 or c['generation'].get('budget_observed') is not True:
            raise ValueError('Native role identity or budget missing')
    plan=parse_plan(calls[0]['answer'],BRIEF)
    if len(plan['tasks'])!=2 or any(not parse_review(calls[i]['answer'])['accepted'] for i in (1,3)):
        raise ValueError('Plan or result was not independently reviewed')
    from deepthort_local.chat_action_router import typed_model_json
    if any('client_answer' in c and typed_model_json(c['answer'])!=typed_model_json(c['client_answer']) for c in calls):
        raise ValueError('Native and client answers differ')
    expected={'plan':'janus','review_plan':'sentinel','task:'+plan['tasks'][0]['id']:'implementation',
              'task:'+plan['tasks'][1]['id']:'multimedia','review_result':'sentinel','deliver':'host'}
    stages=summary.get('stages',[])
    if len(stages)!=len(expected) or {x['stage']:x['role'] for x in stages}!=expected:
        raise ValueError('Exact completed team stages missing')
    score=parse_midi_design(calls[2]['answer'],BRIEF)
    if (score!=EXPECTED or score!=inspect_midi(raw) or score!=parse_score(native['answer']) or
        receipt.get('sha256')!=digest(raw) or receipt.get('native_inference_verified') is not True or
        receipt.get('model')!=MODEL_NAME or receipt.get('revision')!=REVISION or
        native.get('revision')!=REVISION or native.get('pid')!=receipt.get('pid') or type(receipt.get('pid')) is not int or receipt['pid']<=0 or
        receipt.get('project_publication_authorized') is not False or receipt.get('assignment_sha256')!=validate_creative_assignment(packet) or
        receipt.get('scope')!=packet['scope'] or receipt.get('requester')!='implementation' or packet['requester']!='implementation' or
        BRIEF not in packet['brief'] or json.dumps(score,separators=(',',':')) not in packet['brief'] or
        summary.get('state')!='complete' or any(s['state']!='complete' for s in summary['stages'])):
        raise ValueError('Actual MIDI or native score evidence differed from staged design')
    return {'fixture_profile':'varied','actual_plan':True,'independent_plan_and_result_review':True,'exact_notes':score['notes'],
            'exact_bpm':score['bpm'],'native_gemma_score_verified':True,
            'artifact_sha256':digest(raw),'all_stages_complete':True,
            'publication_authorized':False,'musical_quality_verified':False}

def check_negative(row):
    if row.get('role')!='sentinel' or row.get('revision')!=ALL_PROFILES['sentinel'][2] or row.get('generation',{}).get('budget_observed') is not True:
        raise ValueError('Independent negative-control identity missing')
    r=parse_review(row['answer'])
    if r['accepted'] or 'pitch' not in r['reason'].casefold() or not all(value in r['reason'] for value in ('55','56')):
        raise ValueError('Reviewer did not identify the deliberately changed pitch')
    return True


def exercise(record,proof):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.creative_profile import installed
    from deepthort_local.creative_core import create_midi
    verify_root_cap(include_cpu=True)
    if not installed(ROOT):raise RuntimeError('Expected pinned installed Gemma model')
    with tempfile.TemporaryDirectory(prefix='cobble-team-midi-',dir=os.environ['RUNNER_TEMP']) as folder:
        work=Path(folder);calls=[];outputs=[]
        conversations=ConversationStore(work/'conversation.sqlite3')
        assets=ROOT/'state'/'creative-tasks';assets.mkdir(parents=True,exist_ok=True)
        store=TeamDelegationStore(conversations.path,assets)
        ident=conversations.submit('native-team-fixture','synthetic-music','chat',BRIEF)
        separate=conversations.submit('unrelated-chat','synthetic-music','chat','Explain musical meter.')
        if not store.start(ident):raise RuntimeError('Could not start exact conversation')
        class Client:
            def chat_as(self,role,session,prompt,max_tokens,*,library_request=None):
                if library_request!=BRIEF or conversations.get(separate)['state']!='pending':raise ValueError('Team library request identity or unrelated chat changed')
                n=len(calls)+1;request=work/f'call-{n}.json';output=work/f'answer-{n}.json'
                request.write_text(json.dumps(dict(role=role,session=session,prompt=prompt,max_tokens=max_tokens,library_request=library_request)),encoding='utf8')
                p=subprocess.run([str(runtime_path(ROOT)),'-I',str(ROOT/'ci_native_self_regression.py'),'--child',str(request),str(output)],
                      cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8',errors='replace',timeout=600)
                print(p.stdout[-16000:],flush=True)
                if p.returncode:raise RuntimeError('Native team role failed: '+role)
                r=json.loads(output.read_text('utf8'));calls.append(r);print('RAW_TEAM_ROLE '+json.dumps(r),flush=True)
                return r.get('client_answer',r['answer'])
        def compose(**kw):
            folder,receipt=create_midi(**kw,root=ROOT)
            outputs.append((folder,receipt))
            return folder,receipt
        answer=run_team(store,ident,Client(),compose,lambda:False,lambda message:print(message,flush=True))
        if len(outputs)!=1 or conversations.get(ident)['state']!='responded' or 'score.mid' not in answer:
            raise ValueError('Missing completed native team delivery')
        folder,receipt=outputs[0]
        raw=(folder/'score.mid').read_bytes();packet=json.loads((folder/'request.json').read_text('utf8'))
        native=json.loads((folder/'native-result.json').read_text('utf8'))
        summary=store.summary(ident)
        exact=verify(calls,raw,receipt,packet,native,summary)
        from copy import deepcopy
        plan=parse_plan(calls[0]['answer'],BRIEF)
        bad=deepcopy(EXPECTED);bad['notes'][0][0]=56
        evidence=[{'id':plan['tasks'][0]['id'],'design_score':EXPECTED},
                  {'id':plan['tasks'][1]['id'],'artifact':'synthetic-score.mid','sha256':receipt['sha256'],
                   'notes':5,'bpm':96,'decoded_score':bad,'score_contract_verified':True}]
        Client().chat_as('sentinel','team-negative-control',score_review_prompt(BRIEF,evidence,'result'),192,library_request=BRIEF)
        negative=calls.pop()
        check_negative(negative)
        if negative['pid'] in {c['pid'] for c in calls}:raise ValueError('Negative review process was not independently loaded')
        reopened=ConversationStore(conversations.path)
        if reopened.get(ident)['response']!=answer or reopened.get(ident)['state']!='responded' or reopened.get(separate)['state']!='pending':
            raise ValueError('Completed exact team response or separate chat state not persisted')
        exact.update(negative_review_verified=True,persisted_result=True,separate_chat_unchanged=True)
        with proof.with_name('Native-team-score.mid').open('xb') as f:f.write(raw)
        return dict(platform='win32',scope='installed-native-team-exact-midi',source_commit=record['source_commit'],
            source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],calls=calls,receipt=receipt,packet=packet,
            native=native,summary=summary,negative_review=negative,verified=exact,production_broker_verified=False,whole_release_verified=False)

def main():
    parser=argparse.ArgumentParser();parser.add_argument('build',type=Path);parser.add_argument('proof',type=Path)
    parser.add_argument('--capped',action='store_true');args=parser.parse_args()
    record,build,proof=hosted_paths(ROOT,args.build,args.proof,env=os.environ,platform=sys.platform)
    log=proof.with_suffix('.diagnostics.log')
    if args.capped:
        import traceback
        with log.open('x',encoding='utf8',buffering=1) as f,redirect_stdout(f),redirect_stderr(f):
            try:
                result=exercise(record,proof)
                with proof.open('x',encoding='utf8') as out:json.dump(result,out,indent=2)
            except BaseException:
                traceback.print_exc(file=f);raise
        return
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
    if log.exists():raise RuntimeError('Expected new diagnostics')
    code=run_capped([sys.executable,'-E',__file__,'--capped',str(build),str(proof)],cwd=ROOT,
        percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,
        fixed_ram_ceiling=True,policy_event=lambda m:print(m,flush=True))
    if log.is_file():
        with log.open('rb') as f:
            f.seek(max(0,log.stat().st_size-24000));print(f.read().decode('utf8',errors='replace'),flush=True)
    raise SystemExit(code)
if __name__=='__main__':main()

