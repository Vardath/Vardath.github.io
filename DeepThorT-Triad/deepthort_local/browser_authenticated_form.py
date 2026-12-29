"""Owner-reviewed signed-in form preparation; no automatic submit."""
from __future__ import annotations
import argparse
import json
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import uuid
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from deepthort_local import typed_project_tool as guard
from deepthort_local.browser_authenticated import checked as session_checked,user_session
from deepthort_local.browser_devtools import runtime,MAX_LOG
from deepthort_local.browser_form_assist import request,prompt_for,plan as map_plan,digest
from deepthort_local.structured_source import strict_json
SCHEMA='cobble-authenticated-form-assistance-v1'

def session(s):
    return {k:s[k] for k in ('browser','url','expected_heading','seconds')}

def checked(s):
    """Fields: browser 'chrome'/'edge', exact HTTPS url, expected_heading,
    seconds 30–180, fields list of 1–8 objects each with exact owner-provided
    intent, kind 'text' or 'choice', literal value. No credential values."""
    if not isinstance(s,dict) or set(s)!={'browser','url','expected_heading','seconds','fields'}:
        raise ValueError('Expected exact browser session and user-provided fields')
    session_checked(session(s))
    request(s['fields'])
    return s

def review(root,source,output,exclude=()):
    plan,s=guard.review(root,source,output,exclude,schema=SCHEMA,checked=checked,output_suffix='.json')
    plan['guards'].append(runtime(root,{'browser':s['browser']}))
    return plan,dict(s,scope='Open a separate disposable browser for manual login. The local planner matches exact owner values to visible controls, then asks for approval of the exact mappings before editing. Site scripts may autosave. No automated submit, purchase, upload or credential entry. Review filled values in the browser before it closes.')

def validate(root,plan):
    if not isinstance(plan,dict) or not isinstance(plan.get('guards'),list) or len(plan['guards'])!=2:
        raise ValueError('Missing reviewed browser')
    s,dst,_=guard.validate(root,dict(plan,guards=plan['guards'][:1]),schema=SCHEMA,checked=checked,output_suffix='.json')
    if plan['guards'][1]!=runtime(root,{'browser':s['browser']}):raise ValueError('Reviewed browser changed')
    return s,dst

def dialog(title,text,alive,deadline,sampler,log,button):
    import tkinter as tk
    from tkinter import ttk
    window=tk.Tk();window.title(title);window.geometry('760x480')
    view=tk.Text(window,wrap='word');view.pack(fill='both',expand=True,padx=8,pady=8)
    view.insert('1.0',text);view.configure(state='disabled')
    accepted=[False]
    def yes():
        accepted[0]=True;window.destroy()
    ttk.Button(window,text=button,command=yes).pack(pady=5)
    ttk.Button(window,text='Cancel',command=window.destroy).pack(pady=5)
    def monitor():
        try:
            cpu,ram=sampler.read()
            if not alive() or time.monotonic()>=deadline or ram is None or ram<10 or (cpu is not None and cpu>=90) or log.stat().st_size>MAX_LOG:
                window.destroy();return
            window.after(500,monitor)
        except Exception:window.destroy()
    window.after(500,monitor);window.mainloop()
    return accepted[0] and alive() and time.monotonic()<deadline

def execute(root,plan):
    from deepthort_local.triad_profiles import ROOT,runtime_path
    from deepthort_local.intelligence_mode_readiness import runtime_read_guard
    from deepthort_local.client import LocalModelClient
    from deepthort_local.triad_job import verify_root_cap
    verify_root_cap()
    s,dst=validate(root,plan)
    fields=request(s['fields'])
    with tempfile.TemporaryDirectory(prefix='cobble-form-plan-') as scratch:
      with user_session(plan,session(s),yield_endpoint=True) as (port,path,alive,deadline,sampler,log):
        def remaining():
            seconds=int(deadline-time.monotonic())
            if seconds<2 or not alive():raise ValueError('Browser session ended')
            return seconds
        def bridge(mode,**data):
            validate(root,plan)
            args=dict(mode=mode,port=port,path=path,url=s['url'],expected_heading=s['expected_heading'],**data)
            with runtime_read_guard(ROOT):
                result=subprocess.run([str(runtime_path()),'-I','-B',str(ROOT/'deepthort_local/browser_form_bridge.py')],
                    cwd=ROOT,input=json.dumps(args,ensure_ascii=True),capture_output=True,text=True,
                    timeout=remaining(),check=True)
            remaining()
            return strict_json(result.stdout)
        observed=bridge('observe')
        client=LocalModelClient(Path(scratch)/'plan.sqlite3',base_url='http://127.0.0.1:8765',
                                timeout=min(remaining(),120),role='janus')
        answer=client.chat('form-'+uuid.uuid4().hex,prompt_for(observed,fields),max_tokens=256,
                           visible_prompt='Match reviewed website fields in this disposable session',triad_role='janus',
                           cancelled=lambda:not alive() or time.monotonic()>=deadline)
        decision=map_plan(answer,observed,fields)
        remaining()
        if not dialog('Cobble: approve exact website fields',json.dumps(decision,ensure_ascii=False,indent=2),
                       alive,deadline,sampler,log,'Approve these field edits'):
            raise ValueError('User declined form edits')
        result=bridge('apply',observation=observed,fields=fields,decision=decision,review_sha=digest(decision))
        if result.get('status')!='fields_filled' or result.get('fields_filled')!=len(fields) or result.get('submitted') is not False:
            raise ValueError('Unable to verify filled fields')
        # The user may inspect or operate the browser themselves here. That
        # is not a Cobble submission or a verified change to the remote account.
        dialog('Cobble: fields filled','The approved fields were filled. You can inspect them in the browser and make your own changes. Cobble has not clicked Submit. The temporary browser will close when you finish or its session ends.',
               alive,deadline,sampler,log,'Finish and close browser')
    result.update(schema=SCHEMA,disposable_profile=True,profile_cleanup_completed=True,
                  authentication_independently_verified=False,credentials_read=False,
                  user_manual_actions_verified=False)
    sha=guard.publish(json.dumps(result,ensure_ascii=True,sort_keys=True).encode(),dst,lambda:validate(root,plan))
    return {'schema':SCHEMA,'status':'reviewed_fields_filled','output':plan['output'],'sha256':sha,'submitted':False}

def main():
    p=argparse.ArgumentParser();p.add_argument('--root',required=True);p.add_argument('--plan',required=True);a=p.parse_args()
    try:print(json.dumps(execute(a.root,json.loads(a.plan)),sort_keys=True),flush=True);return 0
    except Exception as e:
        print(json.dumps({'status':'blocked','error_type':type(e).__name__,
              'reason':'Browser form session incomplete. Inspect the website for possible input-script effects before retrying.'}),flush=True);return 1
if __name__=='__main__':sys.exit(main())
