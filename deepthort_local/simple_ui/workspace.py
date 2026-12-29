"""Native chat layout, without additional processes or alternate dispatch."""
import tkinter as tk

DARK={
    'base':'#0b1026', 'panel':'#151d3b', 'surface':'#191f46', 'selected':'#eef2ff',
    'subtle':'#abb7d5', 'accent':'#4246b8', 'warning':'#f5a5a7', 'lattice':'#7086bb',
}
LIGHT={
    'base':'#ebeffc', 'panel':'#ffffff', 'surface':'#e0e5f9', 'selected':'#1f2850',
    'subtle':'#435278', 'accent':'#3e43a8', 'warning':'#8c2431', 'lattice':'#687bb5',
}


def classic_slate():
    """The existing reversible contrast repair still changes a real theme."""
    from .chat_interface import PALETTE
    return {**DARK,'base':PALETTE['base'],'panel':'#3b4252','surface':'#434c5e',
            'lattice':PALETTE['lattice'],'accent':'#43517a'}


def dragon_mark(parent):
    canvas=tk.Canvas(parent,width=36,height=36,bg=DARK['panel'],
                     highlightthickness=0,takefocus=False)
    canvas.create_polygon(18,2,33,10,33,26,18,34,3,26,3,10,
                          fill='',outline=DARK['lattice'],width=1)
    canvas.create_line(7,23,13,12,23,12,28,7,27,17,20,21,14,20,11,26,18,30,25,26,
                       fill=DARK['lattice'],width=2,joinstyle='miter')
    canvas.create_line(13,12,9,9,7,12,fill=DARK['lattice'],width=1)
    canvas.create_oval(21,14,23,16,fill=DARK['warning'],outline='')
    return canvas


def lattice_border(parent,vertical=False):
    canvas=tk.Canvas(parent,width=11 if vertical else 1,height=1 if vertical else 11,
                     bg=DARK['base'],highlightthickness=0,takefocus=False)
    canvas.ink=DARK['lattice']
    def paint(event):
        canvas.delete('lattice')
        length=event.height if vertical else event.width
        def points(values):
            return [v for x,y in values for v in ((y,x) if vertical else (x,y))]
        for x in range(0,length+24,24):
            for pattern in (((0,5),(12,1),(24,5),(12,10),(0,5)),((0,2),(12,9),(24,2))):
                canvas.create_line(*points([(x+dx,dy) for dx,dy in pattern]),
                                   fill=canvas.ink,width=1,tags='lattice')
    canvas.bind('<Configure>',paint)
    return canvas


def _clipboard_menu(widget,editable):
    menu=tk.Menu(widget,tearoff=False)
    for label in (('Cut','Copy','Paste') if editable else ('Copy',)):
        menu.add_command(label=label,command=lambda item=label:widget.event_generate(f'<<{item}>>'))
    def context(event):
        if editable:
            widget.focus_set()
        try:
            menu.tk_popup(event.x_root,event.y_root)
        finally:
            menu.grab_release()
        return 'break'
    widget.bind('<Button-3>',context)


def attach_transcript(parent):
    widget=tk.Text(parent,state=tk.DISABLED,wrap='word',font=('Segoe UI',11),
                   padx=15,pady=12,relief='flat',borderwidth=0,takefocus=True)
    _clipboard_menu(widget,False)
    def append_message(speaker,text):
        try:
            widget.config(state=tk.NORMAL)
            widget.insert(tk.END,f'{speaker}: ',('speaker',))
            widget.insert(tk.END,f'{text}\n\n')
            widget.see(tk.END)
        finally:
            widget.config(state=tk.DISABLED)
    return widget,append_message


def _wire_composer(entry,on_send):
    """Attach message editing and sending controls to the real Tk input."""
    def resize_composer(_event=None):
        if not entry.edit_modified():
            return
        # Count logical lines without extracting or re-encoding the message.
        # Long instructions remain scrollable rather than hiding the transcript.
        rows=int(entry.index('end-1c').split('.')[0])
        entry.configure(height=min(6,rows))
        entry.edit_modified(False)

    def send_message(event=None):
        # Tk always maintains one invisible final newline. Keep every real one.
        message=entry.get('1.0','end-1c')
        if message.strip():
            on_send(message)
            entry.delete('1.0',tk.END)
        return 'break'

    def add_line(_event):
        if entry.tag_ranges(tk.SEL):
            entry.delete(tk.SEL_FIRST,tk.SEL_LAST)
        entry.insert(tk.INSERT,'\n')
        entry.see(tk.INSERT)
        return 'break'

    def select_all(_event):
        entry.tag_add(tk.SEL,'1.0','end-1c')
        return 'break'

    entry.bind('<<Modified>>',resize_composer)
    entry.bind('<Shift-Return>',add_line)
    entry.bind('<Control-a>',select_all)
    # Text normally consumes Tab. Retain keyboard navigation to Send and back.
    def next_control(_event):
        entry.tk_focusNext().focus_set()
        return 'break'

    def prior_control(_event):
        entry.tk_focusPrev().focus_set()
        return 'break'

    entry.bind('<Tab>',next_control)
    entry.bind('<Shift-Tab>',prior_control)
    entry.bind('<ISO_Left_Tab>',prior_control)
    entry.bind('<Return>',send_message)
    return send_message


def create_chat(parent,on_send):
    frame=tk.Frame(parent,bg=DARK['base'],padx=5,pady=5)
    frame.columnconfigure(1,weight=1)
    frame.rowconfigure(1,weight=1)
    top,bottom=lattice_border(frame),lattice_border(frame)
    left,right=lattice_border(frame,vertical=True),lattice_border(frame,vertical=True)
    top.grid(row=0,column=0,columnspan=3,sticky='ew')
    bottom.grid(row=3,column=0,columnspan=3,sticky='ew')
    left.grid(row=1,column=0,rowspan=2,sticky='ns')
    right.grid(row=1,column=2,rowspan=2,sticky='ns')
    reader=tk.Frame(frame)
    reader.grid(row=1,column=1,sticky='nsew',padx=5,pady=(5,0))
    transcript,append_message=attach_transcript(reader)
    scrollbar=tk.Scrollbar(reader,command=transcript.yview)
    transcript.config(yscrollcommand=scrollbar.set)
    scrollbar.pack(side='right',fill='y')
    transcript.pack(side='left',fill='both',expand=True)
    composer=tk.Frame(frame,padx=10,pady=10)
    composer.grid(row=2,column=1,sticky='ew',padx=5,pady=(0,5))
    entry=tk.Text(composer,font=('Segoe UI',11),relief='flat',borderwidth=0,highlightthickness=1,
                  height=1,width=1,wrap='word',undo=False,padx=3,pady=3,takefocus=True)
    _clipboard_menu(entry,True)
    send_message=_wire_composer(entry,on_send)
    send=tk.Button(composer,text='Send',command=send_message,relief='flat',padx=14,pady=4)
    send.pack(side='right',padx=(8,0))
    entry.pack(side='left',fill='x',expand=True,ipady=5)

    def theme(palette):
        frame.configure(bg=palette['base'])
        for widget in (reader,composer):
            widget.configure(bg=palette['panel'])
        for border in (top,bottom,left,right):
            border.ink=palette['lattice']
            border.configure(bg=palette['base'])
            border.itemconfigure('lattice',fill=border.ink)
        transcript.configure(bg=palette['panel'],fg=palette['selected'],
                             selectbackground=palette['accent'],selectforeground='white')
        transcript.tag_configure('speaker',foreground=palette['subtle'],font=('Segoe UI',10,'bold'))
        entry.configure(bg=palette['surface'],fg=palette['selected'],insertbackground=palette['selected'],
                        highlightbackground=palette['lattice'],highlightcolor=palette['accent'],
                        selectbackground=palette['accent'],selectforeground='white')
        send.configure(bg=palette['accent'],fg='white',activebackground=palette['accent'],activeforeground='white')
    theme(DARK)
    frame.append_message=append_message
    frame.apply_theme=theme
    frame.focus_composer=entry.focus_set
    frame.composer=entry
    frame.transcript=transcript
    return frame


def create_workspace(parent,on_send,actions):
    split=tk.PanedWindow(parent,orient='horizontal',sashwidth=8,sashpad=1,
                         opaqueresize=True,borderwidth=0,relief='flat')
    nav=tk.Frame(split,padx=12,pady=14,width=165)
    nav.pack_propagate(False)
    chat=create_chat(split,on_send)
    side=tk.Frame(split,padx=12,pady=14,width=225)
    side.pack_propagate(False)
    split.add(nav,minsize=140,stretch='never')
    split.add(chat,minsize=370,stretch='always')
    split.add(side,minsize=195,stretch='never')
    logo=dragon_mark(nav)
    logo.pack(anchor='w',pady=(0,4))
    brand=tk.Label(nav,text='Cobble',font=('Segoe UI',19,'bold'),anchor='w')
    brand.pack(fill='x',pady=(0,10))
    selected=tk.Label(nav,text='Chat',font=('Segoe UI',11,'bold'),padx=8,pady=7,anchor='w')
    selected.pack(fill='x')
    buttons=[]
    for title,action in actions:
        button=tk.Button(nav,text=title,command=action,padx=8,pady=7,anchor='w',relief='flat')
        button.pack(fill='x',pady=(4,0))
        buttons.append(button)
    heading=tk.Label(side,text='Live work',font=('Segoe UI',13,'bold'),anchor='w')
    heading.pack(fill='x',pady=(1,8))
    progress=tk.Label(side,text='No running jobs in this chat.',justify='left',anchor='nw',
                      font=('Segoe UI',10),wraplength=190)
    progress.pack(fill='x',anchor='n')
    side.bind('<Configure>',lambda e:progress.configure(wraplength=max(80,e.width-24)))
    recovery=tk.Frame(side,bg=DARK['panel'])
    resume=tk.Button(recovery,text='Continue',relief='flat')
    cancel=tk.Button(recovery,text='Cancel',relief='flat')
    resume.pack(side='left',padx=(0,4))
    cancel.pack(side='left')
    def set_restart(active,on_resume,on_cancel):
        if active and not recovery.winfo_manager():
            resume.configure(command=on_resume)
            cancel.configure(command=on_cancel)
            recovery.pack(fill='x',pady=(8,0))
        elif not active and recovery.winfo_manager():
            recovery.pack_forget()
    split.set_restart=set_restart

    def set_theme(palette):
        split.configure(bg=palette['base'])
        for panel in (nav,side):
            panel.configure(bg=palette['panel'])
        for label in (brand,heading,progress):
            label.configure(bg=palette['panel'],fg=palette['selected'])
        selected.configure(bg=palette['accent'],fg='white')
        logo.configure(bg=palette['panel'])
        for button in buttons:
            button.configure(bg=palette['surface'],fg=palette['selected'],
                             activebackground=palette['accent'],activeforeground='white')
        chat.apply_theme(palette)

    # Exposed narrowly for normal UI controls and reproducible native checks.
    split.apply_theme=set_theme
    split.set_progress=lambda value:progress.configure(text=value)
    def toggle_inspector():
        # Native Tk can return Tcl window objects here, not Python strings.
        if str(side) in {str(pane) for pane in split.panes()}:
            split.forget(side)
        else:
            split.add(side,minsize=195,stretch='never')
    split.toggle_inspector=toggle_inspector
    set_theme(DARK)
    return split,chat
