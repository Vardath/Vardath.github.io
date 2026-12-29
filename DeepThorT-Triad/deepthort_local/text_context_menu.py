"""Standard platform text editing popup, installed on Tk widget classes.

Use Tk's platform menu and clipboard. Never read the clipboard merely to
display a menu, nor allow editing of disabled/read-only widgets.
"""
import tkinter as tk
from tkinter import ttk

CLASSES=('Text','Entry','TEntry','Spinbox','TSpinbox','TCombobox')

def editable(widget):
    try:
        return str(widget.cget('state')) not in ('disabled','readonly')
    except tk.TclError:return False

def password(widget):
    if isinstance(widget,tk.Text):return False
    try:return bool(widget.cget('show'))
    except tk.TclError:return False

def selection(widget):
    try:
        if isinstance(widget,tk.Text):
            return widget.get('sel.first','sel.last')
        if widget.selection_present():
            return widget.get()[widget.index('sel.first'):widget.index('sel.last')]
    except tk.TclError:pass
    return ''

def select_all(widget):
    try:
        if isinstance(widget,tk.Text):
            widget.tag_add('sel','1.0','end-1c')
        else:
            widget.selection_range(0,'end')
        return 'break'
    except tk.TclError:return 'break'

def copy(widget):
    if password(widget):return
    text=selection(widget)
    if text:
        widget.clipboard_clear()
        widget.clipboard_append(text)

def delete(widget):
    if not editable(widget) or not selection(widget):return
    try:
        if isinstance(widget,tk.Text):widget.delete('sel.first','sel.last')
        else:widget.delete('sel.first','sel.last')
    except tk.TclError:pass

def cut(widget):
    if editable(widget) and not password(widget) and selection(widget):
        copy(widget)
        delete(widget)

def paste(widget):
    if editable(widget):
        try:widget.event_generate('<<Paste>>')
        except tk.TclError:pass

def undo_redo(widget,action):
    if not editable(widget) or not isinstance(widget,tk.Text) or not widget.cget('undo'):return
    try:getattr(widget,'edit_'+action)()
    except tk.TclError:pass

class TextContextMenu:
    def __init__(self,root):
        self.root=root
        self.menu=tk.Menu(root,tearoff=False)
        # Class bindings apply to current and subsequently created text fields,
        # including child dialogs. Widget-specific handlers may take precedence.
        for cls in CLASSES:
            root.bind_class(cls,'<Button-3>',self.popup,add='+')
            root.bind_class(cls,'<Shift-F10>',self.keyboard_popup,add='+')
            root.bind_class(cls,'<Menu>',self.keyboard_popup,add='+')
            root.bind_class(cls,'<Control-a>',lambda e:select_all(e.widget))

    def populate(self,widget):
        menu=self.menu
        menu.delete(0,'end')
        can_edit=editable(widget)
        selected=bool(selection(widget))
        secret=password(widget)
        def command(label,callback,enabled=True,accelerator=''):
            menu.add_command(label=label,command=callback,accelerator=accelerator,
                             state='normal' if enabled else 'disabled')
        if isinstance(widget,tk.Text) and widget.cget('undo'):
            command('Undo',lambda:undo_redo(widget,'undo'),can_edit,'Ctrl+Z')
            command('Redo',lambda:undo_redo(widget,'redo'),can_edit,'Ctrl+Y')
            menu.add_separator()
        command('Cut',lambda:cut(widget),can_edit and selected and not secret,'Ctrl+X')
        command('Copy',lambda:copy(widget),selected and not secret,'Ctrl+C')
        command('Paste',lambda:paste(widget),can_edit,'Ctrl+V')
        command('Delete',lambda:delete(widget),can_edit and selected,'Del')
        menu.add_separator()
        command('Select All',lambda:select_all(widget),True,'Ctrl+A')
        extra=getattr(widget,'_text_menu_extra',None)
        if callable(extra):
            actions=extra()
            if actions:
                menu.add_separator()
                for label,callback in actions:command(label,callback)
        return menu

    def popup(self,event):
        widget=event.widget
        if widget.winfo_class() not in CLASSES:return
        # Preserve existing selected text. Otherwise place the insertion
        # cursor at the clicked location for conventional paste behaviour.
        try:
            widget.focus_set()
            if editable(widget) and not selection(widget):
                if isinstance(widget,tk.Text):widget.mark_set('insert','@%d,%d'%(event.x,event.y))
                else:widget.icursor(widget.index('@%d'%event.x))
        except tk.TclError:pass
        return self._show(widget,event.x_root,event.y_root)

    def keyboard_popup(self,event):
        widget=event.widget
        return self._show(widget,widget.winfo_rootx()+8,
                          widget.winfo_rooty()+min(24,widget.winfo_height()))

    def _show(self,widget,x,y):
        menu=self.populate(widget)
        try:menu.tk_popup(x,y)
        finally:menu.grab_release()
        return 'break'

def install(root):
    current=getattr(root,'_native_text_context_menu',None)
    if current is None:
        current=TextContextMenu(root)
        root._native_text_context_menu=current
    return current
