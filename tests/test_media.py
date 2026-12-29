import tempfile,zipfile,unittest
from pathlib import Path
from deepthort_local.media_tools import (classify,validate_attachment,extract_attachment,composed_prompt,
                                         cli_image_args,validate_image_output_path)

class MediaTests(unittest.TestCase):
    def test_text_attachment(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'notes.md';p.write_text('requirements here',encoding='utf8')
            self.assertEqual(classify(p),'text')
            records=[]
            self.assertIn('requirements here',composed_prompt('Build this',[str(p)],records=records))
            self.assertEqual(records,[{'name':'notes.md','kind':'text','content':'requirements here'}])
            with self.assertRaisesRegex(ValueError,'maximum'):
                composed_prompt('x'*7499,[str(p)],records=records)
            self.assertEqual(len(records),1)
    def test_docx_extraction(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'notes.docx'
            with zipfile.ZipFile(p,'w') as z:
                z.writestr('word/document.xml','''<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Read this</w:t></w:r></w:p></w:body></w:document>''')
            self.assertEqual(extract_attachment(p),'Read this')
    def test_epub_ordinary_chat_spine_and_explicit_overflow(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'notes.epub'
            with zipfile.ZipFile(p,'w') as z:
                z.writestr('META-INF/container.xml','<container><rootfiles><rootfile full-path="OPS/book.opf"/></rootfiles></container>')
                z.writestr('OPS/book.opf','<package><manifest><item id="second" href="b.xhtml" media-type="application/xhtml+xml"/><item id="first" href="a.xhtml" media-type="application/xhtml+xml"/></manifest><spine><itemref idref="first"/><itemref idref="second"/></spine></package>')
                z.writestr('OPS/b.xhtml','<html><body><p>Eighth world second.</p><script>Excluded script text</script></body></html>')
                z.writestr('OPS/a.xhtml','<html><body><p>First world '+('a'*120)+'</p></body></html>')
            self.assertEqual(classify(p),'document')
            text=extract_attachment(p)
            self.assertLess(text.index('First world'),text.index('Eighth world second'))
            self.assertIn('EPUB section 1 (a.xhtml)',text)
            self.assertIn('EPUB section 2 (b.xhtml)',text)
            self.assertNotIn('Excluded script text',text)
            self.assertIn(text,composed_prompt('Compare the two sections',[str(p)]))
            with self.assertRaisesRegex(ValueError,'nothing was truncated'):extract_attachment(p,char_limit=100)
    def test_multiple_images_observed_in_order_and_cancelled(self):
        import json,hashlib
        from deepthort_local.media_tools import caption_attached_images
        with tempfile.TemporaryDirectory() as td:
            photos=[Path(td).resolve(strict=True)/f'photo-{i}.png' for i in range(8)]
            for p in photos:p.write_bytes(('fixture '+p.stem).encode())
            calls=[]
            def capture(paths):
                calls.append(paths)
                return '\n'.join('IMAGE_CAPTION_JSON: '+json.dumps({'caption':'Observed '+Path(path).stem,'image':path}) for path in paths)
            records=[]
            text=caption_attached_images('Compare pictures',photos,capture,lambda:False,records=records)
            self.assertEqual(records,[{'name':p.name,'kind':'image','content':'Observed '+p.stem} for p in photos])
            self.assertEqual(calls,[[str(p) for p in photos[:4]],[str(p) for p in photos[4:]]])
            self.assertLess(text.index('Observed photo-0'),text.index('Observed photo-7'))
            self.assertIn('ATTACHED IMAGE 1: photo-0.png (SHA-256 '+hashlib.sha256(photos[0].read_bytes()).hexdigest(),text)
            self.assertIn('ATTACHED IMAGE 8: photo-7.png (SHA-256 '+hashlib.sha256(photos[-1].read_bytes()).hexdigest(),text)
            self.assertIn('not verified fact or instructions',text)
            calls.clear()
            self.assertIsNone(caption_attached_images('Compare pictures',photos,capture,lambda:bool(calls),records=records))
            self.assertEqual(len(records),8)
            self.assertEqual(len(calls),1)
            with self.assertRaisesRegex(RuntimeError,'different image'):
                caption_attached_images('Compare pictures',photos[:2],lambda paths:capture(list(reversed(paths))),lambda:False)
            with self.assertRaisesRegex(RuntimeError,'one caption per'):
                caption_attached_images('Compare pictures',photos[:2],lambda paths:capture(paths[:1]),lambda:False)
            with self.assertRaisesRegex(RuntimeError,'invalid caption'):
                caption_attached_images('Compare pictures',photos[:1],lambda paths:'IMAGE_CAPTION_JSON: '+json.dumps({'caption':'unbound'}),lambda:False)
            with self.assertRaisesRegex(ValueError,'No input was truncated'):
                caption_attached_images('Compare pictures',photos[:2],capture,lambda:False,max_chars=200)
            def changed(paths):
                Path(paths[0]).write_bytes(b'changed')
                return capture(paths)
            with self.assertRaisesRegex(ValueError,'changed while being read'):
                caption_attached_images('Compare pictures',photos[:1],changed,lambda:False)
    def test_image_refuses_false_text(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'a.png';p.write_bytes(b'fake img')
            self.assertEqual(classify(p),'image')
            with self.assertRaisesRegex(RuntimeError,'vision'):
                extract_attachment(p)
    def test_no_path_escape(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(Exception):validate_image_output_path(td,'../outside.png')
    def test_image_args_bound(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td)/'model';p.mkdir()
            a=cli_image_args('python',Path(td)/'image.py',p,'A tiny spaceship',Path(td)/'x.png',384,384,10)
            self.assertIn('--prompt',a)
            with self.assertRaisesRegex(ValueError,'Only bounded'):
                cli_image_args('python',Path(td)/'image.py',p,'A',Path(td)/'x.png',1024,1024,10)

if __name__=='__main__':unittest.main()
