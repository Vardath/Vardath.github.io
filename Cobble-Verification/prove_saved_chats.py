"""Open and close a real Windows Tk history tab while preserving records and work."""
import json
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
import tkinter as tk
from tkinter import ttk

archive,receipt=(Path(x).resolve() for x in sys.argv[1:])
sys.path.insert(0,str(archive))
from cobble.state import State
from cobble.ui.saved_chats import open_saved_chats

with TemporaryDirectory(prefix='cobble-saved-chats-') as folder:
    state=State(Path(folder)/'saved.sqlite')
    tok=state.add_chat('project','saved-ideas','Keep older material available.')
    state.finish_chat(tok,'A real preserved response.')
    secret=state.add_chat('other-project','unrelated','A fixture from another project.')
    state.finish_chat(secret,'Test that scopes stay distinct.')
    job=state.register_work('project','saved-ideas','Keep compiling this independent project.',2)
    assert state.claim_work(job)
    root=tk.Tk()
    try:
        root.withdraw()
        history=open_saved_chats(root,state,'project')
        history.update()
        tabs=next(w for w in history.winfo_children() if isinstance(w,ttk.Notebook))
        tools=next(w for w in history.winfo_children() if isinstance(w,ttk.Frame))
        selector=next(w for w in tools.winfo_children() if isinstance(w,ttk.Combobox))
        by_label={w['text']:w for w in tools.winfo_children() if isinstance(w,ttk.Button)}
        assert tabs.tabs()==()
        assert tuple(selector['values'])==('saved-ideas',)
        by_label['Open'].invoke()
        history.update()
        frame=tabs.nametowidget(tabs.tabs()[0])
        text=next(w for w in frame.winfo_children() if isinstance(w,tk.Text))
        assert text['state']==tk.DISABLED and 'A real preserved response.' in text.get('1.0','end')
        assert tabs.bind('<Button-3>')
        by_label['Close tab'].invoke()
        history.update()
        assert tabs.tabs()==()
        assert state.history('project','saved-ideas')[-1]['response']=='A real preserved response.'
        assert state.latest_work('project','saved-ideas',job)['state']=='running'
    finally:
        root.destroy()
data={'platform':sys.platform,'no_saved_chats_auto_opened':True,'saved_conversation_visible_read_only':True,
      'close_view_preserves_saved_record_and_activity':True,'context_menu_binding_present':True}
receipt.write_text(json.dumps(data,indent=2),encoding='utf-8')
print(json.dumps(data))
