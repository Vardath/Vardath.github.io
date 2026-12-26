"""Installed Planner promotion drafting and isolated connector receipt checks.

Research, contacts and the HTTP transport are owned synthetic fixtures. The
native generation, production ranking, immutable report, request encoding and
SQLite receipt/restart behavior are real. No live network or spend is tested.
"""
from __future__ import annotations
import argparse,hashlib,json,os,subprocess,sys
from pathlib import Path
from contextlib import redirect_stdout,redirect_stderr
from datetime import datetime,timezone
from email.message import Message
from io import BytesIO
from tempfile import TemporaryDirectory
from unittest.mock import patch
from urllib.parse import parse_qs
ROOT=Path(__file__).resolve().parent;sys.path.insert(0,str(ROOT))
from ci_native_gemma_midi import hosted_paths
from deepthort_local import book_promotion as promotion,social_publish as social
from deepthort_local.chat_action_router import resolve,prepare_typed,typed_model_json
from deepthort_local.triad_profiles import ALL_PROFILES,runtime_path

URL='https://books.example.org/copper-observatory'
REQUEST=('Plan book promotion using research.json for the one permitted free outlet. No paid ads. '
         'The Copper Observatory explores historical astronomy and architecture. Save campaign.json.')

def research():
    today=datetime.now(timezone.utc).date().isoformat()
    def row(id,permission,topics,cost=0,retailer='reachable'):
        return {'id':id,'name':id,'topics':topics,'rules_url':'https://'+id+'.example.org/rules',
                'rules_excerpt':'Synthetic research record','permission':permission,'checked_date':today,
                'retailer_url':URL,'retailer_status':retailer,'cost_minor':cost,'currency':'AUD','copy_limit':180}
    return {'book':'The Copper Observatory','topics':['astronomy','architecture'],'outlets':[
        row('prohibited','prohibited',['astronomy']),row('observatory-review','allowed',['astronomy','architecture']),
        row('general','allowed',['sport']),row('paid','allowed',['astronomy'],4200),
        row('failed','allowed',['astronomy'],retailer='failed'),
        row('uncertain','unknown',['architecture']),
        dict(row('stale','allowed',['astronomy']),checked_date='2001-01-01')]}

def verify_plan(draft,calls,report,receipt,raw):
    if not (1<=len(calls)<=3) or any(c.get('role')!='janus' or c.get('revision')!=ALL_PROFILES['janus'][2] or
            type(c.get('pid')) is not int or c['pid']<=0 or c.get('generation',{}).get('budget_observed') is not True for c in calls):
        raise ValueError('Missing exact native Planner draft evidence')
    spec=draft['spec'];proposals=spec['drafts']
    if spec['research']!='research.json' or len(proposals)!=1 or proposals[0]['outlet']!='observatory-review':
        raise ValueError('Draft did not select the one eligible free outlet')
    copy=proposals[0]['copy'];body=copy.removesuffix(' '+URL).strip()
    if not body or len(copy)>180 or not promotion.exact_copy_link(copy,URL):raise ValueError('Invalid reader copy or link')
    # The prose body must come from an observed model answer, not a fixed test answer.
    observed=[]
    for call in calls:
        try:value=typed_model_json(call['answer'])
        except (ValueError,TypeError):continue
        if not isinstance(value,dict):continue
        if isinstance(value.get('copy'),str):observed.append(value['copy'])
        if isinstance(value.get('spec'),dict):
            observed.extend(d.get('copy','') for d in value['spec'].get('drafts',[]) if isinstance(d,dict) and d.get('outlet')=='observatory-review')
    if not any(isinstance(v,str) and v.removesuffix(' '+URL).strip()==body for v in observed):
        raise ValueError('Final text was not model-authored')
    rows=report['candidates'];by={r['outlet']:r for r in rows}
    if (set(by)!={'observatory-review','prohibited','general','paid','failed','uncertain','stale'} or rows[0]['outlet']!='observatory-review' or
        by['observatory-review']['status']!='free_candidate' or by['observatory-review']['copy']!=copy or
        by['paid']['status']!='paid_candidate' or by['paid']['requires_spend_approval'] is not True or by['paid']['copy'] is not None or
        any(not by[k]['blocked'] or by[k]['copy'] is not None for k in ('prohibited','general','failed','uncertain','stale')) or
        'permission_unknown' not in by['uncertain']['blocked'] or 'research_date_needs_refresh' not in by['stale']['blocked'] or
        report['research_independently_verified'] is not False or report['publication_authorized'] is not False or
        report['spend_authorized'] is not False or report['recheck_live_before_publication'] is not True or
        receipt['sha256']!=hashlib.sha256(raw).hexdigest() or receipt['status']!='drafted'):
        raise ValueError('Campaign evidence, cost or authority mismatch')
    return copy


def connector_fixture(work,copy):
    """Real API request encoding and attempt storage, synthetic HTTP responses only."""
    target={'account':'fixture_reviewer','text':copy,'visibility':'public'}
    owner={'id':'123','acct':'fixture_reviewer','username':'fixture_reviewer'}
    calls=[];posts=[];state={'owner':owner,'lose':False,'copy':copy};path=work/'attempts.sqlite3'
    def resolver(host,port,*args):
        if host!=social.HOST or port!=443:raise ValueError('Unexpected destination')
        return [(None,None,None,None,('8.8.8.8',443))] # inert address, never connected
    class Response:
        status=200
        def __init__(self,row):
            self.raw=BytesIO(json.dumps(row).encode());self.headers=Message()
            self.headers['Content-Type']='application/json'
            self.headers['Content-Length']=str(len(self.raw.getvalue()))
        def getheader(self,key,default=None):return self.headers.get(key,default)
        def read1(self,size):return self.raw.read(size)
    class Connection:
        def __init__(self,host,ip):
            if host!=social.HOST or ip!='8.8.8.8':raise ValueError('Fixture destination mismatch')
        def request(self,method,route,body=None,headers=None):
            calls.append((method,route));self.route=route
            if headers['Authorization']!='Bearer fixture_token':raise ValueError('Unexpected identity')
            if method=='POST':
                if route!='/api/v1/statuses' or parse_qs(body.decode())!={'status':[state['copy']],'visibility':['public']}:
                    raise ValueError('Exact reviewed payload changed')
                key=headers['Idempotency-Key']
                if key in posts:raise ValueError('Repeated provider mutation')
                posts.append(key)
        def getresponse(self):
            if self.route=='/api/v1/accounts/verify_credentials':return Response(state['owner'])
            if state['lose']:raise TimeoutError('Synthetic accepted response lost')
            return Response({'id':str(456+len(posts)),'visibility':'public','account':owner})
        def close(self):pass
    def submit(approved,*,data=target):
        return social.publish(data,'fixture_token',approved=approved,resolver=resolver,connection=Connection,attempts=social.PostAttempts(path))
    def refuse(operation,kind):
        try:operation()
        except kind:return
        raise ValueError('Expected refusal did not happen')
    with patch('deepthort_local.network_permissions.POLICY_PATH',work/'network-policy.json'):
        refuse(lambda:submit(False),PermissionError)
        if calls:raise ValueError('Unapproved network request attempted')
        state['owner']=dict(owner,acct='other');refuse(lambda:submit(True),ValueError)
        if posts:raise ValueError('Mismatched account mutated fixture')
        state['owner']=owner;state['lose']=True
        refuse(lambda:submit(True),TimeoutError)
        if len(posts)!=1:raise ValueError('Expected one uncertain acceptance')
        refuse(lambda:submit(True),ValueError)
        if len(posts)!=1:raise ValueError('Uncertain submission was retried')
        attempts=social.PostAttempts(path);ident=attempts.unresolved(target)
        if ident is None:raise ValueError('Missing unresolved attempt after restart')
        if not attempts.reconcile(ident,target,published=True,owner_confirmed=True):raise ValueError('Missing exact reconciliation')
        # A deliberately distinct new post needs its own explicit approval.
        state['lose']=False
        second='A separately approved reminder. '+URL
        state['copy']=second
        receipt=submit(True,data=dict(target,text=second))
        if len(posts)!=2 or receipt['provider_accepted'] is not True or receipt['rendered_text_verified'] is not False or receipt['post_id']!='458' or receipt['requested_text_sha256']!=hashlib.sha256(second.encode()).hexdigest():
            raise ValueError('Provider acceptance receipt invalid')
    return {'actual_request_encoding':True,'approved_receipt':True,'mismatch_refused':True,'unapproved_refused':True,
            'uncertain_restart_blocked':True,'synthetic_provider_mutations':2,'live_network_used':False,
            'paid_spend':False,'rendered_live_post_verified':False}


def exercise(record,proof):
    from deepthort_local.triad_job import verify_root_cap
    verify_root_cap(include_cpu=True)
    with TemporaryDirectory(prefix='native-promotion-',dir=os.environ['RUNNER_TEMP']) as folder:
        work=Path(folder);project=work/'project';project.mkdir();calls=[]
        class Client:
            def chat(self,session,prompt,*,max_tokens):
                request=work/f'call-{len(calls)}.json';output=work/f'answer-{len(calls)}.json'
                request.write_text(json.dumps(dict(role='janus',session=session,prompt=prompt,max_tokens=max_tokens)),encoding='utf8')
                p=subprocess.run([str(runtime_path(ROOT)),'-I',str(ROOT/'ci_native_self_regression.py'),'--child',str(request),str(output)],
                   cwd=ROOT,stdout=subprocess.PIPE,stderr=subprocess.STDOUT,encoding='utf8',errors='replace',timeout=600)
                print(p.stdout[-16000:],flush=True)
                if p.returncode:raise RuntimeError('Native promotion draft failed')
                value=json.loads(output.read_text('utf8'));calls.append(value)
                return value.get('client_answer',value['answer'])
        source=project/'research.json';source.write_text(json.dumps(research()),encoding='utf8');original=source.read_bytes()
        route=resolve(REQUEST)
        if not route or route['id']!='tool.book_promotion':raise ValueError('Promotion not reachable from ordinary chat')
        draft=prepare_typed(Client(),'native-promotion',route,REQUEST,project,paths=('research.json',))
        (project/'spec.json').write_text(json.dumps(draft['spec']),encoding='utf8')
        plan,preview=promotion.review(project,'spec.json',draft['output'])
        receipt=promotion.execute(project,plan);raw=(project/draft['output']).read_bytes();report=json.loads(raw)
        if preview!=report or source.read_bytes()!=original:raise ValueError('Reviewed research or report changed')
        copy=verify_plan(draft,calls,report,receipt,raw)
        connector=connector_fixture(work,copy)
        return dict(platform='win32',fixture_profile='varied',scope='installed-native-promotion-and-isolated-text-connector',source_commit=record['source_commit'],
                    source_tree=record['source_tree'],setup_sha256=record['setup_sha256'],draft=draft,native=calls,report=report,
                    receipt=receipt,connector=connector,live_discovery_verified=False,paid_provider_verified=False,
                    production_broker_verified=False,whole_release_verified=False)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('build',type=Path);parser.add_argument('proof',type=Path);parser.add_argument('--capped',action='store_true');args=parser.parse_args()
    record,build,proof=hosted_paths(ROOT,args.build,args.proof,env=os.environ,platform=sys.platform)
    log=proof.with_suffix('.diagnostics.log')
    if args.capped:
        import traceback
        with log.open('x',encoding='utf8',buffering=1) as f,redirect_stdout(f),redirect_stderr(f):
            try:
                result=exercise(record,proof)
                with proof.open('x',encoding='utf8') as out:json.dump(result,out,indent=2)
            except BaseException:traceback.print_exc(file=f);raise
        return
    from deepthort_local.resource_policy import DESKTOP_CPU_PERCENT,HIGH_RESERVE
    from deepthort_local.win_cpu_cap import MAX_RAM_PERCENT,run_capped
    code=run_capped([sys.executable,'-E',__file__,str(build),str(proof),'--capped'],cwd=ROOT,
        percent=DESKTOP_CPU_PERCENT,ram_percent=MAX_RAM_PERCENT,free_reserve_percent=HIGH_RESERVE,fixed_ram_ceiling=True)
    if log.is_file():print(log.read_text('utf8')[-18000:],flush=True)
    raise SystemExit(code)
if __name__=='__main__':main()
