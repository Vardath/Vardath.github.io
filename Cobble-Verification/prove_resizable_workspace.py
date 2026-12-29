"""Test the real Tk workspace geometry and controls from the exact installed app."""
from hashlib import sha256
import json
from pathlib import Path
import sys
import tkinter as tk
from tempfile import TemporaryDirectory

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
    entry=next(w for w in walk(chat) if isinstance(w,tk.Text) and w['state']==tk.NORMAL)
    transcript=next(w for w in walk(chat) if isinstance(w,tk.Text) and w['state']==tk.DISABLED)
    assert entry.winfo_ismapped() and entry.winfo_width()>100
    assert transcript.winfo_ismapped() and transcript['state']==tk.DISABLED

    chat.append_message('You','Saved text can be copied.')
    transcript.tag_add(tk.SEL,'1.0','1.end')
    transcript.event_generate('<<Copy>>')
    root.update()
    assert root.clipboard_get()=='You: Saved text can be copied.'
    entry.insert('1.0','Check real progress.')
    send=next(w for w in walk(chat) if isinstance(w,tk.Button) and w['text']=='Send')
    send.invoke()
    queue=next(w for w in walk(workspace) if isinstance(w,tk.Button) and w['text']=='Work queue')
    queue.invoke()
    assert called==[('send','Check real progress.'),('queue',None)]
    assert entry.get('1.0','end-1c')==''
    entry.focus_force()
    root.update()
    entry.insert('1.0','First line')
    entry.mark_set(tk.INSERT,'end-1c')
    entry.event_generate('<Shift-Return>',when='now')
    entry.insert(tk.INSERT,'Second line')
    assert entry.get('1.0','end-1c')=='First line\nSecond line'
    assert len(called)==2
    entry.event_generate('<Return>',when='now')
    assert called[-1]==('send','First line\nSecond line')

    # Pasting this large, Unicode test brief exercises real Tk clipboard and
    # Enter behavior. It contains no executable requests for its subsections.
    lead='Build this Windows desktop application as a usable installer. Keep this request.\n\n'
    paragraph='Describe the local records and evidence, without installing auxiliary tools. Café ink.  \n'
    sections=[]
    for i in range(40):
        block=f'## Requirement {i+1} — Evidence\n\n'+paragraph*21+'\n'
        if i<15:
            block+=f'### Scenario {chr(65+i)} — Verify\n\nRetain the original evidence.\n\n'
        sections.append(block)
    brief=lead+''.join(sections)
    assert len(brief.encode('utf-8'))>70_000
    root.clipboard_clear()
    root.clipboard_append(brief)
    entry.event_generate('<<Paste>>',when='now')
    root.update()
    assert entry.get('1.0','end-1c')==brief
    assert int(entry['height'])==6 and transcript.winfo_ismapped()
    entry.event_generate('<Return>',when='now')
    assert called[-1]==('send',brief)
    root.update()
    assert entry.get('1.0','end-1c')=='' and int(entry['height'])==1

    # Follow the unaltered callback text into the packaged Receptionist and
    # real brief ledger. Retention and dispatch are separate release gates.
    from cobble.commission import CommissionWorker
    from cobble.reception import Reception
    from cobble.software_work import WorkHub
    from cobble.state import State
    with TemporaryDirectory(prefix='cobble-gui-brief-') as work:
        state=State(Path(work)/'state.sqlite')
        controller=Reception(state,'project','chat',None,work=WorkHub(
            commission=CommissionWorker(state,'project','chat')))
        try:
            reply=controller.submit(called[-1][1]).result(timeout=20)
            assert 'retained the exact build brief' in reply
            controller.work.commission.pool.shutdown(wait=True)
            assert state.history('project','chat')[0]['request']==brief
            saved=state.commission_order('project','chat',1)
            scope=json.loads(saved['brief_index'])
            assert saved['original']==brief and scope['brief_sha256']==sha256(brief.encode()).hexdigest()
            assert sum(x['kind']=='section' for x in scope['index'])==40
            assert sum(x['kind']=='scenario' for x in scope['index'])==15
            assert len(state.list_work('project','chat'))==1
        finally:
            controller.close()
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
           shift_enter_does_not_submit=True, clipboard_large_brief_and_terminal_newlines_preserved=True,
           composer_height_bounded=True, real_brief_ledger_matches_full_utf8_input=True,
           only_retained_not_full_build=True,
           app_archive_sha256=sha256(archive.read_bytes()).hexdigest())
receipt.write_text(json.dumps(proof,indent=2),encoding='utf-8')
print(json.dumps(proof))
