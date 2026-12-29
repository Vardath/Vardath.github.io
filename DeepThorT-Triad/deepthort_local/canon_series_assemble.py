"""Reopen reviewed chapter artifacts, independently check same canon and assemble in order."""
from __future__ import annotations
import argparse,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deepthort_local import canon_audit as canon,typed_project_tool as guard,canon_series_plan as series,canon_chapter as chapter,long_form_writing as writing
from deepthort_local.action_guards import snapshot_file
from deepthort_local.structured_source import strict_json
SCHEMA='cobble-canon-series-assemble-v1'
def checked(s):
    if not isinstance(s,dict) or set(s)!={'series_plan','chapters'} or not canon.string(s['series_plan'],300):
        raise ValueError('Expected exact plan and draft artifacts')
    if not isinstance(s['chapters'],list) or not 1<=len(s['chapters'])<=100 or not all(canon.string(x,300) for x in s['chapters']) or len(set(s['chapters']))!=len(s['chapters']):
        raise ValueError('Distinct draft units required')
    return s
def paths(root,s,exclude):
    p=guard.path_for(root,s['series_plan'],exclude,{'.json'},exists=True)
    plan=series.checked(strict_json(guard.read_bound(p,guard.MAX_SPEC).decode('utf-8-sig')))
    other=[guard.path_for(root,plan['canon'],exclude,{'.json'},exists=True)]
    other.extend(guard.path_for(root,x,exclude,{'.json'},exists=True) for x in s['chapters'])
    if len({p,*other})!=len(other)+1:raise ValueError('Duplicate source roles')
    return [p,*other]
def assemble(s,raw_plan,ledger,blobs):
    checked(s);plan=series.checked(strict_json(raw_plan.decode('utf-8-sig')))
    if len(blobs)!=len(plan['chapters']):raise ValueError('All ordered chapter units required')
    outline=[];drafts={};voices=[]
    for expected,raw in zip(plan['chapters'],blobs,strict=True):
        proof=strict_json(raw.decode('utf-8-sig'))
        if not isinstance(proof,dict) or proof.get('schema')!=chapter.SCHEMA or proof.get('chapter')!=expected:
            raise ValueError('Chapter order or identity mismatch')
        spec=dict(series_plan=s['series_plan'],chapter_id=expected['id'],paragraphs=proof['paragraphs'],claims=proof['claims'])
        if proof.get('citation_method')=='host-literal-anchor':
            spec.update(plan_sha256=proof['plan_sha256'],ledger_sha256=proof['ledger_sha256'],citation_method='host-literal-anchor')
        if chapter.verified(spec,raw_plan,ledger)!=proof:raise ValueError('Chapter artifact changed or stale canon/plan')
        outline.append(dict(id=expected['id'],heading=expected['heading'],level=1,min_words=expected['min_words']))
        drafts[expected['id']]=proof['paragraphs'];voices.append(expected['voice'])
    spec=dict(title=plan['title'],outline=outline,drafts=drafts)
    # Up to 100 independently guarded units of 12,000 characters each.
    # The original generic manuscript tool retains its 200,000-char limit.
    writing.checked_volume(spec);payload,sections=writing.assemble(spec)
    return payload,sections,voices
def validate(root,plan):
    if not isinstance(plan,dict) or not isinstance(plan.get('guards'),list) or not 4<=len(plan['guards'])<=103:raise ValueError('Missing exact series sources')
    s,dst,_=guard.validate(root,dict(plan,guards=plan['guards'][:1]),schema=SCHEMA,checked=checked,output_suffix='.txt')
    p=paths(Path(root).resolve(strict=True),s,plan['exclude'])
    if [snapshot_file(x) for x in p]!=plan['guards'][1:]:raise ValueError('Chapter or canon source changed')
    blobs=[guard.exact(x,g,canon.MAX_LEDGER if i==1 else guard.MAX_SPEC) for i,(x,g) in enumerate(zip(p,plan['guards'][1:],strict=True))]
    return s,dst,blobs[0],blobs[1],blobs[2:]
def review(root,source,output,exclude=()):
    plan,s=guard.review(root,source,output,exclude,schema=SCHEMA,checked=checked,output_suffix='.txt')
    plan['guards'].extend(snapshot_file(p) for p in paths(Path(plan['root']),s,plan['exclude']))
    _,_,p,ledger,blobs=validate(root,plan);_,sections,voices=assemble(s,p,ledger,blobs)
    return plan,dict(s,sections=sections,voices=voices,scope='Assembled draft, no automatic publication or canon changes.')
def execute(root,plan):
    s,dst,p,ledger,blobs=validate(root,plan);payload,sections,voices=assemble(s,p,ledger,blobs)
    digest=guard.publish(payload,dst,lambda:validate(root,plan))
    return dict(status='canon_manuscript_assembled',output=plan['output'],sha256=digest,sections=sections,voices=voices,
        words=sum(x['words'] for x in sections),canon_changed=False,declared_claims_verified=True,literary_quality_verified=False)
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--plan',required=True);a=p.parse_args()
    try:print(json.dumps(execute(a.root,json.loads(a.plan)),sort_keys=True),flush=True);return 0
    except Exception as e:print(json.dumps({'status':'blocked','error_type':type(e).__name__}),flush=True);return 1
if __name__=='__main__':sys.exit(main())
