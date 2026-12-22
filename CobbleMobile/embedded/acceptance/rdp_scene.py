"""Benign visual/input test app in the dedicated disposable xrdp session."""
import tkinter as tk
from pathlib import Path

def layout_scene(root,canvas):
    # The owned Xorg fixture intentionally starts no desktop window manager.
    # EWMH fullscreen is therefore not a promise of actual screen geometry.
    # Draw a real unmanaged window over the full X screen and prove it mapped.
    width,height=root.winfo_screenwidth(),root.winfo_screenheight()
    if width<200 or height<200:raise RuntimeError('Unexpected X screen dimensions')
    root.overrideredirect(True)
    root.geometry(f'{width}x{height}+0+0')
    canvas.pack(fill='both',expand=True)
    root.update_idletasks();root.update()
    if not root.winfo_ismapped():root.wait_visibility()
    root.update()
    if (root.winfo_rootx(),root.winfo_rooty(),root.winfo_width(),root.winfo_height())!=(0,0,width,height):
        raise RuntimeError('Owned scene did not map to the complete X screen')
    if (canvas.winfo_width(),canvas.winfo_height())!=(width,height):
        raise RuntimeError('Owned scene canvas did not fill the X screen')
    canvas.focus_force()
    root.update()
    print(f'Owned scene mapped to {width}x{height}; canvas fills screen',flush=True)

def main():
    root=tk.Tk();root.title('Cobble owned RDP fixture')
    canvas=tk.Canvas(root,bg='#0dcc4a',highlightthickness=0,borderwidth=0)
    log=Path.home()/'cobble-rdp-events.txt'
    def mark(name,colour):
        canvas.configure(bg=colour)
        canvas.update_idletasks()
        with log.open('a',encoding='ascii') as out:out.write(name+'\n')
    canvas.bind('<Button-1>',lambda ev:mark('CLICK','#d2119a'))
    root.bind('<KeyPress-a>',lambda ev:mark('KEY_A','#164bd2'))
    root.bind('<Escape>',lambda ev:mark('ESC','#ed8a15'))
    layout_scene(root,canvas)
    mark('READY','#0dcc4a')
    root.mainloop()

if __name__=='__main__':main()
