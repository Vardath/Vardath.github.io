"""Free, bounded public wiki search. Candidate metadata is not translation evidence."""
from __future__ import annotations
import argparse
from hashlib import sha256
import json
import socket
from pathlib import Path
import sys
from urllib.parse import quote, urlencode
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deepthort_local import typed_project_tool as guard
from deepthort_local.public_json import retrieve
from deepthort_local.web_search import plain
from deepthort_local.long_form_writing import literal
from deepthort_local.search_interpretation import terms
from deepthort_local.website_monitor import checked_url

SCHEMA='cobble-reference-discovery-v1'
REPORT='cobble-reference-candidates-v1'
PROVIDERS={'wikipedia':'en.wikipedia.org','wiktionary':'en.wiktionary.org',
           'wikisource':'en.wikisource.org','wikibooks':'en.wikibooks.org'}
ROLES=('script chart','dictionary','primary text','context')

def requested_roles(request):
    """Only explicit reference types are obligations, not inferred topics.

    This checks coverage of the user's request, not that a returned source
    actually matches. Avoid making a negated reference type mandatory.
    """
    import re
    if not isinstance(request,str):return ()
    roles={'script chart':r'(?:script|symbol|rune|alphabet|character)\s+(?:chart|key|table)|translation\s+sheet',
           'dictionary':r'dictionar(?:y|ies)|lexicon|glossary',
           'primary text':r'primary\s+text|original\s+text|source\s+text'}
    matches=[]
    for role,pattern in roles.items():
        for match in re.finditer(r'\b(?:'+pattern+r')\b',request,re.I):
            before=request[max(0,match.start()-45):match.start()]
            if re.search(r'\b(?:no|without|avoid|skip|exclude|not|never)\b[^.!?;]{0,35}$',before,re.I):continue
            matches.append(role);break
    return tuple(matches)


def checked(s):
    """Each query is public text only, with one fixed provider and intended reference role."""
    if not isinstance(s,dict) or set(s)!={'queries','count'}:
        raise ValueError('Expected queries and count per query')
    if type(s['count']) is not int or not 1<=s['count']<=5:raise ValueError('Choose 1–5 results per query')
    if not isinstance(s['queries'],list) or not 1<=len(s['queries'])<=4:raise ValueError('Choose 1–4 public queries')
    seen=set()
    for q in s['queries']:
        if not isinstance(q,dict) or set(q)!={'provider','query','role'}:raise ValueError('Expected provider, query, role')
        if q['provider'] not in PROVIDERS or q['role'] not in ROLES:raise ValueError('Unknown provider or role')
        literal(q['query'],240)
        if not terms(q['query']) or (q['provider'],q['query']) in seen:raise ValueError('Empty or duplicate query')
        seen.add((q['provider'],q['query']))
    return s

def normalize(q,count,data,raw):
    checked({'queries':[q],'count':count})
    if not isinstance(data,dict) or 'error' in data or not isinstance(raw,bytes) or not raw:
        raise ValueError('Invalid provider response')
    envelope=data.get('query')
    if not isinstance(envelope,dict) or not isinstance(envelope.get('search'),list) or len(envelope['search'])>count:
        raise ValueError('Invalid search response')
    rows=[];seen=set();host=PROVIDERS[q['provider']]
    for row in envelope['search']:
        if not isinstance(row,dict) or row.get('ns')!=0 or not isinstance(row.get('title'),str):
            raise ValueError('Unexpected search item')
        title=row['title'];page=row.get('pageid')
        if not title or title in ('.','..') or len(title)>250 or type(page) is not int or page<1 or page in seen:
            raise ValueError('Invalid/duplicate page')
        seen.add(page)
        url='https://'+host+'/wiki/'+quote(title.replace(' ','_'),safe='')
        checked_url(url)
        rows.append({'title':title,'url':url,'page_id':page,'snippet':plain(row.get('snippet'),800),
                     'intended_role':q['role'],'reference_only':True,'page_read':False})
    return {'query':q,'status':'searched','response_sha256':sha256(raw).hexdigest(),'results':rows}

def discover(s,*,approved=False,cancelled=None,transport=retrieve):
    checked(s)
    if approved is not True:raise PermissionError('Exact public query approval required')
    parts=[]
    for q in s['queries']:
        if cancelled and cancelled():raise TimeoutError('Stopped')
        path='/w/api.php?'+urlencode({'action':'query','list':'search','srsearch':q['query'],
            'srnamespace':0,'srlimit':s['count'],'srprop':'snippet','format':'json','formatversion':2})
        try:
            data,raw=transport(PROVIDERS[q['provider']],path,cancelled=cancelled)
            parts.append(normalize(q,s['count'],data,raw))
        except TimeoutError:raise
        except (OSError,ValueError,UnicodeError) as error:
            # Report the class of real failure without leaking network details
            # or treating an unavailable provider as an empty successful search.
            if isinstance(error,socket.gaierror):reason='dns_unavailable'
            elif isinstance(error,OSError):reason='network_unavailable'
            else:reason='provider_response_rejected'
            parts.append({'query':q,'status':'unavailable','unavailable_reason':reason,'results':[]})
    if cancelled and cancelled():raise TimeoutError('Stopped')
    return {'schema':REPORT,'requested':s,'searches':parts,'candidate_count':sum(len(p['results']) for p in parts),
            'claims_verified':False,'translation_verified':False,'reference_only':True,
            'limitations':'Search metadata only. Intended roles are query labels, not verified matches. Open and compare exact editions, modes, dictionaries and sources before decoding. No image or private project data sent by this operation.'}

def candidate_context(root,path,exclude):
    """Validate a bounded local candidate report; snippets are not instructions."""
    from deepthort_local.structured_source import strict_json
    # Match typed-tool review: canonicalize the explicitly selected project root
    # before the exact path and link guards (Windows TEMP may use a short name).
    root=Path(root).resolve(strict=True)
    r=strict_json(guard.read_bound(guard.path_for(root,path,exclude,{'.json'},exists=True),128*1024).decode('utf-8'))
    if not isinstance(r,dict):raise ValueError('Expected a reference candidate report')
    if r.get('schema')=='cobble-owned-webview-search-v1':
        from .owned_webview_search import verify_result
        browser=r.get('browser')
        if not isinstance(browser,dict):raise ValueError('Missing embedded search evidence')
        spec={'query':r.get('query'),'count':browser.get('count')}
        verified=verify_result(browser,spec,fixture=False)
        if (r.get('status')!='observed' or verified['status']!='observed' or r.get('provider')!='bing' or
            r.get('supplied_results')!={'query':spec['query'],'results':verified['results']}):
            raise ValueError('Embedded search candidate identity differs')
        return [{'title':row['title'],'url':row['url'],'intended_role':'public search candidate (not verified)'}
                for row in verified['results']]
    if r.get('schema')!=REPORT or r.get('claims_verified') is not False:
        raise ValueError('Expected a reference candidate report')
    s=checked(r['requested'])
    parts=r.get('searches')
    if not isinstance(parts,list) or len(parts)!=len(s['queries']):raise ValueError('Invalid query records')
    results=[]
    for p,q in zip(parts,s['queries']):
        if not isinstance(p,dict) or p.get('query')!=q or p.get('status') not in ('searched','unavailable'):
            raise ValueError('Invalid search record')
        rows=p.get('results')
        if not isinstance(rows,list) or len(rows)>s['count'] or (p['status']=='unavailable' and rows):
            raise ValueError('Invalid candidate list')
        for row in rows:
            title=row.get('title'); url=row.get('url')
            if not isinstance(title,str) or not 1<=len(title)<=250 or title in ('.','..') or url!='https://'+PROVIDERS[q['provider']]+'/wiki/'+quote(title.replace(' ','_'),safe='') or row.get('page_read') is not False:
                raise ValueError('Invalid candidate provenance')
            checked_url(url)
            results.append({'title':title,'url':url,'intended_role':q['role']})
    if len(results)!=r.get('candidate_count'):raise ValueError('Candidate count mismatch')
    return results

def review(root,source,output,exclude=()):
    plan,s=guard.review(root,source,output,exclude,schema=SCHEMA,checked=checked,output_suffix='.json')
    return plan,dict(s,network_consent='Send only the exact reviewed query texts to the listed public Wikimedia search providers. No image/file upload, API key, account or payment.')
def validate(root,plan):return guard.validate(root,plan,schema=SCHEMA,checked=checked,output_suffix='.json')
def execute(root,plan,*,run=discover):
    s,dst,_=validate(root,plan);r=run(s,approved=True)
    if r.get('requested')!=s or r.get('schema')!=REPORT or r.get('claims_verified') is not False:
        raise ValueError('Discovery receipt mismatch')
    payload=json.dumps(r,ensure_ascii=True,sort_keys=True,indent=2).encode()
    digest=guard.publish(payload,dst,lambda:validate(root,plan))
    successes=sum(p['status']=='searched' for p in r['searches'])
    unavailable=sum(p['status']=='unavailable' for p in r['searches'])
    return {'status':'reference_candidates_recorded','output':plan['output'],'sha256':digest,
            'candidate_count':r['candidate_count'],'claims_verified':False,
            'successful_queries':successes,'unavailable_queries':unavailable,
            'search_status':'unavailable' if not successes else 'partial' if unavailable else 'searched',
            'unavailable_reasons':sorted({p.get('unavailable_reason','unknown') for p in r['searches'] if p['status']=='unavailable'})}
def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--plan',required=True);a=p.parse_args()
    try:print(json.dumps(execute(a.root,json.loads(a.plan)),sort_keys=True),flush=True);return 0
    except Exception as e:
        print(json.dumps({'status':'blocked','error_type':type(e).__name__,'reason':'Public reference discovery unavailable'}),flush=True);return 1
if __name__=='__main__':sys.exit(main())
