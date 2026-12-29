"""Read-only assistant library gallery and genuine, bounded avatar playback."""
from __future__ import annotations
import io
import re
import tempfile
from pathlib import Path
from . import assistant_library as lib
from . import assistant_library_update as update
from .action_guards import snapshot_file
from .source_security import exclusions
from .texture_pixels import image_module

def named_catalog(brief):
    if not isinstance(brief,str):return None
    pattern=r"""(?:"([^"\r\n]+\.db)"|'([^'\r\n]+\.db)'|(?<![\w/\\.])([\w./\\-]+\.db)(?![\w.]))"""
    found=[next(v for v in m.groups() if v is not None).replace('\\','/') for m in re.finditer(pattern,brief,re.I)]
    if len(set(found))>1:raise ValueError('Name one assistant catalog to preview')
    return found[0] if found else None

def preview_frames(raw):
    lib._avatar(raw)
    Image=image_module()
    result=[]
    with Image.open(io.BytesIO(raw),formats=['PNG','GIF','WEBP']) as image:
        for i in range(image.n_frames if hasattr(image,'n_frames') else 1):
            image.seek(i)
            with image.convert('RGBA') as frame:
                frame.thumbnail((192,192),Image.Resampling.LANCZOS)
                duration=image.info.get('duration',100)
                if not isinstance(duration,(int,float)) or not 0<duration<=60000:duration=100
                # Preview-only frame pacing: no faster than 25fps, no longer
                # than 60 seconds per frame. Original stored bytes are untouched.
                result.append((frame.size,frame.tobytes(),max(40,int(duration))))
    return result

class Gallery:
    def __init__(self,root,relative,exclude=()):
        root=Path(root).resolve(strict=True)
        prior=update.paths(root,{'catalog':relative,'assets':[]},exclusions(exclude))[0]
        self.temp=tempfile.TemporaryDirectory(prefix='cobble-gallery-')
        try:
            copy=update._copy_source(prior,snapshot_file(prior),self.temp.name)
            update._verified(copy)
            self.catalog=lib.AssistantLibrary(copy)
            self.assets=self.catalog.list_assets(update.SCOPE)
            self.selection=self.catalog.selected_avatar(update.SCOPE)
        except Exception:
            self.close()
            raise
    def frames(self,ident,version):
        if not any(r['id']==ident and r['category']=='avatar' and 1<=version<=r['version'] for r in self.assets):
            raise ValueError('No such avatar revision in this library')
        return preview_frames(self.catalog.read_asset(update.SCOPE,ident,version))
    def close(self):self.temp.cleanup()

class Playback:
    """Timer owner; cancels every old callback on change, pause or window close."""
    def __init__(self,schedule,cancel,render):
        self.schedule=schedule;self.cancel=cancel;self.render=render
        self.pending=None;self.frames=[];self.index=0;self.generation=0
    def stop(self):
        self.generation+=1
        if self.pending is not None:
            self.cancel(self.pending);self.pending=None
    def set(self,frames):
        self.stop();self.frames=frames;self.index=0
        if frames:self._next(self.generation)
    def _next(self,generation):
        if generation!=self.generation or not self.frames:return
        self.pending=None
        frame=self.frames[self.index]
        self.render(frame)
        if len(self.frames)>1:
            self.index=(self.index+1)%len(self.frames)
            self.pending=self.schedule(frame[2],lambda:self._next(generation))
    def resume(self):
        self.stop()
        if self.frames:self._next(self.generation)

def open_window(parent,gallery):
    import tkinter as tk
    from tkinter import ttk
    from PIL import ImageTk
    Image=image_module()
    dialog=tk.Toplevel(parent);dialog.title('Cobble assistant asset library')
    dialog.geometry('820x500');dialog.minsize(560,340)
    ttk.Label(dialog,text='Read-only catalog preview. Revise or select an avatar via chat.').pack(anchor='w',padx=8,pady=8)
    body=ttk.Frame(dialog);body.pack(fill='both',expand=True,padx=8,pady=4)
    listing=ttk.Treeview(body,columns=('category','version','origin'),show='tree headings',selectmode='browse')
    for col,title,width in (('#0','Name',190),('category','Category',85),('version','Revision',65),('origin','Origin',100)):
        listing.heading(col,text=title);listing.column(col,width=width,stretch=True)
    listing.pack(side='left',fill='both',expand=True)
    panel=ttk.Frame(body);panel.pack(side='right',fill='both',padx=8)
    avatar=ttk.Label(panel,text='Select an avatar');avatar.pack(pady=8)
    caption=ttk.Label(panel,text='',wraplength=200);caption.pack()
    def render(frame):
        size,raw,_=frame
        with Image.frombytes('RGBA',size,raw) as im:
            photo=ImageTk.PhotoImage(im,master=dialog)
        avatar.configure(image=photo,text='');avatar.image=photo
    player=Playback(dialog.after,dialog.after_cancel,render)
    rows={}
    for row in gallery.assets:
        ident=row['id'];rows[ident]=row
        listing.insert('', 'end',iid=ident,text=row['name'],values=(row['category'],row['version'],row['origin']))
    def show(ident,version):
        player.set([]);avatar.configure(image='',text='No avatar preview');avatar.image=None
        row=rows[ident]
        caption.configure(text=f"{row['name']} · revision {version} · {row['origin']}")
        if row['category']=='avatar':
            try:player.set(gallery.frames(ident,version))
            except (OSError,ValueError):caption.configure(text='Avatar preview unavailable; source was preserved.')
    def selected(_event):
        ids=listing.selection()
        if ids and ids[0] in rows:show(ids[0],rows[ids[0]]['version'])
    listing.bind('<<TreeviewSelect>>',selected)
    if gallery.selection and gallery.selection['id'] in rows:
        show(gallery.selection['id'],gallery.selection['version'])
    buttons=ttk.Frame(panel);buttons.pack(pady=8)
    ttk.Button(buttons,text='Pause',command=player.stop).pack(side='left')
    ttk.Button(buttons,text='Play',command=player.resume).pack(side='left')
    def closed(event):
        if event.widget is dialog:
            player.stop();gallery.close()
    dialog.bind('<Destroy>',closed,add='+')
    dialog.bind('<Unmap>',lambda event:player.stop() if event.widget is dialog else None,add='+')
    dialog.protocol('WM_DELETE_WINDOW',dialog.destroy)
    return dialog
