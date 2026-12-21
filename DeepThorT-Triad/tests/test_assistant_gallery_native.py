"""Explicit native Tk smoke test; run only on a GUI-capable CI runner."""
import json
import tempfile
import time
import unittest
from pathlib import Path
import tkinter as tk
from PIL import Image
from deepthort_local import assistant_gallery as g,assistant_library_build as build,assistant_library_update as update

def descendants(widget):
    for child in widget.winfo_children():
        yield child
        yield from descendants(child)

class NativeGalleryTests(unittest.TestCase):
    def test_window_displays_changing_frames_and_closes(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp).resolve()
            a=Image.new('RGB',(12,12),'red');b=Image.new('RGB',(12,12),'blue')
            a.save(path/'pet.gif',save_all=True,append_images=[b],duration=200,loop=0)
            a.close();b.close()
            (path/'spec.json').write_text(json.dumps({'assets':[{'name':'pet','path':'pet.gif','category':'avatar','origin':'owner_import'}]}))
            plan,_=build.review(path,'spec.json','original.db');result=build.execute(path,plan)
            (path/'select.json').write_text(json.dumps({'catalog':'original.db','assets':[],'select':{'id':result['assets'][0]['id'],'version':1}}))
            plan,_=update.review(path,'select.json','selected.db');update.execute(path,plan)
            before=(path/'selected.db').read_bytes()
            root=tk.Tk();root.withdraw()
            gallery=g.Gallery(path,'selected.db')
            try:
                dialog=g.open_window(root,gallery)
                root.update()
                colors=set();deadline=time.monotonic()+2
                while time.monotonic()<deadline:
                    root.update()
                    for widget in descendants(dialog):
                        photo=getattr(widget,'image',None)
                        if photo is not None:
                            value=root.tk.call(str(photo),'get',0,0)
                            colors.add(tuple(map(int,value)))
                    if {(255,0,0),(0,0,255)}<=colors:break
                    time.sleep(.02)
                self.assertTrue({(255,0,0),(0,0,255)}<=colors,colors)
                dialog.destroy();root.update()
                self.assertEqual((path/'selected.db').read_bytes(),before)
                self.assertFalse(Path(gallery.temp.name).exists())
            finally:
                root.destroy();gallery.close()
if __name__=='__main__':unittest.main()
