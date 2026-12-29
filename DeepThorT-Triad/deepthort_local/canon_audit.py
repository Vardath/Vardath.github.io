"""Branch-aware cross-media continuity audit over explicitly selected project records.

A ledger is owner-approved fiction data, not a claim about the real world.
Source quotations anchor model-extracted claims but do not prove semantic entailment
or catch every unreported contradiction. Never modifies the ledger or drafts.
"""
from __future__ import annotations
import argparse
import hashlib
import json
from pathlib import Path
import re
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deepthort_local import typed_project_tool as guard
from deepthort_local.action_guards import snapshot_file
from deepthort_local.structured_source import strict_json

SCHEMA='cobble-canon-audit-v1'
LEDGER='cobble-branch-ledger-v1'
KINDS=('fact','belief','artifact')
MAX_LEDGER=1024*1024
MAX_DRAFT=256*1024
DRAFT_SUFFIXES={'.txt','.md','.json'}

def source_ids(name):
    if Path(name).suffix.casefold()=='.json':
        return (name+'::option-1',name+'::option-2')
    return (name,)

def draft_texts(names,blobs):
    # A scene JSON is consumed directly: only actual prose is evidence, never
    # the author model's metadata or self-declared fact citations.
    result={}
    for name,raw in zip(names,blobs,strict=True):
        ids=source_ids(name)
        if len(ids)==1:
            result[ids[0]]=raw.decode('utf-8-sig');continue
        from . import scene_options
        doc=strict_json(raw.decode('utf-8-sig'))
        if (not isinstance(doc,dict) or doc.get('schema')!=scene_options.SCHEMA
                or doc.get('draft_only') is not True or doc.get('canon_changed') is not False):
            raise ValueError('Expected an actual scene-options draft artifact')
        rows=scene_options.checked({'canon':'canon.json','options':doc.get('options')})['options']
        result.update((key,row['prose']) for key,row in zip(ids,rows,strict=True))
    return result

def string(x,n):return isinstance(x,str) and 0<len(x.strip())<=n and not any(ord(c)<32 and c not in '\n\t\r' for c in x)
def identifier(x):return isinstance(x,str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,79}',x) is not None
def year(x):return type(x) is int and -1000000000<=x<=1000000000
def claim_fields(c):
    if not all(identifier(c[k]) for k in ('branch','subject','property')) or c['kind'] not in KINDS or not year(c['year']) or not string(c['value'],1200):
        raise ValueError('Invalid branch, time or claim identity')
def checked(s):
    if not isinstance(s,dict) or set(s)!={'canon','drafts','claims'} or not string(s['canon'],300):
        raise ValueError('Expected canon, drafts and extracted claims')
    if not isinstance(s['drafts'],list) or not 1<=len(s['drafts'])<=4 or not all(string(x,300) for x in s['drafts']) or len(set(s['drafts']))!=len(s['drafts']):
        raise ValueError('Select 1–4 distinct text or scene draft files')
    if not isinstance(s['claims'],list) or not 1<=len(s['claims'])<=40:raise ValueError('Extract 1–40 claims')
    for c in s['claims']:
        if not isinstance(c,dict) or set(c)!={'source','quote','branch','year','kind','subject','property','value'}:
            raise ValueError('A claim needs a literal source quote and branch, year, kind, subject, property and value')
        claim_fields(c)
        if c['source'] not in {key for name in s['drafts'] for key in source_ids(name)} or not string(c['quote'],1200):raise ValueError('Claim quote must refer to a selected draft')
    return s

def paths(root,s,exclude):
    checked(s)
    root=Path(root).resolve(strict=True)
    p=[guard.path_for(root,s['canon'],exclude,{'.json'},exists=True)]
    p.extend(guard.path_for(root,x,exclude,DRAFT_SUFFIXES,exists=True) for x in s['drafts'])
    if len(set(p))!=len(p) or p[0].stat().st_size>MAX_LEDGER or any(x.stat().st_size>MAX_DRAFT for x in p[1:]):
        raise ValueError('Duplicate source or source exceeds bound')
    return p

def ledger(raw):
    b=strict_json(raw.decode('utf-8-sig'))
    if not isinstance(b,dict) or set(b)!={'schema','branches','events'} or b['schema']!=LEDGER:
        raise ValueError('Expected branch ledger schema, branches and events')
    if not isinstance(b['branches'],list) or not 1<=len(b['branches'])<=64 or not isinstance(b['events'],list) or len(b['events'])>5000:
        raise ValueError('Ledger exceeds bounded branch/event counts')
    branches={}
    for r in b['branches']:
        if not isinstance(r,dict) or set(r)!={'id','parent','fork_year'} or not identifier(r['id']) or r['id'] in branches:
            raise ValueError('Invalid branch identity')
        if r['parent'] is None:
            if r['fork_year'] is not None or branches:raise ValueError('Ledger must start with one root')
        elif (r['parent'] not in branches or not year(r['fork_year']) or
                (branches[r['parent']]['fork_year'] is not None and r['fork_year']<branches[r['parent']]['fork_year'])):
            raise ValueError('Parent must precede child; fork cannot precede parent')
        branches[r['id']]=r
    events={};ids=set()
    for e in b['events']:
        if not isinstance(e,dict) or set(e)!={'id','branch','year','kind','subject','property','value'} or not identifier(e['id']) or e['id'] in ids:
            raise ValueError('Invalid or duplicate event')
        claim_fields(e);branch=branches.get(e['branch'])
        if branch is None or (branch['fork_year'] is not None and e['year']<branch['fork_year']):
            raise ValueError('Event outside branch existence')
        key=(e['branch'],e['kind'],e['subject'],e['property'])
        rows=events.setdefault(key,[])
        if any(x['year']==e['year'] for x in rows):raise ValueError('Conflicting same-year state')
        rows.append(e);ids.add(e['id'])
    for rows in events.values():rows.sort(key=lambda x:x['year'],reverse=True)
    # A physical artifact identity cannot silently change its origin or its exact
    # passage after crossing a branch. Explicitly distinct editions/copies need
    # distinct IDs. Time travel may place the copy before the original date.
    artifacts={}
    for (branch,kind,subject,prop),rows in events.items():
        if kind=='artifact' and prop in ('origin','passage'):
            artifacts.setdefault(subject,[]).extend(rows)
    for subject,rows in artifacts.items():
        origins={r['value'] for r in rows if r['property']=='origin'}
        passages={r['value'] for r in rows if r['property']=='passage'}
        if len(origins)!=1 or len(passages)!=1:raise ValueError('Artifact origin and exact passage must be unambiguous')
        origin=next(iter(origins))
        if origin not in branches or not all((origin,'artifact',subject,p) in events for p in ('origin','passage')):
            raise ValueError('Artifact lacks original branch records')
    return branches,events

def at(branches,events,c):
    """Resolve a value at a year; parent changes at/after the fork never leak in."""
    name=c['branch'];when=c['year']
    if name not in branches or (branches[name]['fork_year'] is not None and when<branches[name]['fork_year']):
        raise ValueError('Claim outside branch existence')
    while name is not None:
        for e in events.get((name,c['kind'],c['subject'],c['property']),()):
            if e['year']<=when:return e
        b=branches[name]
        if b['parent'] is None:return None
        when=min(when,b['fork_year']-1);name=b['parent']
    return None

def audit(s,raw,drafts):
    checked(s);branches,events=ledger(raw)
    results=[];seen=set()
    for c in s['claims']:
        key=tuple(c[k] for k in ('source','branch','year','kind','subject','property'))
        if key in seen:raise ValueError('Duplicate claim in same draft scope')
        seen.add(key)
        if c['source'] not in drafts:raise ValueError('Claim source missing from selected draft evidence')
        source=drafts[c['source']]
        if c['quote'] not in source:state='uncited';event=None
        elif c['kind']=='artifact' and c['property']=='passage' and c['quote']!=c['value']:
            state='not_verbatim';event=None
        else:
            event=at(branches,events,c)
            state='unknown' if event is None else ('consistent' if event['value']==c['value'] else 'contradiction')
        results.append({**c,'status':state,'event':None if event is None else event['id'],
                        'canonical_value':None if event is None else event['value']})
    return {'schema':SCHEMA,'ledger_sha256':hashlib.sha256(raw).hexdigest(),'results':results,
            'consistent_count':sum(r['status']=='consistent' for r in results),
            'issues':sum(r['status']!='consistent' for r in results),
            'unreported_claims_verified':False,'literary_quality_verified':False,'canon_changed':False}

def validate(root,plan):
    if not isinstance(plan,dict) or not isinstance(plan.get('guards'),list) or not 3<=len(plan['guards'])<=6:
        raise ValueError('Missing reviewed source guards')
    s,dst,_=guard.validate(root,dict(plan,guards=plan['guards'][:1]),schema=SCHEMA,checked=checked,output_suffix='.json')
    files=paths(root,s,plan['exclude'])
    if [snapshot_file(f) for f in files]!=plan['guards'][1:]:raise ValueError('Reviewed canon or draft changed')
    blobs=[guard.exact(f,g,MAX_LEDGER if i==0 else MAX_DRAFT) for i,(f,g) in enumerate(zip(files,plan['guards'][1:]))]
    return s,dst,blobs

def review(root,source,output,exclude=()):
    plan,s=guard.review(root,source,output,exclude,schema=SCHEMA,checked=checked,output_suffix='.json')
    plan['guards'].extend(snapshot_file(f) for f in paths(root,s,plan['exclude']))
    _,_,blobs=validate(root,plan)
    report=audit(s,blobs[0],draft_texts(s['drafts'],blobs[1:]))
    return plan,dict(s,reviewed_report=report,scope='Audit declared claims only. No canon is changed.')

def explicit_literal_scope(request, evidence):
    """Bind a simple fact question only where the owner names every field."""
    branches=re.findall(r'\bbranch\s+([A-Za-z0-9._-]+)\s*,?\s+year\s+(-?\d+)\b',request,re.I)
    identities=re.findall(r'\bkind\s+(fact|belief|artifact)\s*,\s*subject\s+([A-Za-z0-9._-]+)\s*,\s*property\s+([A-Za-z0-9._-]+)\b',request,re.I)
    if len(branches)!=1 or len(identities)!=1:return None
    branch,when=branches[0];kind,subject,prop=identities[0];when=int(when)
    if branch not in evidence['branch_ids'] or not year(when) or (kind,subject,prop) not in [tuple(x) for x in evidence['claim_identities']]:
        return None
    return dict(branch=branch,year=when,kind=kind,subject=subject,property=prop)


def literal_predicate_choices(prose, prop):
    """Offer exact direct textual predicates, not expected ledger answers.

    This intentionally handles only unambiguous short copular forms. The
    reviewer can refuse a candidate; narrative context remains evidence.
    """
    if not identifier(prop):return []
    pattern=(r"(?<![\w-])"+re.escape(prop)+
             r"(?:(?:[ \t]+(?:on|in|at|of|near|by|inside|outside|under|above)[ \t]+(?:[\w’'-]+[ \t]+){1,6})?(?:[ \t]+|(?<=\s))(?:was|is|were|are|remained|remains|stayed|stays)[ \t]+|['’]s[ \t]+)"
             r"(?P<value>(?:not[ \t]+)?[\w-]+)(?=[ \t]*(?:[.,;!?\x27\x22’”]|$))")
    def grounded(match,number):
        # Contiguous exact surrounding clause/sentence, not a paraphrase.
        start=max(prose.rfind(mark,0,match.start()) for mark in ('.','!','?','\n'))+1
        stops=[i for mark in ('.','!','?','\n') if (i:=prose.find(mark,match.end()))>=0]
        end=min(stops)+1 if stops else len(prose)
        start=max(start,match.start()-120);end=min(end,match.end()+200)
        return {'id':number,'quote':match[0],'value':match['value'],'context':prose[start:end].strip()}
    rows=[]
    for match in re.finditer(pattern,prose,re.I):
        candidate=grounded(match,len(rows)+1)
        if any(x['quote']==candidate['quote'] for x in rows):continue
        rows.append(candidate)
        if len(rows)>8:return []  # not a safely scoped choice; use general extraction
    if not rows:
        # An explicit appositive description can state a present fact, e.g.
        # "the bell, silent, hung..." or "bell, silent as the night".
        appositive=(r"(?<![\w-])"+re.escape(prop)+r",[ \t]+(?P<value>(?:not[ \t]+)?[\w-]+)"
                    r"(?=[ \t]*(?:[,.;!?]|[ \t]+(?:as|like)\b|$))")
        for match in re.finditer(appositive,prose,re.I):
            candidate=grounded(match,len(rows)+1)
            if any(x['quote']==candidate['quote'] for x in rows):continue
            rows.append(candidate)
            if len(rows)>8:return []
    if not rows:
        # An explicit attributive description in prose can also be a fact:
        # 'the silent bell'. Offer it only if no direct predicate was found,
        # and never use the ledger's expected value to choose the adjective.
        adjective=(r"(?<![\w-])(?:the|a|an|this|that|his|her|their)[ \t]+"
                   r"(?P<value>(?:not[ \t]+)?[\w-]+)[ \t]+"+re.escape(prop)+r"(?![\w-])")
        for match in re.finditer(adjective,prose,re.I):
            candidate=grounded(match,len(rows)+1)
            if any(x['quote']==candidate['quote'] for x in rows):continue
            rows.append(candidate)
            if len(rows)>8:return []
    return rows


def context_for(root,canon,drafts,exclude):
    root=Path(root).resolve(strict=True)
    b=guard.read_bound(guard.path_for(root,canon,exclude,{'.json'},exists=True),MAX_LEDGER)
    branches,events=ledger(b)
    # Do not disclose all private canon; expose identities, not approved values,
    # so the model extracts from drafts instead of copying expected answers.
    keys=[list(k[1:]) for k in events]
    data=draft_texts(drafts,[guard.read_bound(guard.path_for(root,x,exclude,DRAFT_SUFFIXES,exists=True),MAX_DRAFT) for x in drafts])
    if sum(len(v) for v in data.values())>3000:
        raise ValueError('Select shorter drafts for this audit; no silent truncation')
    unique=list(dict.fromkeys(tuple(k) for k in keys))
    if len(unique)>80:raise ValueError('Select a scoped canon ledger for this audit')
    return {'branch_ids':list(branches),'claim_identities':unique,'draft_text':data}
def execute(root,plan):
    s,dst,blobs=validate(root,plan)
    report=audit(s,blobs[0],draft_texts(s['drafts'],blobs[1:]))
    report['draft_sha256']={p:hashlib.sha256(raw).hexdigest() for p,raw in zip(s['drafts'],blobs[1:])}
    payload=json.dumps(report,ensure_ascii=True,sort_keys=True,indent=2).encode()
    digest=guard.publish(payload,dst,lambda:validate(root,plan))
    return {'status':'canon_audit_recorded','output':plan['output'],'sha256':digest,'issues':report['issues'],'canon_changed':False}

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--plan',required=True);a=p.parse_args()
    try:print(json.dumps(execute(a.root,json.loads(a.plan)),sort_keys=True),flush=True);return 0
    except (OSError,ValueError,KeyError,TypeError) as e:
        print(json.dumps({'status':'blocked','error_type':type(e).__name__,'reason':'Reviewed canon or draft evidence is invalid'}),flush=True);return 1
if __name__=='__main__':sys.exit(main())
