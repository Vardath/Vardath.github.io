import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from PIL import Image
from deepthort_local import assistant_gallery as g,assistant_library_build as build
from deepthort_local.chat_action_router import resolve,invoke
from unittest.mock import Mock

class GalleryTests(unittest.TestCase):
    def test_actual_gif_frames_and_exact_source(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            a=Image.new('RGBA',(16,16),'red');b=Image.new('RGBA',(16,16),'blue')
            a.save(root/'pet.gif',save_all=True,append_images=[b],duration=[80,160],loop=0)
            a.close();b.close()
            spec={'assets':[{'name':'pet','path':'pet.gif','category':'avatar','origin':'owner_import'}]}
            (root/'spec.json').write_text(json.dumps(spec))
            plan,_=build.review(root,'spec.json','catalog.db');result=build.execute(root,plan)
            original=(root/'catalog.db').read_bytes()
            gallery=g.Gallery(root,'catalog.db')
            try:
                key=result['assets'][0]['id'];frames=gallery.frames(key,1)
                self.assertEqual([x[2] for x in frames],[80,160])
                self.assertEqual(frames[0][1][:4],bytes((255,0,0,255)))
                self.assertEqual(frames[1][1][:4],bytes((0,0,255,255)))
                self.assertEqual((root/'catalog.db').read_bytes(),original)
                self.assertFalse((root/'catalog.db-wal').exists())
            finally:gallery.close()
    def test_playback_real_frames_pause_and_stale_callbacks(self):
        calls=[];pending={};counter=[0]
        def schedule(delay,fn):
            counter[0]+=1;pending[counter[0]]=fn;return counter[0]
        def cancel(key):pending.pop(key,None)
        player=g.Playback(schedule,cancel,calls.append)
        red=((1,1),b'red',80);blue=((1,1),b'blue',160)
        player.set([red,blue]);first=pending.pop(1);first()
        self.assertEqual(calls,[red,blue])
        stale=pending[2];player.stop();stale()
        self.assertEqual(calls,[red,blue]);self.assertEqual(pending,{})
        player.resume();self.assertEqual(calls[-1],red)
        player.set([blue]);self.assertEqual(calls[-1],blue);self.assertEqual(pending,{})
    def test_chat_open_explicit_catalog(self):
        phrase='Open assistant library "my library.db"'
        self.assertEqual(g.named_catalog(phrase),'my library.db')
        self.assertEqual(g.named_catalog('Open assistant library folder/catalog.db'),'folder/catalog.db')
        self.assertIsNone(g.named_catalog('Open assistant library'))
        with self.assertRaises(ValueError):g.named_catalog('Open first.db and second.db')
        row=resolve(phrase)
        self.assertEqual(row['id'],'show_assistant_gallery')
        handler=Mock(return_value='opened')
        self.assertEqual(invoke(SimpleNamespace(_show_assistant_gallery=handler),row['id'],phrase),'opened')
        handler.assert_called_once_with(brief=phrase)

if __name__=='__main__':unittest.main()
