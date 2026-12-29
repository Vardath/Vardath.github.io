"""Explicitly approved account inventory, using the connected OAuth account."""
import json
import queue
import threading
import tkinter as tk
from tkinter import ttk,messagebox,simpledialog
from .lattice_ui import fit_dialog
from .github_account import inspect,MAX_PAGE

def show(app,*,brief=None):
    from .account_chat import result,AccountReadResult
    def outcome(text):
        return AccountReadResult(text) if brief is not None else None
    if getattr(app,'_web_research_active',False):
        return outcome('Another account operation is in progress. Finish it, then retry the repository read.')
    project=app._project_key();chat=app.current_chat
    session=getattr(app,'_github_oauth_session',None)
    try:
        if session is None:raise ValueError('Not connected')
        session.token()
    except ValueError:
        from .github_oauth_dialog import show as connect_account
        connect_account(app,for_access=True)
        session=getattr(app,'_github_oauth_session',None)
        if session is None:
            return outcome('Cobble did not establish a verified GitHub session. No repository request was sent. Check the GitHub authorization dialog before retrying.')
    def permitted():
        return (not app._quitting and app._project_key()==project and app.current_chat==chat and
                not app.queue_paused and not app._explicit_model_stop and
                not app.janus.status().get('paused') and getattr(app,'_github_oauth_session',None) is session)
    if not permitted():
        return outcome('The GitHub read could not start while Cobble is paused or the conversation changed. No repository request was sent.')
    try:session.token()
    except ValueError:
        messagebox.showwarning('Session expired','Reconnect your GitHub account.',parent=app)
        return outcome('The GitHub session expired before the repository request. Reconnect and retry.')
    visibility='authorized public/private' if session.repository_access else 'public'
    page=simpledialog.askinteger('Repositories','Page of up to 30 '+visibility+' repositories owned by '+session.login+' (1–10):',minvalue=1,maxvalue=MAX_PAGE,parent=app)
    if page is None:return outcome('Repository page selection was cancelled. No GitHub read was sent.')
    if not messagebox.askyesno('Approve account inventory','Use the connected account to verify identity and retrieve repository page '+str(page)+'? Three HTTPS GET requests; no remote changes.'+(' Results will be saved in this local chat for follow-up AI work.' if brief is not None else ''),parent=app):
        return outcome('Repository read was not approved. No GitHub read was sent.')
    if not permitted():return outcome('GitHub read was stopped before sending the request.')
    dlg=tk.Toplevel(app);dlg.title('GitHub account inventory');fit_dialog(dlg,760,540);dlg.transient(app)
    state=tk.StringVar(value='Retrieving approved repository page…')
    ttk.Label(dlg,textvariable=state,wraplength=720).pack(fill='x',padx=8,pady=8)
    view=tk.Text(dlg,wrap='word',state='disabled');view.pack(fill='both',expand=True,padx=8,pady=8)
    cancelled=threading.Event();messages=queue.Queue(maxsize=1);closing=False;returned=[None]
    app._web_research_active=True
    def work():
        try:messages.put(('ok',inspect(session,page,cancelled.is_set,approved=True)))
        except Exception:messages.put(('error',None))
    thread=threading.Thread(target=work,daemon=True,name='github-account-inventory')
    def close():
        nonlocal closing
        closing=True;cancelled.set();state.set('Stopping account inventory…')
    def poll():
        if not permitted():cancelled.set()
        if thread.is_alive():dlg.after(150,poll);return
        app._web_research_active=False
        if closing:dlg.destroy();return
        try:kind,value=messages.get_nowait()
        except queue.Empty:kind,value='error',None
        if kind=='ok' and not cancelled.is_set():
            view.configure(state='normal');view.insert('1.0',json.dumps(value,indent=2));view.configure(state='disabled')
            if brief is not None and permitted():returned[0]=result('github',value,approved=True)
            state.set('Repository page retrieved. Inventory is bounded; no repository was cloned or changed.')
        else:
            returned[0]=outcome('The approved GitHub repository read did not return a verified page. No repository data was shared in chat.')
            state.set('Account inventory unavailable or cancelled.')
        button.configure(text='Close',command=dlg.destroy);dlg.protocol('WM_DELETE_WINDOW',dlg.destroy)
    button=ttk.Button(dlg,text='Cancel',command=close);button.pack(pady=8)
    dlg.protocol('WM_DELETE_WINDOW',close);thread.start();dlg.after(150,poll);dlg.grab_set();app.wait_window(dlg)
    return returned[0] if permitted() and returned[0] else outcome('GitHub repository read was stopped. No results were shared in chat.')
