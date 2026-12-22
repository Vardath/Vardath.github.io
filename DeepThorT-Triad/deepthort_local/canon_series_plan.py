"""Reviewed source-bound canon writing plan, reusable across separately drafted chapters."""
from __future__ import annotations
import argparse,hashlib,json,sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deepthort_local import canon_audit as canon,typed_project_tool as guard,long_form_writing as writing
SCHEMA='cobble-canon-series-plan-v1'
EXTRA=('canon','.json')

def checked(s):
    if not isinstance(s,dict) or set(s)!={'canon','title','chapters'} or not canon.string(s['canon'],300):
        raise ValueError('Expected selected canon, series title and chapter plan')
    writing.literal(s['title'],200)
    chapters=s['chapters'];ids=set()
    if not isinstance(chapters,list) or not 1<=len(chapters)<=100:raise ValueError('Plan up to 100 chapter units per volume')
    for row in chapters:
        if not isinstance(row,dict) or set(row)!={'id','heading','branch','year','viewpoint','voice','directive','min_words','facts'}:
            raise ValueError('Invalid chapter plan unit')
        if not isinstance(row['id'],str) or not writing.ID.fullmatch(row['id']) or row['id'] in ids or not canon.identifier(row['branch']) or not canon.year(row['year']):
            raise ValueError('Invalid chapter identity or scope')
        ids.add(row['id'])
        for k,n in [('heading',200),('viewpoint',120),('voice',160),('directive',800)]:writing.literal(row[k],n)
        if type(row['min_words']) is not int or not 20<=row['min_words']<=600:raise ValueError('Bounded draft unit word minimum 20–600; larger chapters use multiple units')
        facts=row['facts']
        if not isinstance(facts,list) or not 1<=len(facts)<=8:raise ValueError('Require scoped canon identities')
        keys=set()
        for f in facts:
            if not isinstance(f,dict) or set(f)!={'kind','subject','property'} or f['kind'] not in canon.KINDS or not canon.identifier(f['subject']) or not canon.identifier(f['property']):
                raise ValueError('Invalid required chapter fact')
            key=tuple(f[k] for k in ('kind','subject','property'))
            if key in keys:raise ValueError('Repeated chapter fact')
            keys.add(key)
    return s

def resolve(s,raw):
    checked(s);branches,events=canon.ledger(raw);result={}
    for chapter in s['chapters']:
        rows=[]
        for fact in chapter['facts']:
            event=canon.at(branches,events,dict(fact,branch=chapter['branch'],year=chapter['year']))
            if event is None:raise ValueError('Unresolved required chapter fact '+chapter['id'])
            rows.append(event)
        result[chapter['id']]=rows
    return result

def validate(root,plan):return guard.validate(root,plan,schema=SCHEMA,checked=checked,output_suffix='.json',extra=EXTRA)
def review(root,source,output,exclude=()):
    plan,s=guard.review(root,source,output,exclude,schema=SCHEMA,checked=checked,output_suffix='.json',extra=EXTRA)
    _,_,p=validate(root,plan);resolved=resolve(s,guard.exact(p,plan['guards'][1],canon.MAX_LEDGER))
    return plan,dict(s,required_event_ids={k:[e['id'] for e in v] for k,v in resolved.items()},scope='Drafting plan, not accepted new canon.')
def execute(root,plan):
    s,dst,p=validate(root,plan);raw=guard.exact(p,plan['guards'][1],canon.MAX_LEDGER);resolved=resolve(s,raw)
    payload=json.dumps(s,sort_keys=True,ensure_ascii=True).encode()
    digest=guard.publish(payload,dst,lambda:validate(root,plan))
    return dict(status='canon_series_plan_recorded',output=plan['output'],sha256=digest,ledger_sha256=hashlib.sha256(raw).hexdigest(),
        chapters=len(resolved),canon_changed=False)
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--plan',required=True);a=p.parse_args()
    try:print(json.dumps(execute(a.root,json.loads(a.plan)),sort_keys=True),flush=True);return 0
    except Exception as e:print(json.dumps({'status':'blocked','error_type':type(e).__name__}),flush=True);return 1
if __name__=='__main__':sys.exit(main())
