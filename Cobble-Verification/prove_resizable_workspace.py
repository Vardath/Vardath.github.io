"""Test the real Tk workspace geometry and controls from the exact installed app."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import tkinter as tk

archive,receipt=(Path(arg).resolve() for arg in sys.argv[1:])
sys.path.insert(0,str(archive))
from cobble.ui.workspace import create_workspace, DARK, LIGHT, classic_slate


def walk(widget):
    for child in widget.winfo_children():
        yield child
        yield from walk(child)


root=tk.Tk()
called=[]
try:
    root.geometry('1040x670')
    workspace,chat=create_workspace(root,lambda value:called.append(('send',value)),
                                   [('Work queue',lambda:called.append(('queue',None)))])
    workspace.pack(fill='both',expand=True)
    root.update()
    assert len(workspace.panes())==3
    width=chat.winfo_width()
    left_x,left_y=workspace.sash_coord(0)
    workspace.sash_place(0,left_x+34,left_y)
    root.update()
    assert chat.winfo_width()!=width, (width,chat.winfo_width())
    root.geometry('760x500')
    root.update()
    entry=next(w for w in walk(chat) if isinstance(w,tk.Entry))
    transcript=next(w for w in walk(chat) if isinstance(w,tk.Text))
    assert entry.winfo_ismapped() and entry.winfo_width()>100
    assert transcript.winfo_ismapped() and transcript['state']==tk.DISABLED

    chat.append_message('You','Saved text can be copied.')
    transcript.tag_add(tk.SEL,'1.0','1.end')
    transcript.event_generate('<<Copy>>')
    root.update()
    assert root.clipboard_get()=='You: Saved text can be copied.'
    entry.insert(0,'Check real progress.')
    send=next(w for w in walk(chat) if isinstance(w,tk.Button) and w['text']=='Send')
    send.invoke()
    queue=next(w for w in walk(workspace) if isinstance(w,tk.Button) and w['text']=='Work queue')
    queue.invoke()
    assert called==[('send','Check real progress.'),('queue',None)]
    assert entry.get()==''
    workspace.set_progress('Job #3 is running.')
    root.update()
    assert any(w['text']=='Job #3 is running.' for w in walk(workspace) if isinstance(w,tk.Label))
    workspace.toggle_inspector()
    root.update()
    assert len(workspace.panes())==2
    workspace.toggle_inspector()
    root.update()
    assert len(workspace.panes())==3
    assert len([w for w in walk(chat) if isinstance(w,tk.Canvas) and w.find_withtag('lattice')])==4
    assert transcript['background']==DARK['panel']
    workspace.apply_theme(LIGHT)
    root.update()
    assert transcript['background']==LIGHT['panel'] and entry['background']==LIGHT['surface']
    from cobble.ui.chat_interface import PALETTE
    workspace.apply_theme(classic_slate())
    root.update()
    assert all(w.ink==PALETTE['lattice'] for w in walk(chat) if isinstance(w,tk.Canvas))
finally:
    root.destroy()

proof=dict(platform=sys.platform, real_window_draggable_three_panes=True,
           narrow_window_kept_compose_visible=True, copied_readonly_prior_reply=True,
           original_send_and_queue_callbacks_called=True, live_inspector_hides_restores=True,
           four_panels_lattice_borders_drawn=True, palette_changed_entire_chat=True,
           app_archive_sha256=sha256(archive.read_bytes()).hexdigest())
receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
print(json.dumps(proof))
