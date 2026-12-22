"""Private, opt-in mobile inbox integrated with original desktop conversation storage."""
from __future__ import annotations
import hashlib, json, os, re, subprocess
from pathlib import Path

def mobile_folder():
    root=os.environ.get('LOCALAPPDATA')
    if not root:raise ValueError('Local Windows application data directory unavailable')
    return Path(root)/'CobbleMobilePrivate'

def protect(folder):
    """Apply user-only inherited ACL in the app's own local profile directory."""
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    if folder.is_symlink() or bool(getattr(folder.stat(),'st_file_attributes',0)&0x400):
        raise ValueError('Mobile private directory must not be a reparse point')
    if os.name!='nt':return
    # Native Windows ACL APIs; no elevation, no shell expansion or arbitrary path.
    # User and SYSTEM retain access. Existing known files must inherit this DACL.
    script=r"""$ErrorActionPreference='Stop'
$p=$env:COBBLE_MOBILE_PRIVATE_FOLDER
$sid=[System.Security.Principal.WindowsIdentity]::GetCurrent().User
$system=[System.Security.Principal.SecurityIdentifier]::new('S-1-5-18')
$acl=[System.Security.AccessControl.DirectorySecurity]::new()
$acl.SetOwner($sid)
$acl.SetAccessRuleProtection($true,$false)
foreach($id in @($sid,$system)){
 $r=[System.Security.AccessControl.FileSystemAccessRule]::new($id,'FullControl','ContainerInherit,ObjectInherit','None','Allow')
 $acl.AddAccessRule($r)
}
Set-Acl -LiteralPath $p -AclObject $acl
foreach($file in @('host.pem','host-key.pem','mobile.sqlite3','mobile.sqlite3-journal','mobile.sqlite3-wal','mobile.sqlite3-shm','config.json','config.tmp')){
 $f=Join-Path $p $file
 if(Test-Path -LiteralPath $f -PathType Leaf){
  if((Get-Item -LiteralPath $f).Attributes -band [IO.FileAttributes]::ReparsePoint){throw 'Unexpected mobile state reparse point'}
  $fa=[System.Security.AccessControl.FileSecurity]::new()
  $fa.SetOwner($sid);$fa.SetAccessRuleProtection($true,$false)
  foreach($id in @($sid,$system)){$fa.AddAccessRule([System.Security.AccessControl.FileSystemAccessRule]::new($id,'FullControl','Allow'))}
  Set-Acl -LiteralPath $f -AclObject $fa
 }
}
"""
    env=dict(os.environ,COBBLE_MOBILE_PRIVATE_FOLDER=str(folder))
    executable=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    subprocess.run([str(executable),'-NoProfile','-NonInteractive','-Command',script],env=env,
                   check=True,capture_output=True,timeout=30,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))

class _StatusScope:
    """Read-only status path from the original desktop, without switching tabs."""
    def __init__(self,app,project,chat,ident):
        self._app=app;self._scope=project;self.current_chat=chat;self.ident=ident
        self.project=None if project=='(general)' else Path(project)
    def __getattr__(self,name):return getattr(self._app,name)
    def _project_key(self):return self._scope
    def _direct_chat_notice(self,prompt,response):
        self.conversations.change(self.ident,'responded','Mobile status',response=response,allowed=('pending',))

class MobileController:
    def __init__(self,app,folder,address,project,port=8768):
        from .mobile_transport import MobileBridge
        self.app=app;self.project=project;self.folder=Path(folder)
        self.bridge=MobileBridge(folder,address,self,port=port)
    def chat_id(self,device):
        if not re.fullmatch(r'[0-9a-f]{64}',device):raise ValueError('Invalid mobile device')
        return 'mobile-'+hashlib.sha256((self.project+'\x00'+device).encode('utf-8')).hexdigest()
    def read(self,device,ident):
        row=self.app.conversations.get(ident)
        if row and (row['project'],row['chat_id'])==(self.project,self.chat_id(device)):
            return {'state':row['state'],'response':row['response']}
        return None
    def submit(self,device,key,prompt,kind):
        # Called only from the original Tk scheduler, never HTTP worker threads.
        from .interactive_chat import command,discussion_only,team_handoff,ordinary_advice
        from .team_plan import is_team_request
        from .production_intent import is_complete_project_request
        chat=self.app.chats.ensure_mobile(self.project,device)
        if chat!=self.chat_id(device):raise ValueError('Mobile registry identity mismatch')
        kind_cmd,arg=command(prompt)
        read_status=kind_cmd in ('status','greet')
        discussion=discussion_only(prompt)
        team=is_team_request(prompt) and not discussion
        explicit=kind=='work' or (not discussion and (team_handoff(prompt) or team))
        if not discussion and not ordinary_advice(prompt) and not read_status:
            # Same original semantic-work scope and complete-project detection.
            # No remote arbitrary typed execution or new authority is granted.
            explicit=explicit or team_handoff('Receptionist, '+prompt) or is_complete_project_request(prompt)
        semantic=explicit and not team and not read_status
        advisory=not explicit or read_status
        ident=self.app.conversations.submit(chat,self.project,'chat',prompt,
            semantic_owner=semantic,discussion=advisory,mobile_key=device+':'+key)
        if read_status and self.app.conversations.get(ident)['state']=='pending':
            scoped=_StatusScope(self.app,self.project,chat,ident)
            # Call the exact original implementation, using a read-only scope proxy.
            type(self.app)._chat_work_control(scoped,prompt)
        return ident
    def tick(self):
        for device,key,_,_ in self.bridge.pending():
            self.bridge.claim(device,key,lambda prompt,kind:self.submit(device,key,prompt,kind))
    def next_discussion(self,view):
        pending=[]
        for device in self.bridge.paired_devices():
            row=self.app.delegations.next_interactive(self.project,self.chat_id(device),priority=view,dedicated=True)
            if row and row.get('discussion_chat'):
                row=dict(row,mobile_discussion=True)
                pending.append(row)
        return min(pending,key=lambda row:row['id']) if pending else None
    def stop(self):self.bridge.stop()

def write_config(folder,data):
    tmp=folder/'config.tmp';tmp.write_text(json.dumps(data),encoding='utf-8');tmp.replace(folder/'config.json')

def restore(app):
    """Restart access only after the owner previously explicitly enabled it."""
    if getattr(app,'_mobile_controller',None) is not None:return
    try:
        folder=mobile_folder();path=folder/'config.json'
        if not path.is_file():return
        protect(folder)
        config=json.loads(path.read_text('utf-8'))
        if set(config)!={'enabled','address','project'} or config['enabled'] is not True:return
        controller=MobileController(app,folder,config['address'],config['project'])
        controller.bridge.start();app._mobile_controller=controller
        app._log('Cobble Mobile paired access enabled on the configured private interface.')
    except Exception as exc:app._log('Cobble Mobile unavailable: '+type(exc).__name__+'; open Mobile setup locally.')

def setup(app):
    from tkinter import simpledialog,messagebox
    controller=getattr(app,'_mobile_controller',None)
    try:
        folder=mobile_folder();protect(folder)
        if controller is not None:
            choice=messagebox.askyesnocancel('Cobble Mobile App','Yes: create another single-use pairing code. No: revoke all paired phones and disable access. Cancel: leave unchanged.',parent=app)
            if choice is None:return
            if not choice:
                controller.bridge.revoke_all();controller.stop();app._mobile_controller=None
                write_config(folder,{'enabled':False,'address':controller.bridge.address,'project':controller.project});return
        else:
            address=simpledialog.askstring('Cobble Mobile App','Private IPv4 address of this PC on your home LAN or trusted VPN. Do not forward ports on the internet.',parent=app)
            if not address:return
            project=app._project_key()
            if not messagebox.askyesno('Enable paired mobile access?','Allow this scoped mobile chat to reconnect while Cobble is running, including after restart? Scope: '+project+'. Work requests still follow normal project approvals.',parent=app):return
            old=folder/'config.json'
            previous=json.loads(old.read_text('utf-8')) if old.is_file() else None
            if previous and (previous.get('project')!=project or previous.get('address')!=address.strip()):
                raise ValueError('Existing mobile identity has a different scope or address. Reset mobile state locally before re-pairing.')
            controller=MobileController(app,folder,address.strip(),project)
            controller.bridge.start();app._mobile_controller=controller
            write_config(folder,{'enabled':True,'address':address.strip(),'project':project})
        host=controller.bridge
        code=host.new_code()
        messagebox.showinfo('Pair Cobble Mobile App','Enter these values on your phone within five minutes:\n\nHTTPS: https://'+host.address+':'+str(host.port)+'\nSHA-256 fingerprint: '+host.pin+'\nOne-time code: '+code,parent=app)
    except Exception as exc:messagebox.showerror('Mobile chat unavailable',str(exc),parent=app)
