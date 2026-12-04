"""User-authorized GitHub device login and durable Windows authorization."""
from __future__ import annotations
import queue
import threading
import tkinter as tk
import webbrowser
from tkinter import ttk,messagebox,simpledialog
from .lattice_ui import fit_dialog
from .credential_vault import available
from .github_oauth import connect,client_id,VERIFY,saved_available,save_session,restore_session,forget_session,SavedSessionDeferred
def _worker_messages(thread,messages):
    """After observing worker exit, drain all messages it could have queued."""
    finished=not thread.is_alive()
    items=[]
    try:
        while True:items.append(messages.get_nowait())
    except queue.Empty:pass
    return finished,items


def show(app,*,for_access=False):
    if getattr(app,'_web_research_active',False):return
    project=app._project_key();chat=app.current_chat
    def permitted():
        return not app._quitting and app._project_key()==project and app.current_chat==chat and not app.queue_paused and not app._explicit_model_stop and not app.janus.status().get('paused')
    if not permitted():return
    old=getattr(app,'_github_oauth_session',None)
    if old:
        try:old.token()
        except ValueError:app._github_oauth_session=None
        else:
            if for_access:return
            if messagebox.askyesno('Connected GitHub account','Connected as '+old.login+'. Disconnect and remove the saved local authorization? Provider authorization is not revoked by this action.',parent=app):
                try:
                    if available():forget_session(approved=True)
                except (OSError,ValueError):messagebox.showwarning('Credential not removed','Windows credential removal failed.',parent=app);return
                old.disconnect();app._github_oauth_session=None
            return
    saved=False
    if available():
        try:saved=saved_available(approved=True)
        except (OSError,ValueError):
            messagebox.showwarning('Credential unavailable','Windows credential storage could not be read. No secret will be stored outside it.',parent=app)
    client=None;repository_access=False
    if not saved:
        client=simpledialog.askstring('Registered GitHub OAuth client','Enter your registered GitHub OAuth application client ID with device flow enabled. No client secret.',parent=app)
        if not client:return
        try:client_id(client)
        except ValueError as e:messagebox.showwarning('Invalid OAuth client',str(e),parent=app);return
        repository_access=messagebox.askyesno('Repository access','Also request GitHub repo authorization for your public and private repositories? This provider scope permits repository writes. Existing explicit task/action authorization still applies. Choose No for account read access only.',parent=app)
        scope='read:user and repo' if repository_access else 'read:user'
        if not messagebox.askyesno('Approve GitHub connection','Authorize '+scope+' in your browser and retain authorization in Windows Credential Manager for future requested work? Provider expiration and revocation still apply. Approve only your own trusted OAuth application.',parent=app):return
    if not permitted():return
    dialog=tk.Toplevel(app);dialog.title('GitHub authorization');fit_dialog(dialog,640,280);dialog.transient(app)
    state=tk.StringVar(value='Verifying saved GitHub authorization…' if saved else 'Requesting device code…')
    ttk.Label(dialog,textvariable=state,wraplength=600).pack(fill='x',padx=12,pady=12)
    ttk.Label(dialog,text='Official GitHub sign-in: '+VERIFY+' — enter only the displayed code and check application identity before authorizing.',wraplength=600).pack(fill='x',padx=12,pady=8)
    ttk.Button(dialog,text='Open GitHub sign-in',command=lambda:webbrowser.open(VERIFY)).pack(pady=4)
    cancel=threading.Event();messages=queue.Queue();closing=False;deferred=False;app._web_research_active=True
    def worker():
        try:
            session=restore_session(cancel.is_set,approved=True,wait=cancel.wait) if saved else connect(client,lambda code:messages.put(('code',code)),cancel.is_set,approved=True,repository_access=repository_access,wait=cancel.wait)
            if session is None:raise ValueError('No saved authorization')
            messages.put(('session',session))
        except SavedSessionDeferred:messages.put(('deferred',None))
        except Exception:messages.put(('error',None))
    thread=threading.Thread(target=worker,daemon=True,name='github-device-auth');thread.start()
    def close():
        nonlocal closing
        closing=True;cancel.set();state.set('Stopping GitHub authorization…')
    def forget():
        if not messagebox.askyesno('Forget saved authorization','Remove the saved local GitHub authorization? Connect again to replace it. This does not revoke it at GitHub.',parent=dialog):return
        try:forget_session(approved=True)
        except (OSError,ValueError):state.set('Windows credential removal failed.');return
        state.set('Saved authorization removed. Close and connect again.')
        forget_button.configure(state='disabled')
    def poll():
        nonlocal deferred
        if not permitted():cancel.set()
        finished,items=_worker_messages(thread,messages)
        for kind,value in items:
            if kind=='code' and not cancel.is_set():
                state.set('Device code: '+value+' — waiting for authorization.')
                try:webbrowser.open(VERIFY)
                except Exception:pass
            elif kind=='session':
                if cancel.is_set():value.disconnect()
                else:
                    app._github_oauth_session=value
                    retained=saved
                    if not saved and available():
                        try:save_session(value,approved=True);retained=True
                        except (OSError,ValueError):pass
                    scope='Repository access' if value.repository_access else 'Account read access'
                    state.set('Connected as '+value.login+'. '+scope+'. '+('Authorization saved for future tasks.' if retained else 'Windows storage unavailable; current session only.'))
            elif kind=='deferred':
                deferred=True
                state.set('Connection temporarily unavailable. Saved GitHub authorization retained.')
            elif kind=='error':
                state.set('Saved authorization could not be verified. Retry if offline, or forget it and reconnect if revoked or expired.' if saved else 'Authorization unsuccessful or cancelled; no new session retained.')
                if saved and not cancel.is_set():forget_button.configure(state='normal')
        if finished:
            app._web_research_active=False
            if closing or (for_access and deferred):dialog.destroy();return
            if for_access and getattr(app,'_github_oauth_session',None) is not None:dialog.destroy();return
            button.configure(text='Close',command=dialog.destroy);dialog.protocol('WM_DELETE_WINDOW',dialog.destroy)
        else:dialog.after(150,poll)
    forget_button=ttk.Button(dialog,text='Forget saved authorization',command=forget,state='disabled');forget_button.pack(pady=4)
    button=ttk.Button(dialog,text='Cancel',command=close);button.pack(pady=6)
    dialog.protocol('WM_DELETE_WINDOW',close);dialog.after(150,poll);dialog.grab_set();app.wait_window(dialog)
