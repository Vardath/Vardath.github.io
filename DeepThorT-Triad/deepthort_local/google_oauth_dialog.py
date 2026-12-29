"""Browser-based Google connection dialog. Credentials never enter the chat or Memory."""
from __future__ import annotations
import queue
import threading
import tkinter as tk
from tkinter import ttk,messagebox,simpledialog,filedialog
from .lattice_ui import fit_dialog
from . import google_oauth as oauth
from .credential_vault import available

def access_token(app,parent,account,purpose,permitted):
    """Use a stored grant or open the provider consent page; return only to the host tool."""
    if not permitted():return None
    if not available():
        messagebox.showwarning('Windows credential storage unavailable','Durable Google authorization requires Windows Credential Manager. You can use a temporary token instead.',parent=parent)
        return simpledialog.askstring('Temporary Google access token','Use only a provider-issued access token for this task, not your password.',show='*',parent=parent)
    try:existing=oauth.saved(account,purpose)
    except (ValueError,OSError):
        messagebox.showwarning('Google credential unavailable','Windows could not read the stored authorization. No credentials were removed.',parent=parent);return None
    def run(config):
        if not permitted():return None
        dlg=tk.Toplevel(parent);dlg.title('Google account connection');fit_dialog(dlg,620,260);dlg.transient(parent)
        state=tk.StringVar(value='Opening official Google sign-in in your browser…' if config is not None else 'Reusing your saved Google authorization…')
        ttk.Label(dlg,text='Account: '+account+'\nOperation: '+purpose.replace('_',' '),wraplength=580).pack(fill='x',padx=12,pady=10)
        ttk.Label(dlg,textvariable=state,wraplength=580).pack(fill='x',padx=12,pady=10)
        ttk.Label(dlg,text='Sign in only on the official Google website. No passwords or authorization tokens belong in the AI chat.',wraplength=580).pack(fill='x',padx=12,pady=8)
        cancel=threading.Event();messages=queue.Queue(maxsize=1);out=[None];finished=False;deferred=False
        prior=getattr(app,'_web_research_active',False);app._web_research_active=True
        def work():
            try:
                value=oauth.refresh(account,purpose,cancel.is_set,approved=True) if config is None else oauth.connect(account,purpose,config,cancel.is_set,approved=True)
                messages.put(('ok',value))
            except oauth.AuthorizationDeferred:messages.put(('deferred',None))
            except Exception:messages.put(('error',None))
        thread=threading.Thread(target=work,daemon=True,name='google-provider-authorization')
        def close():
            cancel.set();state.set('Stopping connection…');button.configure(state='disabled')
        def poll():
            nonlocal finished,deferred
            if not permitted():cancel.set()
            if thread.is_alive():dlg.after(150,poll);return
            try:kind,value=messages.get_nowait()
            except queue.Empty:kind,value='error',None
            if not cancel.is_set() and kind=='ok':out[0]=value
            if kind=='deferred':deferred=True
            finished=True;app._web_research_active=prior
            dlg.destroy()
        button=ttk.Button(dlg,text='Cancel',command=close);button.pack(pady=8)
        dlg.protocol('WM_DELETE_WINDOW',close);thread.start();dlg.after(150,poll);dlg.grab_set()
        try:app.wait_window(dlg)
        finally:
            if not finished:cancel.set();app._web_research_active=prior
            if parent is not app and parent.winfo_exists():parent.grab_set()
        if cancel.is_set():return None
        if deferred:raise oauth.AuthorizationDeferred()
        return out[0]
    if existing:
        try:value=run(None)
        except oauth.AuthorizationDeferred:
            # Do not convert an offline/uncertain provider result into a
            # manual reconnect prompt or replace the saved authorization.
            return None
        if value:return value
        if not permitted():return None
        if not messagebox.askyesno('Reconnect Google','The saved Google authorization could not be verified. Reauthorize through Google? The existing stored grant will not be replaced unless the new account and permissions are verified.',parent=parent):return None
    if not messagebox.askyesno('Connect Google account','Open the official Google sign-in and request the permissions for this operation. The refresh authorization will be stored in Windows Credential Manager for future requests.\n\nA registered Google Desktop OAuth client configuration is required. Choose Yes to select it, or No to use a temporary token instead.',parent=parent):
        if not permitted():return None
        return simpledialog.askstring('Temporary Google access token','Use a provider-issued access token for this task, not your password.',show='*',parent=parent)
    path=filedialog.askopenfilename(parent=parent,title='Select registered Google Desktop OAuth client JSON',filetypes=[('JSON configuration','*.json')])
    if not path or not permitted():return None
    try:config=oauth.load_client(path)
    except (OSError,ValueError):
        messagebox.showwarning('Invalid Google client','Select the registered Desktop app OAuth JSON from Google Cloud. Enable the applicable Gmail/Drive API and consent scopes first.',parent=parent);return None
    try:token=run(config)
    except oauth.AuthorizationDeferred:token=None
    if not token and permitted():messagebox.showwarning('Connection not established','Google authorization was cancelled, refused, or unavailable. Verify the registered client, permitted API scopes, account and internet access. No existing authorization was deleted.',parent=parent)
    return token
