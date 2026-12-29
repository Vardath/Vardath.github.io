"""Private, opt-in mobile inbox integrated with original desktop conversation storage."""
from __future__ import annotations
import hashlib, json, os, re, subprocess
from pathlib import Path

def mobile_folder():
    root=os.environ.get('LOCALAPPDATA')
    if not root:raise ValueError('Local Windows application data directory unavailable')
    return Path(root)/'CobbleMobilePrivate'

def protect(folder, *, diagnostic=False):
    """Apply and independently verify private DACLs without changing ownership or elevating."""
    import base64
    folder=Path(folder)
    folder.mkdir(parents=True,exist_ok=True)
    if folder.is_symlink() or bool(getattr(folder.stat(),'st_file_attributes',0)&0x400):
        raise ValueError('Mobile private directory must not be a reparse point')
    if os.name!='nt':return
    # Keep existing owner/group, replace only DACL on this private directory and
    # its known state files. Typed .NET enums avoid PowerShell overload ambiguity.
    script=r"""$ErrorActionPreference='Stop'
$p=$env:COBBLE_MOBILE_PRIVATE_FOLDER
$sid=[System.Security.Principal.WindowsIdentity]::GetCurrent().User
$system=[System.Security.Principal.SecurityIdentifier]::new('S-1-5-18')
$admins=[System.Security.Principal.SecurityIdentifier]::new('S-1-5-32-544')
$ids=@($sid)
if($sid.Value -ne $system.Value){$ids+= $system}
$allow=[System.Security.AccessControl.AccessControlType]::Allow
$rights=[System.Security.AccessControl.FileSystemRights]::FullControl
$none=[System.Security.AccessControl.PropagationFlags]::None
$sections=[System.Security.AccessControl.AccessControlSections]::Access -bor [System.Security.AccessControl.AccessControlSections]::Owner -bor [System.Security.AccessControl.AccessControlSections]::Group
# Use built-in Windows .NET Framework ACL APIs directly. Inherited PS7 module
# environment can prevent Windows PowerShell's Security cmdlets from loading.
function ReadPrivateDescriptor([string]$target,[bool]$directory){
 if($directory){return [IO.Directory]::GetAccessControl($target,$sections)}
 return [IO.File]::GetAccessControl($target,$sections)
}
function WritePrivateDescriptor([string]$target,[bool]$directory,$descriptor){
 if($directory){[IO.Directory]::SetAccessControl($target,$descriptor)}
 else{[IO.File]::SetAccessControl($target,$descriptor)}
}
$stage='initialization'
function SetPrivateAcl([string]$target,[bool]$directory){
 $script:stage='read current descriptor'
 $item=Get-Item -LiteralPath $target -Force
 if(($item.Attributes -band [IO.FileAttributes]::ReparsePoint) -or ($item.PSIsContainer -ne $directory)){throw 'Unexpected mobile state object'}
 $acl=ReadPrivateDescriptor $target $directory
 $owner=$acl.GetOwner([System.Security.Principal.SecurityIdentifier]).Value
 if($owner -notin @($sid.Value,$system.Value,$admins.Value)){throw 'Unexpected owner of mobile state'}
 $script:stage='replace access rules'
 $acl.SetAccessRuleProtection($true,$false)
 foreach($rule in @($acl.GetAccessRules($true,$false,[System.Security.Principal.SecurityIdentifier]))){
  $acl.RemoveAccessRuleSpecific($rule)
 }
 $inherit=[System.Security.AccessControl.InheritanceFlags]::None
 if($directory){$inherit=[System.Security.AccessControl.InheritanceFlags]::ContainerInherit -bor [System.Security.AccessControl.InheritanceFlags]::ObjectInherit}
 foreach($id in $ids){
  $rule=[System.Security.AccessControl.FileSystemAccessRule]::new($id,$rights,$inherit,$none,$allow)
  $acl.AddAccessRule($rule)
 }
 $script:stage='write private DACL'
 WritePrivateDescriptor $target $directory $acl
 $script:stage='verify private DACL'
 $actual=ReadPrivateDescriptor $target $directory
 if(!$actual.AreAccessRulesProtected -or $actual.GetOwner([System.Security.Principal.SecurityIdentifier]).Value -ne $owner){throw 'Unexpected ACL protection or owner'}
 $rules=@($actual.GetAccessRules($true,$true,[System.Security.Principal.SecurityIdentifier]))
 if($rules.Count -ne $ids.Count){throw 'Unexpected access rule count'}
 foreach($id in $ids){
  $matching=@($rules | Where-Object {
   $_.IdentityReference.Value -eq $id.Value -and $_.AccessControlType -eq $allow -and
   $_.FileSystemRights -eq $rights -and $_.InheritanceFlags -eq $inherit -and
   $_.PropagationFlags -eq $none -and !$_.IsInherited
  })
  if($matching.Count -ne 1){throw 'Unexpected private access rule'}
 }
}
try{
 SetPrivateAcl $p $true
 foreach($file in @('host.pem','host-key.pem','mobile.sqlite3','mobile.sqlite3-journal','mobile.sqlite3-wal','mobile.sqlite3-shm','config.json','config.tmp')){
  $f=Join-Path $p $file
  if(Test-Path -LiteralPath $f){SetPrivateAcl $f $false}
 }
}catch{
 [Console]::Error.WriteLine($stage+': '+$_.Exception.Message)
 exit 1
}
"""
    env=dict(os.environ,COBBLE_MOBILE_PRIVATE_FOLDER=str(folder))
    executable=Path(os.environ.get('SystemRoot',r'C:\Windows'))/'System32'/'WindowsPowerShell'/'v1.0'/'powershell.exe'
    # EncodedCommand prevents command-line quoting from reinterpreting the
    # script; the only runtime data is its literal-path environment variable.
    encoded=base64.b64encode(script.encode('utf-16le')).decode('ascii')
    try:
        subprocess.run([str(executable),'-NoProfile','-NonInteractive','-EncodedCommand',encoded],env=env,
                       check=True,capture_output=True,timeout=30,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
    except subprocess.CalledProcessError as exc:
        message='Windows could not establish and verify private mobile state permissions.'
        if diagnostic:
            # Only the synthetic CI test opts in; do not dump the script or actual owner data.
            message+=' Fixture ACL diagnostic: '+(exc.stderr or b'').decode('utf-8','replace')[-1200:]
        raise RuntimeError(message) from None
    except (OSError,subprocess.TimeoutExpired):
        raise RuntimeError('Windows mobile state permission verification could not run.') from None

class _StatusConversations:
    def __init__(self,store,ident):self._store=store;self._ident=ident
    def __getattr__(self,name):return getattr(self._store,name)
    def recent_chat_exchange(self,chat,project):
        return self._store.recent_chat_exchange(chat,project,before_id=self._ident)

class _StatusScope:
    """Read-only status path from the original desktop, without switching tabs."""
    def __init__(self,app,project,chat,ident):
        self._app=app;self._scope=project;self.current_chat=chat;self.ident=ident
        self.project=None if project=='(general)' else Path(project)
        self.conversations=_StatusConversations(app.conversations,ident)
    def __getattr__(self,name):return getattr(self._app,name)
    def _project_key(self):return self._scope
    def _direct_chat_notice(self,prompt,response):
        self.conversations.change(self.ident,'responded','Mobile status',response=response,allowed=('pending',))

class QueueControlUnavailable(ValueError):pass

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
    def submit(self,device,key,prompt,kind,*,project=None,chat=None,attachments=()):
        # Called only from the original Tk scheduler, never HTTP worker threads.
        from .interactive_chat import command,discussion_only,team_handoff,ordinary_advice
        from .team_plan import is_team_request
        from .production_intent import is_complete_project_request
        shared=project is not None
        if project is None:
            project=self.project
            chat=self.app.chats.ensure_mobile(project,device)
            if chat!=self.chat_id(device):raise ValueError('Mobile registry identity mismatch')
        elif not self.app.chats.mobile_thread(project,chat):
            raise ValueError('Unknown shared chat')
        from .verified_music.conversation_adapter import music_work_command,submission_audio_capture
        if music_work_command(prompt):
            # Preserve the same authenticated shared scope and request identity.
            # An attachment is never silently ignored by the production lane.
            from .media_tools import validate_attachment
            paths=[str(p) for p in attachments]
            capture=submission_audio_capture(prompt,paths)
            # The authenticated upload staging path belongs to this request.
            # Capture checks bytes within the new DB transaction; a replay
            # uses the previous receipt without opening a changed source.
            if not capture:paths=[str(validate_attachment(p)) for p in attachments]
            return self.app.conversations.submit(chat,project,'chat',prompt,attachments=paths,
                mobile_key=device+':'+key,owner_audio_capture=capture)
        if attachments:
            # Same original ordinary chat attachment path. Do not classify as
            # a read-only discussion or invoke a desktop command on transfer.
            from .media_tools import validate_attachment
            from .large_input import attachment_presence,document_build_order
            paths=[str(validate_attachment(p)) for p in attachments]
            semantic=bool(len(paths)==1 and document_build_order(prompt))
            ident=self.app.conversations.submit(chat,project,'chat',prompt,attachments=paths,
                semantic_owner=semantic,mobile_key=device+':'+key)
            if attachment_presence(prompt):
                reply='Yes. I can see '+', '.join(Path(p).name for p in paths)+'. I haven’t read the contents for this reply.'
                self.app.conversations.change(ident,'responded','Attachment metadata checked locally',response=reply,allowed=('pending',))
            return ident
        kind_cmd,arg=command(prompt)
        # Narrow natural control phrases describe the same reversible future
        # admission operation as the explicit Work buttons, never a global or
        # running-job stop. All other privileged control remains on desktop.
        normalized=re.sub(r'^\s*@?receptionist\s*[, :]\s*','',prompt.strip(),flags=re.I).casefold().rstrip('.!')
        typed_hold=bool(re.fullmatch(r'(?:please )?(?:hold|pause) (?:future|queued) work in this (?:conversation|chat)',normalized))
        typed_resume=bool(re.fullmatch(r'(?:please )?resume (?:future|queued) work in this (?:conversation|chat)',normalized))
        if typed_hold or typed_resume:
            if shared:
                try:
                    ident,_=self.apply_queue_control(device,key,project,chat,'hold' if typed_hold else 'resume',prompt=prompt)
                    return ident
                except QueueControlUnavailable:
                    detail='Queue control unavailable for this conversation. Open Work to inspect the existing queue entry; no conversation hold was changed.'
            else:detail='Queue controls require an authorised named desktop conversation. Choose Desktop chats and Work; nothing was changed.'
            ident=self.app.conversations.submit(chat,project,'chat',prompt,discussion=True,mobile_key=device+':'+key)
            self.app.conversations.change(ident,'responded','Queue control unavailable',response='Receptionist: '+detail,allowed=('pending',))
            return ident
        if kind_cmd in ('stop','stop_all','stop_plan','open'):
            ident=self.app.conversations.submit(chat,project,'chat',prompt,discussion=True,mobile_key=device+':'+key)
            self.app.conversations.change(ident,'responded','Desktop control required',response='Receptionist: This chat has not stopped, opened, or changed a running job. Use Work for scoped future queue controls, or the desktop viewer and existing Work Queue to select the exact item.',allowed=('pending',))
            return ident
        read_status=kind_cmd in ('status','greet','status_followup')
        discussion=discussion_only(prompt)
        if not discussion and '?' in prompt and len(prompt)<=160:
            discussion=discussion_only(prompt,previous=self.app.conversations.recent_chat_prompt(chat,project))
        team=is_team_request(prompt) and not discussion
        explicit=kind=='work' or (not discussion and (team_handoff(prompt) or team))
        if not discussion and not ordinary_advice(prompt) and not read_status:
            # Same original semantic-work scope and complete-project detection.
            # No remote arbitrary typed execution or new authority is granted.
            explicit=explicit or team_handoff('Receptionist, '+prompt) or is_complete_project_request(prompt)
        semantic=explicit and not team and not read_status
        advisory=not explicit or read_status
        ident=self.app.conversations.submit(chat,project,'chat',prompt,
            semantic_owner=semantic,discussion=advisory,mobile_key=device+':'+key)
        if read_status and self.app.conversations.get(ident)['state']=='pending':
            scoped=_StatusScope(self.app,project,chat,ident)
            # Call the exact original implementation, using a read-only scope proxy.
            type(self.app)._chat_work_control(scoped,prompt)
        return ident
    def shared_work_progress(self,project,chat):
        """Original scoped queue, plan and review receipts; no raw grants or new approval."""
        return {'policy':self.app.project_queue.mobile_scope_state(project,chat),
                'work':self.app.jobs.mobile_scope_progress(project,chat),
                'planning':self.app.conversations.mobile_scope_progress(project,chat)}

    def apply_queue_control(self,device,key,project,chat,kind,*,prompt=None):
        """Explicit phone control in the same existing named-project chat."""
        if kind not in ('hold','resume'):raise QueueControlUnavailable('Unknown queue control')
        row=self.app.chats.mobile_thread(project,chat)
        if not row or row['closed']:raise QueueControlUnavailable('Open the conversation before changing its queue')
        # Original queue inventory creates only genuine existing task scopes.
        refresh=getattr(self.app,'_project_queue_rows',None)
        if callable(refresh):refresh()
        try:detail=self.app.project_queue.mobile_hold(project,chat,held=kind=='hold',receipt=device+':'+key)
        except ValueError as exc:raise QueueControlUnavailable(str(exc)) from exc
        prompt=prompt or ('Hold future work in this conversation' if kind=='hold' else 'Resume future work in this conversation')
        try:
            ident=self.app.conversations.submit(chat,project,'chat',prompt,discussion=True,mobile_key=device+':'+key)
            self.app.conversations.change(ident,'responded','Existing scoped queue control',response='Receptionist: '+detail,allowed=('pending',))
        except ValueError as exc:
            # Policy receipt is already durable. Retry linkage without reapplying
            # the hold and never report that no operation occurred.
            raise RuntimeError('Queue policy operation recorded; chat receipt linkage pending') from exc
        return ident,detail

    def tick(self):
        import time
        now=time.monotonic()
        if now>=getattr(self,'_next_attachment_cleanup',0):
            self._next_attachment_cleanup=now+30
            self.bridge.cleanup_failed_uploads()
        for device,key,_,_ in self.bridge.pending():
            self.bridge.claim(device,key,lambda prompt,kind:self.submit(device,key,prompt,kind))
        for device,key in self.bridge.shared_pending():
            result=self.bridge.claim_shared(device,key)
            if type(result) is int:
                row=self.app.conversations.get(result)
                reload=getattr(self.app,'_reload_chat',None)
                scope=getattr(self.app,'_project_key',None)
                if row and callable(reload) and callable(scope) and (row['project'],row['chat_id'])==(scope(),getattr(self.app,'current_chat',None)):
                    # Refresh transcript only, never change the desktop selection or composer.
                    reload()
    def next_discussion(self,view):
        pending=[]
        for device in self.bridge.paired_devices():
            row=self.app.delegations.next_interactive(self.project,self.chat_id(device),priority=view,dedicated=True)
            if row and row.get('discussion_chat'):
                row=dict(row,mobile_discussion=True)
                pending.append(row)
        for project in self.bridge.authorised_shared_scopes():
            for chat in self.app.chats.mobile_threads(project):
                if chat['closed']:continue
                row=self.app.delegations.next_interactive(project,chat['id'],priority=view,dedicated=True,mobile_only=True)
                if row and row.get('discussion_chat'):
                    pending.append(dict(row,mobile_discussion=True))
                elif row and row.get('attachments')!='[]':
                    try:self.bridge.attachment_reply_scope(row)
                    except (PermissionError,ValueError,OSError,__import__('sqlite3').Error):
                        self.app.conversations.change(row['id'],'cancelled','Mobile attachment authorization expired',allowed=('pending',))
                        continue
                    pending.append(dict(row,mobile_discussion=True))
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
        # Sharing existing desktop conversations requires explicit local consent;
        # migrated devices remain legacy-only until locally paired with these grants.
        selected=[]
        if messagebox.askyesno('Share saved desktop chats?','Allow the paired phone to open and use all saved conversations in '+controller.project+'? This includes existing conversation history. Select no for a separate mobile-only chat.',parent=app):
            selected.append(controller.project)
            for project in app.chats.recent_projects(limit=10):
                if project==controller.project:continue
                if messagebox.askyesno('Add another project?','Also share saved desktop conversations in '+project+' with this phone?',parent=app):
                    selected.append(project)
            if '(general)' not in selected and messagebox.askyesno('Share General chats?','Also share saved General conversations with this phone?',parent=app):
                selected.append('(general)')
        code=host.new_code(selected)
        messagebox.showinfo('Pair Cobble Mobile App','Enter these values on your phone within five minutes:\n\nHTTPS: https://'+host.address+':'+str(host.port)+'\nSHA-256 fingerprint: '+host.pin+'\nOne-time code: '+code,parent=app)
    except Exception as exc:messagebox.showerror('Mobile chat unavailable',str(exc),parent=app)
