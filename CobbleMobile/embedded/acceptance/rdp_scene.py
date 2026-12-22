"""Benign visual/input test app in the dedicated disposable xrdp session."""
import tkinter as tk
from pathlib import Path
root=tk.Tk();root.title('Cobble owned RDP fixture');root.attributes('-fullscreen',True)
canvas=tk.Canvas(root,bg='#0dcc4a',highlightthickness=0);canvas.pack(fill='both',expand=True)
log=Path.home()/'cobble-rdp-events.txt'
def mark(name,colour):
    with log.open('a',encoding='ascii') as out:out.write(name+'\n')
    canvas.configure(bg=colour)
canvas.bind('<Button-1>',lambda ev:mark('CLICK','#d2119a'))
root.bind('<KeyPress-a>',lambda ev:mark('KEY_A','#164bd2'))
root.bind('<Escape>',lambda ev:mark('ESC','#ed8a15'))
root.after(100,canvas.focus_set)
mark('READY','#0dcc4a')
root.mainloop()
