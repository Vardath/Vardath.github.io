"""Create a reviewed fiction ledger or append events/branches in a new revision."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deepthort_local import typed_project_tool as guard
from deepthort_local.action_guards import snapshot_file
from deepthort_local import canon_audit as canon
from deepthort_local.structured_source import strict_json

SCHEMA='cobble-canon-ledger-edit-v1'

def checked(s):
    if not isinstance(s,dict) or set(s)!={'base','add_branches','add_events','retrospective'}:
        raise ValueError('Expected base (null for new), add_branches, add_events, retrospective boolean')
    if s['base'] is not None and not canon.string(s['base'],300):raise ValueError('Invalid base filename')
    if type(s['retrospective']) is not bool:raise ValueError('Explicit retrospective flag required')
    if not isinstance(s['add_branches'],list) or len(s['add_branches'])>64 or not isinstance(s['add_events'],list) or len(s['add_events'])>200:
        raise ValueError('Too many new branches or events')
    if not s['add_branches'] and not s['add_events']:raise ValueError('Nothing to add')
    for b in s['add_branches']:
        if not isinstance(b,dict) or set(b)!={'id','parent','fork_year'}:raise ValueError('Expected branch id, parent, fork_year')
    for e in s['add_events']:
        if not isinstance(e,dict) or set(e)!={'id','branch','year','kind','subject','property','value'}:raise ValueError('Expected event id, branch, year, kind, subject, property, value')
        canon.claim_fields(e)
    return s

def paths(root,s,exclude):
    if s['base'] is None:return []
    p=guard.path_for(Path(root).resolve(strict=True),s['base'],exclude,{'.json'},exists=True)
    if p.stat().st_size>canon.MAX_LEDGER:raise ValueError('Ledger exceeds byte bound')
    return [p]

def merge(s,raw=None):
    checked(s)
    if (s['base'] is None)!=(raw is None):raise ValueError('Base ledger presence mismatch')
    old={'schema':canon.LEDGER,'branches':[],'events':[]} if raw is None else strict_json(raw.decode('utf-8-sig'))
    if raw is not None:canon.ledger(raw)
    latest={}
    for e in old['events']:latest[e['branch']]=max(latest.get(e['branch'],e['year']),e['year'])
    historical=[e['id'] for e in s['add_events'] if e['branch'] in latest and e['year']<latest[e['branch']]]
    if historical and not s['retrospective']:raise ValueError('Retroactive additions require explicit retrospective review')
    new={'schema':canon.LEDGER,'branches':old['branches']+s['add_branches'],'events':old['events']+s['add_events']}
    payload=json.dumps(new,ensure_ascii=True,sort_keys=True,indent=2).encode()
    if len(payload)>canon.MAX_LEDGER:raise ValueError('Ledger exceeds byte bound')
    canon.ledger(payload)
    return payload,historical

def validate(root,plan):
    if not isinstance(plan,dict) or not isinstance(plan.get('guards'),list) or len(plan['guards']) not in (1,2):
        raise ValueError('Invalid ledger review')
    s,dst,_=guard.validate(root,dict(plan,guards=plan['guards'][:1]),schema=SCHEMA,checked=checked,output_suffix='.json')
    pp=paths(root,s,plan['exclude'])
    if [snapshot_file(p) for p in pp]!=plan['guards'][1:]:raise ValueError('Base ledger changed')
    raw=None if not pp else guard.exact(pp[0],plan['guards'][1],canon.MAX_LEDGER)
    return s,dst,raw

def review(root,source,output,exclude=()):
    plan,s=guard.review(root,source,output,exclude,schema=SCHEMA,checked=checked,output_suffix='.json')
    plan['guards'].extend(snapshot_file(p) for p in paths(root,s,plan['exclude']))
    _,_,raw=validate(root,plan)
    payload,historical=merge(s,raw)
    return plan,dict(s,retrospective_event_ids=historical,scope='Create a new ledger snapshot. Existing ledger and its events are unchanged.')

def execute(root,plan):
    s,dst,raw=validate(root,plan);payload,historical=merge(s,raw)
    digest=guard.publish(payload,dst,lambda:validate(root,plan))
    return {'status':'canon_ledger_revision_recorded','output':plan['output'],'sha256':digest,
            'base_preserved':True,'new_events':len(s['add_events']),'retrospective_event_ids':historical}

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--plan',required=True);a=p.parse_args()
    try:print(json.dumps(execute(a.root,json.loads(a.plan)),sort_keys=True),flush=True);return 0
    except (OSError,ValueError,KeyError,TypeError) as e:
        print(json.dumps({'status':'blocked','error_type':type(e).__name__,'reason':'Reviewed ledger revision invalid'}),flush=True);return 1
if __name__=='__main__':sys.exit(main())
