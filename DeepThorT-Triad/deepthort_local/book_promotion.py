"""Local review of a proposed book promotion campaign; never publish or spend.

Evidence is a supplied research snapshot, not independent verification by this tool.
The model drafts copy and selects observed outlet IDs; this module checks eligibility,
cost and exact retailer linkage before making a local ranked report.
"""
from __future__ import annotations
import argparse
from datetime import date, datetime, timezone
import json
from pathlib import Path
import re
import sys
from urllib.parse import urlsplit

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deepthort_local import typed_project_tool as guard

SCHEMA='cobble-book-promotion-v1'
EXTRA=('research','.json')

def bounded(value,n):
    return type(value) is str and bool(value.strip()) and len(value)<=n

def checked(spec):
    """Provide research (project JSON path) and drafts (list of {outlet, copy}).
    Research JSON should come from scoped prior browser research or reviewed
    attachments, not invented results. Each draft uses an observed outlet ID,
    respects its format and includes its exact retailer HTTPS URL.
    This tool only writes a local planning report; it cannot make posts or ads live.
    """
    if type(spec) is not dict or set(spec)!={'research','drafts'} or not bounded(spec['research'],300):
        raise ValueError('Supply a researched outlet file and draft proposals')
    rows=spec['drafts']
    if type(rows) is not list or not 1<=len(rows)<=24:
        raise ValueError('Supply one to 24 proposed drafts')
    ids=[]
    for row in rows:
        if type(row) is not dict or set(row)!={'outlet','copy'} or not bounded(row['outlet'],80) or not bounded(row['copy'],3000):
            raise ValueError('Each draft needs an observed outlet ID and proposed copy')
        ids.append(row['outlet'])
    if len(ids)!=len(set(ids)):raise ValueError('Duplicate outlet proposal')
    return spec

def https(value):
    if not bounded(value,1000) or any(ord(c)<33 for c in value):return False
    try:
        u=urlsplit(value)
        return u.scheme=='https' and bool(u.hostname) and not (u.username or u.password)
    except ValueError:return False

def words(values,limit):
    if type(values) is not list or not 1<=len(values)<=limit or any(not bounded(t,80) for t in values):
        raise ValueError('Invalid topic list')
    out={t.strip().casefold() for t in values}
    if len(out)!=len(values):raise ValueError('Duplicate topic')
    return out

def evidence(data):
    """Stored research schema/size/identity check; never treats labels as authority."""
    if type(data) is not dict or set(data)!={'book','topics','outlets'} or not bounded(data['book'],200):
        raise ValueError('Expected book title, topics and outlet research')
    words(data['topics'],20)
    rows=data['outlets']
    if type(rows) is not list or not 1<=len(rows)<=48:raise ValueError('Invalid outlet collection')
    ids=set()
    for row in rows:
        if type(row) is not dict or set(row)!={'id','name','topics','rules_url','rules_excerpt','permission','checked_date','retailer_url','retailer_status','cost_minor','currency','copy_limit'}:
            raise ValueError('Incomplete outlet research evidence')
        if (not bounded(row['id'],80) or row['id'] in ids or not bounded(row['name'],120)
            or not https(row['rules_url']) or not bounded(row['rules_excerpt'],1000)
            or not https(row['retailer_url']) or row['permission'] not in ('allowed','prohibited','unknown')
            or row['retailer_status'] not in ('reachable','failed','unknown')
            or type(row['cost_minor']) is not int or not 0<=row['cost_minor']<=10**8
            or not isinstance(row['currency'],str) or not re.fullmatch('[A-Z]{3}',row['currency'])
            or type(row['copy_limit']) is not int or not 1<=row['copy_limit']<=3000):
            raise ValueError('Invalid outlet evidence')
        if not re.fullmatch(r'\d{4}-\d{2}-\d{2}',str(row['checked_date'])):
            raise ValueError('Expected ISO research date')
        date.fromisoformat(row['checked_date'])
        words(row['topics'],30)
        ids.add(row['id'])
    return data

def exact_copy_link(copy,retailer):
    # An allowed destination must be the complete link, not a prefix of
    # an unrelated URL. Additional links need separate research evidence.
    urls=re.findall(r'https?://[^\s<>()\[\]{}]+',copy,re.I)
    return bool(urls) and all(url==retailer or url.rstrip('.,!?;')==retailer for url in urls)

def rank(data,drafts,*,today=None):
    evidence(data)
    today=today or datetime.now(timezone.utc).date()
    proposals={d['outlet']:d['copy'] for d in drafts}
    if set(proposals)-{r['id'] for r in data['outlets']}:
        raise ValueError('Draft refers to an unobserved outlet')
    book_topics=words(data['topics'],20)
    candidates=[]
    for r in data['outlets']:
        overlap=sorted(book_topics & words(r['topics'],30))
        age=(today-date.fromisoformat(r['checked_date'])).days
        reason=[]
        if not 0<=age<=7:reason.append('research_date_needs_refresh')
        if r['permission']!='allowed':reason.append('permission_'+r['permission'])
        if r['retailer_status']!='reachable':reason.append('retailer_'+r['retailer_status'])
        if not overlap:reason.append('no_shared_book_topic')
        copy=proposals.get(r['id'])
        if copy and (len(copy)>r['copy_limit'] or not exact_copy_link(copy,r['retailer_url'])):
            reason.append('draft_format_or_link_mismatch')
        candidates.append(dict(outlet=r['id'],name=r['name'],shared_topics=overlap,
            research_checked_date=r['checked_date'],rules_url=r['rules_url'],rules_excerpt=r['rules_excerpt'],
            retailer_url=r['retailer_url'],blocked=reason,copy=copy,cost_minor=r['cost_minor'],
            currency=r['currency'],requires_spend_approval=r['cost_minor']>0,
            status='blocked' if reason else ('paid_candidate' if r['cost_minor'] else 'free_candidate')))
    candidates.sort(key=lambda r:(bool(r['blocked']),bool(r['cost_minor']),-len(r['shared_topics']),r['outlet']))
    return {'schema':SCHEMA,'book':data['book'],'candidates':candidates,
            'research_independently_verified':False,'recheck_live_before_publication':True,
            'publication_authorized':False,'spend_authorized':False,'draft_only':True}

def verified(root,plan):
    spec,dst,path=guard.validate(root,plan,schema=SCHEMA,checked=checked,output_suffix='.json',extra=EXTRA)
    data=guard.inspect_spec(guard.exact(path,plan['guards'][1],128*1024),evidence)
    return dst,rank(data,spec['drafts'])

def review(root,source,output,exclude=()):
    plan,_=guard.review(root,source,output,exclude,schema=SCHEMA,checked=checked,output_suffix='.json',extra=EXTRA)
    _,preview=verified(root,plan)
    return plan,preview

def execute(root,plan):
    dst,result=verified(root,plan)
    payload=(json.dumps(result,ensure_ascii=False,sort_keys=True)+'\n').encode()
    sha=guard.publish(payload,dst,lambda:verified(root,plan),max_output=256*1024)
    return {'status':'drafted','output':plan['output'],'sha256':sha,'publication_authorized':False,'spend_authorized':False}

def main():
    p=argparse.ArgumentParser()
    p.add_argument('--root',required=True)
    p.add_argument('--plan',required=True)
    args=p.parse_args()
    try:print(json.dumps(execute(args.root,json.loads(args.plan))))
    except (OSError,ValueError,TypeError,KeyError):
        print(json.dumps({'status':'blocked','reason':'Reviewed promotion evidence is invalid or changed'}))
        return 1
    return 0

if __name__=='__main__':sys.exit(main())
