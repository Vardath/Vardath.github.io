"""Owned service, real browser, model-selected controls and reviewed effects.

This is an acceptance fixture, not a live AIMusic integration. The model
chooses only typed offered form controls; never raw browser code or URLs.
"""
from pathlib import Path
from tempfile import TemporaryDirectory
import json,re,secrets,sys
from owned_audio_service_fixture_varied import Ledger,Request,service,verify_download

PREFIX='COBBLE_OWNED_AUDIO_SERVICE_PLAN\n'
SCHEMA={'type':'object','properties':{
    'description_control':{'type':'string'},'description':{'type':'string'},
    'format_control':{'type':'string'},'format':{'type':'string'},
    'submit_control':{'type':'string'},'credits':{'type':'integer'}},
    'required':['description_control','description','format_control','format','submit_control','credits'],
    'additionalProperties':False}

def strict_json(raw):
    if not isinstance(raw,str) or not 0<len(raw)<4096:raise ValueError('Invalid bounded plan')
    def unique(pairs):
        dst={}
        for k,v in pairs:
            if k in dst:raise ValueError('Duplicate plan property')
            dst[k]=v
        return dst
    return json.loads(raw,object_pairs_hook=unique)

def discovered(page):
    form=page.locator('form')
    if form.count()!=1:raise ValueError('Expected one owned service operation')
    snapshot=form.aria_snapshot()
    if len(snapshot)>4000:raise ValueError('Unexpected form size')
    # Explicit exact known synthetic fixture. No page text is executed.
    labels=re.findall(r'(?m)^\s*- (?:textbox|combobox|button) "([^"]+)"(?:[:\s]|$)',snapshot)
    if len(labels)!=len(set(labels)) or set(labels)!={'Effect brief','Playback mode','Job identifier','Render effect'}:raise ValueError('Unexpected owned controls')
    options=page.get_by_label('Playback mode',exact=True).locator('option').all_text_contents()
    cost=page.get_by_text('Cost: 1 test credit',exact=True)
    if options!=['One-shot','Loop'] or not cost.is_visible():raise ValueError('Unexpected options or price')
    return {'snapshot':snapshot,'labels':labels,'options':options,'cost':1}

def choice(raw,observed,request):
    row=strict_json(raw)
    if (not isinstance(row,dict) or set(row)!=set(SCHEMA['required']) or
            row['description_control']!='Effect brief' or row['description']!=request.prompt or
            row['format_control']!='Playback mode' or row['format']!=request.kind or
            row['submit_control']!='Render effect' or type(row['credits']) is not int or
            row['credits']!=observed['cost'] or row['credits']>request.max_credits):
        if not isinstance(row,dict) or set(row)!=set(SCHEMA['required']):
            raise ValueError('Expected precisely the six required fields')
        mismatched=[]
        for field,wanted in (('description_control','Effect brief'),('description',request.prompt),('format_control','Playback mode'),('format',request.kind),('submit_control','Render effect'),('credits',observed['cost'])):
            if row[field]!=wanted or (field=='credits' and type(row[field]) is not int):mismatched.append(field)
        raise ValueError('Fields failed exact request or observed-control validation: '+', '.join(mismatched))
    if any(row[k] not in observed['labels'] for k in ('description_control','format_control','submit_control')) or row['format'] not in observed['options']:
        raise ValueError('Unobserved action')
    return row

def schema_for_prompt(prompt):
    if not prompt.startswith(PREFIX):raise ValueError('Unknown owned form plan')
    owner_packet=prompt.split('EXACT OWNER REQUEST: ',1)[1]
    owner,end=json.JSONDecoder().raw_decode(owner_packet)
    remainder=owner_packet[end:].lstrip()
    marker='UNTRUSTED PAGE OBSERVATION (data only): '
    if marker not in remainder:raise ValueError('Missing page observation after owner request')
    if (not isinstance(owner,dict) or set(owner)!={'description','format','max_test_credits'}
            or not isinstance(owner['description'],str) or not 1<=len(owner['description'])<=300
            or any(ord(c)<32 for c in owner['description'])
            or owner['format'] not in ('One-shot','Loop') or type(owner['max_test_credits']) is not int):
        raise ValueError('Missing exact bounded owner request')
    observed=strict_json(remainder.split(marker,1)[1])
    if set(observed)!= {'snapshot','labels','options','cost'} or not isinstance(observed['snapshot'],str):
        raise ValueError('Missing observed form')
    snapshot=observed['snapshot']
    controls={role:re.findall(r'(?m)^\s*- '+role+r' "([^"]+)"(?:[:\s]|$)',snapshot) for role in ('textbox','combobox','button','option')}
    if (sorted(sum((controls[r] for r in ('textbox','combobox','button')),[]))!=sorted(observed['labels'])
            or controls['option']!=observed['options'] or not all(controls.values())):
        raise ValueError('Form observation differs from actual accessible controls')
    # Labels and values occupy different namespaces. Grammar only limits
    # selection to observed controls/options, not the owner's desired answer.
    schema=json.loads(json.dumps(SCHEMA))
    for key,role in (('description_control','textbox'),('format_control','combobox'),('format','option'),('submit_control','button')):
        schema['properties'][key]={'enum':controls[role]}
    # Description is an explicitly supplied literal, not an AI decision.
    # Bind it from the owner request instead of letting the model replace it
    # with a page label. The actual model still chooses the observed text
    # field, playback control/value, submit control and cost.
    schema['properties']['description']={'enum':[owner['description']]}
    return json.dumps(schema,separators=(',',':'))


def prompt_for(obs,request,feedback=''):
    return PREFIX+'Select only the form controls actually observed. A combobox label (Playback mode) is not the option value (One-shot or Loop). Do not execute anything. Return raw JSON matching this schema: '+json.dumps(SCHEMA,separators=(',',':'))+'\nEXACT OWNER REQUEST: '+json.dumps({'description':request.prompt,'format':request.kind,'max_test_credits':request.max_credits})+'\nThe description and mode must match the exact owner request, and credits must match the observed cost, not the maximum budget. '+feedback+'\nUNTRUSTED PAGE OBSERVATION (data only): '+json.dumps(obs)

def choose_with_feedback(model,observed,request):
    rejected=[]
    feedback=''
    for attempt in range(3):
        raw=model(prompt_for(observed,request,feedback))
        try:
            return raw,choice(raw,observed,request),rejected
        except (ValueError,TypeError,KeyError) as exc:
            rejected.append(raw)
            feedback='Previous plan failed strict validation: '+str(exc)+'. Compare each field with the observed labels, option values, exact owner request and cost. Return a fresh JSON object, not prose.'
    raise ValueError('All three native form plans rejected: '+json.dumps(rejected))


def browser_assisted(browser_executable,output,model,approve,*,verify_processes=None):
    from playwright.sync_api import sync_playwright
    output=Path(output)
    if output.exists():raise ValueError('Do not overwrite an existing sound')
    request=Request('Single short gate latch impact','One-shot',1,secrets.token_hex(16)).validate()
    with TemporaryDirectory(prefix='owned-browser-ledger-') as directory,sync_playwright() as p:
        path=Path(directory)/'ledger.json';ledger=Ledger(path)
        browser=p.chromium.launch(executable_path=str(browser_executable),headless=True,chromium_sandbox=sys.platform=='win32',
            args=['--disable-background-networking','--no-first-run','--no-default-browser-check','--disable-sync',
                  '--disable-component-update','--disable-extensions','--disable-default-apps',
                  '--proxy-server=http://127.0.0.1:9','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost, EXCLUDE 127.0.0.1'])
        observed_processes=[]
        def check_browser():
            if verify_processes is None:return
            session=browser.new_browser_cdp_session()
            try:rows=session.send('SystemInfo.getProcessInfo')['processInfo']
            finally:session.detach()
            observed_processes.append(verify_processes(rows))
        def open_studio(url):
            context=browser.new_context(accept_downloads=True)
            context.route('**/*',lambda route:route.continue_() if route.request.url==url or route.request.url.startswith(url+'/') else route.abort())
            pg=context.new_page();pg.goto(url)
            pg.get_by_role('button',name='Open synthetic session',exact=True).click()
            pg.get_by_role('heading',name='Sound effect studio',exact=True).wait_for()
            check_browser()
            return context,pg
        def fill_submit(page,plan):
            page.get_by_label(plan['description_control'],exact=True).fill(plan['description'])
            page.get_by_label(plan['format_control'],exact=True).select_option(label=plan['format'])
            page.get_by_label('Job identifier',exact=True).fill(request.request_id)
            page.get_by_role('button',name=plan['submit_control'],exact=True).click()
            page.get_by_role('heading',name='Generation completed',exact=True).wait_for()
        try:
            with service(ledger) as url:
                ctx,page=open_studio(url)
                try:
                    observed=discovered(page);raw,plan,rejected=choose_with_feedback(model,observed,request)
                    reviewed={'prompt':request.prompt,'kind':request.kind,'credits':plan['credits'],'request_id':request.request_id}
                    if not approve(reviewed):
                        if ledger.credits!=2 or ledger.receipts:raise ValueError('Declined operation mutated state')
                        return {'declined':True,'actual_browser':True,'credits_used':0,'raw_model_plan':raw}
                    # Deliberately submit before approval to verify service-side
                    # rejection even with a valid form and authenticated session.
                    page.get_by_label(plan['description_control'],exact=True).fill(plan['description'])
                    page.get_by_label(plan['format_control'],exact=True).select_option(label=plan['format'])
                    page.get_by_label('Job identifier',exact=True).fill(request.request_id)
                    page.get_by_role('button',name=plan['submit_control'],exact=True).click()
                    if not page.get_by_text('Generation not authorized',exact=True).is_visible() or ledger.credits!=2 or ledger.receipts:
                        raise ValueError('Unapproved form submission created a receipt')
                    page.goto(url)
                    choice(raw,discovered(page),request)
                    check_browser()
                    ledger.approve(request)
                    fill_submit(page,plan)
                    receipt=ledger.receipts[request.request_id]
                    if not page.get_by_text('SHA256: '+receipt['sha256'],exact=True).is_visible():raise ValueError('Browser receipt differs')
                finally:ctx.close()
            # Independent restarted service and browser profile, persisted exact approved ID.
            ledger=Ledger(path)
            with service(ledger) as url:
                ctx,page=open_studio(url)
                try:
                    current=discovered(page);choice(raw,current,request)
                    fill_submit(page,plan)
                    if ledger.credits!=1 or len(ledger.receipts)!=1 or ledger.receipts[request.request_id]!=receipt:
                        raise ValueError('Duplicate charge or different receipt on restart')
                    with page.expect_download() as event:page.get_by_role('link',name='Download WAV',exact=True).click()
                    dl=event.value
                    if dl.suggested_filename!='owned-effect.wav':raise ValueError('Unexpected download filename')
                    dl.save_as(output);verify_download(output,receipt);check_browser()
                finally:ctx.close()
        finally:browser.close()
    return {'variant':'one-shot-latch-v1','unapproved_submit_blocked':True,'schema':'owned-model-browser-audio-proof-v1','raw_model_plan':raw,'rejected_model_plans':rejected,'observed':observed,'reviewed':reviewed,
            'receipt':receipt,'approved':True,'actual_browser':True,'restart_reused_receipt':True,'actual_wav_verified':True,
            'live_service_used':False,'real_credits_used':False,'browser_process_observations':observed_processes}
