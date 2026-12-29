"""Carry forward unchanged prose into a revised plan/append-only canon.

A saved chapter can be reused only when its exact scene contract and effective
canon events remain identical. A changed fact, viewpoint, directive or approved
passage requires a new actual draft, never a silent global rewrite.
"""
from __future__ import annotations
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deepthort_local import canon_audit as canon,canon_series_plan as series,canon_chapter as chapter
from deepthort_local import canon_saga_audit as saga,typed_project_tool as guard
from deepthort_local.action_guards import snapshot_file
from deepthort_local.structured_source import strict_json
SCHEMA='cobble-canon-chapter-carry-forward-v1'

def checked(s):
    if (not isinstance(s,dict) or set(s)!={'old_plan','old_draft','new_plan','chapter_id'}
            or not all(canon.string(s[k],300) for k in ('old_plan','old_draft','new_plan'))
            or len({s[k].casefold() for k in ('old_plan','old_draft','new_plan')})!=3
            or not canon.identifier(s['chapter_id'])):
        raise ValueError('Select the distinct original plan, original chapter proof, revised plan and exact chapter ID')
    return s

def paths(root,s,exclude):
    checked(s);result=[];seen=set()
    for name in (s['old_plan'],s['old_draft'],s['new_plan']):
        path=guard.path_for(Path(root).resolve(strict=True),name,exclude,{'.json'},exists=True)
        result.append(path);seen.add(path)
    for p in (result[0],result[2]):
        plan=series.checked(strict_json(guard.read_bound(p,guard.MAX_SPEC).decode('utf-8-sig')))
        source=guard.path_for(Path(root).resolve(strict=True),plan['canon'],exclude,{'.json'},exists=True)
        if source in result[:3]:raise ValueError('A chapter or plan cannot also be its canon ledger')
        if source not in seen:result.append(source);seen.add(source)
    return result

def carry(s,read):
    checked(s)
    old_plan=read(s['old_plan'],guard.MAX_SPEC);new_plan=read(s['new_plan'],guard.MAX_SPEC)
    old=series.checked(strict_json(old_plan.decode('utf-8-sig')))
    new=series.checked(strict_json(new_plan.decode('utf-8-sig')))
    old_ledger=read(old['canon'],canon.MAX_LEDGER);new_ledger=read(new['canon'],canon.MAX_LEDGER)
    if not saga.is_append_only(old_ledger,new_ledger):raise ValueError('Revised canon is not an append-only descendant')
    cid=s['chapter_id']
    previous=next((r for r in old['chapters'] if r['id']==cid),None)
    revised=next((r for r in new['chapters'] if r['id']==cid),None)
    if previous is None or previous!=revised:
        raise ValueError('Chapter contract changed; write a revised chapter instead of reusing old prose')
    old_events=series.resolve(old,old_ledger)[cid];new_events=series.resolve(new,new_ledger)[cid]
    if old_events!=new_events:
        raise ValueError('Effective chapter canon changed; independently revise and review this chapter')
    raw=read(s['old_draft'],guard.MAX_SPEC)
    original=saga._verified_draft(raw,s['old_plan'],old_plan,old_ledger,previous)
    spec={'series_plan':s['new_plan'],'chapter_id':cid,'paragraphs':original['paragraphs'],'claims':original['claims'],
          'plan_sha256':saga.sha(new_plan),'ledger_sha256':saga.sha(new_ledger)}
    if original['citation_method']=='host-literal-anchor':spec['citation_method']='host-literal-anchor'
    proof=chapter.verified(spec,new_plan,new_ledger)
    if proof['paragraphs']!=original['paragraphs'] or proof['claims']!=original['claims']:
        raise ValueError('Carry-forward would change original prose or claims')
    return proof,{'prior_draft_sha256':saga.sha(raw),'old_ledger_sha256':saga.sha(old_ledger),'new_ledger_sha256':saga.sha(new_ledger),
                  'old_plan_sha256':saga.sha(old_plan),'new_plan_sha256':saga.sha(new_plan),'prose_unchanged':True,
                  'original_preserved':True,'canon_changed':False,'unreported_claims_verified':False,'literary_quality_verified':False}

def validate(root,plan):
    if not isinstance(plan,dict) or not isinstance(plan.get('guards'),list) or not 5<=len(plan['guards'])<=6:raise ValueError('Missing reviewed source guards')
    s,dst,_=guard.validate(root,dict(plan,guards=plan['guards'][:1]),schema=SCHEMA,checked=checked,output_suffix='.json')
    root=Path(root).resolve(strict=True);pp=paths(root,s,plan['exclude'])
    if [snapshot_file(p) for p in pp]!=plan['guards'][1:]:raise ValueError('Reviewed original/revised source changed')
    resolved={p.relative_to(root).as_posix():(p,g) for p,g in zip(pp,plan['guards'][1:],strict=True)}
    def read(name,limit):
        p,g=resolved[name];return guard.exact(p,g,limit)
    return s,dst,read

def review(root,source,output,exclude=()):
    plan,s=guard.review(root,source,output,exclude,schema=SCHEMA,checked=checked,output_suffix='.json')
    plan['guards'].extend(snapshot_file(p) for p in paths(Path(plan['root']),s,plan['exclude']))
    _,_,read=validate(root,plan);proof,receipt=carry(s,read)
    return plan,dict(s,chapter=proof['chapter'],words=proof['words'],carry_forward_verified=receipt,scope='Preserve original exact prose in a new separately reviewed chapter artifact.')

def execute(root,plan):
    s,dst,read=validate(root,plan);proof,receipt=carry(s,read)
    digest=guard.publish(json.dumps(proof,sort_keys=True,ensure_ascii=True).encode(),dst,lambda:validate(root,plan))
    return dict(status='canon_chapter_carried_forward',output=plan['output'],sha256=digest,**receipt)

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--plan',required=True);a=p.parse_args()
    try:print(json.dumps(execute(a.root,json.loads(a.plan)),sort_keys=True),flush=True);return 0
    except Exception as e:print(json.dumps({'status':'blocked','error_type':type(e).__name__}),flush=True);return 1
if __name__=='__main__':sys.exit(main())
