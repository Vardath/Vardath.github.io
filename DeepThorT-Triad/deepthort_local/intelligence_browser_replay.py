"""Playwright locators for the existing guarded disposable browser replay."""
from importlib.metadata import version
from .browser_automation import document,fields
from .browser_devtools import local_version,runtime
from .website_form_completion import SCHEMA as FORM_SCHEMA

VERSION='1.65.2'

def validated_rows(rows):
    if not isinstance(rows,list) or any(not isinstance(r,dict) or set(r)!={'name','value'} for r in rows):
        raise ValueError('Expected reviewed form literals')
    return fields({'schema':FORM_SCHEMA,'submitted':False,'browser_used':False,
        'form_filled_in_browser':False,'fields':[dict(r,locator='fixture',type='text') for r in rows]})

def replay_page(page,rows):
    rows=validated_rows(rows)
    if page.url!='about:blank':raise ValueError('Expected disposable blank page')
    page.set_content(document(rows),wait_until='domcontentloaded',timeout=10000)
    inputs=page.locator('input[data-janus]')
    if inputs.count()!=len(rows):raise ValueError('Unexpected form controls')
    for i,row in enumerate(rows):
        target=page.get_by_label(row['name'],exact=True)
        if target.count()!=1 or target.get_attribute('id')!='f'+str(i):
            raise ValueError('Accessible label not uniquely associated with reviewed field')
        target.fill(row['value'],timeout=3000)
    if page.url!='about:blank' or [inputs.nth(i).input_value() for i in range(len(rows))]!=[r['value'] for r in rows]:
        raise ValueError('Browser replay values or page identity changed')
    return {'controls_filled':len(rows),'dom_values_verified':True,'native_browser_input_used':True,
            'live_website_filled':False,'submitted':False,'external_site_tested':False,
            'backend':'playwright','accessible_labels_verified':True}

def solve(port,path,rows):
    # Host-owned disposable browser, not a user/model-selected endpoint.
    if version('playwright')!=VERSION:raise RuntimeError('Unexpected Playwright version')
    local_version(port,path)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as driver:
        browser=driver.chromium.connect_over_cdp('http://127.0.0.1:'+str(port),timeout=10000)
        contexts=browser.contexts
        if len(contexts)!=1 or len(contexts[0].pages)!=1:raise ValueError('Expected a single disposable context and page')
        result=replay_page(contexts[0].pages[0],rows)
        session=browser.new_browser_cdp_session()
        try:
            observed=session.send('Browser.getVersion')
            result['version']={k:observed[k] for k in ('protocolVersion','product','revision','jsVersion')}
        finally:session.detach()
        return result

def smoke(root):
    if version('playwright')!=VERSION:raise RuntimeError('Unexpected Playwright version')
    from playwright.sync_api import sync_playwright
    with sync_playwright() as driver:
        if driver.chromium.name!='chromium':raise RuntimeError('Playwright driver did not respond')
        exe=None
        for name in ('edge','chrome'):
            try:exe=runtime(root,{'browser':name})['path'];break
            except (ValueError,OSError):continue
        if exe is None:
            print('Playwright driver verified; installed Chromium unavailable for local browser fixture',flush=True)
            return
        browser=driver.chromium.launch(executable_path=exe,headless=True,chromium_sandbox=True,
            args=['--disable-background-networking','--disable-sync','--disable-component-update',
                  '--proxy-server=http://127.0.0.1:9','--host-resolver-rules=MAP * ~NOTFOUND, EXCLUDE localhost'],
            timeout=20000)
        try:
            context=browser.new_context(offline=True,java_script_enabled=False)
            page=context.new_page()
            receipt=replay_page(page,[{'name':'title','value':'Test & verify'},{'name':'description','value':''}])
            if receipt['controls_filled']!=2 or not receipt['accessible_labels_verified']:
                raise RuntimeError('Playwright native locator fixture failed')
            context.close()
            print('Playwright local browser locator and DOM fixture passed',flush=True)
        finally:browser.close()
