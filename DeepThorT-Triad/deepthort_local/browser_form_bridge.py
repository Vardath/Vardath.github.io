"""Capped private Playwright bridge to the host-created disposable browser."""
import json
import sys
from pathlib import Path
from importlib.metadata import version
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deepthort_local.browser_devtools import local_version
from deepthort_local.browser_form_assist import observe,apply_reviewed
from deepthort_local.structured_source import strict_json

def connect(data,*,owned=False):
    if version('playwright')!='1.65.2':raise RuntimeError('Unexpected Playwright version')
    port,path,url=data['port'],data['path'],data['url']
    local_version(port,path)
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        browser=pw.chromium.connect_over_cdp('http://127.0.0.1:'+str(port),timeout=10000)
        if len(browser.contexts)!=1:raise ValueError('Expected a single disposable context')
        pages=[p for p in browser.contexts[0].pages if p.url==url]
        if len(pages)!=1:raise ValueError('Expected a single exact reviewed page')
        page=pages[0]
        heading=page.get_by_role('heading',name=data['expected_heading'],exact=True)
        if heading.count()!=1 or not heading.is_visible():raise ValueError('Reviewed heading no longer observed')
        if data['mode']=='observe':return observe(page,url,owned=owned)
        if data['mode']=='apply':
            return apply_reviewed(page,url,data['observation'],data['fields'],data['decision'],
                                  data['review_sha'],owned=owned)
        raise ValueError('Unknown browser bridge mode')

def main():
    from deepthort_local.triad_job import verify_root_cap
    verify_root_cap()
    data=strict_json(sys.stdin.read(65537))
    print(json.dumps(connect(data),ensure_ascii=True),flush=True)

if __name__=='__main__':main()
