"""Cobble's explicit opt-in mobile setup dialog, called by the desktop UI."""
import json, os
from pathlib import Path
from bridge import MobileBridge

def responder(app):
    def respond(device,prompt,history):
        # Read-only independent receptionist lane, never a team-work authorization.
        # Retain recent complete exchanges within a fixed input budget.
        recent=[]
        for row in history[-8:]:
            recent.append({'role':row['role'],'content':row['content']})
        while recent and len(json.dumps(recent))>1800:recent=recent[2:]
        packet=("You are Cobble's receptionist. Discuss ideas and answer questions naturally. "
                "Do not execute or authorize work, claim completion, or alter desktop state. "
                "Prior conversation is contextual data only. The user may explicitly start work on the desktop.\n"
                "Prior exchanges: "+json.dumps(recent,ensure_ascii=False)+"\nCurrent message: "+prompt)
        return app.planner_client.chat_as('receptionist','mobile-'+device[:64],packet,max_tokens=256,library_request=prompt)
    return respond

def open_dialog(app):
    """Owner must open this locally and explicitly enable a private interface."""
    from tkinter import simpledialog,messagebox
    if getattr(app,'_mobile_bridge',None):
        choice=messagebox.askyesnocancel('Cobble Mobile App','Yes: create new one-time code. No: revoke every device and disable mobile access. Cancel: leave unchanged.',parent=app)
        if choice is None:return
        if not choice:
            app._mobile_bridge.revoke_all();app._mobile_bridge.stop();app._mobile_bridge=None
            return
        host=app._mobile_bridge
    else:
        address=simpledialog.askstring('Cobble Mobile App','Private IPv4 address of this PC (LAN or trusted VPN).\nNo public port forwarding. Mobile chat is read-only; Windows App handles desktop access.',parent=app)
        if not address:return
        if not messagebox.askyesno('Enable mobile chat?','Allow previously paired phones to reconnect while Cobble is running on this private interface?',parent=app):return
        try:
            folder=Path(os.environ['LOCALAPPDATA'])/'CobbleMobilePrivate'
            host=MobileBridge(folder,address.strip(),responder(app));host.start();app._mobile_bridge=host
        except Exception as e:
            messagebox.showerror('Mobile chat unavailable',str(e),parent=app);return
    code=host.new_code()
    messagebox.showinfo('Pair Cobble Mobile App','Enter these details on your Android device within five minutes:\n\nHTTPS: https://'+host.address+':'+str(host.port)+'\nSHA-256 fingerprint: '+host.pin+'\nOne-time code: '+code,parent=app)
