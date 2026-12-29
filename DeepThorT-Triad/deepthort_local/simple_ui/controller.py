"""The simple workspace is a view over one original Cobble controller."""
from .workspace import create_workspace

class SimpleWorkspace:
    def __init__(self, owner):
        self.owner=owner
        self.visible=False
        self.scope=None
        self.rows=()
        self.progress=None
        self.frame,self.chat=create_workspace(owner,self.submit,(
            ('New chat',owner._new_chat),('Saved chats',owner._pick_conversation),
            ('Choose project',owner._choose_project),('Attach files',owner._add_attachments),
            ('Start AI',owner._start_ai),('Install AI',self.install),
            ('Work queue',lambda:self.show_advanced(1)),
            ('Settings',lambda:self.show_advanced(12)),
            ('Advanced tools',self.show_advanced)))
        owner.bind('<F6>',self.toggle,add='+')

    def install(self):
        self.owner._install_ai()
        if getattr(self.owner,'installing',False):self.show_advanced(4)

    def submit(self,message):
        # No secondary model dispatcher or separate database. Every request,
        # attachment, project route and approval uses the original controller.
        self.owner._queue_input('chat',prompt_override=message)
        self.refresh()

    def show(self):
        if self.visible:return
        self.frame.place(x=0,y=0,relwidth=1,relheight=1)
        self.frame.lift()
        self.visible=True
        self.refresh()
        self.chat.focus_composer()

    def show_advanced(self,tab=None):
        if tab is not None:self.owner.tabs.select(tab)
        self.frame.place_forget()
        self.visible=False

    def toggle(self,_event=None):
        if self.visible:self.show_advanced()
        else:self.show()
        return 'break'

    def refresh(self):
        if not self.visible:return
        scope=getattr(self.owner,'_transcript_scope',None)
        rows=tuple(getattr(self.owner,'_transcript_rows',()))
        previous=self.rows
        if scope!=self.scope or rows!=previous:
            view=self.chat.transcript
            same=scope==self.scope
            if same and rows[:len(previous)]==previous:
                start='end-1c'
                changed=rows[len(previous):]
            else:
                start='1.0'
                changed=rows
            follow=not same or (not view.tag_ranges('sel') and view.yview()[1]>=.999)
            view.configure(state='normal')
            try:
                if start=='1.0':view.delete('1.0','end')
                for label,_tag,body,_style in changed:
                    view.insert('end-1c',label,('speaker',))
                    view.insert('end-1c',body)
            finally:
                view.configure(state='disabled')
            if follow:view.see('end')
            self.scope,self.rows=scope,rows
        status=self.owner.reply_notice.get()
        restart=self.owner.restart_notice.get()
        status=status + ('\n\n'+restart if restart else '')
        self.frame.set_restart(bool(restart),
            lambda:self.owner._pick_restart_choice('continue'),
            lambda:self.owner._pick_restart_choice('cancel'))
        if self.progress!=status:
            self.frame.set_progress(status)
            self.progress=status
