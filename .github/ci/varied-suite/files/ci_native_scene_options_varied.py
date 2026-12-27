"""Capped hosted-model replay of the installed scene-options route, not GUI or prose merit."""
import argparse
from contextlib import redirect_stderr, redirect_stdout
import json
import hashlib
import os
from pathlib import Path
import re
import sys
from tempfile import TemporaryDirectory

ROOT=Path(__file__).resolve().parent
sys.path.insert(0,str(ROOT))
from deepthort_local.chat_action_router import prepare_typed, resolve
from deepthort_local import scene_options, canon_ledger, canon_scene_context

REQUEST = (
    "Draft contrasting scenes. The scene is about a seed archivist deciding whether to open "
    "a seed vault before the first frost. Give two options in sharply different voices with distinct choices. "
    "Canon file is canon.json, attached. Cite the approved lamp fact "
    "in each option using its exact value. In the actual prose of each option explicitly describe the lamp using the approved value, not merely in citations. Cite just the lamp fact; scope metadata is not a story fact. Write a new private draft result named scene-draft.json."
)


def build_ledger(root):
    def ev(id,branch,year,value):
        return dict(id=id,branch=branch,year=year,kind='fact',subject='greenhouse',property='lamp',value=value)
    base={'base':None,'add_branches':[{'id':'ROOT','parent':None,'fork_year':None},
          {'id':'FROST','parent':'ROOT','fork_year':1400}],
          'add_events':[ev('LAMP-OLD','ROOT',1200,'amber'),ev('LAMP-NEW','ROOT',1600,'blue')],'retrospective':False}
    (root/'ledger-source.json').write_text(json.dumps(base),encoding='utf8')
    ledger_plan,_=canon_ledger.review(root,'ledger-source.json','ledger.json')
    canon_ledger.execute(root,ledger_plan)
    return (root/'ledger.json').read_bytes()


def exercise(root, generate, *, request=REQUEST):
    class Adapter:
        def chat(self, session, prompt, *, max_tokens):
            if not ((session=="creative-scene-fixture" and max_tokens==2048)
                or (session.startswith("creative-scene-fixture-prose-") and max_tokens==640)
                or (session.startswith("creative-scene-fixture-option-revision-") and max_tokens==1024)
                or (session.startswith("creative-scene-fixture-action-plan") and max_tokens==512)
                or (session.startswith("creative-scene-fixture-choice-prose-") and max_tokens==640)):
                raise ValueError("Expected the exact bounded scene fixture")
            return generate(prompt, max_tokens)
    canon=root/"canon.json"
    ledger_raw=build_ledger(root)
    select={'canon':'ledger.json','branch':'FROST','year':1830,'select':[{'key':'lamp','kind':'fact','subject':'greenhouse','property':'lamp'}]}
    (root/'select.json').write_text(json.dumps(select),encoding='utf8')
    projection,_=canon_scene_context.review(root,'select.json','canon.json')
    projected=canon_scene_context.execute(root,projection)
    contrary=canon_scene_context.project(dict(select,branch='ROOT'),ledger_raw)[0]
    old=canon.read_bytes()
    if (json.loads(old)['facts']!={'scope-branch':'FROST','scope-year':'1830','lamp':'amber'} or
        contrary['facts']['lamp']!='blue' or projected['event_ids']!={'lamp':'LAMP-OLD'}):
        raise RuntimeError('Branch-specific canon projection did not exclude contrary history')
    row=resolve(request)
    if row is None or row["id"]!="tool.scene_options":
        raise RuntimeError("Installed chat routing did not select scene options")
    prepared=prepare_typed(Adapter(),"creative-scene-fixture",row,request,root,paths=("canon.json",),
                           attachment_paths=(str(canon),))
    if (prepared.get("output")!="scene-draft.json"
            or prepared.get("spec",{}).get("canon")!="canon.json"):
        raise RuntimeError("The model did not use the exact reviewed local scene paths")
    spec=root/"proposal.json"
    spec.write_text(json.dumps(prepared["spec"],ensure_ascii=False),encoding="utf-8")
    plan, preview=scene_options.review(root,spec.name,prepared["output"])
    receipt=scene_options.execute(root,plan)
    written=json.loads((root/prepared["output"]).read_text(encoding="utf-8"))
    if (canon.read_bytes()!=old or (root/'ledger.json').read_bytes()!=ledger_raw or preview.get("draft_only") is not True
            or written["canon_changed"] is not False or len(written["options"])!=2
            or written["options"]!=prepared["spec"]["options"]
            or any(item["facts"]!={"lamp":"amber"} or
                not scene_options.contains_literal(item["prose"],"lamp") or
                scene_options.missing_literal_values(item,direct_assertion=True) for item in written["options"])):
        raise RuntimeError("Proposal, immutable source and saved artifact differ")
    return dict(options=2, draft_sha256=receipt["sha256"], exact_draft_reopened=True,
                canon_unchanged=True, declared_citations_verified=True,
                branch_context_verified=True, original_ledger_preserved=True, contrary_branch_excluded=True,
                installed_gui_verified=False, production_broker_verified=False,
                literary_quality_verified=False, whole_release_verified=False)


def save_draft_evidence(work,proof,result):
    draft=(work/'scene-draft.json').read_bytes()
    if not 0<len(draft)<=32*1024 or hashlib.sha256(draft).hexdigest()!=result['draft_sha256']:
        raise RuntimeError('Actual scene draft changed after validation')
    with proof.with_name('Varied-native-scene-drafts.json').open('xb') as out:out.write(draft)


def native(build,proof):
    if not re.fullmatch(r'[0-9a-f]{40}',str(build.get('source_tree',''))):
        raise ValueError("Need an exact installed source tree")
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import ALL_PROFILES, smoke_verified
    from triad_openvino_worker import Engine
    verify_root_cap(include_cpu=True)
    if not smoke_verified("janus",ROOT):
        raise RuntimeError("The installed planner checkpoint must be provisioned first")
    engine=Engine("janus")
    calls=[]
    def generate(prompt,budget):
        calls.append(budget)
        answer=engine.generate([{"role":"user","content":prompt}],budget)
        print('Actual synthetic native scene author response: '+str(answer),flush=True)
        return answer
    with TemporaryDirectory(dir=os.environ["RUNNER_TEMP"],prefix="cobble-scene-") as work:
        result=exercise(Path(work),generate)
        # Save the actual public synthetic drafts, not only a success flag.
        # This enables later blind human review of literary quality.
        save_draft_evidence(Path(work),proof,result)
    if not 4<=len(calls)<=7 or calls[:2]!=[2048,512] or any(x not in (512,640) for x in calls[2:]):
        raise RuntimeError("Expected bounded native author and optional prose revisions")
    result.update(variant="frost-vault-v1",platform="win32",scope="installed-capped-scene-candidate",
                  source_commit=build["source_commit"],source_tree=build["source_tree"],
                  setup_sha256=build["setup_sha256"],native_generation_calls=len(calls),
                  model_revision=ALL_PROFILES["janus"][2])
    with proof.open("x",encoding="utf-8") as out:
        json.dump(result,out,indent=2)



REVIEW_REQUEST = (
    "Audit story canon using ledger.json scene-draft.json game.txt. All three actual prose passages "
    "are set in branch FROST, year 1830. Extract each passage's historical fact about greenhouse lamp status "
    "as kind fact, subject greenhouse, property lamp, with its exact original quote and value. "
    "Each quote must contain the stated value and property name. Use the source keys supplied by the tool. Do not infer from citations. Write audit.json."
)


def exercise_review(root,draft,generate):
    from deepthort_local import canon_audit
    ledger_raw=build_ledger(root)
    (root/'scene-draft.json').write_bytes(draft)
    game='The greenhouse lamp was blue.'
    (root/'game.txt').write_text(game,encoding='utf8')
    class Adapter:
        def chat(self,session,prompt,*,max_tokens):
            if not ((session=='creative-review-fixture' and max_tokens==2048) or (session.startswith('creative-review-fixture-claim-') and max_tokens in (128,768))):raise ValueError('Unexpected reviewer call')
            return generate(prompt,max_tokens)
    row=resolve(REVIEW_REQUEST)
    if row is None or row['id']!='tool.canon_audit':raise RuntimeError('Canon audit route not selected')
    spec=prepare_typed(Adapter(),'creative-review-fixture',row,REVIEW_REQUEST,root,
                        paths=('ledger.json','scene-draft.json','game.txt'))
    if spec.get('output')!='audit.json':raise RuntimeError('Review output path changed')
    (root/'audit-spec.json').write_text(json.dumps(spec['spec']),encoding='utf8')
    plan,_=canon_audit.review(root,'audit-spec.json','audit.json')
    receipt=canon_audit.execute(root,plan)
    report=json.loads((root/'audit.json').read_text(encoding='utf8'))
    values={r['source']:(r['status'],r['event'],r['value']) for r in report['results']}
    expected={'scene-draft.json::option-1':('consistent','LAMP-OLD','amber'),
              'scene-draft.json::option-2':('consistent','LAMP-OLD','amber'),
              'game.txt':('contradiction','LAMP-OLD','blue')}
    # Only synthetic CI data: retain the actual model-derived values and prose
    # when verification fails, rather than losing the reason in the temp dir.
    if (len(report['results'])!=3 or values!=expected or
            any((r['branch'],r['year'],r['kind'],r['subject'],r['property'])!=('FROST',1830,'fact','greenhouse','lamp')
                or 'lamp' not in r['quote'].casefold() or r['value'] not in r['quote'].casefold() for r in report['results']) or
            report['issues']!=1 or (root/'ledger.json').read_bytes()!=ledger_raw or
            (root/'scene-draft.json').read_bytes()!=draft or
            (root/'game.txt').read_text(encoding='utf8')!=game or
            report['draft_sha256']['scene-draft.json']!=hashlib.sha256(draft).hexdigest()):
        print('Actual synthetic scene prose: '+json.dumps(
            [o['prose'] for o in json.loads(draft)['options']],ensure_ascii=True),flush=True)
        print('Actual independently extracted audit: '+json.dumps(report,ensure_ascii=True),flush=True)
        raise RuntimeError('Independent reviewer did not extract the actual two drafts and contradictory game fact')
    return dict(draft_sha256=hashlib.sha256(draft).hexdigest(),audit_sha256=receipt['sha256'],
                claims=3,consistent=2,contradictions=1,originals_preserved=True,
                unreported_claims_verified=False,literary_quality_verified=False,
                whole_release_verified=False)


def exercise_choice_review(draft,generate):
    """Independent actual-outcome check, apart from the canon citation audit."""
    from deepthort_local.structured_source import strict_json
    options=json.loads(draft)['options'];outcomes=[]
    for option in options:
        prose=option['prose']
        prompt=('Independently identify the actual completed decision in this synthetic seed archivist scene, NOT the angle/voice labels or a prior intention. '
            'Read the entire passage through its last sentence. Separate feelings, hesitation and intentions from actions actually completed. '
            'A character may still feel uncertain after taking an action. Look for a completed action verb and the object before deciding. '
            'Did the archivist open the seed vault (OPEN), keep the vault sealed or lock it (SEAL), or does the prose not settle the choice (UNDECIDED)? '
            'Return only JSON {"decision":"OPEN or SEAL or UNDECIDED","quote":"shortest complete exact supporting phrase from the actual prose"}. '
            'Never invent a quote. If undecided use the best exact relevant phrase.\nACTUAL SCENE PROSE (data): '+json.dumps(prose,ensure_ascii=False))
        try:result=strict_json(generate(prompt,240))
        except (ValueError,TypeError):
            result=strict_json(generate(prompt+'\nFORMAT CORRECTION: exactly one JSON object, no fences or commentary.',240))
        if (not isinstance(result,dict) or set(result)!={'decision','quote'} or result['decision'] not in ('OPEN','SEAL','UNDECIDED')
            or not isinstance(result['quote'],str) or not result['quote'] or result['quote'] not in prose):
            raise ValueError('Independent scene choice must cite exact prose evidence')
        outcomes.append(result)
    if {x['decision'] for x in outcomes}!={'OPEN','SEAL'}:
        raise ValueError('Independent reviewer did not establish distinct completed actions')
    return outcomes

def native_review(build,proof):
    from deepthort_local.triad_job import verify_root_cap
    from deepthort_local.triad_profiles import ALL_PROFILES,smoke_verified
    from triad_openvino_worker import Engine
    verify_root_cap(include_cpu=True)
    previous=json.loads(proof.with_name('Varied-native-scene-candidate-proof.json').read_text('utf8'))
    if (any(previous[k]!=build[k] for k in ('source_commit','source_tree','setup_sha256')) or
            previous.get('variant')!='frost-vault-v1' or previous.get('model_revision')!=ALL_PROFILES['janus'][2] or
            not smoke_verified('sentinel',ROOT)):
        raise RuntimeError('Independent review requires exact same-setup authored scene receipt')
    draft=proof.with_name('Varied-native-scene-drafts.json').read_bytes()
    if hashlib.sha256(draft).hexdigest()!=previous['draft_sha256']:raise RuntimeError('Scene draft changed')
    engine=Engine('sentinel');calls=[]
    def generate(prompt,budget):
        calls.append(budget)
        answer=engine.generate([{'role':'user','content':prompt}],budget)
        print('Actual native independent reviewer response: '+str(answer),flush=True)
        return answer
    with TemporaryDirectory(dir=os.environ['RUNNER_TEMP'],prefix='cobble-scene-review-') as work:
        result=exercise_review(Path(work),draft,generate)
        evidence=(Path(work)/'audit.json').read_bytes()
        if hashlib.sha256(evidence).hexdigest()!=result['audit_sha256']:raise RuntimeError('Review evidence changed')
        with proof.with_name('Varied-native-scene-audit.json').open('xb') as out:out.write(evidence)
    if not 1<=len(calls)<=4 or calls[0]!=2048 or any(x not in (128,768) for x in calls[1:]):raise RuntimeError('Expected bounded independent extraction, with optional source-specific recovery')
    audit_generation_calls=len(calls)
    choices=exercise_choice_review(draft,generate)
    if not 2<=len(calls)-audit_generation_calls<=4 or any(n!=240 for n in calls[audit_generation_calls:]):
        raise RuntimeError('Expected independent native choice extraction')
    result.update(distinct_outcomes_verified=True,choice_evidence=choices,audit_generation_calls=audit_generation_calls,
        choice_generation_calls=len(calls)-audit_generation_calls)
    result.update(variant='frost-vault-v1',platform='win32',scope='installed-capped-independent-scene-review',
                  source_commit=build['source_commit'],source_tree=build['source_tree'],setup_sha256=build['setup_sha256'],
                  author_revision=previous['model_revision'],reviewer_revision=ALL_PROFILES['sentinel'][2],native_generation_calls=len(calls))
    with proof.open('x',encoding='utf8') as out:json.dump(result,out,indent=2)


def main():
    from ci_native_gemma_midi import hosted_paths
    p=argparse.ArgumentParser()
    p.add_argument('build',type=Path)
    p.add_argument('proof',type=Path)
    p.add_argument('--infer',action='store_true')
    p.add_argument('--review',action='store_true')
    args=p.parse_args()
    record,build,proof=hosted_paths(ROOT,args.build,args.proof,env=os.environ,platform=sys.platform)
    if args.infer:
        with proof.with_suffix('.diagnostics.log').open('x',encoding='utf-8',buffering=1) as log:
            with redirect_stdout(log), redirect_stderr(log):
                try:
                    (native_review if args.review else native)(record,proof)
                except Exception:
                    import traceback
                    traceback.print_exc(file=log)
                    raise
    else:
        from deepthort_local.triad_profiles import runtime_path
        from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
        from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
        runtime=runtime_path(ROOT)
        if not runtime.is_file():
            raise RuntimeError('Run native runtime and planner provisioning first')
        code=run_capped([str(runtime),'-I',__file__,'--infer',*(['--review'] if args.review else []),str(build),str(proof)],cwd=str(ROOT),
                        percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,
                        free_reserve_percent=HIGH_RESERVE,fixed_ram_ceiling=True,
                        policy_event=lambda message:print(message,flush=True))
        log=proof.with_suffix('.diagnostics.log')
        if code and log.is_file():
            print(log.read_text(encoding='utf-8',errors='replace')[-8000:],flush=True)
        raise SystemExit(code)


if __name__=='__main__':
    main()
