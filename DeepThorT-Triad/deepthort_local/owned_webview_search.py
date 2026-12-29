"""Reviewed public Bing search in Cobble's separate embedded WebView profile.

Search-result metadata only. No login, personal profile, result opening,
challenge handling or external submission. Offline fixture is explicitly
labelled and only runnable in owned hosted acceptance.
"""
from __future__ import annotations
import argparse,json,re,sys,time
from pathlib import Path
from urllib.parse import urlsplit
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deepthort_local import typed_project_tool as guard
from deepthort_local.owned_webview_payload import HOST,PREFIX
from deepthort_local.source_security import linked
from deepthort_local.search_interpretation import checked as checked_rows,terms
ROOT=Path(__file__).resolve().parents[1]
SCHEMA='cobble-owned-webview-search-v1'
FIXTURE_QUERY='synthetic moon library'
MAX_LOG=65536

def checked(spec):
    if not isinstance(spec,dict) or set(spec)!={'query','count'}:raise ValueError('Expected public query and result count')
    q,n=spec['query'],spec['count']
    if not isinstance(q,str) or not 1<=len(q)<=300 or not terms(q) or any(ord(ch)<32 or ord(ch)==127 for ch in q):
        raise ValueError('Invalid bounded public query')
    if type(n) is not int or not 1<=n<=10:raise ValueError('Choose 1–10 results')
    return spec

def verify_result(data,spec,*,fixture=False):
    checked(spec)
    fields={'status','results','query','count','provider','runtime_version','separate_profile','owned_offline_fixture',
            'network_search_attempted','personal_tabs_used','sources_opened','claims_verified'}
    if (not isinstance(data,dict) or set(data)!=fields or data['status'] not in ('observed','unavailable','needs_user') or
        data['query']!=spec['query'] or data['count']!=spec['count'] or data['provider']!='bing' or
        not isinstance(data['runtime_version'],str) or not re.fullmatch(r'[0-9]+(?:\.[0-9]+){3}',data['runtime_version']) or
        data['separate_profile'] is not True or data['owned_offline_fixture'] is not fixture or
        data['network_search_attempted'] is not (not fixture) or any(data[k] is not False for k in ('personal_tabs_used','sources_opened','claims_verified'))):
        raise ValueError('Unexpected exact search profile or result')
    rows=data['results']
    checked_rows({'query':spec['query'],'results':rows})
    if len(rows)>spec['count'] or bool(rows)!=(data['status']=='observed'):raise ValueError('Result count or blocked status mismatch')
    seen=set()
    for row in rows:
        p=urlsplit(row['url'])
        if p.scheme!='https' or p.hostname=='bing.com' or p.hostname.endswith('.bing.com') or row['url'] in seen:
            raise ValueError('Search result is not a distinct visible HTTPS source')
        seen.add(row['url'])
    if fixture:
        expected=[{'title':'Synthetic moon atlas','url':'https://first.example.org/moon','snippet':'Owned fixture atlas.'},
                  {'title':'Synthetic library catalogue','url':'https://second.example.org/library','snippet':'Owned catalogue.'}]
        if spec['query']!=FIXTURE_QUERY or rows!=expected[:spec['count']]:
            raise ValueError('Exact owned rendered result rows not observed')
    return data

def render(spec,cancelled=lambda:False,*,fixture=False):
    import os
    checked(spec)
    if sys.platform!='win32' or (fixture and os.environ.get('GITHUB_ACTIONS')!='true'):
        raise RuntimeError('Embedded search requires Windows and owned fixture scope')
    from deepthort_local.browser_devtools import disposable_browser_directory
    from deepthort_local.triad_job import child_server,verify_root_cap
    verify_root_cap(include_cpu=True)
    root=ROOT.resolve(strict=True);state=root/'state';state.mkdir(exist_ok=True)
    exe=root/PREFIX/(HOST+'.exe')
    if not exe.is_file() or any(linked(p) for p in (state,exe,exe.parent,exe.parent.parent)):
        raise RuntimeError('Installed browser host not available')
    if cancelled():raise RuntimeError('Search cancelled')
    with disposable_browser_directory(prefix='cobble-public-webview-',dir=state) as tmp:
        stage=Path(tmp);output=stage/'browser-output.txt'
        (stage/'request.json').write_text(json.dumps(spec),encoding='utf8')
        flag='--owned-search-fixture' if fixture else '--public-search'
        with child_server([str(exe),flag],stage,output) as (pid,alive):
            if not alive.member(pid):raise RuntimeError('Search host not supervised')
            deadline=time.monotonic()+65
            while alive():
                if cancelled() or time.monotonic()>=deadline or (output.exists() and output.stat().st_size>MAX_LOG):
                    raise RuntimeError('Search cancelled or exceeded bounds')
                time.sleep(.15)
            if alive.code()!=0:raise RuntimeError('Embedded search unavailable; no results claimed')
            with output.open('rb') as f:raw=f.read(MAX_LOG+1)
            if len(raw)>MAX_LOG:raise RuntimeError('Search output exceeded bound')
            data=verify_result(json.loads(raw.decode('utf-8-sig')),spec,fixture=fixture)
    if stage.exists() or cancelled():raise RuntimeError('Search cleanup or cancellation failed')
    return data

def review(root,source,output,exclude=()):
    plan,spec=guard.review(root,source,output,exclude,schema=SCHEMA,checked=checked,output_suffix='.json')
    return plan,dict(spec,provider='Bing public search page',network_consent='Send the exact query to Bing in a disposable Cobble profile. Search-result metadata only; no account, uploads, clicks, payment, or page verification. If challenged, stop and let the user use a normal browser.')

def validate(root,plan):
    return guard.validate(root,plan,schema=SCHEMA,checked=checked,output_suffix='.json')

def execute(root,plan,*,run=render,fixture=False):
    spec,out,_=validate(root,plan)
    data=verify_result(run(spec),spec,fixture=fixture)
    report={'schema':SCHEMA,'query':spec['query'],'provider':'bing','status':data['status'],
            'supplied_results':{'query':spec['query'],'results':data['results']},
            'browser':data,'limitations':'Visible search metadata only, not verified pages. No sources opened; challenge or unavailable means no results, not permission to bypass.'}
    payload=json.dumps(report,ensure_ascii=False,sort_keys=True,indent=2).encode()
    digest=guard.publish(payload,out,lambda:validate(root,plan))
    return {'status':data['status'],'output':plan['output'],'sha256':digest,'result_count':len(data['results']),
            'network_search_attempted':not fixture,'owned_offline_fixture':fixture,'claims_verified':False}

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--root',required=True);parser.add_argument('--plan',required=True);args=parser.parse_args()
    try:print(json.dumps(execute(args.root,json.loads(args.plan)),sort_keys=True),flush=True);return 0
    except Exception as exc:
        print(json.dumps({'status':'blocked','error_type':type(exc).__name__,'reason':'Public search unavailable; no verified sources claimed'}),flush=True)
        return 1
if __name__=='__main__':sys.exit(main())
