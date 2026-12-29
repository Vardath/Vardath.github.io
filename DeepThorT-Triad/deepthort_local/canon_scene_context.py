"""Project exact branch/year state into the existing scene-options facts format."""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deepthort_local import typed_project_tool as guard
from deepthort_local import canon_audit as canon

SCHEMA='cobble-canon-scene-context-v1'
EXTRA=('canon','.json')

def checked(s):
    if not isinstance(s,dict) or set(s)!={'canon','branch','year','select'} or not canon.string(s['canon'],300):
        raise ValueError('Expected exact canon filename, branch, year, select')
    if not canon.identifier(s['branch']) or not canon.year(s['year']):raise ValueError('Invalid branch or year')
    if not isinstance(s['select'],list) or not 1<=len(s['select'])<=40:raise ValueError('Select 1–40 scoped facts')
    keys=set()
    for c in s['select']:
        if not isinstance(c,dict) or set(c)!={'key','kind','subject','property'}:
            raise ValueError('Each selection needs key, kind, subject, property')
        if not all(canon.identifier(c[k]) for k in ('key','subject','property')) or c['kind'] not in canon.KINDS or c['key'] in keys or c['key'] in ('scope-branch','scope-year'):
            raise ValueError('Invalid or duplicate selection')
        keys.add(c['key'])
    return s

def project(s,raw):
    checked(s);branches,events=canon.ledger(raw)
    facts={'scope-branch':s['branch'],'scope-year':str(s['year'])};ids={}
    for c in s['select']:
        e=canon.at(branches,events,dict(c,branch=s['branch'],year=s['year']))
        if e is None:raise ValueError('Requested fact unknown for this branch/year')
        if len(e['value'])>300:raise ValueError('Value too long for scene context; use source-bound audit')
        facts[c['key']]=e['value'];ids[c['key']]=e['id']
    return {'facts':facts},ids

def validate(root,plan):
    return guard.validate(root,plan,schema=SCHEMA,checked=checked,output_suffix='.json',extra=EXTRA)
def result(root,plan):
    s,dst,source=validate(root,plan)
    raw=guard.exact(source,plan['guards'][1],canon.MAX_LEDGER)
    facts,ids=project(s,raw)
    return dst,facts,ids,hashlib.sha256(raw).hexdigest()
def review(root,source,output,exclude=()):
    plan,s=guard.review(root,source,output,exclude,schema=SCHEMA,checked=checked,output_suffix='.json',extra=EXTRA)
    _,facts,ids,digest=result(root,plan)
    return plan,dict(s,exact_facts=facts,event_ids=ids,ledger_sha256=digest)
def execute(root,plan):
    dst,facts,ids,digest=result(root,plan)
    sha=guard.publish(json.dumps(facts,ensure_ascii=True,sort_keys=True,indent=2).encode(),dst,lambda:validate(root,plan))
    return {'status':'canon_scene_context_recorded','output':plan['output'],'sha256':sha,'ledger_sha256':digest,
            'event_ids':ids,'canon_changed':False}
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--plan',required=True);a=p.parse_args()
    try:print(json.dumps(execute(a.root,json.loads(a.plan)),sort_keys=True),flush=True);return 0
    except (OSError,ValueError,KeyError,TypeError) as e:
        print(json.dumps({'status':'blocked','error_type':type(e).__name__,'reason':'Reviewed branch/year scene context unavailable'}),flush=True);return 1
if __name__=='__main__':sys.exit(main())
