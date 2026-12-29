"""Saved conversations open only when selected; closing a view never closes a job."""
import tkinter as tk
from tkinter import ttk


def open_saved_chats(root,store,project):
    window=tk.Toplevel(root)
    window.title('Saved conversations')
    window.geometry('760x500')
    toolbar=ttk.Frame(window)
    toolbar.pack(fill='x',padx=8,pady=8)
    ttk.Label(toolbar,text='Open a saved conversation:').pack(side='left')
    names=tuple(row['chat'] for row in store.conversation_index(project))
    choice=ttk.Combobox(toolbar,values=names,state='readonly',width=34)
    choice.pack(side='left',padx=6)
    if names:
        choice.current(0)
    tabs=ttk.Notebook(window)
    tabs.pack(fill='both',expand=True,padx=8,pady=(0,8))
    opened={}
    def open_tab():
        name=choice.get()
        if name not in names:
            return
        if name in opened:
            tabs.select(opened[name])
            return
        frame=ttk.Frame(tabs)
        view=tk.Text(frame,wrap='word',undo=False)
        bar=ttk.Scrollbar(frame,command=view.yview)
        view['yscrollcommand']=bar.set
        bar.pack(side='right',fill='y')
        view.pack(side='left',fill='both',expand=True)
        for row in store.history(project,name,limit=200):
            view.insert('end','You\n'+row['request']+'\n\n')
            if row['response']:
                view.insert('end','Receptionist\n'+row['response']+'\n\n')
        view.configure(state='disabled')
        tabs.add(frame,text=name)
        opened[name]=frame
        tabs.select(frame)
    def close_name(name):
        child=opened.pop(name,None)
        if child is not None:
            tabs.forget(child)
            child.destroy()
    def reveal_menu(event):
        try:
            address=tabs.tabs()[tabs.index(f'@{event.x},{event.y}')]
            selected=next((tag for tag,frame in opened.items() if str(frame)==address),None)
        except (tk.TclError,IndexError):
            return
        if selected is not None:
            menu=tk.Menu(tabs,tearoff=False)
            menu.add_command(label='Close this conversation tab',command=lambda:close_name(selected))
            try:
                menu.tk_popup(event.x_root,event.y_root)
            finally:
                menu.grab_release()
    open_button=ttk.Button(toolbar,text='Open',command=open_tab)
    open_button.pack(side='left')
    if not names:
        open_button.configure(state='disabled')
    def close_selected():
        item=tabs.select()
        name=next((value for value,frame in opened.items() if str(frame)==item),None)
        if name is not None:
            close_name(name)
    ttk.Button(toolbar,text='Close tab',command=close_selected).pack(side='left',padx=6)
    tabs.bind('<Button-3>',reveal_menu)
    return window
